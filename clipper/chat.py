from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from . import auth
from .util import ROOT

CHAT_DIR = ROOT / "chat"
INBOX = CHAT_DIR / "inbox.jsonl"
DB_PATH = ROOT / "out" / "bot.db"


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session():
    conn = db()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.execute(
            """
            create table if not exists chat_sessions (
                chat_id integer primary key,
                active integer not null default 0,
                updated_at text not null
            )
            """
        )


def enable(chat_id: int) -> None:
    init_db()
    with db_session() as conn:
        conn.execute(
            "insert or replace into chat_sessions(chat_id, active, updated_at) values (?,1,?)",
            (int(chat_id), time.strftime("%Y-%m-%d %H:%M:%S")),
        )


def disable(chat_id: int) -> None:
    init_db()
    with db_session() as conn:
        conn.execute(
            "insert or replace into chat_sessions(chat_id, active, updated_at) values (?,0,?)",
            (int(chat_id), time.strftime("%Y-%m-%d %H:%M:%S")),
        )


def is_active(chat_id: int) -> bool:
    try:
        with db_session() as conn:
            row = conn.execute(
                "select active from chat_sessions where chat_id=?", (int(chat_id),)
            ).fetchone()
        return bool(row and row["active"])
    except sqlite3.Error:
        return False


def active_chats() -> list[int]:
    try:
        with db_session() as conn:
            rows = conn.execute(
                "select chat_id from chat_sessions where active=1"
            ).fetchall()
        return [int(r["chat_id"]) for r in rows]
    except sqlite3.Error:
        return []


def _read() -> list[dict]:
    if not INBOX.exists():
        return []
    records = []
    for line in INBOX.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except ValueError:
            continue
    return records


def _write(records: list[dict]) -> None:
    CHAT_DIR.mkdir(parents=True, exist_ok=True)
    INBOX.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8",
    )


def append(chat_id: int, text: str, username: str = "") -> int:
    records = _read()
    next_id = max((int(r.get("id", 0)) for r in records), default=0) + 1
    records.append(
        {
            "id": next_id,
            "chat_id": int(chat_id),
            "username": username or "",
            "text": text,
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "replied": False,
        }
    )
    _write(records)
    return next_id


def pending() -> list[dict]:
    return [r for r in _read() if not r.get("replied")]


def mark_replied(message_id: int) -> bool:
    return _set_flag(message_id, "replied", True)


def mark_forwarded(message_id: int) -> bool:
    """The message was handed to the OpenCode bridge and must not be sent twice."""
    return _set_flag(message_id, "forwarded", True)


def _set_flag(message_id: int, flag: str, value: bool) -> bool:
    records = _read()
    changed = False
    for record in records:
        if int(record.get("id", -1)) == int(message_id):
            record[flag] = bool(value)
            changed = True
    if changed:
        _write(records)
    return changed


def oldest_pending_for(chat_id: int) -> dict | None:
    """Oldest message in this chat that still waits for an agent reply."""
    for record in pending():
        if int(record.get("chat_id", -1)) == int(chat_id):
            return record
    return None


def send(chat_id: int, text: str) -> bool:
    """Send a message from the agent back to Telegram. Never logs the token."""
    auth.load_env()
    import os

    import requests

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        return False
    response = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={
            "chat_id": str(int(chat_id)),
            "text": text[:4000],
            "disable_web_page_preview": "true",
        },
        timeout=30,
    )
    payload = response.json()
    return bool(payload.get("ok"))
