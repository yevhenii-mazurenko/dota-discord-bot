"""Языки бота: все тексты на английском (основной) и русском.

Как выбирается язык:
  - личные ответы (видит только нажавший) — по языку Discord у пользователя;
  - сообщения в канале (карточки, пати, профиль) — по языку сервера (/settings language).

Чтобы добавить язык (например, словацкий): добавь "sk" в SUPPORTED, словарь STRINGS["sk"]
и, если нужно, перевод команд для discord.Locale.slovak в COMMANDS.
"""

import discord
from discord import app_commands

import storage

SUPPORTED = ("en", "ru")
LANG_NAMES = {"en": "English", "ru": "Русский"}


def lang_from_locale(locale) -> str | None:
    code = str(locale or "").split("-")[0].lower()
    return code if code in SUPPORTED else None


def guild_lang(guild: discord.Guild | None) -> str:
    if guild is None:
        return "en"
    lang = storage.get_config(guild.id).get("lang")
    return lang or lang_from_locale(guild.preferred_locale) or "en"


def user_lang(interaction: discord.Interaction) -> str:
    return lang_from_locale(interaction.locale) or guild_lang(interaction.guild)


def plural(lang: str, n: int, forms: tuple) -> str:
    """Число со словом в правильной форме: 1 игра, 3 игры, 253 игры, 11 игр / 1 game, 5 games."""
    if lang == "ru":
        one, few, many = forms
        if n % 10 == 1 and n % 100 != 11:
            word = one
        elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            word = few
        else:
            word = many
    else:
        word = forms[0] if n == 1 else forms[1]
    return f"{n} {word}"


def games(lang: str, n: int) -> str:
    return plural(lang, n, t(lang, "games_forms"))


def t(lang: str, key: str, **kwargs):
    value = STRINGS.get(lang, {}).get(key, STRINGS["en"][key])
    return value.format(**kwargs) if kwargs and isinstance(value, str) else value


STRINGS = {
    "en": {
        "no_access": "I can't post in this channel. Open the channel settings → Permissions → add the bot's role "
                     "and allow “View Channel”, “Send Messages” and “Embed Links”.",
        # ники
        "nick_modal_title": "Dota 2 nickname",
        "nick_label": "Your Dota 2 nickname",
        "nick_placeholder": "For example: Miracle-",
        "nick_owner": "Saved **{nick}**. You own this server, and Discord doesn't let bots change the owner's "
                      "nickname, so please set it yourself.",
        "nick_forbidden": "Couldn't change your nickname: the bot is missing permissions. "
                          "Ask an admin to move the bot's role above yours.",
        "nick_done": "📦 Delivered! Your nickname on this server is now **{nick}**\nSee you in the lobby! ⚔️",
        "nick_button": "Set Dota nickname",
        "nick_card_title": "🎮 Hero registration",
        "nick_card_text": "Hi, hero! Set your **Dota 2** nickname so your allies recognize you in the lobby.\n\n"
                          "**How it works:**\n"
                          "1️⃣ Press **“Set Dota nickname”**\n"
                          "2️⃣ Type your in-game nickname\n"
                          "3️⃣ The courier delivers it to the server 📦",
        "nick_card_footer": "You can change it any time: just press the button again",
        "nick_posted": "Message with the button posted.",
        # напоминание
        "remind_all_done": "Every hero has set a nickname! The courier can rest 🎉",
        "remind_count": "Not set yet: {n}. Sending a reminder.",
        "remind_header": "📯 **The courier is waiting!** These heroes haven't set their Dota 2 nickname yet. "
                         "Press **“Set Dota nickname”** in the registration channel:\n",
        # навигация
        "nav_title": "🧭 {guild} navigation",
        "nav_text": "Don't get lost! All the main channels are here: click a name to jump there.",
        "nav_empty": "The navigation is empty. Add channels with `/settings nav_add`, then run `/setup_nav` again.",
        "nav_posted": "Navigation posted.",
        # позиции
        "pos1": "Carry", "pos1_desc": "I farm and carry the late game",
        "pos2": "Mid", "pos2_desc": "I hold mid and decide the game",
        "pos3": "Offlaner", "pos3_desc": "I tank and create space",
        "pos4": "Soft support", "pos4_desc": "I roam and help across the map",
        "pos5": "Hard support", "pos5_desc": "Wards, saves, sacrifices for the team",
        "roles_cant_create": "I can't create the position roles: the bot needs the “Manage Roles” permission. "
                             "Grant it and run the command again.",
        "roles_title": "🎯 Which position do you play?",
        "roles_text": "Pick one or more positions in the menu: the bot gives you the roles, and teammates{where} "
                      "instantly know whom to call.\n\n{roles}\n\nChanged your mind? Pick again and the roles update.",
        "roles_where": " in {channel}",
        "roles_placeholder": "Pick the positions you play…",
        "roles_clear": "Clear all positions",
        "roles_posted": "Position menu posted.",
        "roles_created": "\nCreated roles: {roles}. The bot's role must be above them in the role list.",
        "roles_forbidden": "Couldn't assign roles: the bot lacks the “Manage Roles” permission. Ask an admin.",
        "roles_done": "Done! Your positions:\n{picked}\n\nGood luck finding a party! 🎮",
        "roles_cleared": "All position roles removed.",
        # пати
        "party_title_open": "🎮 Looking for party · {mode}",
        "party_title_full": "✅ Party ready · {mode}",
        "party_title_closed": "❌ Closed · {mode}",
        "party_leader": "Leader",
        "party_mode": "Mode",
        "party_looking": "Looking for",
        "party_roster": "Roster ({n}/{total})",
        "party_free": "*free*",
        "party_footer": "Press “Join” to hop in",
        "party_join": "Join",
        "party_leave": "Leave",
        "party_close": "Close",
        "party_already": "You're already in this party 😉",
        "party_no_slots": "No slots left 😔",
        "party_ready": "⚔️ **Party ready!** {pings}\nEveryone to the lobby, leader {leader} sends the invites. GL HF!",
        "party_leader_leave": "You're the leader: if you changed your mind, press “Close”.",
        "party_not_in": "You're not in this party.",
        "party_close_denied": "Only the party leader can close it.",
        "party_ping": "{role}, you're invited to a party!",
        "party_any_pos": "Any position",
        "mode_ranked": "Ranked", "mode_normal": "Normal", "mode_turbo": "Turbo",
        "mode_battle_cup": "Battle Cup", "mode_ability_draft": "Ability Draft", "mode_any": "Any mode",
        # привязка аккаунта
        "link_bad": "Can't tell which account that is 🤔\n"
                    "Send your **Friend ID** (Dota → profile → the number under your name) or a link like "
                    "`dotabuff.com/players/123456` / `steamcommunity.com/profiles/7656…`.\n"
                    "Links like `steamcommunity.com/id/name` don't work.",
        "link_not_found": "Couldn't find that account on OpenDota. Check the ID and turn on "
                          "“Settings → Expose Public Match Data” in Dota.",
        "link_done": "✅ Linked **{name}**! Now try `/profile`.",
        # профиль
        "profile_not_linked_self": "You haven't linked a Dota account yet. Use `/dota_link`.",
        "profile_not_linked_other": "{name} hasn't linked a Dota account yet. That's done with `/dota_link`.",
        "profile_unavailable": "OpenDota isn't responding or the account is private. Try again later.",
        "profile_desc": "{member}'s Dota 2 profile",
        "profile_rank": "Rank",
        "profile_matches": "Matches",
        "profile_matches_value": "{games} · **{wr}** wins",
        "profile_heroes": "Favorite heroes",
        "profile_hero_line": "**{hero}**: {games}, {wr} wins",
        "games_forms": ("game", "games"),
        "error": "Something went wrong on my side 😔 Try again in a minute. If it keeps happening, tell the server admin.",
        "profile_recent": "Recent matches",
        "profile_recent_hidden": "Hidden: turn on “Expose Public Match Data” in Dota",
        "profile_footer": "Data: OpenDota · updates after every game",
        "hero_unknown": "Hero #{id}",
        "rank_none": "Unranked / hidden",
        "medals": ["Herald", "Guardian", "Crusader", "Archon", "Legend", "Ancient", "Divine", "Immortal"],
        # случайный герой
        "random_unavailable": "OpenDota isn't responding, try again later 😔",
        "random_phrases": ["The courier brought you", "Today you play", "Fate has chosen", "Your hero this game:"],
        "random_roles": "Roles: ",
        # настройки
        "settings_title": "⚙️ Bot settings",
        "s_nick": "Bot nickname",
        "s_party": "Party channel",
        "s_remind": "Role for /remind",
        "s_lang": "Language",
        "s_nav": "Navigation",
        "s_footer": "Navigation footer",
        "not_set": "not set",
        "everyone": "all members",
        "s_nav_empty": "empty: add channels with `/settings nav_add`",
        "none": "none",
        "lang_auto": "automatic ({lang})",
        "nick_set": "Done, my name is now **{nick}**.",
        "nick_set_failed": "Saved the nickname but couldn't apply it: give the bot's role the “Change Nickname” permission.",
        "nick_reset": "Bot nickname reset.",
        "party_channel_set": "Party channel: {channel}.",
        "party_channel_reset": "Party channel reset.",
        "remind_role_set": "/remind now pings only {role}.",
        "remind_role_reset": "/remind pings all members again.",
        "nav_max_sections": "The navigation already has {n} sections, no more fit.",
        "nav_max_channels": "Section “{section}” already has {n} channels.",
        "nav_added": "Added {channel} to “{section}”. Run `/setup_nav` again to refresh the card.",
        "nav_not_there": "{channel} isn't in the navigation.",
        "nav_removed": "Removed {channel} from the navigation.",
        "footer_saved": "Footer saved.",
        "footer_removed": "Footer removed.",
        "lang_set": "Server language: {lang}. Cards that are already posted keep their language: post them again to update.",
    },
    "ru": {
        "no_access": "У бота нет доступа к этому каналу. Открой настройки канала → Права доступа → добавь роль бота "
                     "и разреши ей «Просматривать канал», «Отправлять сообщения» и «Встраивать ссылки».",
        "nick_modal_title": "Ник в Dota 2",
        "nick_label": "Твой ник в Dota 2",
        "nick_placeholder": "Например: Miracle-",
        "nick_owner": "Ник **{nick}** записан. Ты владелец сервера, а владельцу бот ник поменять не может "
                      "(так устроен Discord) — поменяй его себе вручную.",
        "nick_forbidden": "Не получилось поменять ник: у бота не хватает прав. "
                          "Напиши администратору — роль бота должна стоять выше твоих ролей.",
        "nick_done": "📦 Курьер доставил! Теперь твой ник на сервере: **{nick}**\nУвидимся в лобби! ⚔️",
        "nick_button": "Указать ник в Dota",
        "nick_card_title": "🎮 Регистрация героя",
        "nick_card_text": "Привет, герой! Чтобы союзники узнавали тебя в лобби, укажи свой ник из **Dota 2**.\n\n"
                          "**Как это работает:**\n"
                          "1️⃣ Нажми кнопку **«Указать ник в Dota»**\n"
                          "2️⃣ Впиши свой игровой ник\n"
                          "3️⃣ Курьер сам доставит его тебе на сервер 📦",
        "nick_card_footer": "Ник можно поменять в любой момент — просто нажми кнопку ещё раз",
        "nick_posted": "Сообщение с кнопкой опубликовано.",
        "remind_all_done": "Все герои уже указали ник! Курьеру можно отдыхать 🎉",
        "remind_count": "Ещё не указали ник: {n}. Отправляю напоминание.",
        "remind_header": "📯 **Курьер ждёт!** Эти герои ещё не указали свой ник в Dota 2 — "
                         "нажмите кнопку **«Указать ник в Dota»** в канале регистрации:\n",
        "nav_title": "🧭 Навигация по {guild}",
        "nav_text": "Не потеряйся! Здесь все главные каналы сервера — жми на название, чтобы перейти.",
        "nav_empty": "Навигация пока пустая. Добавь каналы командой `/settings nav_add`, а потом снова вызови `/setup_nav`.",
        "nav_posted": "Навигация опубликована.",
        "pos1": "Керри", "pos1_desc": "Фармлю и тащу лейт",
        "pos2": "Мидер", "pos2_desc": "Стою на миде и решаю игру",
        "pos3": "Оффлейнер", "pos3_desc": "Танкую и создаю пространство",
        "pos4": "Софт-саппорт", "pos4_desc": "Роумлю и помогаю по карте",
        "pos5": "Хард-саппорт", "pos5_desc": "Варды, сейвы, жертвы ради команды",
        "roles_cant_create": "Не могу создать роли позиций: у бота нет права «Управлять ролями». "
                             "Выдай его роли бота и повтори команду.",
        "roles_title": "🎯 На какой позиции ты играешь?",
        "roles_text": "Выбери в меню одну или несколько позиций — бот выдаст тебе роли, и тиммейты{where} "
                      "сразу поймут, кого звать.\n\n{roles}\n\nПередумал? Выбери заново — роли обновятся.",
        "roles_where": " в {channel}",
        "roles_placeholder": "Выбери позиции, на которых играешь…",
        "roles_clear": "Снять все позиции",
        "roles_posted": "Меню выбора позиций опубликовано.",
        "roles_created": "\nСоздал роли: {roles}. Роль бота должна стоять выше них в списке ролей.",
        "roles_forbidden": "Не получилось выдать роли: у бота нет права «Управлять ролями». Напиши администратору.",
        "roles_done": "Готово! Твои позиции:\n{picked}\n\nУдачи в поиске пати! 🎮",
        "roles_cleared": "Все роли позиций сняты.",
        "party_title_open": "🎮 Сбор пати · {mode}",
        "party_title_full": "✅ Пати собрана · {mode}",
        "party_title_closed": "❌ Сбор закрыт · {mode}",
        "party_leader": "Лидер",
        "party_mode": "Режим",
        "party_looking": "Ищем",
        "party_roster": "Состав ({n}/{total})",
        "party_free": "*свободно*",
        "party_footer": "Жми «Залететь», чтобы присоединиться",
        "party_join": "Залететь",
        "party_leave": "Выйти",
        "party_close": "Закрыть сбор",
        "party_already": "Ты уже в этой пати 😉",
        "party_no_slots": "Мест уже нет 😔",
        "party_ready": "⚔️ **Пати собрана!** {pings}\nВсе в лобби, лидер {leader} кидает инвайты. GL HF!",
        "party_leader_leave": "Ты лидер — если передумал, нажми «Закрыть сбор».",
        "party_not_in": "Тебя и так нет в этой пати.",
        "party_close_denied": "Закрыть сбор может только лидер пати.",
        "party_ping": "{role}, вас зовут в пати!",
        "party_any_pos": "Любая позиция",
        "mode_ranked": "Рейтинг", "mode_normal": "Обычная", "mode_turbo": "Турбо",
        "mode_battle_cup": "Battle Cup", "mode_ability_draft": "Ability Draft", "mode_any": "Любой режим",
        "link_bad": "Не понял, что это за аккаунт 🤔\n"
                    "Пришли **Friend ID** (Dota → профиль → число под ником) или ссылку вида "
                    "`dotabuff.com/players/123456` / `steamcommunity.com/profiles/7656…`.\n"
                    "Ссылки вида `steamcommunity.com/id/ник` не подходят.",
        "link_not_found": "Не нашёл такой аккаунт на OpenDota. Проверь ID, а в Dota включи "
                          "«Настройки → Общедоступная история матчей».",
        "link_done": "✅ Привязал аккаунт **{name}**! Теперь попробуй `/profile`.",
        "profile_not_linked_self": "Ты ещё не привязал аккаунт Dota. Это делается командой `/dota_link`.",
        "profile_not_linked_other": "{name} ещё не привязал аккаунт Dota. Это делается командой `/dota_link`.",
        "profile_unavailable": "OpenDota сейчас не отвечает или аккаунт скрыт. Попробуй позже.",
        "profile_desc": "Профиль {member} в Dota 2",
        "profile_rank": "Ранг",
        "profile_matches": "Матчи",
        "profile_matches_value": "{games} · **{wr}** побед",
        "profile_heroes": "Любимые герои",
        "profile_hero_line": "**{hero}** — {games}, {wr} побед",
        "games_forms": ("игра", "игры", "игр"),
        "error": "Что-то пошло не так на моей стороне 😔 Попробуй ещё раз через минуту. Если повторяется — напиши админу сервера.",
        "profile_recent": "Последние матчи",
        "profile_recent_hidden": "Скрыты — включи в Dota «Общедоступная история матчей»",
        "profile_footer": "Данные: OpenDota · обновляются после каждой игры",
        "hero_unknown": "Герой #{id}",
        "rank_none": "Без ранга / скрыт",
        "medals": ["Рекрут", "Страж", "Рыцарь", "Герой", "Легенда", "Властелин", "Божество", "Титан"],
        "random_unavailable": "OpenDota сейчас не отвечает, попробуй позже 😔",
        "random_phrases": ["Курьер принёс тебе", "Сегодня ты играешь на", "Судьба выбрала", "Твой герой на эту катку —"],
        "random_roles": "Роли: ",
        "settings_title": "⚙️ Настройки бота",
        "s_nick": "Ник бота",
        "s_party": "Канал пати",
        "s_remind": "Роль для /remind",
        "s_lang": "Язык",
        "s_nav": "Навигация",
        "s_footer": "Подпись навигации",
        "not_set": "не задано",
        "everyone": "все участники",
        "s_nav_empty": "пусто — добавь каналы через `/settings nav_add`",
        "none": "нет",
        "lang_auto": "автоматически ({lang})",
        "nick_set": "Готово, теперь меня зовут **{nick}**.",
        "nick_set_failed": "Ник сохранил, но поставить не смог: дай роли бота право «Изменить никнейм».",
        "nick_reset": "Ник бота сброшен.",
        "party_channel_set": "Канал пати: {channel}.",
        "party_channel_reset": "Канал пати сброшен.",
        "remind_role_set": "/remind теперь отмечает только роль {role}.",
        "remind_role_reset": "/remind снова отмечает всех участников.",
        "nav_max_sections": "В навигации уже {n} разделов, больше не влезет.",
        "nav_max_channels": "В разделе «{section}» уже {n} каналов.",
        "nav_added": "Добавил {channel} в раздел «{section}». Чтобы обновить карточку, вызови `/setup_nav` ещё раз.",
        "nav_not_there": "{channel} и так нет в навигации.",
        "nav_removed": "Убрал {channel} из навигации.",
        "footer_saved": "Подпись сохранена.",
        "footer_removed": "Подпись убрана.",
        "lang_set": "Язык сервера: {lang}. Уже опубликованные карточки останутся на старом языке — опубликуй их заново.",
    },
}

# ---------- перевод слэш-команд в меню Discord ----------
# В коде команды описаны по-английски. Discord покажет русский вариант тем,
# у кого клиент Discord на русском. Названия самих команд (/profile, /party) не переводим.

COMMANDS = {
    discord.Locale.russian: {
        # описания команд
        "Post a message with a button to set the Dota nickname": "Опубликовать сообщение с кнопкой для ввода ника",
        "Ping members who haven't set their Dota nickname": "Отметить тех, кто ещё не указал ник в Dota",
        "Post the server navigation": "Опубликовать навигацию по серверу",
        "Post the Dota position picker": "Опубликовать меню выбора позиций в Dota",
        "Find a party for Dota 2": "Собрать пати в Dota 2",
        "Link your Dota 2 account to Discord": "Привязать свой аккаунт Dota 2 к Discord",
        "Show a player's Dota 2 profile": "Показать профиль игрока в Dota 2",
        "The courier picks a random hero for you": "Курьер выберет тебе случайного героя",
        "Bot settings for this server": "Настройки бота на этом сервере",
        "Show current settings": "Показать текущие настройки",
        "Bot nickname on this server (empty = reset)": "Ник бота на этом сервере (пусто = сбросить)",
        "Channel where people look for parties (empty = reset)": "Канал, где ищут пати (пусто = сбросить)",
        "/remind pings only members with this role (empty = everyone)": "/remind будет отмечать только людей с этой ролью (пусто = всех)",
        "Add a channel to the navigation (/setup_nav)": "Добавить канал в навигацию (/setup_nav)",
        "Remove a channel from the navigation": "Убрать канал из навигации",
        "Footer under the navigation (empty = remove)": "Подпись внизу навигации (пусто = убрать)",
        "Language of the bot's messages on this server": "Язык сообщений бота на этом сервере",
        # названия параметров
        "mode": "режим", "need": "нужно_игроков", "position": "позиция", "comment": "комментарий",
        "account": "аккаунт", "player": "игрок", "type": "тип", "nick": "ник", "channel": "канал",
        "role": "роль", "section": "раздел", "description": "описание", "text": "текст", "language": "язык",
        # описания параметров
        "What are we playing": "Во что играем",
        "How many players you need (besides you)": "Сколько игроков ищешь (кроме тебя)",
        "Which position you need: the bot pings that role": "Какая позиция нужна — бот пингнёт эту роль",
        "For example: rank, time, “no toxic players”": "Например: ранг, время, «без токсиков»",
        "Friend ID or a Steam / Dotabuff / OpenDota profile link": "Friend ID или ссылка на профиль Steam / Dotabuff / OpenDota",
        "Whose profile to show (yours by default)": "Чей профиль показать (по умолчанию — твой)",
        "What kind of hero you want (any by default)": "Какого героя хочешь (по умолчанию — любого)",
        "For example: 📦 Courier": "Например: 📦 Курьер",
        "Section, e.g. “🎮 Dota 2”. Created if it doesn't exist": "Раздел, например «🎮 Dota 2». Если такого нет, он создастся",
        "Which channel to add": "Какой канал добавить",
        "A few words about the channel": "Пара слов о канале",
        # варианты выбора
        "Ranked": "Рейтинг", "Normal": "Обычная", "Turbo": "Турбо", "Any mode": "Любой режим", "Any": "Любая",
        "⚔️ Carry": "⚔️ Керри", "🔮 Mid": "🔮 Мидер", "🛡️ Offlaner": "🛡️ Оффлейнер",
        "🌀 Soft support": "🌀 Софт-саппорт", "💚 Hard support": "💚 Хард-саппорт",
        "💚 Support": "💚 Саппорт", "🌀 Initiator": "🌀 Инициатор", "💥 Nuker": "💥 Нюкер",
        "Automatic": "Автоматически",
    },
}


class CommandTranslator(app_commands.Translator):
    async def translate(self, string: app_commands.locale_str, locale: discord.Locale, context) -> str | None:
        return COMMANDS.get(locale, {}).get(string.message)
