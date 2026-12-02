from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import rules
from .util import ROOT

PLATFORMS = ("tiktok", "youtube_shorts", "instagram_reels")
PLATFORM_LABEL = {
    "tiktok": "TikTok",
    "youtube_shorts": "YouTube Shorts",
    "instagram_reels": "Instagram Reels",
}


def build(days: int = 14, per_day: int = 3, start: date | None = None) -> list[dict]:
    streamers = [
        entry
        for entry in rules.load()["streamers"]
        if entry.get("status") == "active" and entry.get("login")
    ]
    if not streamers:
        return []
    start = start or date.today()
    plan: list[dict] = []
    for day_index in range(days):
        day = start + timedelta(days=day_index)
        for slot in range(per_day):
            entry = streamers[(day_index * per_day + slot) % len(streamers)]
            platform = PLATFORMS[(day_index + slot) % len(PLATFORMS)]
            tier = (entry.get("tiers") or [{}])[0]
            plan.append(
                {
                    "id": f"{day.isoformat()}-{slot + 1}",
                    "date": day.isoformat(),
                    "slot": slot + 1,
                    "streamer": entry["name"],
                    "source": f"{entry.get('platform', '')}/{entry.get('login', '')}",
                    "platform": platform,
                    "caption": rules.caption_for(entry),
                    "tags": entry.get("tags") or [],
                    "threshold_views": tier.get("views", 0),
                    "target_payout": (
                        f"{tier.get('amount')}{'₽' if tier.get('currency') == 'RUB' else '$'}"
                        if tier.get("amount")
                        else "—"
                    ),
                    "submit": entry.get("submit", ""),
                    "status": "planned",
                }
            )
    return plan


def markdown(plan: list[dict]) -> str:
    lines = [
        "# Контент-план",
        "",
        "Равномерная ротация активных стримеров по трём площадкам. "
        "Перед публикацией сверьте ставку с `rules.md`.",
        "",
        "| Дата | Слот | Стример | Площадка | Порог | Описание |",
        "|---|---|---|---|---|---|",
    ]
    for item in plan:
        caption = item["caption"] or "—"
        lines.append(
            "| {date} | {slot} | {streamer} | {platform} | {views} · {payout} | {caption} |".format(
                date=item["date"],
                slot=item["slot"],
                streamer=item["streamer"],
                platform=PLATFORM_LABEL.get(item["platform"], item["platform"]),
                views=item["threshold_views"] or "—",
                payout=item["target_payout"],
                caption=caption.replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="clipper.content_plan")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--per-day", type=int, default=3)
    parser.add_argument("--out", type=Path, default=ROOT / "content_plan.json")
    parser.add_argument("--md", type=Path, default=ROOT / "content_plan.md")
    args = parser.parse_args(argv)

    plan = build(args.days, args.per_day)
    args.out.write_text(
        json.dumps({"plan": plan}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    args.md.write_text(markdown(plan), encoding="utf-8")
    print(f"{args.out.name}: {len(plan)} записей; {args.md.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
