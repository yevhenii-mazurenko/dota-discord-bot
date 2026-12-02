"""Хранилище бота: SQLite-файл bot.db рядом с bot.py.

Здесь живут:
  - настройки каждого сервера (guild_config): ник бота, канал пати, навигация и т.д.;
  - ники игроков в Dota (nicks);
  - привязанные аккаунты Dota (dota_accounts).

При первом запуске данные из старых nicks.json / dota_accounts.json переносятся сюда.
Старые файлы не удаляются: пусть лежат как резервная копия.
"""

import copy
import json
import sqlite3
from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = BASE / "bot.db"
LEGACY_NICKS = BASE / "nicks.json"
LEGACY_ACCOUNTS = BASE / "dota_accounts.json"

# Настройки нового сервера по умолчанию. Всё меняется командой /settings.
DEFAULT_CONFIG = {
    "lang": None,              # язык сообщений: "en" / "ru"; None = по языку сервера в Discord
    "bot_nick": None,          # ник бота на сервере; None = не трогать
    "remind_role_id": None,    # /remind отмечает только людей с этой ролью; None = всех
    "party_channel_id": None,  # канал, где ищут пати (упоминается в меню позиций)
    "nav_footer": None,        # подпись внизу навигации
    "nav": [],                 # [{"title": "🎮 Dota 2", "channels": [[channel_id, "описание"], ...]}]
}

_db = sqlite3.connect(DB_PATH)
_db.execute("PRAGMA journal_mode=WAL")  # файл не ломается, если бота убили посреди записи


def init() -> None:
    """Создаёт таблицы и один раз переносит данные из старых JSON-файлов."""
    with _db:
        _db.execute("CREATE TABLE IF NOT EXISTS guild_config (guild_id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        _db.execute(
            "CREATE TABLE IF NOT EXISTS nicks ("
            " guild_id INTEGER, user_id INTEGER, nick TEXT NOT NULL, PRIMARY KEY (guild_id, user_id))"
        )
        _db.execute("CREATE TABLE IF NOT EXISTS dota_accounts (user_id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL)")
    _import_legacy()


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _import_legacy() -> None:
    with _db:
        if not _db.execute("SELECT 1 FROM nicks LIMIT 1").fetchone():
            for guild_id, users in _read_json(LEGACY_NICKS).items():
                for user_id, nick in users.items():
                    _db.execute("INSERT OR IGNORE INTO nicks VALUES (?, ?, ?)", (int(guild_id), int(user_id), nick))
        if not _db.execute("SELECT 1 FROM dota_accounts LIMIT 1").fetchone():
            for user_id, account_id in _read_json(LEGACY_ACCOUNTS).items():
                _db.execute("INSERT OR IGNORE INTO dota_accounts VALUES (?, ?)", (int(user_id), int(account_id)))


# ---------- настройки сервера ----------

def get_config(guild_id: int) -> dict:
    config = copy.deepcopy(DEFAULT_CONFIG)
    row = _db.execute("SELECT data FROM guild_config WHERE guild_id = ?", (guild_id,)).fetchone()
    if row:
        config.update(json.loads(row[0]))
    return config


def save_config(guild_id: int, config: dict) -> None:
    with _db:
        _db.execute(
            "INSERT INTO guild_config VALUES (?, ?) ON CONFLICT(guild_id) DO UPDATE SET data = excluded.data",
            (guild_id, json.dumps(config, ensure_ascii=False)),
        )


def update_config(guild_id: int, **changes) -> dict:
    config = get_config(guild_id)
    config.update(changes)
    save_config(guild_id, config)
    return config


# ---------- ники ----------

def save_nick(guild_id: int, user_id: int, nick: str) -> None:
    with _db:
        _db.execute(
            "INSERT INTO nicks VALUES (?, ?, ?) ON CONFLICT(guild_id, user_id) DO UPDATE SET nick = excluded.nick",
            (guild_id, user_id, nick),
        )


def users_with_nick(guild_id: int) -> set[int]:
    rows = _db.execute("SELECT user_id FROM nicks WHERE guild_id = ?", (guild_id,))
    return {r[0] for r in rows}


# ---------- аккаунты Dota ----------

def save_account(user_id: int, account_id: int) -> None:
    with _db:
        _db.execute(
            "INSERT INTO dota_accounts VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET account_id = excluded.account_id",
            (user_id, account_id),
        )


def get_account(user_id: int) -> int | None:
    row = _db.execute("SELECT account_id FROM dota_accounts WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None
