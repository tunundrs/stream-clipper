from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .util import ROOT

ENV_PATH = ROOT / "bot.env"
SECURITY_PATH = ROOT / "bot_security.json"
DB_PATH = ROOT / "out" / "bot.db"

# Быстрая отсечка: если первые 6 символов не совпали, сообщение даже не
# проверяется по хэшу пароля.
PREFIX = "Ygaday"
ITERATIONS = 200_000


def load_env() -> None:
    """Load bot.env without adding a dotenv dependency."""
    if not ENV_PATH.exists():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def make_record(password: str) -> dict:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    )
    return {
        "prefix": PREFIX,
        "iterations": ITERATIONS,
        "salt": salt.hex(),
        "hash": digest.hex(),
    }


def verify_record(record: dict, text: str) -> bool:
    """Check the 6-char prefix first, then the full password hash."""
    if not isinstance(text, str):
        return False
    if text[: len(PREFIX)] != PREFIX:
        return False
    if record.get("prefix") != PREFIX:
        return False
    try:
        salt = bytes.fromhex(record["salt"])
        expected = bytes.fromhex(record["hash"])
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            text.encode("utf-8"),
            salt,
            int(record.get("iterations") or ITERATIONS),
        )
    except (KeyError, ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def check(text: str) -> bool:
    if not SECURITY_PATH.exists():
        return False
    try:
        record = json.loads(SECURITY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return verify_record(record, text)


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
            create table if not exists authorized (
                chat_id integer primary key,
                authorized_at text not null
            )
            """
        )


def is_authorized(chat_id: int) -> bool:
    try:
        with db_session() as conn:
            row = conn.execute(
                "select 1 from authorized where chat_id=?", (int(chat_id),)
            ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False


def authorize(chat_id: int) -> None:
    init_db()
    with db_session() as conn:
        conn.execute(
            "insert or replace into authorized(chat_id, authorized_at) values (?,?)",
            (int(chat_id), time.strftime("%Y-%m-%d %H:%M:%S")),
        )


def revoke(chat_id: int) -> None:
    with db_session() as conn:
        conn.execute("delete from authorized where chat_id=?", (int(chat_id),))
