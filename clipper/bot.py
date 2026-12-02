from __future__ import annotations

import json
import os
from contextlib import contextmanager
import queue
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path

import requests

from . import auth, chat, publish, rules, sources, uploader
from .pipeline import run_pipeline, run_highlights
from .util import slugify

# Читаем bot.env до того, как возьмём токен из окружения.
auth.load_env()

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
OUT.mkdir(parents=True, exist_ok=True)
DB_PATH = OUT / "bot.db"

TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
ALLOWED = {
    int(x)
    for x in (os.environ.get("TELEGRAM_ALLOWED_IDS") or "").replace(" ", "").split(",")
    if x
}
JOBS: "queue.Queue[tuple]" = queue.Queue()


def api(method: str, **params):
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    resp = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/{method}", data=params, timeout=120
    )
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"telegram {method}: {payload.get('description')}")
    return payload["result"]


def db() -> sqlite3.Connection:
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
            create table if not exists clips (
                id integer primary key autoincrement,
                chat_id integer not null,
                source text,
                path text,
                title text,
                status text not null default 'pending',
                payout_name text,
                created_at text not null
            )
            """
        )
        columns = {row[1] for row in conn.execute("pragma table_info(clips)")}
        if "payout_name" not in columns:
            conn.execute("alter table clips add column payout_name text")


def send_text(chat_id: int, text: str) -> None:
    api("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview="true")


def entry_for(meta: dict) -> dict | None:
    """Find the streamer whose rules must be used for this clip."""
    by_name_value = meta.get("payout_name") or ""
    entry = rules.by_name(by_name_value) if by_name_value else None
    if entry:
        return entry
    for key in ("channel", "login", "uploader", "title"):
        value = meta.get(key) or ""
        if not value:
            continue
        entry = rules.by_login(value) or rules.by_name(value)
        if entry:
            return entry
    return None


def send_clip(chat_id: int, path: Path, meta: dict) -> None:
    title = (meta.get("title") or path.stem)[:200]
    entry = entry_for(meta)
    payout_name = entry["name"] if entry else meta.get("payout_name")

    # Описание берём строго из правил стримера: первая строка, теги, куда сдавать.
    if entry:
        caption = rules.caption_for(entry).strip()
    else:
        caption = (title or path.stem)[:200]

    with db_session() as conn:
        cur = conn.execute(
            "insert into clips(chat_id, source, path, title, payout_name, created_at) "
            "values (?,?,?,?,?,?)",
            (
                chat_id,
                meta.get("url", ""),
                str(path),
                title,
                payout_name,
                time.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        clip_id = cur.lastrowid

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Выложить", "callback_data": f"ok:{clip_id}"},
                {"text": "❌ Отмена", "callback_data": f"no:{clip_id}"},
            ]
        ]
    }
    with path.open("rb") as fh:
        resp = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendVideo",
            data={
                "chat_id": str(chat_id),
                "caption": caption[:1024],
                "reply_markup": json.dumps(keyboard),
                "supports_streaming": "true",
            },
            files={"video": (path.name, fh, "video/mp4")},
            timeout=600,
        )
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"sendVideo: {payload.get('description')}")


def handle_job(job: tuple) -> None:
    kind, chat_id, payload = job
    if kind == "clip":
        send_text(chat_id, "Скачиваю и делаю вертикаль...")
        meta: dict = {"url": payload}
        path = run_pipeline(url=payload, out_dir=OUT / "bot", meta_out=meta)
        send_clip(chat_id, path, meta)
        return

    if kind == "batch":
        platform, channel, limit = payload
        clips = sources.fetch(platform, channel, limit)
        if not clips:
            send_text(chat_id, "Клипы не найдены.")
            return
        send_text(chat_id, f"{channel}: {len(clips)} клипов, нарезаю.")
        payout = rules.by_login(channel)
        for clip in clips:
            try:
                path = run_pipeline(
                    url=clip["url"],
                    out_dir=OUT / "bot",
                    name_hint=f"{channel}-{clip['id']}",
                )
                meta = dict(clip)
                if payout:
                    meta["payout_caption"] = rules.caption_for(payout)
                    meta["payout_name"] = payout["name"]
                send_clip(chat_id, path, meta)
            except Exception as exc:
                send_text(chat_id, f"Ошибка на {clip['id']}: {exc}")
        return

    if kind == "highlights":
        url, top, length, max_minutes = payload
        send_text(chat_id, f"Ищу моменты из стрима... (top={top}, {int(length)}с)")
        paths = run_highlights(
            url=url,
            out_dir=OUT / "bot",
            top=top,
            length=length,
            max_minutes=max_minutes,
            model="medium",
            language="ru",
        )
        if not paths:
            send_text(chat_id, "Не нашёл хорошие моменты.")
            return
        for path in paths:
            meta = {"url": url, "title": path.stem, "channel": "", "kind": "highlight"}
            send_clip(chat_id, path, meta)
        return

    if kind == "recent":
        platform, channel, top, length = payload
        videos = sources.fetch(platform, channel, 1, kind="videos")
        if not videos:
            send_text(chat_id, f"Не нашёл свежий стрим/VOD для {channel}.")
            return
        vod = videos[0]
        send_text(
            chat_id,
            f"Нашёл свежий VOD: {vod.get('title','')[:120]}\n{vod['url']}\nНарезаю моменты...",
        )
        paths = run_highlights(
            url=vod["url"],
            out_dir=OUT / "bot",
            top=top,
            length=length,
            max_minutes=60.0,
            model="medium",
            language="ru",
            name_hint=f"{channel}-vod",
        )
        if not paths:
            send_text(chat_id, "Не нашёл моменты в этом VOD.")
            return
        payout = rules.by_login(channel)
        for path in paths:
            meta = dict(vod)
            meta["kind"] = "highlight"
            if payout:
                meta["payout_caption"] = rules.caption_for(payout)
                meta["payout_name"] = payout["name"]
            send_clip(chat_id, path, meta)
        return

def worker() -> None:
    while True:
        job = JOBS.get()
        try:
            handle_job(job)
        except Exception as exc:
            try:
                send_text(job[1], f"Ошибка: {exc}")
            except Exception:
                pass
        finally:
            JOBS.task_done()


def move_clip(clip_id: int, status: str) -> str | None:
    with db_session() as conn:
        row = conn.execute("select * from clips where id=?", (clip_id,)).fetchone()
        if not row:
            return None
        conn.execute("update clips set status=? where id=?", (status, clip_id))
    src = Path(row["path"])
    if not src.exists():
        return None
    dest_dir = OUT / ("approved" if status == "approved" else "rejected")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.move(str(src), str(dest))
    if status == "approved" and row["payout_name"]:
        entry = rules.by_name(row["payout_name"])
        if entry:
            publish.write_description(dest, entry)
    with db_session() as conn:
        conn.execute("update clips set path=? where id=?", (str(dest), clip_id))
    return str(dest)


def publish_approved(clip_id: int, chat_id: int) -> None:
    """Upload an approved clip to the configured platforms for its streamer."""
    with db_session() as conn:
        row = conn.execute("select * from clips where id=?", (clip_id,)).fetchone()
    if not row:
        return
    entry = rules.by_name(row["payout_name"]) if row["payout_name"] else None
    if not entry:
        send_text(chat_id, "Не знаю стримера для этого клипа — автоupload пропущен.")
        return

    video = Path(row["path"])
    if not video.exists():
        send_text(chat_id, f"Файл не найден: {video.name}")
        return

    package = publish.make_package(video, entry, OUT / "publish")
    platforms = [
        item.strip()
        for item in os.environ.get("PUBLISH_PLATFORMS", "youtube").split(",")
        if item.strip()
    ]
    for platform in platforms:
        try:
            result = uploader.upload(package, platform, entry["name"])
            if result.get("ok"):
                url = result.get("url") or ""
                suffix = f" {url}" if url else ""
                send_text(chat_id, f"✅ {platform}: опубликовано{suffix}")
            else:
                send_text(chat_id, f"❌ {platform}: ошибка {result.get('error','')}")
        except Exception as exc:
            send_text(chat_id, f"❌ {platform}: {exc}")


def _download_tg_file(file_id: str, dest: Path) -> Path:
    """Download a Telegram file by file_id to dest."""
    info = api("getFile", file_id=file_id)
    file_path = info.get("file_path") or ""
    if not file_path:
        raise RuntimeError("Telegram getFile returned no file_path")
    url = f"https://api.telegram.org/file/bot{TOKEN}/{file_path}"
    resp = requests.get(url, timeout=600)
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.content)
    return dest


def publish_from_message(msg: dict, streamer_name: str, chat_id: int) -> None:
    """Publish a clip from a Telegram message (used for cloud-run clips)."""
    entry = rules.by_name(streamer_name)
    if not entry:
        send_text(chat_id, f"Не знаю стримера: {streamer_name}")
        return
    video_info = msg.get("video") or msg.get("document") or {}
    file_id = video_info.get("file_id")
    if not file_id:
        send_text(chat_id, "В сообщении нет видео для публикации.")
        return
    dest = OUT / "cloud_incoming" / f"{slugify(streamer_name)}-{int(time.time())}.mp4"
    try:
        _download_tg_file(file_id, dest)
    except Exception as exc:
        send_text(chat_id, f"Не смог скачать видео: {exc}")
        return
    package = publish.make_package(dest, entry, OUT / "publish")
    platforms = [
        item.strip()
        for item in os.environ.get("PUBLISH_PLATFORMS", "youtube").split(",")
        if item.strip()
    ]
    for platform in platforms:
        try:
            result = uploader.upload(package, platform, entry["name"])
            if result.get("ok"):
                url = result.get("url") or ""
                suffix = f" {url}" if url else ""
                send_text(chat_id, f"✅ {platform}: опубликовано{suffix}")
            else:
                send_text(chat_id, f"❌ {platform}: ошибка {result.get('error','')}")
        except Exception as exc:
            send_text(chat_id, f"❌ {platform}: {exc}")


def on_callback(cb: dict) -> None:
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    if not auth.is_authorized(chat.get("id", -1)):
        return
    data = cb.get("data") or ""
    if ":" not in data:
        return
    action, _, raw_id = data.partition(":")

    # Cloud/direct callback: okc:<streamer_name> / noc:<streamer_name>
    if action in ("okc", "noc"):
        streamer_name = raw_id.strip()
        api(
            "answerCallbackQuery",
            callback_query_id=cb["id"],
            text="Выкладываю" if action == "okc" else "Отменено",
        )
        if msg.get("message_id"):
            try:
                api(
                    "editMessageReplyMarkup",
                    chat_id=chat["id"],
                    message_id=msg["message_id"],
                    reply_markup=json.dumps({"inline_keyboard": []}),
                )
            except Exception:
                pass
        if action == "okc":
            threading.Thread(
                target=publish_from_message,
                args=(msg, streamer_name, chat["id"]),
                daemon=True,
            ).start()
        else:
            send_text(chat["id"], "Клип отклонён, в очередь не пойдёт.")
        return

    try:
        clip_id = int(raw_id)
    except ValueError:
        return
    status = "approved" if action == "ok" else "rejected"
    moved = move_clip(clip_id, status)
    api(
        "answerCallbackQuery",
        callback_query_id=cb["id"],
        text="Выкладываю" if status == "approved" else "Отменено",
    )
    if status == "approved" and moved:
        threading.Thread(
            target=publish_approved,
            args=(clip_id, chat["id"]),
            daemon=True,
        ).start()
    elif status == "rejected":
        send_text(chat["id"], "Клип отклонён, в очередь не пойдёт.")
    if msg.get("message_id"):
        api(
            "editMessageReplyMarkup",
            chat_id=msg["chat"]["id"],
            message_id=msg["message_id"],
            reply_markup=json.dumps({"inline_keyboard": []}),
        )


HELP = """Привет. Я делаю вертикальные клипы с субтитрами.

Сначала пришли пароль - без этого я молчу. /logout - отозвать доступ.

/chat - общение в чате, /stopchat - выключить
/clip <url> - нарезать клип Twitch/Kick/YouTube
/batch <twitch|kick> <канал> <сколько> - пачка готовых клипов
/highlights <url> [top] [len] [max_min] - нарезать моменты из стрима/VOD
/recent <twitch|kick> <канал> [top] [len] - взять свежий VOD и нарезать моменты
/rules - таблица выплат; /rules <имя> - детали
/caption <имя> - готовое описание для публикации
/status - сколько клипов в работе
/id - твой chat id

После рендера пришлю видео с кнопками ✅/❌."""


def rules_text(name: str | None = None) -> str:
    if name:
        entry = rules.by_name(name) or rules.by_login(name)
        if not entry:
            return f"Не нашёл «{name}». Список: /rules"
        return "\n".join(
            [
                f"{entry['name']} — {rules.STATUS_MARK.get(entry['status'], entry['status'])}",
                f"Выплаты: {rules.tier_text(entry)}",
                f"Описание: {rules.caption_for(entry)}",
                f"Сдача: {entry.get('submit') or '—'}",
                f"Источник: {entry.get('source')}",
                entry.get("notes") or "",
            ]
        )[:3800]

    lines = ["Выплаты за нарезки (кратко):"]
    for entry in rules.load()["streamers"]:
        status = rules.STATUS_MARK.get(entry["status"], entry["status"])
        lines.append(f"• {entry['name']} [{status}] — {rules.tier_text(entry)}")
    lines.append("\n/rules <имя> — детали, /caption <имя> — готовое описание")
    return "\n".join(lines)[:3800]


def status_text() -> str:
    with db_session() as conn:
        rows = conn.execute(
            "select status, count(*) as n from clips group by status"
        ).fetchall()
    if not rows:
        return "Пока пусто."
    return "\n".join(f"{r['status']}: {r['n']}" for r in rows)


def handle_message(msg: dict) -> None:
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if not text:
        return

    # До авторизации бот молчит: сначала смотрим только первые 6 символов.
    if not auth.is_authorized(chat_id):
        if auth.check(text):
            auth.authorize(chat_id)
            send_text(chat_id, "Пароль принят, доступ разрешён.\n" + HELP)
        return

    if ALLOWED and chat_id not in ALLOWED:
        send_text(chat_id, f"Доступ закрыт. Твой id: {chat_id}")
        return

    if text.startswith("/logout"):
        auth.revoke(chat_id)
        chat.disable(chat_id)
        send_text(chat_id, "Доступ отозван. Пришли пароль заново.")
    elif text.startswith("/stopchat"):
        chat.disable(chat_id)
        send_text(chat_id, "Чат с агентом выключен. Сообщения больше не передаются.")
    elif text.startswith("/chat"):
        chat.enable(chat_id)
        send_text(
            chat_id,
            "Чат с агентом включён. Пиши обычные сообщения — я их прочитаю и отвечу здесь. "
            "/stopchat — выключить.",
        )
    elif text.startswith("/start") or text.startswith("/help"):
        send_text(chat_id, HELP)
    elif text.startswith("/id"):
        send_text(chat_id, str(chat_id))
    elif text.startswith("/rules"):
        name = text[len("/rules"):].strip()
        send_text(chat_id, rules_text(name or None))
    elif text.startswith("/caption"):
        name = text[len("/caption"):].strip()
        entry = rules.by_name(name) or rules.by_login(name)
        if entry:
            send_text(chat_id, rules.caption_for(entry))
        else:
            send_text(chat_id, f"Не нашёл «{name}». Список: /rules")
    elif text.startswith("/status"):
        send_text(chat_id, status_text())
    elif text.startswith("/clip"):
        url = text[len("/clip"):].strip()
        if not url:
            send_text(chat_id, "Нужна ссылка: /clip https://clips.twitch.tv/...")
            return
        JOBS.put(("clip", chat_id, url))
        send_text(chat_id, "В очереди.")
    elif text.startswith("/batch"):
        parts = text.split()
        if len(parts) < 4:
            send_text(chat_id, "Формат: /batch twitch xqc 3")
            return
        platform, channel, raw_limit = parts[1], parts[2], parts[3]
        try:
            limit = max(1, min(10, int(raw_limit)))
        except ValueError:
            send_text(chat_id, "Сколько клипов? Числом.")
            return
        if platform not in ("twitch", "kick"):
            send_text(chat_id, "Платформа: twitch или kick.")
            return
        JOBS.put(("batch", chat_id, (platform, channel, limit)))
        send_text(chat_id, f"В очередь: {channel} x{limit}.")
    elif text.startswith("/highlights"):
        parts = text.split()
        if len(parts) < 2:
            send_text(chat_id, "Формат: /highlights <url> [top=3] [len=25] [max_min=60]")
            return
        url = parts[1].strip()
        try:
            top = max(1, min(8, int(parts[2]))) if len(parts) > 2 else 3
            length = float(parts[3]) if len(parts) > 3 else 25.0
            max_minutes = float(parts[4]) if len(parts) > 4 else 60.0
        except ValueError:
            send_text(chat_id, "Числа неверные. Формат: /highlights <url> [top] [len] [max_min]")
            return
        JOBS.put(("highlights", chat_id, (url, top, length, max_minutes)))
        send_text(chat_id, f"В очередь: нарежу {top} моментов по ~{int(length)}с.")
    elif text.startswith("/recent"):
        parts = text.split()
        if len(parts) < 3:
            send_text(chat_id, "Формат: /recent twitch xqc [top=3] [len=25]")
            return
        platform, channel = parts[1].lower(), parts[2]
        if platform not in ("twitch", "kick"):
            send_text(chat_id, "Платформа: twitch или kick.")
            return
        try:
            top = max(1, min(8, int(parts[3]))) if len(parts) > 3 else 3
            length = float(parts[4]) if len(parts) > 4 else 25.0
        except ValueError:
            send_text(chat_id, "Числа неверные. Формат: /recent twitch xqc [top] [len]")
            return
        JOBS.put(("recent", chat_id, (platform, channel, top, length)))
        send_text(chat_id, f"В очередь: свежий VOD {channel}, нарежу {top} моментов.")
    elif chat.is_active(chat_id):    elif chat.is_active(chat_id):
        username = ((msg.get("from") or {}).get("username") or "").strip()
        message_id = chat.append(chat_id, text, username)
        send_text(chat_id, f"Принял ✓ #{message_id} — передаю агенту.")
    else:
        send_text(chat_id, HELP)


def poll() -> None:
    offset = 0
    while True:
        try:
            updates = api(
                "getUpdates",
                offset=offset,
                timeout=50,
                allowed_updates=json.dumps(["message", "callback_query"]),
            )
        except Exception as exc:
            print(f"[bot] poll error: {exc}", flush=True)
            time.sleep(5)
            continue
        for upd in updates:
            offset = max(offset, upd["update_id"] + 1)
            try:
                if "message" in upd:
                    handle_message(upd["message"])
                elif "callback_query" in upd:
                    on_callback(upd["callback_query"])
            except Exception as exc:
                print(f"[bot] update error: {exc}", flush=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN is not set", file=sys.stderr)
        return 2
    init_db()
    auth.init_db()
    chat.init_db()
    threading.Thread(target=worker, daemon=True).start()
    print("[bot] started", flush=True)
    poll()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
