from __future__ import annotations

import json
import sys
from pathlib import Path

KEYS = (
    "правил", "услов", "оплат", "выплат", "просмотр", "конкурс", "требован",
    "нарезк", "$", "цен", "прайс", "хештег", "описан", "ролик", "видео",
)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    data = json.loads(Path("tg_feed.json").read_text(encoding="utf-8"))
    lines: list[str] = []
    for rec in data["streamers"]:
        lines.append("=" * 90)
        lines.append(f"{rec['name']}  @{rec['channel']}  ({len(rec['items'])} posts)")
        if rec.get("error"):
            lines.append(f"ERROR: {rec['error']}")
            continue
        shown = 0
        for item in rec["items"]:
            blob = item["title"] + "\n" + item["text"]
            low = blob.lower()
            if not any(k in low for k in KEYS):
                continue
            lines.append(f"\n--- {item['date']}  {item['link']}")
            lines.append(blob[:1600])
            shown += 1
            if shown >= 4:
                break
        if not shown:
            lines.append("(no keyword posts; last titles:)")
            for item in rec["items"][:5]:
                lines.append(f"  {item['date']}  {item['title'][:120]}")
    out = Path("rules_report.txt")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
