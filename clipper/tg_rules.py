from __future__ import annotations

import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

MIRROR = "https://tg.i-c-a.su"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


def get(url: str, timeout: int = 40) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def parse_telegram(url: str) -> tuple[str, int | None]:
    match = re.match(r"https?://t\.me/([A-Za-z0-9_]+)(?:/(\d+))?", url.strip())
    if not match:
        raise ValueError(f"bad telegram url: {url}")
    return match.group(1), int(match.group(2)) if match.group(2) else None


def channel_about(channel: str) -> str:
    try:
        rss = get(f"{MIRROR}/rss/{channel}")
    except Exception:
        return ""
    match = re.search(r"<description>(.*?)</description>", rss, re.S)
    if not match:
        return ""
    text = html.unescape(match.group(1))
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


def post_text(channel: str, post_id: int) -> str:
    data = json.loads(get(f"{MIRROR}/json/{channel}?id={post_id}"))
    for msg in data.get("messages") or []:
        if msg.get("id") == post_id:
            return (msg.get("message") or "").strip()
    return ""


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    seed_path = Path(argv[0]) if argv else Path("channels.seed.json")
    out_path = Path(argv[1]) if len(argv) > 1 else Path("rules.json")

    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    result = []
    for entry in seed["streamers"]:
        channel, post_id = parse_telegram(entry["telegram"])
        print(f"[rules] {entry['name']} -> @{channel}/{post_id}", flush=True)
        item = {
            "name": entry["name"],
            "telegram": entry["telegram"],
            "channel": channel,
            "post_id": post_id,
            "about": "",
            "text": "",
            "error": None,
        }
        try:
            item["about"] = channel_about(channel)
            if post_id:
                item["text"] = post_text(channel, post_id)
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {exc}"
        result.append(item)

    out_path.write_text(
        json.dumps({"streamers": result}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    for item in result:
        print("\n" + "=" * 78)
        print(f"{item['name']}  @{item['channel']}/{item['post_id']}")
        if item["error"]:
            print(f"ERROR: {item['error']}")
        if item["about"]:
            print("--- about ---")
            print(item["about"][:700])
        if item["text"]:
            print("--- post ---")
            print(item["text"][:3000])
        elif not item["error"]:
            print("(post text empty)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
