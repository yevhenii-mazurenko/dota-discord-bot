# Discord-бот для Dota 2 серверов: ники, позиции, сбор пати, профили OpenDota.
# Работает на любом количестве серверов: настройки каждого сервера хранятся в bot.db
# и меняются командой /settings прямо в Discord, без правки кода.
#
# Запуск:  python bot.py

import asyncio
import os
import random
import re
from pathlib import Path

import aiohttp
import discord
from discord import app_commands

import storage

# ===================== ОБЩИЕ НАСТРОЙКИ =====================

# Токен бота: Developer Portal -> Bot -> Reset Token. Хранится в .env, никому не показывай.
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

# Статус бота «Смотрит ...» (один на все серверы) и цвет карточек
BOT_STATUS = "за порядком на сервере"
EMBED_COLOR = discord.Color.from_rgb(194, 60, 42)  # тёмно-красный, как в Dota

# Ограничения навигации, чтобы карточка влезала в лимиты Discord
NAV_MAX_SECTIONS = 8
NAV_MAX_CHANNELS = 10

# Выбор позиций (/setup_roles): название роли на сервере, подпись, эмодзи, описание.
# Если таких ролей на сервере нет, /setup_roles создаст их сам.
POSITIONS = [
    ("POS 1 (Carry)", "Керри", "⚔️", "Фармлю и тащу лейт"),
    ("POS 2 (Mid)", "Мидер", "🔮", "Стою на миде и решаю игру"),
    ("POS 3 (Offlane)", "Оффлейнер", "🛡️", "Танкую и создаю пространство"),
    ("POS 4 (Soft Support)", "Софт-саппорт", "🌀", "Роумлю и помогаю по карте"),
    ("POS 5 (Hard Support)", "Хард-саппорт", "💚", "Варды, сейвы, жертвы ради команды"),
]

# =====================================================

BUTTON_ID = "dota_nick:set"
NO_ACCESS_TEXT = (
    "У бота нет доступа к этому каналу. Открой настройки канала → Права доступа → "
    "добавь роль бота и разреши ей «Просматривать канал», «Отправлять сообщения» "
    "и «Встраивать ссылки»."
)


class NickModal(discord.ui.Modal, title="Ник в Dota 2"):
    nick = discord.ui.TextInput(
        label="Твой ник в Dota 2",
        placeholder="Например: Miracle-",
        min_length=1,
        max_length=32,  # больше 32 символов Discord не разрешает
    )

    async def on_submit(self, interaction: discord.Interaction):
        member = interaction.user
        new_nick = self.nick.value.strip()

        if member.id == interaction.guild.owner_id:
            # Discord не даёт ботам менять ник владельцу сервера
            storage.save_nick(interaction.guild.id, member.id, new_nick)
            await interaction.response.send_message(
                f"Ник **{new_nick}** записан. Ты владелец сервера, а владельцу бот ник "
                "поменять не может (так устроен Discord) — поменяй его себе вручную.",
                ephemeral=True,
            )
            return

        try:
            await member.edit(nick=new_nick, reason="Игрок указал ник в Dota")
        except discord.Forbidden:
            await interaction.response.send_message(
                "Не получилось поменять ник: у бота не хватает прав. "
                "Напиши администратору — роль бота должна стоять выше твоих ролей.",
                ephemeral=True,
            )
            print(f"[!] Нет прав сменить ник {member} — подними роль бота выше его ролей.")
            return

        storage.save_nick(interaction.guild.id, member.id, new_nick)
        await interaction.response.send_message(
            f"📦 Курьер доставил! Теперь твой ник на сервере: **{new_nick}**\n"
            "Увидимся в лобби! ⚔️", ephemeral=True
        )


class NickButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # кнопка работает всегда, даже после перезапуска бота

    @discord.ui.button(
        label="Указать ник в Dota",
        style=discord.ButtonStyle.primary,
        emoji="🎮",
        custom_id=BUTTON_ID,
    )
    async def set_nick(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(NickModal())


async def apply_positions(interaction: discord.Interaction, chosen: list[str]):
    """Выдаёт игроку выбранные роли позиций и снимает остальные."""
    member = interaction.user
    guild = interaction.guild
    all_roles = {name: discord.utils.get(guild.roles, name=name) for name, *_ in POSITIONS}
    to_add = [r for n, r in all_roles.items() if r and n in chosen and r not in member.roles]
    to_remove = [r for n, r in all_roles.items() if r and n not in chosen and r in member.roles]
    try:
        if to_add:
            await member.add_roles(*to_add, reason="Игрок выбрал позиции")
        if to_remove:
            await member.remove_roles(*to_remove, reason="Игрок выбрал позиции")
    except discord.Forbidden:
        await interaction.response.send_message(
            "Не получилось выдать роли: у бота нет права «Управлять ролями». "
            "Напиши администратору.", ephemeral=True
        )
        print("[!] Нет права «Управлять ролями» — выдай его роли бота.")
        return

    if chosen:
        picked = "\n".join(f"{e} **{label}**" for n, label, e, _ in POSITIONS if n in chosen)
        text = f"Готово! Твои позиции:\n{picked}\n\nУдачи в поиске пати! 🎮"
    else:
        text = "Все роли позиций сняты."
    await interaction.response.send_message(text, ephemeral=True)


class PositionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        custom_id="dota_pos:select",
        placeholder="Выбери позиции, на которых играешь…",
        min_values=1,
        max_values=len(POSITIONS),
        options=[
            discord.SelectOption(label=f"Pos {name.split()[1]} · {label}", value=name, emoji=emoji, description=desc)
            for name, label, emoji, desc in POSITIONS
        ],
    )
    async def pick(self, interaction: discord.Interaction, select: discord.ui.Select):
        await apply_positions(interaction, select.values)

    @discord.ui.button(label="Снять все позиции", style=discord.ButtonStyle.secondary,
                       emoji="🗑️", custom_id="dota_pos:clear")
    async def clear(self, interaction: discord.Interaction, button: discord.ui.Button):
        await apply_positions(interaction, [])


# ===================== СБОР ПАТИ (/party) =====================
# Всё состояние пати хранится прямо в карточке-сообщении, поэтому кнопки
# продолжают работать и после перезапуска бота.

PARTY_MODES = ["Рейтинг", "Обычная", "Турбо", "Battle Cup", "Ability Draft", "Любой режим"]
MENTION_RE = re.compile(r"<@!?(\d+)>")


def build_party_embed(leader_id, mode, looking_for, comment, members, total, state="open"):
    titles = {
        "open": f"🎮 Сбор пати · {mode}",
        "full": f"✅ Пати собрана · {mode}",
        "closed": f"❌ Сбор закрыт · {mode}",
    }
    colors = {"open": EMBED_COLOR, "full": discord.Color.green(), "closed": discord.Color.dark_grey()}
    embed = discord.Embed(title=titles[state], description=comment or None, color=colors[state])
    embed.add_field(name="Лидер", value=f"<@{leader_id}>", inline=True)
    embed.add_field(name="Режим", value=mode, inline=True)
    embed.add_field(name="Ищем", value=looking_for, inline=True)
    slots = [f"{i + 1}. <@{m}>" for i, m in enumerate(members)]
    slots += [f"{i + 1}. *свободно*" for i in range(len(members), total)]
    embed.add_field(name=f"Состав ({len(members)}/{total})", value="\n".join(slots), inline=False)
    if state == "open":
        embed.set_footer(text="Жми «Залететь», чтобы присоединиться")
    return embed


def parse_party(message: discord.Message):
    e = message.embeds[0]
    f = {field.name.split(" (")[0]: field for field in e.fields}
    leader_id = int(MENTION_RE.search(f["Лидер"].value).group(1))
    members = [int(x) for x in MENTION_RE.findall(f["Состав"].value)]
    total = int(re.search(r"/(\d+)\)", f["Состав"].name).group(1))
    return leader_id, f["Режим"].value, f["Ищем"].value, e.description, members, total


class PartyView(discord.ui.View):
    def __init__(self, active: bool = True):
        super().__init__(timeout=None)
        if not active:
            for item in self.children:
                item.disabled = True

    @discord.ui.button(label="Залететь", emoji="➕", style=discord.ButtonStyle.success, custom_id="party:join")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        uid = interaction.user.id
        if uid in members:
            return await interaction.response.send_message("Ты уже в этой пати 😉", ephemeral=True)
        if len(members) >= total:
            return await interaction.response.send_message("Мест уже нет 😔", ephemeral=True)
        members.append(uid)
        if len(members) < total:
            embed = build_party_embed(leader, mode, looking, comment, members, total)
            return await interaction.response.edit_message(embed=embed, view=PartyView())
        embed = build_party_embed(leader, mode, looking, comment, members, total, state="full")
        await interaction.response.edit_message(embed=embed, view=PartyView(active=False))
        pings = " ".join(f"<@{m}>" for m in members)
        await interaction.followup.send(
            f"⚔️ **Пати собрана!** {pings}\nВсе в лобби, лидер <@{leader}> кидает инвайты. GL HF!",
            allowed_mentions=discord.AllowedMentions(users=True),
        )

    @discord.ui.button(label="Выйти", emoji="➖", style=discord.ButtonStyle.secondary, custom_id="party:leave")
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        uid = interaction.user.id
        if uid == leader:
            return await interaction.response.send_message(
                "Ты лидер — если передумал, нажми «Закрыть сбор».", ephemeral=True)
        if uid not in members:
            return await interaction.response.send_message("Тебя и так нет в этой пати.", ephemeral=True)
        members.remove(uid)
        embed = build_party_embed(leader, mode, looking, comment, members, total)
        await interaction.response.edit_message(embed=embed, view=PartyView())

    @discord.ui.button(label="Закрыть сбор", emoji="🗑️", style=discord.ButtonStyle.danger, custom_id="party:close")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        leader, mode, looking, comment, members, total = parse_party(interaction.message)
        is_mod = interaction.user.guild_permissions.manage_messages
        if interaction.user.id != leader and not is_mod:
            return await interaction.response.send_message("Закрыть сбор может только лидер пати.", ephemeral=True)
        embed = build_party_embed(leader, mode, looking, comment, members, total, state="closed")
        await interaction.response.edit_message(embed=embed, view=PartyView(active=False))


# ===================== ПРОФИЛЬ DOTA (OpenDota) =====================

OPENDOTA = "https://api.opendota.com/api"
STEAM_CDN = "https://cdn.cloudflare.steamstatic.com"
STEAM64_BASE = 76561197960265728
MEDALS = ["Рекрут", "Страж", "Рыцарь", "Герой", "Легенда", "Властелин", "Божество", "Титан"]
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
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None


async def get_heroes() -> dict:
    global _heroes_cache
    if not _heroes_cache:
        data = await od_get("/constants/heroes")
        _heroes_cache = {int(h["id"]): h for h in (data or {}).values()}
    return _heroes_cache


def rank_text(rank_tier, leaderboard_rank) -> str:
    if not rank_tier:
        return "Без ранга / скрыт"
    medal, stars = divmod(int(rank_tier), 10)
    name = MEDALS[medal - 1] if 1 <= medal <= len(MEDALS) else "?"
    if medal == 8:
        return f"🏆 {name}" + (f" #{leaderboard_rank}" if leaderboard_rank else "")
    return f"🎖️ {name} " + "★" * stars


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
                await self.prepare_guild(guild)
            self._prepared = True
        print(f"Бот {self.user} онлайн! Серверов: {len(self.guilds)}")
        if not self.guilds:
            print("Бот ещё не добавлен ни на один сервер — добавь его по ссылке-приглашению.")

    async def on_guild_join(self, guild: discord.Guild):
        print(f"Бота добавили на сервер «{guild.name}»")
        await self.prepare_guild(guild)


async def apply_bot_nick(guild: discord.Guild) -> str | None:
    """Ставит боту ник из настроек сервера. Возвращает текст ошибки или None."""
    nick = storage.get_config(guild.id)["bot_nick"]
    if not nick or guild.me.nick == nick:
        return None
    try:
        await guild.me.edit(nick=nick)
    except discord.Forbidden:
        msg = "дай роли бота право «Изменить никнейм»"
        print(f"[!] Не могу сменить себе ник на «{guild.name}»: {msg}.")
        return msg
    return None


bot = DotaBot()


@bot.tree.command(name="setup_nick", description="Опубликовать сообщение с кнопкой для ввода ника")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def setup_nick(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎮 Регистрация героя",
        description=(
            "Привет, герой! Чтобы союзники узнавали тебя в лобби, "
            "укажи свой ник из **Dota 2**.\n\n"
            "**Как это работает:**\n"
            "1️⃣ Нажми кнопку **«Указать ник в Dota»**\n"
            "2️⃣ Впиши свой игровой ник\n"
            "3️⃣ Курьер сам доставит его тебе на сервер 📦"
        ),
        color=EMBED_COLOR,
    )
    embed.set_footer(text="Ник можно поменять в любой момент — просто нажми кнопку ещё раз")
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    try:
        await interaction.channel.send(embed=embed, view=NickButtonView())
    except discord.Forbidden:
        await interaction.response.send_message(NO_ACCESS_TEXT, ephemeral=True)
        return
    await interaction.response.send_message("Сообщение с кнопкой опубликовано.", ephemeral=True)


@bot.tree.command(name="remind", description="Отметить тех, кто ещё не указал ник в Dota")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def remind(interaction: discord.Interaction):
    done = storage.users_with_nick(interaction.guild.id)
    role_id = storage.get_config(interaction.guild.id)["remind_role_id"]
    missing = [
        m for m in interaction.guild.members
        if not m.bot
        and m.id not in done
        and (role_id is None or any(r.id == role_id for r in m.roles))
    ]

    if not missing:
        await interaction.response.send_message("Все герои уже указали ник! Курьеру можно отдыхать 🎉", ephemeral=True)
        return

    await interaction.response.send_message(
        f"Ещё не указали ник: {len(missing)}. Отправляю напоминание.", ephemeral=True
    )

    # Discord ограничивает сообщение 2000 символами, поэтому делим упоминания на части
    header = ("📯 **Курьер ждёт!** Эти герои ещё не указали свой ник в Dota 2 — "
              "нажмите кнопку **«Указать ник в Dota»** в канале регистрации:\n")
    chunks, chunk = [], header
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
        await interaction.followup.send(NO_ACCESS_TEXT, ephemeral=True)


@bot.tree.command(name="setup_nav", description="Опубликовать навигацию по серверу")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def setup_nav(interaction: discord.Interaction):
    config = storage.get_config(interaction.guild.id)
    embed = discord.Embed(
        title=f"🧭 Навигация по {interaction.guild.name}",
        description="Не потеряйся! Здесь все главные каналы сервера — жми на название, чтобы перейти.",
        color=EMBED_COLOR,
    )
    for section in config["nav"]:
        lines = [f"<#{cid}> — {desc}" for cid, desc in section["channels"] if interaction.guild.get_channel(cid)]
        if lines:
            embed.add_field(name=section["title"], value="\n".join(lines), inline=False)
    if not embed.fields:
        return await interaction.response.send_message(
            "Навигация пока пустая. Добавь каналы командой `/settings nav_add`, "
            "а потом снова вызови `/setup_nav`.", ephemeral=True)
    if config["nav_footer"]:
        embed.set_footer(text=config["nav_footer"])
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    try:
        await interaction.channel.send(embed=embed)
    except discord.Forbidden:
        await interaction.response.send_message(NO_ACCESS_TEXT, ephemeral=True)
        return
    await interaction.response.send_message("Навигация опубликована.", ephemeral=True)


@bot.tree.command(name="setup_roles", description="Опубликовать меню выбора позиций в Dota")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def setup_roles(interaction: discord.Interaction):
    guild = interaction.guild
    # Создаём роли позиций, которых ещё нет на сервере
    created = []
    for name, *_ in POSITIONS:
        if discord.utils.get(guild.roles, name=name):
            continue
        try:
            await guild.create_role(name=name, mentionable=True, reason="Роли позиций для /setup_roles")
        except discord.Forbidden:
            return await interaction.response.send_message(
                "Не могу создать роли позиций: у бота нет права «Управлять ролями». "
                "Выдай его роли бота и повтори команду.", ephemeral=True)
        created.append(name)

    party_id = storage.get_config(guild.id)["party_channel_id"]
    where = f" в <#{party_id}>" if party_id and guild.get_channel(party_id) else ""
    roles_text = "\n".join(f"{e} **{label}** — {desc}" for _, label, e, desc in POSITIONS)
    embed = discord.Embed(
        title="🎯 На какой позиции ты играешь?",
        description=(
            "Выбери в меню одну или несколько позиций — бот выдаст тебе роли, "
            f"и тиммейты{where} сразу поймут, кого звать.\n\n"
            f"{roles_text}\n\n"
            "Передумал? Выбери заново — роли обновятся."
        ),
        color=EMBED_COLOR,
    )
    try:
        await interaction.channel.send(embed=embed, view=PositionView())
    except discord.Forbidden:
        await interaction.response.send_message(NO_ACCESS_TEXT, ephemeral=True)
        return
    text = "Меню выбора позиций опубликовано."
    if created:
        text += f"\nСоздал роли: {', '.join(created)}. Роль бота должна стоять выше них в списке ролей."
    await interaction.response.send_message(text, ephemeral=True)


@bot.tree.command(name="party", description="Собрать пати в Dota 2")
@app_commands.guild_only()
@app_commands.rename(mode="режим", need="нужно_игроков", position="позиция", comment="комментарий")
@app_commands.describe(
    mode="Во что играем",
    need="Сколько игроков ищешь (кроме тебя)",
    position="Какая позиция нужна — бот пингнёт эту роль",
    comment="Например: ранг, время, «без токсиков»",
)
@app_commands.choices(
    mode=[app_commands.Choice(name=m, value=m) for m in PARTY_MODES],
    position=[app_commands.Choice(name="Любая", value="any")]
    + [app_commands.Choice(name=f"{e} {label}", value=n) for n, label, e, _ in POSITIONS],
)
async def party(
    interaction: discord.Interaction,
    mode: app_commands.Choice[str],
    need: app_commands.Range[int, 1, 4],
    position: app_commands.Choice[str] | None = None,
    comment: app_commands.Range[str, 0, 200] | None = None,
):
    role = None
    looking_for = "Любая позиция"
    if position and position.value != "any":
        role = discord.utils.get(interaction.guild.roles, name=position.value)
        looking_for = position.name
    embed = build_party_embed(interaction.user.id, mode.value, looking_for, comment,
                              [interaction.user.id], need + 1)
    content = f"{role.mention}, вас зовут в пати!" if role else None
    await interaction.response.send_message(
        content=content, embed=embed, view=PartyView(),
        allowed_mentions=discord.AllowedMentions(roles=[role] if role else False),
    )


@bot.tree.command(name="dota_link", description="Привязать свой аккаунт Dota 2 к Discord")
@app_commands.rename(account="аккаунт")
@app_commands.describe(account="Friend ID или ссылка на профиль Steam / Dotabuff / OpenDota")
async def dota_link(interaction: discord.Interaction, account: str):
    account_id = parse_account_id(account)
    if account_id is None:
        return await interaction.response.send_message(
            "Не понял, что это за аккаунт 🤔\n"
            "Пришли **Friend ID** (Dota → профиль → число под ником) или ссылку вида "
            "`dotabuff.com/players/123456` / `steamcommunity.com/profiles/7656…`.\n"
            "Ссылки вида `steamcommunity.com/id/ник` не подходят.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    player = await od_get(f"/players/{account_id}")
    if not player or not player.get("profile"):
        return await interaction.followup.send(
            "Не нашёл такой аккаунт на OpenDota. Проверь ID, а в Dota включи "
            "«Настройки → Общедоступная история матчей».", ephemeral=True)
    storage.save_account(interaction.user.id, account_id)
    await interaction.followup.send(
        f"✅ Привязал аккаунт **{player['profile'].get('personaname')}**! "
        "Теперь попробуй `/profile`.", ephemeral=True)


@bot.tree.command(name="profile", description="Показать профиль игрока в Dota 2")
@app_commands.rename(member="игрок")
@app_commands.describe(member="Чей профиль показать (по умолчанию — твой)")
async def profile(interaction: discord.Interaction, member: discord.Member | None = None):
    member = member or interaction.user
    account_id = storage.get_account(member.id)
    if not account_id:
        who = "Ты ещё не привязал" if member == interaction.user else f"{member.display_name} ещё не привязал"
        return await interaction.response.send_message(
            f"{who} аккаунт Dota. Это делается командой `/dota_link`.", ephemeral=True)

    await interaction.response.defer()
    player = await od_get(f"/players/{account_id}")
    if not player or not player.get("profile"):
        return await interaction.followup.send("OpenDota сейчас не отвечает или аккаунт скрыт. Попробуй позже.")
    # Четыре запроса к OpenDota отправляем одновременно, а не по очереди: так в ~3 раза быстрее
    wl, top, recent, heroes = await asyncio.gather(
        od_get(f"/players/{account_id}/wl"),
        od_get(f"/players/{account_id}/heroes"),
        od_get(f"/players/{account_id}/recentMatches"),
        get_heroes(),
    )
    wl, top, recent = wl or {}, (top or [])[:3], (recent or [])[:5]
    hname = lambda hid: heroes.get(hid, {}).get("localized_name", f"Герой #{hid}")

    p = player["profile"]
    embed = discord.Embed(
        title=f"{p.get('personaname', '???')}",
        url=f"https://www.opendota.com/players/{account_id}",
        description=f"Профиль {member.mention} в Dota 2",
        color=EMBED_COLOR,
    )
    if p.get("avatarfull"):
        embed.set_thumbnail(url=p["avatarfull"])
    embed.add_field(name="Ранг", value=rank_text(player.get("rank_tier"), player.get("leaderboard_rank")))
    win, lose = wl.get("win", 0), wl.get("lose", 0)
    if win + lose:
        embed.add_field(name="Матчи", value=f"{win + lose} игр · **{win / (win + lose):.0%}** побед")
    top_lines = [f"**{hname(h['hero_id'])}** — {h['games']} игр, {h['win'] / h['games']:.0%} побед"
                 for h in top if h.get("games")]
    if top_lines:
        embed.add_field(name="Любимые герои", value="\n".join(top_lines), inline=False)
    if recent:
        lines = []
        for m in recent:
            won = (m["player_slot"] < 128) == m["radiant_win"]
            lines.append(f"{'✅' if won else '❌'} {hname(m['hero_id'])} · {m['kills']}/{m['deaths']}/{m['assists']}")
        embed.add_field(name="Последние матчи", value="\n".join(lines), inline=False)
    else:
        embed.add_field(name="Последние матчи",
                        value="Скрыты — включи в Dota «Общедоступная история матчей»", inline=False)
    embed.set_footer(text="Данные: OpenDota · обновляются после каждой игры")
    await interaction.followup.send(embed=embed)


# ===================== НАСТРОЙКИ СЕРВЕРА (/settings) =====================
# Всё, что раньше было зашито в код, теперь меняется прямо в Discord.
# Команды видны только тем, у кого есть право «Управлять сервером».

settings = app_commands.Group(
    name="settings",
    description="Настройки бота на этом сервере",
    guild_only=True,
    default_permissions=discord.Permissions(manage_guild=True),
)


def _mention(kind: str, value) -> str:
    if not value:
        return "не задано"
    return f"<#{value}>" if kind == "channel" else f"<@&{value}>"


@settings.command(name="show", description="Показать текущие настройки")
async def settings_show(interaction: discord.Interaction):
    c = storage.get_config(interaction.guild.id)
    embed = discord.Embed(title="⚙️ Настройки бота", color=EMBED_COLOR)
    embed.add_field(name="Ник бота", value=c["bot_nick"] or "не задан", inline=True)
    embed.add_field(name="Канал пати", value=_mention("channel", c["party_channel_id"]), inline=True)
    embed.add_field(name="Роль для /remind", value=_mention("role", c["remind_role_id"]) if c["remind_role_id"] else "все участники", inline=True)
    nav = "\n".join(
        f"**{s['title']}**: " + ", ".join(f"<#{cid}>" for cid, _ in s["channels"]) for s in c["nav"]
    )
    embed.add_field(name="Навигация", value=nav or "пусто — добавь каналы через `/settings nav_add`", inline=False)
    embed.add_field(name="Подпись навигации", value=c["nav_footer"] or "нет", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


@settings.command(name="nickname", description="Ник бота на этом сервере (пусто = сбросить)")
@app_commands.describe(nick="Например: 📦 Курьер")
async def settings_nickname(interaction: discord.Interaction, nick: app_commands.Range[str, 1, 32] | None = None):
    storage.update_config(interaction.guild.id, bot_nick=nick)
    if nick:
        error = await apply_bot_nick(interaction.guild)
        text = f"Готово, теперь меня зовут **{nick}**." if not error else f"Ник сохранил, но поставить не смог: {error}."
    else:
        try:
            await interaction.guild.me.edit(nick=None)
        except discord.Forbidden:
            pass
        text = "Ник бота сброшен."
    await interaction.response.send_message(text, ephemeral=True)


@settings.command(name="party_channel", description="Канал, где ищут пати (пусто = сбросить)")
async def settings_party_channel(interaction: discord.Interaction, channel: discord.TextChannel | None = None):
    storage.update_config(interaction.guild.id, party_channel_id=channel.id if channel else None)
    text = f"Канал пати: {channel.mention}." if channel else "Канал пати сброшен."
    await interaction.response.send_message(text, ephemeral=True)


@settings.command(name="remind_role", description="/remind будет отмечать только людей с этой ролью (пусто = всех)")
async def settings_remind_role(interaction: discord.Interaction, role: discord.Role | None = None):
    storage.update_config(interaction.guild.id, remind_role_id=role.id if role else None)
    text = f"/remind теперь отмечает только роль {role.mention}." if role else "/remind снова отмечает всех участников."
    await interaction.response.send_message(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


@settings.command(name="nav_add", description="Добавить канал в навигацию (/setup_nav)")
@app_commands.describe(
    section="Раздел, например «🎮 Dota 2». Если такого нет, он создастся",
    channel="Какой канал добавить",
    description="Пара слов о канале",
)
async def settings_nav_add(
    interaction: discord.Interaction,
    section: app_commands.Range[str, 1, 100],
    channel: discord.abc.GuildChannel,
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
            return await interaction.response.send_message(
                f"В навигации уже {NAV_MAX_SECTIONS} разделов, больше не влезет.", ephemeral=True)
        target = {"title": section, "channels": []}
        nav.append(target)
    if len(target["channels"]) >= NAV_MAX_CHANNELS:
        return await interaction.response.send_message(
            f"В разделе «{target['title']}» уже {NAV_MAX_CHANNELS} каналов.", ephemeral=True)
    target["channels"].append([channel.id, description])
    config["nav"] = [s for s in nav if s["channels"]]
    storage.save_config(interaction.guild.id, config)
    await interaction.response.send_message(
        f"Добавил {channel.mention} в раздел «{target['title']}». "
        "Чтобы обновить карточку, вызови `/setup_nav` ещё раз.", ephemeral=True)


@settings.command(name="nav_remove", description="Убрать канал из навигации")
async def settings_nav_remove(interaction: discord.Interaction, channel: discord.abc.GuildChannel):
    config = storage.get_config(interaction.guild.id)
    before = sum(len(s["channels"]) for s in config["nav"])
    for s in config["nav"]:
        s["channels"] = [ch for ch in s["channels"] if ch[0] != channel.id]
    config["nav"] = [s for s in config["nav"] if s["channels"]]
    if sum(len(s["channels"]) for s in config["nav"]) == before:
        return await interaction.response.send_message(f"{channel.mention} и так нет в навигации.", ephemeral=True)
    storage.save_config(interaction.guild.id, config)
    await interaction.response.send_message(f"Убрал {channel.mention} из навигации.", ephemeral=True)


@settings.command(name="nav_footer", description="Подпись внизу навигации (пусто = убрать)")
async def settings_nav_footer(interaction: discord.Interaction, text: app_commands.Range[str, 1, 200] | None = None):
    storage.update_config(interaction.guild.id, nav_footer=text)
    await interaction.response.send_message("Подпись сохранена." if text else "Подпись убрана.", ephemeral=True)


bot.tree.add_command(settings)


HERO_TYPES = {"Carry": "⚔️ Керри", "Support": "💚 Саппорт", "Initiator": "🌀 Инициатор", "Nuker": "💥 Нюкер"}


@bot.tree.command(name="random_hero", description="Курьер выберет тебе случайного героя")
@app_commands.rename(hero_type="тип")
@app_commands.describe(hero_type="Какого героя хочешь (по умолчанию — любого)")
@app_commands.choices(hero_type=[app_commands.Choice(name=v, value=k) for k, v in HERO_TYPES.items()])
async def random_hero(interaction: discord.Interaction, hero_type: app_commands.Choice[str] | None = None):
    await interaction.response.defer()
    heroes = list((await get_heroes()).values())
    if hero_type:
        heroes = [h for h in heroes if hero_type.value in h.get("roles", [])]
    if not heroes:
        return await interaction.followup.send("OpenDota сейчас не отвечает, попробуй позже 😔")
    hero = random.choice(heroes)
    phrases = ["Курьер принёс тебе", "Сегодня ты играешь на", "Судьба выбрала", "Твой герой на эту катку —"]
    embed = discord.Embed(title=f"🎲 {random.choice(phrases)}: {hero['localized_name']}!", color=EMBED_COLOR)
    if hero.get("img"):
        embed.set_image(url=STEAM_CDN + hero["img"])
    embed.set_footer(text="Роли: " + ", ".join(hero.get("roles", [])))
    await interaction.followup.send(embed=embed)


if __name__ == "__main__":
    if TOKEN == "ВСТАВЬ_СЮДА_ТОКЕН" or not TOKEN.strip():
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
