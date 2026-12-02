from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

MIRROR = "https://tg.i-c-a.su"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"

TARGETS = [
    ("strogotiktok", None),
    ("t2xtwitch", 5421),
    ("lagoda1337", 4785),
    ("drakestudio", 7084),
    ("thestint", 4990),
    ("joper5", 11507),
    ("KussiaOfficial", 1135),
    ("toxiclegion", 4407),
    ("uglyfacekkk", 2176),
    ("mer1tus", 613),
    ("mellsher", 6584),
    ("mudotalida", 6530),
    ("levatiktok", 12),
]


def get(url: str, timeout: int = 30) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def unlock_seconds(body: str) -> int | None:
    m = re.search(r"Time to unlock access:\s*(\d+):(\d+):(\d+)", body)
    if not m:
        return None
    h, mi, s = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out_path = Path("tg_posts.json")
    result: dict[str, dict] = {}
    if out_path.exists():
        try:
            result = {r["channel"]: r for r in json.loads(out_path.read_text(encoding="utf-8"))["channels"]}
        except Exception:
            result = {}

    for channel, post_id in TARGETS:
        if channel in result and result[channel].get("text"):
            print(f"[tg] {channel}: already have text", flush=True)
            continue
        url = f"{MIRROR}/json/{channel}" + (f"?id={post_id}" if post_id else "")
        print(f"[tg] {channel} <- {url}", flush=True)
        for attempt in range(8):
            status, body = get(url)
            if status == 200:
                try:
                    data = json.loads(body)
                except ValueError:
                    print(f"[tg] {channel}: bad json", flush=True)
                    break
                messages = data.get("messages") or []
                target = None
                if post_id:
                    target = next((m for m in messages if m.get("id") == post_id), None)
                if target is None and messages:
                    target = messages[0]
                result[channel] = {
                    "channel": channel,
                    "post_id": post_id,
                    "found_id": (target or {}).get("id"),
                    "date": (target or {}).get("date"),
                    "text": (target or {}).get("message") or "",
                    "recent": [
                        {"id": m.get("id"), "date": m.get("date"), "text": (m.get("message") or "")[:800]}
                        for m in messages[:5]
                    ],
                }
                print(f"[tg] {channel}: got {len(result[channel]['text'])} chars", flush=True)
                break
            wait = unlock_seconds(body)
            if status == 429:
                wait = wait if wait else 65
                print(f"[tg] {channel}: 429, waiting {wait + 3}s", flush=True)
                time.sleep(wait + 3)
                continue
            print(f"[tg] {channel}: HTTP {status} {body[:120]}", flush=True)
            break
        out_path.write_text(
            json.dumps({"channels": list(result.values())}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        time.sleep(62)
    print("[tg] done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
