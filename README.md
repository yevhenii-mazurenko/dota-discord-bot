<p align="center"><img src="docs/banner.svg" alt="Courier: a Discord bot for Dota 2 communities" width="100%"></p>

**English** · [Русский](README.ru.md)

# Courier: a Discord bot for Dota 2 communities

Courier takes care of the routine on a Dota 2 Discord server: it sets members' server nicknames to their in-game names, hands out position roles, gathers parties with one command and shows player stats from OpenDota.

It runs on any number of servers. Each server has its own settings, changed with `/settings` right in Discord, with no code edits. Commands and messages are available in English and Russian.

## Screenshots

Taken on a live Russian-language community server, where the bot runs under the nickname set by the server admins.

| Party finder (`/party`) | Player profile (`/profile`) |
|---|---|
| <img src="docs/screenshots/party.png" alt="Party card: leader, mode, wanted position, roster and Join / Leave / Close buttons" width="440"> | <img src="docs/screenshots/profile.png" alt="Profile card: rank, win rate, favorite heroes, recent matches" width="440"> |
| **Position picker (`/setup_roles`)** | **Nickname registration (`/setup_nick`)** |
| <img src="docs/screenshots/roles.png" alt="Position picker with a select menu" width="440"> | <img src="docs/screenshots/nick.png" alt="Nickname registration card with a button" width="440"> |
| **Localized command menu (`/party`)** | **Random hero (`/random_hero`)** |
| <img src="docs/screenshots/party-command.png" alt="Party command with translated options" width="440"> | <img src="docs/screenshots/random-hero.png" alt="Random hero card with the hero image" width="300"> |

## Features

| Command | What it does |
|---|---|
| `/setup_nick` | Posts a card with a **Set Dota nickname** button. The member types their in-game name and the bot sets it as their server nickname |
| `/remind` | Pings everyone who hasn't set a nickname yet (optionally only members with a given role) |
| `/setup_roles` | Posts a position picker (Pos 1–5). Creates missing roles automatically |
| `/party` | Starts a party card: mode, slots, wanted position. Members join with a button; the leader can close it. Pings the position role |
| `/dota_link` | Links a Dota 2 account: Friend ID, Steam64 or a Steam / Dotabuff / OpenDota / Stratz link |
| `/profile` | Rank, win rate, favorite heroes and recent matches from OpenDota |
| `/random_hero` | Random hero, optionally by role (carry, support, initiator, nuker) |
| `/setup_nav` | Posts a navigation card with the server's main channels |

### Server settings: `/settings`

| Command | What it does |
|---|---|
| `/settings show` | Current settings |
| `/settings language` | Language of the bot's messages: auto, English, Russian |
| `/settings nickname` | Bot nickname on this server |
| `/settings party_channel` | Channel where people look for parties |
| `/settings remind_role` | `/remind` pings only this role |
| `/settings nav_add` / `nav_remove` | Add or remove a channel in the navigation |
| `/settings nav_footer` | Footer under the navigation |

`/setup_*`, `/remind` and `/settings` are visible only to members with the **Manage Server** permission.

### Languages
- Slash-command hints follow each member's Discord language.
- Private replies (seen only by the person who clicked) use the member's language.
- Messages posted in channels (cards, parties, profiles) use the server language from `/settings language`.
- All texts live in [`i18n.py`](i18n.py). Adding a language means adding one more dictionary.

## How it's built

- **Python, discord.py 2**: slash commands, buttons, select menus, modals, command localization.
- **Persistent UI**: buttons keep working after a restart. The party state is stored in the card itself, so no database is needed for it.
- **SQLite** ([`storage.py`](storage.py)): per-server settings, nicknames, linked accounts.
- **OpenDota API** over a shared `aiohttp` session; profile requests run in parallel, and network errors turn into a friendly message instead of a crash.

```
bot.py        commands, buttons and cards
storage.py    SQLite storage (bot.db)
i18n.py       English and Russian texts, command translations
run.bat       keeps the bot running on Windows: restarts it 10 s after a crash
```

## Run it yourself

1. Create an application in the [Discord Developer Portal](https://discord.com/developers/applications), add a bot and turn on **Server Members Intent**.
2. Install the dependencies (Python 3.11+):
   ```
   pip install discord.py aiohttp
   ```
3. Copy `.env.example` to `.env` and put the bot token there.
4. Run `python bot.py`.
5. Invite the bot with the permissions **Manage Roles**, **Manage Nicknames**, **Change Nickname**, **Send Messages**, **Embed Links**, then move the bot's role above the members' roles.
6. On the server: `/settings nav_add` for the channels you want, then `/setup_nav`, `/setup_roles` and `/setup_nick` in their channels.

On Windows, `start-hidden.vbs` starts `run.bat` without a window (put a shortcut to it in Startup), and `stop.bat` stops the bot.

## Author

Yevhenii Mazurenko: websites, bots and automation. Need a bot like this for your community? [yevhenii-mazurenko.github.io](https://yevhenii-mazurenko.github.io)
