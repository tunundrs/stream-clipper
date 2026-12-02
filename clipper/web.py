from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import sys
import time
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from . import auth, rules
from .util import ROOT

WEB_DIR = ROOT / "web"
OUT = ROOT / "out"
DB_PATH = OUT / "bot.db"
STATUSES = ("pending", "approved", "rejected", "rendered")


def db() -> sqlite3.Connection:
    OUT.mkdir(parents=True, exist_ok=True)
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
                chat_id integer not null default 0,
                source text,
                path text,
                title text,
                status text not null default 'pending',
                payout_name text,
                created_at text not null
            )
            """
        )


def _candidate_dirs() -> list[Path]:
    if not OUT.exists():
        return []
    dirs = [OUT]
    for child in sorted(OUT.iterdir()):
        if child.is_dir() and not child.name.startswith(".work-"):
            dirs.append(child)
    return dirs


def scan_clips() -> list[dict]:
    """Merge DB rows with mp4 files on disk so the UI is never empty."""
    init_db()
    with db_session() as conn:
        rows = [dict(r) for r in conn.execute("select * from clips")]
    by_path = {}
    for row in rows:
        if row.get("path"):
            by_path[Path(row["path"]).resolve()] = row

    items: list[dict] = []
    seen: set[Path] = set()
    for directory in _candidate_dirs():
        for video in sorted(directory.glob("*.mp4")):
            resolved = video.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            row = by_path.get(resolved, {})
            status = row.get("status")
            if not status:
                status = {
                    "approved": "approved",
                    "rejected": "rejected",
                    "bot": "pending",
                }.get(directory.name, "rendered")
            description = video.with_suffix(".description.txt")
            items.append(
                {
                    "id": row.get("id") or f"file-{resolved.name}",
                    "title": row.get("title") or video.stem.replace("-", " "),
                    "status": status,
                    "payout_name": row.get("payout_name") or "",
                    "path": str(resolved),
                    "url": "/video/" + quote(str(resolved.relative_to(ROOT)).replace("\\", "/")),
                    "size_mb": round(video.stat().st_size / 1e6, 2),
                    "created_at": row.get("created_at")
                    or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(video.stat().st_mtime)),
                    "has_description": description.exists(),
                    "description_url": (
                        "/api/description/" + quote(str(resolved.relative_to(ROOT)).replace("\\", "/"))
                        if description.exists()
                        else ""
                    ),
                }
            )

    # DB rows whose file was already moved/deleted still appear in stats.
    for row in rows:
        p = Path(row.get("path") or "")
        if p.resolve() in seen or not p.exists():
            continue
        seen.add(p.resolve())
        items.append(
            {
                "id": row["id"],
                "title": row.get("title") or p.stem,
                "status": row.get("status") or "pending",
                "payout_name": row.get("payout_name") or "",
                "path": str(p.resolve()),
                "url": "/video/" + quote(str(p.resolve().relative_to(ROOT)).replace("\\", "/")),
                "size_mb": round(p.stat().st_size / 1e6, 2),
                "created_at": row.get("created_at") or "",
                "has_description": p.with_suffix(".description.txt").exists(),
                "description_url": "",
            }
        )

    items.sort(key=lambda x: x["created_at"], reverse=True)
    return items


def stats() -> dict:
    clips = scan_clips()
    counts = {s: 0 for s in STATUSES}
    for item in clips:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "counts": counts,
        "total": len(clips),
        "active_streamers": sum(
            1 for p in rules.load()["streamers"] if p["status"] == "active"
        ),
    }


def move_clip(clip_id: str, status: str) -> tuple[bool, str]:
    if status not in ("approved", "rejected"):
        return False, "unknown status"
    items = scan_clips()
    item = next((c for c in items if str(c["id"]) == str(clip_id)), None)
    if not item:
        return False, "clip not found"
    src = Path(item["path"])
    if not src.exists():
        return False, "file not found"
    dest_dir = OUT / status
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if src.resolve() != dest.resolve():
        shutil.move(str(src), str(dest))

    if isinstance(item["id"], int):
        with db_session() as conn:
            conn.execute(
                "update clips set status=?, path=? where id=?",
                (status, str(dest), item["id"]),
            )
    return True, str(dest.relative_to(ROOT))


class Handler(BaseHTTPRequestHandler):
    server_version = "ClipperConsole/1.0"

    def log_message(self, fmt: str, *args) -> None:
        print("[web] " + (fmt % args), flush=True)

    def _json(self, payload, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _text(self, body: str, content_type: str = "text/plain; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _not_found(self) -> None:
        self.send_error(404, "Not found")

    def _send_file(self, path: Path, download: bool = False) -> None:
        if not path.exists() or not path.is_file():
            self._not_found()
            return
        resolved = path.resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            self._not_found()
            return

        content_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        if resolved.suffix.lower() in (".js", ".css", ".html"):
            content_type += "; charset=utf-8"
        size = resolved.stat().st_size
        status = 200
        start, end = 0, size - 1
        range_header = self.headers.get("Range")
        if range_header:
            match = re.match(r"bytes=(\d+)-(\d*)", range_header)
            if match:
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else size - 1
                end = min(end, size - 1)
                status = 206

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(max(0, end - start + 1)))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{resolved.name}"')
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        with resolved.open("rb") as fh:
            if status == 206:
                fh.seek(start)
                self.wfile.write(fh.read(end - start + 1))
            else:
                shutil.copyfileobj(fh, self.wfile)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path in ("/", "/index.html"):
            self._send_file(WEB_DIR / "index.html")
        elif path.startswith("/static/"):
            self._send_file(WEB_DIR / path[len("/static/"):])
        elif path.startswith("/video/"):
            self._send_file(ROOT / path[len("/video/"):])
        elif path == "/api/clips":
            self._json(scan_clips())
        elif path == "/api/stats":
            self._json(stats())
        elif path == "/api/rules":
            self._json({"streamers": rules.load()["streamers"]})
        elif path == "/api/config":
            auth.load_env()
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
            ffmpeg = shutil.which("ffmpeg") or str(
                next((p for p in ROOT.glob("tools/ffmpeg/**/ffmpeg.exe")), "не найден")
            )
            self._json(
                {
                    "bot": "подключён" if token else "не настроен",
                    "token_masked": (token[:6] + "••••" + token[-4:]) if token else "—",
                    "password": "настроен" if auth.SECURITY_PATH.exists() else "не настроен",
                    "ffmpeg": ffmpeg,
                    "out_dir": str(OUT),
                    "default_model": "small",
                }
            )
        elif path.startswith("/api/description/"):
            target = ROOT / path[len("/api/description/"):]
            desc = target.with_suffix(".description.txt")
            if desc.exists():
                self._text(desc.read_text(encoding="utf-8"))
            else:
                self._not_found()
        else:
            self._not_found()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path.startswith("/api/clip/") and path.endswith(("/approve", "/reject")):
            raw, action = path.rsplit("/", 1)
            clip_id = raw.rsplit("/", 1)[-1]
            ok, detail = move_clip(clip_id, "approved" if action == "approve" else "rejected")
            self._json({"ok": ok, "detail": detail}, 200 if ok else 400)
        else:
            self._not_found()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="clipper.web")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open browser automatically")
    args = parser.parse_args(argv)

    init_db()
    auth.init_db()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}/"
    print(f"[web] {url}", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
