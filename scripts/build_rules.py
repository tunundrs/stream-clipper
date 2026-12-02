from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

KEYS = (
    "правил", "услов", "оплат", "выплат", "просмотр", "конкурс", "требован",
    "нарезк", "₽", "руб", "$", "цен", "прайс", "хештег", "описан", "twitch",
)


def clean(raw: str) -> str:
    text = raw or ""
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"</p>", "\n", text)

    def link(match: re.Match) -> str:
        href, label = match.group(1), match.group(2)
        plain = re.sub(r"<[^>]+>", "", label).strip()
        if not plain or plain in href:
            return href
        return f"{plain} ({href})"

    text = re.sub(r'<a href="([^"]+)"[^>]*>(.*?)</a>', link, text, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_posts() -> dict[str, list[dict]]:
    posts: dict[str, list[dict]] = {}

    rules_path = Path("rules.json")
    if rules_path.exists():
        for item in json.loads(rules_path.read_text(encoding="utf-8"))["streamers"]:
            channel = item["channel"]
            text = clean(item.get("text") or "")
            about = clean(item.get("about") or "")
            if text:
                posts.setdefault(channel, []).append({"id": item.get("post_id"), "text": text, "src": "rules"})
            if about:
                posts.setdefault(channel, []).append({"id": "about", "text": about, "src": "about"})

    feed_path = Path("tg_feed.json")
    if feed_path.exists():
        for rec in json.loads(feed_path.read_text(encoding="utf-8"))["streamers"]:
            for item in rec.get("items") or []:
                posts.setdefault(rec["channel"], []).append(
                    {"id": item["link"], "text": clean(item["title"] + "\n" + item["text"]), "src": "feed"}
                )

    slow_path = Path("tg_posts.json")
    if slow_path.exists():
        for rec in json.loads(slow_path.read_text(encoding="utf-8"))["channels"]:
            text = clean(rec.get("text") or "")
            if text:
                posts.setdefault(rec["channel"], []).append({"id": rec.get("found_id"), "text": text, "src": "slow"})

    missing_path = Path("tg_missing.json")
    if missing_path.exists():
        for rec in json.loads(missing_path.read_text(encoding="utf-8"))["channels"]:
            for item in rec.get("items") or []:
                posts.setdefault(rec["channel"], []).append(
                    {"id": item["link"], "text": clean(item["title"] + "\n" + item["text"]), "src": "missing"}
                )

    return posts


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    seed = json.loads(Path("channels.seed.json").read_text(encoding="utf-8"))
    posts = load_posts()

    out: list[str] = []
    for entry in seed["streamers"]:
        m = re.match(r"https?://t\.me/([A-Za-z0-9_]+)", entry["telegram"])
        channel = m.group(1) if m else ""
        out.append("=" * 92)
        out.append(f"{entry['name']}  @{channel}  {entry['telegram']}")
        items = posts.get(channel) or []
        picked = [it for it in items if any(k in it["text"].lower() for k in KEYS)]
        if not picked:
            picked = items[:1]
        seen = set()
        shown = 0
        for item in picked:
            text = item["text"][:1800]
            if text in seen:
                continue
            seen.add(text)
            out.append(f"\n--- [{item['src']} {item['id']}]\n{text}")
            shown += 1
            if shown >= 3:
                break
        if not shown:
            out.append("(нет данных)")

    Path("rules_digest.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"written rules_digest.txt ({Path('rules_digest.txt').stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
