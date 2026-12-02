from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

RSSHUB = "https://rsshub.ktachibana.party/telegram/channel"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
KEYWORDS = (
    "правил", "услов", "оплат", "выплат", "просмотр", "конкурс",
    "требован", "нарезк", "$", "цен", "прайс", "хештег", "описан",
)


def get(url: str, timeout: int = 40) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def strip_html(text: str) -> str:
    text = html.unescape(text)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"</p>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_items(xml: str) -> list[dict]:
    items = []
    for raw in re.findall(r"<item>([\s\S]*?)</item>", xml):
        def pick(tag: str) -> str:
            m = re.search(rf"<{tag}>(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?</{tag}>", raw)
            return m.group(1) if m else ""

        items.append(
            {
                "title": strip_html(pick("title")),
                "link": pick("link").strip(),
                "date": pick("pubDate").strip(),
                "text": strip_html(pick("description")),
            }
        )
    return items


def channel_from_url(url: str) -> str:
    m = re.match(r"https?://t\.me/([A-Za-z0-9_]+)", url.strip())
    if not m:
        raise ValueError(url)
    return m.group(1)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    seed_path = Path(argv[0]) if argv else Path("channels.seed.json")
    out_path = Path(argv[1]) if len(argv) > 1 else Path("tg_feed.json")
    base = argv[2] if len(argv) > 2 else RSSHUB

    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    existing: dict[str, dict] = {}
    if out_path.exists():
        try:
            for rec in json.loads(out_path.read_text(encoding="utf-8")).get("streamers", []):
                existing[rec["channel"]] = rec
        except Exception:
            pass

    result = []
    for entry in seed["streamers"]:
        channel = channel_from_url(entry["telegram"])
        print(f"[feed] @{channel}", flush=True)
        record = {
            "name": entry["name"],
            "channel": channel,
            "telegram": entry["telegram"],
            "items": [],
            "error": None,
        }
        try:
            xml = get(f"{base}/{channel}")
            items = parse_items(xml)
            if items:
                record["items"] = items
            else:
                record["error"] = "empty feed"
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"

        if not record["items"] and channel in existing and existing[channel].get("items"):
            record["items"] = existing[channel]["items"]
            record["error"] = None
        result.append(record)
        time.sleep(2.0)

    out_path.write_text(
        json.dumps({"streamers": result}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    for rec in result:
        print("\n" + "=" * 78)
        print(rec["name"], f"@{rec['channel']}", f"({len(rec['items'])} posts)")
        if rec["error"]:
            print("ERROR:", rec["error"])
            continue
        shown = 0
        for item in rec["items"]:
            blob = (item["title"] + "\n" + item["text"]).lower()
            if any(k.lower() in blob for k in KEYWORDS):
                print(f"\n--- {item['date']}  {item['link']}")
                print((item["title"] + "\n" + item["text"])[:1400])
                shown += 1
                if shown >= 3:
                    break
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
