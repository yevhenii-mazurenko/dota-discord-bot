# Discord-бот для Dota 2 серверов: ники, позиции, сбор пати, профили OpenDota.
# Работает на любом количестве серверов: настройки каждого сервера хранятся в bot.db
# и меняются командой /settings прямо в Discord, без правки кода.
# Языки: английский и русский (см. i18n.py).
#
# Запуск:  python bot.py

import asyncio
import os
import traceback
import random
import re
from pathlib import Path

import aiohttp
import discord
from discord import app_commands
from discord.app_commands import Choice

import storage
from i18n import LANG_NAMES, SUPPORTED, CommandTranslator, games, guild_lang, t, user_lang

# ===================== ОБЩИЕ НАСТРОЙКИ =====================

def _load_env(path: Path) -> None:
    """Читает KEY=VALUE из файла .env рядом с bot.py (без лишних библиотек)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(Path(__file__).with_name(".env"))

# Токен берётся из файла .env (строка DISCORD_TOKEN=...). Файл .env не попадает в git.
TOKEN = os.environ.get("DISCORD_TOKEN", "")
# Статус бота «Смотрит ...» — один на все серверы, можно поменять строкой BOT_STATUS=... в .env
BOT_STATUS = os.environ.get("BOT_STATUS", "over the server")
EMBED_COLOR = discord.Color.from_rgb(194, 60, 42)  # тёмно-красный, как в Dota

# Ограничения навигации, чтобы карточка влезала в лимиты Discord
NAV_MAX_SECTIONS = 8
NAV_MAX_CHANNELS = 10

# Позиции (/setup_roles): название роли на сервере, эмодзи, ключ текста в i18n.py.
# Названия ролей одинаковые на всех языках. Если ролей нет, /setup_roles создаст их сам.
POSITIONS = [
    ("POS 1 (Carry)", "⚔️", "pos1"),
    ("POS 2 (Mid)", "🔮", "pos2"),
    ("POS 3 (Offlane)", "🛡️", "pos3"),
    ("POS 4 (Soft Support)", "🌀", "pos4"),
    ("POS 5 (Hard Support)", "💚", "pos5"),
]
# Подписи позиций в меню команды /party (переводятся через i18n.COMMANDS)
POSITION_CHOICES = ["⚔️ Carry", "🔮 Mid", "🛡️ Offlaner", "🌀 Soft support", "💚 Hard support"]

PARTY_MODES = {
    "ranked": "Ranked", "normal": "Normal", "turbo": "Turbo",
    "battle_cup": "Battle Cup", "ability_draft": "Ability Draft", "any": "Any mode",
}
HERO_TYPES = {"Carry": "⚔️ Carry", "Support": "💚 Support", "Initiator": "🌀 Initiator", "Nuker": "💥 Nuker"}

BUTTON_ID = "dota_nick:set"


async def report_error(interaction: discord.Interaction, error: Exception, where: str) -> None:
    """Пишет ошибку в лог и вежливо отвечает пользователю вместо «Взаимодействие не удалось»."""
    print(f"[!] Ошибка в {where}: {error!r}")
    traceback.print_exception(error)
    text = t(user_lang(interaction), "error")
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)
    except discord.HTTPException:
        pass


class SafeView(discord.ui.View):
    async def on_error(self, interaction, error, item):
        await report_error(interaction, error, f"кнопке/меню {getattr(item, 'custom_id', item)}")


def position_label(lang: str, role_name: str) -> str:
    emoji, key = next((e, k) for n, e, k in POSITIONS if n == role_name)
    return f"{emoji} {t(lang, key)}"


# ===================== НИКИ =====================

class NickModal(discord.ui.Modal):
    async def on_error(self, interaction, error):
        await report_error(interaction, error, "окне ввода ника")

    def __init__(self, lang: str):
        super().__init__(title=t(lang, "nick_modal_title"))
        self.lang = lang
        self.nick = discord.ui.TextInput(
            label=t(lang, "nick_label"),
            placeholder=t(lang, "nick_placeholder"),
            min_length=1,
            max_length=32,  # больше 32 символов Discord не разрешает
        )
        self.add_item(self.nick)

    async def on_submit(self, interaction: discord.Interaction):
        member = interaction.user
        new_nick = self.nick.value.strip()

        if member.id == interaction.guild.owner_id:
            # Discord не даёт ботам менять ник владельцу сервера
            storage.save_nick(interaction.guild.id, member.id, new_nick)
            return await interaction.response.send_message(t(self.lang, "nick_owner", nick=new_nick), ephemeral=True)

        try:
            await member.edit(nick=new_nick, reason="Dota nickname")
        except discord.Forbidden:
            print(f"[!] Нет прав сменить ник {member} — подними роль бота выше его ролей.")
            return await interaction.response.send_message(t(self.lang, "nick_forbidden"), ephemeral=True)

        storage.save_nick(interaction.guild.id, member.id, new_nick)
        await interaction.response.send_message(t(self.lang, "nick_done", nick=new_nick), ephemeral=True)


class NickButtonView(SafeView):
    def __init__(self, lang: str = "en"):
        super().__init__(timeout=None)  # кнопка работает всегда, даже после перезапуска бота
        self.set_nick.label = t(lang, "nick_button")

    @discord.ui.button(label="Set Dota nickname", style=discord.ButtonStyle.primary, emoji="🎮", custom_id=BUTTON_ID)
    async def set_nick(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(NickModal(user_lang(interaction)))


# ===================== ПОЗИЦИИ =====================

async def apply_positions(interaction: discord.Interaction, chosen: list[str]):
    """Выдаёт игроку выбранные роли позиций и снимает остальные."""
    lang = user_lang(interaction)
    member = interaction.user
    all_roles = {name: discord.utils.get(interaction.guild.roles, name=name) for name, *_ in POSITIONS}
    to_add = [r for n, r in all_roles.items() if r and n in chosen and r not in member.roles]
    to_remove = [r for n, r in all_roles.items() if r and n not in chosen and r in member.roles]
    try:
        if to_add:
            await member.add_roles(*to_add, reason="Dota positions")
        if to_remove:
            await member.remove_roles(*to_remove, reason="Dota positions")
    except discord.Forbidden:
        print("[!] Нет права «Управлять ролями» — выдай его роли бота.")
        return await interaction.response.send_message(t(lang, "roles_forbidden"), ephemeral=True)

    if chosen:
        picked = "\n".join(f"**{position_label(lang, n)}**" for n, *_ in POSITIONS if n in chosen)
        text = t(lang, "roles_done", picked=picked)
    else:
        text = t(lang, "roles_cleared")
    await interaction.response.send_message(text, ephemeral=True)


class PositionView(SafeView):
    def __init__(self, lang: str = "en"):
        super().__init__(timeout=None)
        self.pick.placeholder = t(lang, "roles_placeholder")
        self.pick.options = [
            discord.SelectOption(label=f"Pos {name.split()[1]} · {t(lang, key)}", value=name,
                                 emoji=emoji, description=t(lang, key + "_desc"))
            for name, emoji, key in POSITIONS
        ]
        self.clear.label = t(lang, "roles_clear")

    @discord.ui.select(custom_id="dota_pos:select", min_values=1, max_values=len(POSITIONS),
                       options=[discord.SelectOption(label=n, value=n) for n, *_ in POSITIONS])
    async def pick(self, interaction: discord.Interaction, select: discord.ui.Select):
        await apply_positions(interaction, select.values)

    @discord.ui.button(label="Clear", style=discord.ButtonStyle.secondary, emoji="🗑️", custom_id="dota_pos:clear")
    async def clear(self, interaction: discord.Interaction, button: discord.ui.Button):
        await apply_positions(interaction, [])


# ===================== СБОР ПАТИ (/party) =====================
# Всё состояние пати хранится прямо в карточке-сообщении, поэтому кнопки
# продолжают работать и после перезапуска бота. Поля карточки всегда идут
# в одном порядке (лидер, режим, ищем, состав) — по нему карточка и читается,
# так что работают и старые русские карточки, и новые на любом языке.

MENTION_RE = re.compile(r"<@!?(\d+)>")


def build_party_embed(lang, leader_id, mode, looking_for, comment, members, total, state="open"):
    colors = {"open": EMBED_COLOR, "full": discord.Color.green(), "closed": discord.Color.dark_grey()}
    embed = discord.Embed(title=t(lang, f"party_title_{state}", mode=mode), description=comment or None,
                          color=colors[state])
    embed.add_field(name=t(lang, "party_leader"), value=f"<@{leader_id}>", inline=True)
    embed.add_field(name=t(lang, "party_mode"), value=mode, inline=True)
    embed.add_field(name=t(lang, "party_looking"), value=looking_for, inline=True)
    slots = [f"{i + 1}. <@{m}>" for i, m in enumerate(members)]
    slots += [f"{i + 1}. {t(lang, 'party_free')}" for i in range(len(members), total)]
    embed.add_field(name=t(lang, "party_roster", n=len(members), total=total), value="\n".join(slots), inline=False)
    if state == "open":
        embed.set_footer(text=t(lang, "party_footer"))
    return embed


def parse_party(message: discord.Message):
    e = message.embeds[0]
    leader_f, mode_f, looking_f, roster_f = e.fields[:4]
    leader_id = int(MENTION_RE.search(leader_f.value).group(1))
    members = [int(x) for x in MENTION_RE.findall(roster_f.value)]
    total = int(re.search(r"/(\d+)\)", roster_f.name).group(1))
    return leader_id, mode_f.value, looking_f.value, e.description, members, total


class PartyView(SafeView):
    def __init__(self, lang: str = "en", active: bool = True):
        super().__init__(timeout=None)
        self.join.label = t(lang, "party_join")
        self.leave.label = t(lang, "party_leave")
        self.close.label = t(lang, "party_close")
        if not active:
            for item in self.children:
                item.disabled = True

    @discord.ui.button(label="Join", emoji="➕", style=discord.ButtonStyle.success, custom_id="party:join")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang, ulang = guild_lang(interaction.guild), user_lang(interaction)
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        uid = interaction.user.id
        if uid in members:
            return await interaction.response.send_message(t(ulang, "party_already"), ephemeral=True)
        if len(members) >= total:
            return await interaction.response.send_message(t(ulang, "party_no_slots"), ephemeral=True)
        members.append(uid)
        if len(members) < total:
            embed = build_party_embed(lang, leader, mode, looking, comment, members, total)
            return await interaction.response.edit_message(embed=embed, view=PartyView(lang))
        embed = build_party_embed(lang, leader, mode, looking, comment, members, total, state="full")
        await interaction.response.edit_message(embed=embed, view=PartyView(lang, active=False))
        pings = " ".join(f"<@{m}>" for m in members)
        await interaction.followup.send(
            t(lang, "party_ready", pings=pings, leader=f"<@{leader}>"),
            allowed_mentions=discord.AllowedMentions(users=True),
        )

    @discord.ui.button(label="Leave", emoji="➖", style=discord.ButtonStyle.secondary, custom_id="party:leave")
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang, ulang = guild_lang(interaction.guild), user_lang(interaction)
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        uid = interaction.user.id
        if uid == leader:
            return await interaction.response.send_message(t(ulang, "party_leader_leave"), ephemeral=True)
        if uid not in members:
            return await interaction.response.send_message(t(ulang, "party_not_in"), ephemeral=True)
        members.remove(uid)
        embed = build_party_embed(lang, leader, mode, looking, comment, members, total)
        await interaction.response.edit_message(embed=embed, view=PartyView(lang))

    @discord.ui.button(label="Close", emoji="🗑️", style=discord.ButtonStyle.danger, custom_id="party:close")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang, ulang = guild_lang(interaction.guild), user_lang(interaction)
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        is_mod = interaction.user.guild_permissions.manage_messages
        if interaction.user.id != leader and not is_mod:
            return await interaction.response.send_message(t(ulang, "party_close_denied"), ephemeral=True)
        embed = build_party_embed(lang, leader, mode, looking, comment, members, total, state="closed")
        await interaction.response.edit_message(embed=embed, view=PartyView(lang, active=False))


# ===================== ПРОФИЛЬ DOTA (OpenDota) =====================

OPENDOTA = "https://api.opendota.com/api"
STEAM_CDN = "https://cdn.cloudflare.steamstatic.com"
STEAM64_BASE = 76561197960265728
_heroes_cache: dict = {}
_http: aiohttp.ClientSession | None = None  # одно соединение на все запросы к OpenDota


def parse_account_id(text: str):
    """Понимает Friend ID, Steam64 ID и ссылки Steam / Dotabuff / OpenDota / Stratz."""
    text = text.strip()
    m = re.search(r"steamcommunity\.com/profiles/(\d{17})", text)
    if m:
        return int(m.group(1)) - STEAM64_BASE
    m = re.search(r"(?:dotabuff|opendota|stratz)\.com/players/(\d+)", text)
    if m:
        return int(m.group(1))
    if text.isdigit():
        n = int(text)
        return n - STEAM64_BASE if n > STEAM64_BASE else n
    return None


async def od_get(path: str):
    """GET к OpenDota. При любой ошибке сети или API возвращает None, а не роняет команду."""
    global _http
    if _http is None or _http.closed:
        _http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
    try:
        async with _http.get(OPENDOTA + path) as r:
            if r.status != 200:
                return None
            return await r.json()
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return None


async def get_heroes() -> dict:
    global _heroes_cache
    if not _heroes_cache:
        data = await od_get("/constants/heroes")
        _heroes_cache = {int(h["id"]): h for h in (data or {}).values()}
    return _heroes_cache


def rank_text(lang: str, rank_tier, leaderboard_rank) -> str:
    if not rank_tier:
        return t(lang, "rank_none")
    medals = t(lang, "medals")
    medal, stars = divmod(int(rank_tier), 10)
    name = medals[medal - 1] if 1 <= medal <= len(medals) else "?"
    if medal == 8:
        return f"🏆 {name}" + (f" #{leaderboard_rank}" if leaderboard_rank else "")
    return f"🎖️ {name} " + "★" * stars


# ===================== БОТ =====================

class DotaBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True  # нужен включённый Server Members Intent в Developer Portal
        super().__init__(
            intents=intents,
            activity=discord.Activity(type=discord.ActivityType.watching, name=BOT_STATUS),
        )
        self.tree = app_commands.CommandTree(self)
        self._prepared = False

    async def setup_hook(self):
        storage.init()
        self.tree.on_error = self.on_command_error
        await self.tree.set_translator(CommandTranslator())  # русские подписи команд в меню Discord
        self.add_view(NickButtonView())  # чтобы старые кнопки работали после перезапуска
        self.add_view(PositionView())
        self.add_view(PartyView())

    async def prepare_guild(self, guild: discord.Guild):
        """Регистрирует команды на сервере (так они появляются сразу) и ставит ник бота."""
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        await apply_bot_nick(guild)

    async def on_ready(self):
        # on_ready срабатывает и после каждого переподключения, а команды достаточно
        # зарегистрировать один раз за запуск.
        if not self._prepared:
            for guild in self.guilds:
                try:
                    await self.prepare_guild(guild)
                except discord.HTTPException as e:
                    print(f"[!] Не смог подготовить сервер «{guild.name}»: {e}")
            self._prepared = True
        print(f"Бот {self.user} онлайн! Серверов: {len(self.guilds)}")
        if not self.guilds:
            print("Бот ещё не добавлен ни на один сервер — добавь его по ссылке-приглашению.")

    async def on_guild_join(self, guild: discord.Guild):
        print(f"Бота добавили на сервер «{guild.name}»")
        try:
            await self.prepare_guild(guild)
        except discord.HTTPException as e:
            print(f"[!] Не смог подготовить сервер «{guild.name}»: {e}")

    async def on_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        name = interaction.command.qualified_name if interaction.command else "?"
        await report_error(interaction, getattr(error, "original", error), f"/{name}")

    async def close(self):
        if _http and not _http.closed:
            await _http.close()
        await super().close()


async def apply_bot_nick(guild: discord.Guild) -> bool:
    """Ставит боту ник из настроек сервера. False — если не хватило прав."""
    nick = storage.get_config(guild.id)["bot_nick"]
    if not nick or guild.me.nick == nick:
        return True
    try:
        await guild.me.edit(nick=nick)
    except discord.HTTPException:
        print(f"[!] Не могу сменить себе ник на «{guild.name}»: дай роли бота право «Изменить никнейм».")
        return False
    return True


bot = DotaBot()
admin_only = app_commands.default_permissions(manage_guild=True)


async def post(interaction: discord.Interaction, done_key: str, **kwargs):
    """Публикует сообщение в текущий канал и коротко отвечает админу, что всё получилось."""
    ulang = user_lang(interaction)
    try:
        await interaction.channel.send(**kwargs)
    except discord.Forbidden:
        return await interaction.response.send_message(t(ulang, "no_access"), ephemeral=True)
    await interaction.response.send_message(t(ulang, done_key), ephemeral=True)


@bot.tree.command(name="setup_nick", description="Post a message with a button to set the Dota nickname")
@admin_only
@app_commands.guild_only()
async def setup_nick(interaction: discord.Interaction):
    lang = guild_lang(interaction.guild)
    embed = discord.Embed(title=t(lang, "nick_card_title"), description=t(lang, "nick_card_text"), color=EMBED_COLOR)
    embed.set_footer(text=t(lang, "nick_card_footer"))
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    await post(interaction, "nick_posted", embed=embed, view=NickButtonView(lang))


@bot.tree.command(name="remind", description="Ping members who haven't set their Dota nickname")
@admin_only
@app_commands.guild_only()
async def remind(interaction: discord.Interaction):
    lang, ulang = guild_lang(interaction.guild), user_lang(interaction)
    done = storage.users_with_nick(interaction.guild.id)
    role_id = storage.get_config(interaction.guild.id)["remind_role_id"]
    missing = [
        m for m in interaction.guild.members
        if not m.bot
        and m.id not in done
        and (role_id is None or any(r.id == role_id for r in m.roles))
    ]
    if not missing:
        return await interaction.response.send_message(t(ulang, "remind_all_done"), ephemeral=True)

    await interaction.response.send_message(t(ulang, "remind_count", n=len(missing)), ephemeral=True)

    # Discord ограничивает сообщение 2000 символами, поэтому делим упоминания на части
    chunks, chunk = [], t(lang, "remind_header")
    for m in missing:
        if len(chunk) + len(m.mention) + 1 > 1900:
            chunks.append(chunk)
            chunk = ""
        chunk += m.mention + " "
    if chunk.strip():
        chunks.append(chunk)
    try:
        for text in chunks:
            await interaction.channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
    except discord.Forbidden:
        await interaction.followup.send(t(ulang, "no_access"), ephemeral=True)


@bot.tree.command(name="setup_nav", description="Post the server navigation")
@admin_only
@app_commands.guild_only()
async def setup_nav(interaction: discord.Interaction):
    lang = guild_lang(interaction.guild)
    config = storage.get_config(interaction.guild.id)
    embed = discord.Embed(title=t(lang, "nav_title", guild=interaction.guild.name),
                          description=t(lang, "nav_text"), color=EMBED_COLOR)
    for section in config["nav"]:
        lines = [f"<#{cid}> — {desc}" for cid, desc in section["channels"] if interaction.guild.get_channel(cid)]
        if lines:
            embed.add_field(name=section["title"], value="\n".join(lines), inline=False)
    if not embed.fields:
        return await interaction.response.send_message(t(user_lang(interaction), "nav_empty"), ephemeral=True)
    if config["nav_footer"]:
        embed.set_footer(text=config["nav_footer"])
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    await post(interaction, "nav_posted", embed=embed)


@bot.tree.command(name="setup_roles", description="Post the Dota position picker")
@admin_only
@app_commands.guild_only()
async def setup_roles(interaction: discord.Interaction):
    guild = interaction.guild
    lang, ulang = guild_lang(guild), user_lang(interaction)
    # Создаём роли позиций, которых ещё нет на сервере
    created = []
    for name, *_ in POSITIONS:
        if discord.utils.get(guild.roles, name=name):
            continue
        try:
            await guild.create_role(name=name, mentionable=True, reason="Dota position roles (/setup_roles)")
        except discord.Forbidden:
            return await interaction.response.send_message(t(ulang, "roles_cant_create"), ephemeral=True)
        created.append(name)

    party_id = storage.get_config(guild.id)["party_channel_id"]
    where = t(lang, "roles_where", channel=f"<#{party_id}>") if party_id and guild.get_channel(party_id) else ""
    roles_text = "\n".join(f"{emoji} **{t(lang, key)}** — {t(lang, key + '_desc')}" for _, emoji, key in POSITIONS)
    embed = discord.Embed(title=t(lang, "roles_title"), description=t(lang, "roles_text", where=where, roles=roles_text),
                          color=EMBED_COLOR)
    try:
        await interaction.channel.send(embed=embed, view=PositionView(lang))
    except discord.Forbidden:
        return await interaction.response.send_message(t(ulang, "no_access"), ephemeral=True)
    text = t(ulang, "roles_posted")
    if created:
        text += t(ulang, "roles_created", roles=", ".join(created))
    await interaction.response.send_message(text, ephemeral=True)


@bot.tree.command(name="party", description="Find a party for Dota 2")
@app_commands.guild_only()
@app_commands.describe(
    mode="What are we playing",
    need="How many players you need (besides you)",
    position="Which position you need: the bot pings that role",
    comment="For example: rank, time, “no toxic players”",
)
@app_commands.choices(
    mode=[Choice(name=label, value=key) for key, label in PARTY_MODES.items()],
    position=[Choice(name="Any", value="any")]
    + [Choice(name=label, value=pos[0]) for label, pos in zip(POSITION_CHOICES, POSITIONS)],
)
async def party(
    interaction: discord.Interaction,
    mode: Choice[str],
    need: app_commands.Range[int, 1, 4],
    position: Choice[str] | None = None,
    comment: app_commands.Range[str, 0, 200] | None = None,
):
    lang = guild_lang(interaction.guild)
    role = None
    looking_for = t(lang, "party_any_pos")
    if position and position.value != "any":
        role = discord.utils.get(interaction.guild.roles, name=position.value)
        looking_for = position_label(lang, position.value)
    mode_text = t(lang, f"mode_{mode.value}")
    embed = build_party_embed(lang, interaction.user.id, mode_text, looking_for, comment, [interaction.user.id], need + 1)
    await interaction.response.send_message(
        content=t(lang, "party_ping", role=role.mention) if role else None,
        embed=embed, view=PartyView(lang),
        allowed_mentions=discord.AllowedMentions(roles=[role] if role else False),
    )


@bot.tree.command(name="dota_link", description="Link your Dota 2 account to Discord")
@app_commands.describe(account="Friend ID or a Steam / Dotabuff / OpenDota profile link")
async def dota_link(interaction: discord.Interaction, account: str):
    ulang = user_lang(interaction)
    account_id = parse_account_id(account)
    if account_id is None:
        return await interaction.response.send_message(t(ulang, "link_bad"), ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    player = await od_get(f"/players/{account_id}")
    if not player or not player.get("profile"):
        return await interaction.followup.send(t(ulang, "link_not_found"), ephemeral=True)
    storage.save_account(interaction.user.id, account_id)
    await interaction.followup.send(t(ulang, "link_done", name=player["profile"].get("personaname")), ephemeral=True)


@bot.tree.command(name="profile", description="Show a player's Dota 2 profile")
@app_commands.rename(member="player")
@app_commands.describe(member="Whose profile to show (yours by default)")
async def profile(interaction: discord.Interaction, member: discord.Member | None = None):
    lang, ulang = guild_lang(interaction.guild), user_lang(interaction)
    member = member or interaction.user
    account_id = storage.get_account(member.id)
    if not account_id:
        text = (t(ulang, "profile_not_linked_self") if member == interaction.user
                else t(ulang, "profile_not_linked_other", name=member.display_name))
        return await interaction.response.send_message(text, ephemeral=True)

    await interaction.response.defer()
    player = await od_get(f"/players/{account_id}")
    if not player or not player.get("profile"):
        return await interaction.followup.send(t(lang, "profile_unavailable"))
    # Четыре запроса к OpenDota отправляем одновременно, а не по очереди: так в ~3 раза быстрее
    wl, top, recent, heroes = await asyncio.gather(
        od_get(f"/players/{account_id}/wl"),
        od_get(f"/players/{account_id}/heroes"),
        od_get(f"/players/{account_id}/recentMatches"),
        get_heroes(),
    )
    wl, top, recent = wl or {}, (top or [])[:3], (recent or [])[:5]

    def hname(hid):
        return heroes.get(hid, {}).get("localized_name") or t(lang, "hero_unknown", id=hid)

    p = player["profile"]
    embed = discord.Embed(
        title=p.get("personaname", "???"),
        url=f"https://www.opendota.com/players/{account_id}",
        description=t(lang, "profile_desc", member=member.mention),
        color=EMBED_COLOR,
    )
    if p.get("avatarfull"):
        embed.set_thumbnail(url=p["avatarfull"])
    embed.add_field(name=t(lang, "profile_rank"), value=rank_text(lang, player.get("rank_tier"), player.get("leaderboard_rank")))
    win, lose = wl.get("win", 0), wl.get("lose", 0)
    if win + lose:
        embed.add_field(name=t(lang, "profile_matches"),
                        value=t(lang, "profile_matches_value", games=games(lang, win + lose), wr=f"{win / (win + lose):.0%}"))
    top_lines = [t(lang, "profile_hero_line", hero=hname(h["hero_id"]), games=games(lang, h["games"]), wr=f"{h['win'] / h['games']:.0%}")
                 for h in top if h.get("games")]
    if top_lines:
        embed.add_field(name=t(lang, "profile_heroes"), value="\n".join(top_lines), inline=False)
    if recent:
        lines = []
        for m in recent:
            won = (m["player_slot"] < 128) == m["radiant_win"]
            lines.append(f"{'✅' if won else '❌'} {hname(m['hero_id'])} · {m['kills']}/{m['deaths']}/{m['assists']}")
        embed.add_field(name=t(lang, "profile_recent"), value="\n".join(lines), inline=False)
    else:
        embed.add_field(name=t(lang, "profile_recent"), value=t(lang, "profile_recent_hidden"), inline=False)
    embed.set_footer(text=t(lang, "profile_footer"))
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="random_hero", description="The courier picks a random hero for you")
@app_commands.rename(hero_type="type")
@app_commands.describe(hero_type="What kind of hero you want (any by default)")
@app_commands.choices(hero_type=[Choice(name=label, value=key) for key, label in HERO_TYPES.items()])
async def random_hero(interaction: discord.Interaction, hero_type: Choice[str] | None = None):
    lang = guild_lang(interaction.guild)
    await interaction.response.defer()
    heroes = list((await get_heroes()).values())
    if hero_type:
        heroes = [h for h in heroes if hero_type.value in h.get("roles", [])]
    if not heroes:
        return await interaction.followup.send(t(lang, "random_unavailable"))
    hero = random.choice(heroes)
    embed = discord.Embed(title=f"🎲 {random.choice(t(lang, 'random_phrases'))} {hero['localized_name']}!",
                          color=EMBED_COLOR)
    if hero.get("img"):
        embed.set_image(url=STEAM_CDN + hero["img"])
    embed.set_footer(text=t(lang, "random_roles") + ", ".join(hero.get("roles", [])))
    await interaction.followup.send(embed=embed)


# ===================== НАСТРОЙКИ СЕРВЕРА (/settings) =====================
# Всё, что раньше было зашито в код, теперь меняется прямо в Discord.
# Команды видны только тем, у кого есть право «Управлять сервером».

settings = app_commands.Group(
    name="settings",
    description="Bot settings for this server",
    guild_only=True,
    default_permissions=discord.Permissions(manage_guild=True),
)


async def reply(interaction: discord.Interaction, key: str, **kwargs):
    await interaction.response.send_message(t(user_lang(interaction), key, **kwargs), ephemeral=True,
                                            allowed_mentions=discord.AllowedMentions.none())


@settings.command(name="show", description="Show current settings")
async def settings_show(interaction: discord.Interaction):
    ulang = user_lang(interaction)
    c = storage.get_config(interaction.guild.id)
    current = guild_lang(interaction.guild)
    lang_text = LANG_NAMES[c["lang"]] if c["lang"] else t(ulang, "lang_auto", lang=LANG_NAMES[current])
    nav = "\n".join(f"**{s['title']}**: " + ", ".join(f"<#{cid}>" for cid, _ in s["channels"]) for s in c["nav"])

    embed = discord.Embed(title=t(ulang, "settings_title"), color=EMBED_COLOR)
    embed.add_field(name=t(ulang, "s_lang"), value=lang_text, inline=True)
    embed.add_field(name=t(ulang, "s_nick"), value=c["bot_nick"] or t(ulang, "not_set"), inline=True)
    embed.add_field(name=t(ulang, "s_party"),
                    value=f"<#{c['party_channel_id']}>" if c["party_channel_id"] else t(ulang, "not_set"), inline=True)
    embed.add_field(name=t(ulang, "s_remind"),
                    value=f"<@&{c['remind_role_id']}>" if c["remind_role_id"] else t(ulang, "everyone"), inline=True)
    embed.add_field(name=t(ulang, "s_nav"), value=nav or t(ulang, "s_nav_empty"), inline=False)
    embed.add_field(name=t(ulang, "s_footer"), value=c["nav_footer"] or t(ulang, "none"), inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


@settings.command(name="language", description="Language of the bot's messages on this server")
@app_commands.choices(language=[Choice(name="Automatic", value="auto")]
                      + [Choice(name=LANG_NAMES[code], value=code) for code in SUPPORTED])
async def settings_language(interaction: discord.Interaction, language: Choice[str]):
    storage.update_config(interaction.guild.id, lang=None if language.value == "auto" else language.value)
    current = guild_lang(interaction.guild)
    name = LANG_NAMES[current] if language.value != "auto" else t(user_lang(interaction), "lang_auto", lang=LANG_NAMES[current])
    await reply(interaction, "lang_set", lang=name)


@settings.command(name="nickname", description="Bot nickname on this server (empty = reset)")
@app_commands.describe(nick="For example: 📦 Courier")
async def settings_nickname(interaction: discord.Interaction, nick: app_commands.Range[str, 1, 32] | None = None):
    storage.update_config(interaction.guild.id, bot_nick=nick)
    if nick:
        return await reply(interaction, "nick_set" if await apply_bot_nick(interaction.guild) else "nick_set_failed", nick=nick)
    try:
        await interaction.guild.me.edit(nick=None)
    except discord.Forbidden:
        pass
    await reply(interaction, "nick_reset")


@settings.command(name="party_channel", description="Channel where people look for parties (empty = reset)")
async def settings_party_channel(interaction: discord.Interaction, channel: discord.TextChannel | None = None):
    storage.update_config(interaction.guild.id, party_channel_id=channel.id if channel else None)
    if channel:
        return await reply(interaction, "party_channel_set", channel=channel.mention)
    await reply(interaction, "party_channel_reset")


@settings.command(name="remind_role", description="/remind pings only members with this role (empty = everyone)")
async def settings_remind_role(interaction: discord.Interaction, role: discord.Role | None = None):
    storage.update_config(interaction.guild.id, remind_role_id=role.id if role else None)
    if role:
        return await reply(interaction, "remind_role_set", role=role.mention)
    await reply(interaction, "remind_role_reset")


@settings.command(name="nav_add", description="Add a channel to the navigation (/setup_nav)")
@app_commands.describe(
    section="Section, e.g. “🎮 Dota 2”. Created if it doesn't exist",
    channel="Which channel to add",
    description="A few words about the channel",
)
async def settings_nav_add(
    interaction: discord.Interaction,
    section: app_commands.Range[str, 1, 100],
    channel: discord.TextChannel | discord.VoiceChannel | discord.ForumChannel | discord.StageChannel,
    description: app_commands.Range[str, 1, 100],
):
    config = storage.get_config(interaction.guild.id)
    nav = config["nav"]
    # Если канал уже где-то есть, убираем его оттуда: один канал — одна строка
    for s in nav:
        s["channels"] = [ch for ch in s["channels"] if ch[0] != channel.id]
    target = next((s for s in nav if s["title"].casefold() == section.casefold()), None)
    if target is None:
        if len([s for s in nav if s["channels"]]) >= NAV_MAX_SECTIONS:
            return await reply(interaction, "nav_max_sections", n=NAV_MAX_SECTIONS)
        target = {"title": section, "channels": []}
        nav.append(target)
    if len(target["channels"]) >= NAV_MAX_CHANNELS:
        return await reply(interaction, "nav_max_channels", section=target["title"], n=NAV_MAX_CHANNELS)
    target["channels"].append([channel.id, description])
    config["nav"] = [s for s in nav if s["channels"]]
    storage.save_config(interaction.guild.id, config)
    await reply(interaction, "nav_added", channel=channel.mention, section=target["title"])


@settings.command(name="nav_remove", description="Remove a channel from the navigation")
async def settings_nav_remove(interaction: discord.Interaction, channel: discord.abc.GuildChannel):
    config = storage.get_config(interaction.guild.id)
    before = sum(len(s["channels"]) for s in config["nav"])
    for s in config["nav"]:
        s["channels"] = [ch for ch in s["channels"] if ch[0] != channel.id]
    config["nav"] = [s for s in config["nav"] if s["channels"]]
    if sum(len(s["channels"]) for s in config["nav"]) == before:
        return await reply(interaction, "nav_not_there", channel=channel.mention)
    storage.save_config(interaction.guild.id, config)
    await reply(interaction, "nav_removed", channel=channel.mention)


@settings.command(name="nav_footer", description="Footer under the navigation (empty = remove)")
async def settings_nav_footer(interaction: discord.Interaction, text: app_commands.Range[str, 1, 200] | None = None):
    storage.update_config(interaction.guild.id, nav_footer=text)
    await reply(interaction, "footer_saved" if text else "footer_removed")


bot.tree.add_command(settings)


if __name__ == "__main__":
    if not TOKEN.strip():
        print("Токен не вставлен! Создай файл .env рядом с bot.py и впиши туда DISCORD_TOKEN=твой_токен")
    else:
        try:
            bot.run(TOKEN)
        except discord.LoginFailure:
            print("Discord не принял токен. Скорее всего, он старый или скопирован не полностью. "
                  "Сбрось токен в Developer Portal и вставь новый в файл .env.")
        except discord.PrivilegedIntentsRequired:
            print("Не включён Server Members Intent. Developer Portal -> Bot -> "
                  "включи «Server Members Intent» и нажми Save Changes.")
