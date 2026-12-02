from __future__ import annotations

import json
import os
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clipper import content_plan, publish, rules, sources  # noqa: E402
from clipper.pipeline import run_pipeline  # noqa: E402
from clipper.util import ROOT  # noqa: E402


def send_video(path: Path, caption: str, streamer_name: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        print("[cloud] TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID not set; skipping send")
        return

    import requests

    keyboard = {
        "inline_keyboard": [[
            {"text": "✅ Выложить", "callback_data": f"okc:{streamer_name}"[:64]},
            {"text": "❌ Отмена", "callback_data": f"noc:{streamer_name}"[:64]},
        ]]
    }
    with path.open("rb") as fh:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={
                "chat_id": chat_id,
                "caption": caption[:1024],
                "reply_markup": json.dumps(keyboard, ensure_ascii=False),
            },
            files={"video": (path.name, fh, "video/mp4")},
            timeout=600,
        )
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"sendVideo: {payload.get('description')}")
    print("[cloud] video sent to Telegram")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    plan = content_plan.build(days=19, per_day=1, start=date.today())
    if not plan:
        print("[cloud] empty content plan")
        return 0
    # Rotate by absolute day number, not by "first item of a one-day plan".
    item = plan[date.today().toordinal() % len(plan)]
    streamer_name = item["streamer"]
    entry = rules.by_name(streamer_name)
    if not entry:
        print(f"[cloud] no rules for {streamer_name}")
        return 1

    platform, _, login = item["source"].partition("/")
    platform = platform or entry.get("platform") or "twitch"
    login = login or entry.get("login") or ""
    print(f"[cloud] today: {streamer_name} / {platform}/{login}")

    # GitHub runner IPs sometimes get "service error" from Twitch GQL.
    # Try the planned channel, then a few stable fallbacks.
    candidates = [(platform, login, streamer_name)]
    fallbacks = [
        ("twitch", "xqc", "xqc"),
        ("twitch", "drakeoffc", "Дрейк"),
        ("kick", "mellstroy", "Mellstroy"),
        ("twitch", "evelone2004", "Эвелон"),
    ]
    for attempt in candidates + fallbacks:
        plat, log, name = attempt
        for retry in range(2):
            try:
                clips = sources.fetch(plat, log, 1)
                if clips:
                    break
                print(f"[cloud] no clips for {plat}/{log}")
                break
            except Exception as exc:
                print(f"[cloud] {plat}/{log} failed: {type(exc).__name__}: {exc}")
                if retry == 0:
                    time.sleep(3)
                else:
                    clips = []
        if clips:
            platform, login, streamer_name = plat, log, name
            entry = rules.by_name(streamer_name) or entry
            break
    else:
        print("[cloud] no clips from any candidate; nothing to do")
        return 0

    clip = clips[0]
    print(f"[cloud] clip {clip['id']} ({clip['views']} views)")

    model = os.environ.get("RENDER_MODEL", "small")
    # For a single full clip there is nothing to re-rank; LLM scoring is used
    # by clipper.highlights when cutting moments out of a long VOD.
    video = run_pipeline(
        url=clip["url"],
        out_dir=ROOT / "out" / "cloud",
        name_hint=f"{login}-{clip['id']}",
        model=model,
    )

    package = publish.make_package(video, entry, ROOT / "out" / "publish")
    print(f"[cloud] package: {package}")

    caption = publish.description_text(entry).strip()
    caption += f"\n{clip['title'][:120]}"
    send_video(package / "video.mp4", caption, entry["name"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
