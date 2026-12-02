from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from .util import ROOT

DB_PATH = ROOT / "out" / "bot.db"
CLI_ENV = "OPENCODE_CLI"
SESSION_CONTEXT = (
    "Контекст проекта stream-clipper (не пользовательский вопрос): "
    "бесплатная облачная пайплайна нарезок CIS-стримов в вертикальные клипы "
    "с субтитрами и баннерами, выплаты по программам стримеров. "
    "В payouts.json/rules.md собраны правила всех 19 стримеров (Мафаня неактивна). "
    "Бот @YgadayDolboebbot работает с паролем, /chat уже включён; веб-консоль "
    "на 127.0.0.1:8899; Oracle не регистрируется, запасной план — Google Cloud e2-micro. "
    "Отвечай кратко на русском, при необходимости читай файлы проекта. "
    "Никогда не называй токен и пароль."
)
DEFAULT_CLI = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "@opencodedesktop" /
    "resources" / "opencode-cli.exe"
)


def cli_path() -> Path:
    custom = os.environ.get(CLI_ENV)
    if custom and Path(custom).exists():
        return Path(custom)
    if DEFAULT_CLI.exists():
        return DEFAULT_CLI
    raise FileNotFoundError("opencode-cli.exe not found; set OPENCODE_CLI")


def api(method: str, path: str, data: dict | None = None, params: dict | None = None) -> dict:
    """Call the running OpenCode server through its CLI (auth is built in)."""
    args = [str(cli_path()), "api", method, path]
    if data is not None:
        args += ["-d", json.dumps(data, ensure_ascii=False)]
    for key, value in (params or {}).items():
        args += ["--param", f"{key}={value}"]
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "OpenCode CLI error").strip()
        raise RuntimeError(detail[:400])
    try:
        return json.loads((result.stdout or "").strip())
    except ValueError as exc:
        raise RuntimeError(f"bad OpenCode API response: {(result.stdout or '')[:200]}") from exc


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
            create table if not exists opencode_sessions (
                chat_id integer primary key,
                session_id text not null,
                last_ts integer not null default 0,
                notice_sent integer not null default 0,
                created_at text not null
            )
            """
        )


def available() -> bool:
    try:
        response = api("GET", "/api/session", params={"limit": "1"})
        return isinstance(response, dict) and "data" in response
    except Exception:
        return False


def ensure_session(chat_id: int, model: str | None = None) -> str:
    init_db()
    with db_session() as conn:
        row = conn.execute(
            "select session_id from opencode_sessions where chat_id=?", (int(chat_id),)
        ).fetchone()
        if row:
            return row["session_id"]

    payload: dict = {"title": f"telegram-{int(chat_id)}"}
    if model:
        provider, _, model_id = model.partition("/")
        if not model_id:
            provider, model_id = "opencode", provider
        payload["model"] = {
            "id": model_id,
            "providerID": provider,
            "variant": "default",
        }
    response = api("POST", "/api/session", payload)
    session_id = (response.get("data") or {}).get("id")
    if not session_id:
        raise RuntimeError("OpenCode did not return a session id")
    try:
        api(
            "POST",
            f"/api/session/{session_id}/synthetic",
            {
                "text": SESSION_CONTEXT,
                "description": "Контекст проекта stream-clipper",
            },
        )
    except Exception:
        pass  # context is helpful but not required for the bridge
    with db_session() as conn:
        conn.execute(
            "insert or replace into opencode_sessions(chat_id, session_id, created_at) values (?,?,?)",
            (int(chat_id), session_id, time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return session_id


def send(chat_id: int, text: str) -> str:
    session_id = ensure_session(chat_id, os.environ.get("OPENCODE_MODEL"))
    response = api(
        "POST",
        f"/api/session/{session_id}/prompt",
        {"text": text, "delivery": "steer"},
    )
    return (response.get("data") or {}).get("id", "")


def _text_from_content(content: list) -> str:
    parts = []
    for item in content or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text") or ""))
    return "\n".join(part for part in parts if part).strip()


def new_replies(chat_id: int) -> list[dict]:
    """Read only successful assistant messages newer than the saved watermark."""
    init_db()
    with db_session() as conn:
        row = conn.execute(
            "select session_id, last_ts from opencode_sessions where chat_id=?", (int(chat_id),)
        ).fetchone()
    if not row:
        return []

    response = api(
        "GET",
        f"/api/session/{row['session_id']}/message",
        params={"order": "desc", "limit": "20"},
    )
    messages = response.get("data") or []
    replies = []
    for message in messages:
        if message.get("type") != "assistant":
            continue
        if message.get("finish") == "error" or message.get("error"):
            continue
        created = int(message.get("time", {}).get("created") or 0)
        if created <= int(row["last_ts"]):
            continue
        text = _text_from_content(message.get("content") or [])
        if text:
            replies.append({"ts": created, "text": text})
    replies.sort(key=lambda r: r["ts"])
    return replies


def mark_seen(chat_id: int, ts: int) -> None:
    with db_session() as conn:
        conn.execute(
            "update opencode_sessions set last_ts=max(last_ts, ?) where chat_id=?",
            (int(ts), int(chat_id)),
        )


def quota_problem(chat_id: int) -> bool:
    """Detect a failed generation so the watcher can tell the user once."""
    init_db()
    with db_session() as conn:
        row = conn.execute(
            "select session_id, notice_sent from opencode_sessions where chat_id=?", (int(chat_id),)
        ).fetchone()
    if not row or row["notice_sent"]:
        return False
    response = api(
        "GET",
        f"/api/session/{row['session_id']}/message",
        params={"order": "desc", "limit": "10"},
    )
    for message in response.get("data") or []:
        error = message.get("error") or {}
        text = json.dumps(error, ensure_ascii=False)
        if "quota" in text or "Free usage limit" in text or "Insufficient balance" in text:
            with db_session() as conn:
                conn.execute(
                    "update opencode_sessions set notice_sent=1 where chat_id=?", (int(chat_id),)
                )
            return True
    return False
