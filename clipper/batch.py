from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import sources
from .pipeline import run_pipeline
from .util import ROOT


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clipper.batch",
        description="Fetch top clips of a Twitch/Kick channel and render vertical videos.",
    )
    p.add_argument("--platform", choices=["twitch", "kick"], required=True)
    p.add_argument("--channel", required=True, help="channel login/slug, e.g. xqc")
    p.add_argument("--limit", type=int, default=3, help="how many clips to take")
    p.add_argument("--min-duration", type=float, default=8.0)
    p.add_argument("--max-duration", type=float, default=90.0)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--model", default="small")
    p.add_argument("--lang", default=None)
    p.add_argument("--zoom", action="store_true")
    p.add_argument("--fit", choices=["blur", "cover"], default="blur")
    p.add_argument("--banner", type=Path, default=None)
    p.add_argument("--no-subs", action="store_true")
    p.add_argument("--dry-run", action="store_true", help="only list clips")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)

    print(f"[batch] {args.platform}/{args.channel}: fetching {args.limit} clips")
    clips = sources.fetch(args.platform, args.channel, args.limit)
    clips = [
        c for c in clips if args.min_duration <= float(c.get("duration") or 0) <= args.max_duration
    ]
    if not clips:
        print("[batch] no clips matched the duration filter")
        return 1

    for c in clips:
        print(
            f"  {c['id']}  {int(c.get('duration') or 0):>3}s  "
            f"{int(c.get('views') or 0):>9} views  {c.get('title') or ''}"
        )
    if args.dry_run:
        return 0

    out_dir = (args.out or (ROOT / "out" / f"{args.platform}-{args.channel}")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "manifest.jsonl"

    ok = 0
    for c in clips:
        print(f"[batch] processing {c['id']} ({c['url']})")
        try:
            path = run_pipeline(
                url=c["url"],
                out_dir=out_dir,
                subtitles=not args.no_subs,
                model=args.model,
                language=args.lang,
                zoom=args.zoom,
                fit=args.fit,
                banner=args.banner,
                name_hint=f"{c.get('channel') or args.channel}-{c.get('id')}-{c.get('title') or ''}",
            )
        except Exception as exc:  # keep going, one bad clip must not kill the batch
            print(f"[batch] FAILED {c['id']}: {exc}")
            continue
        ok += 1
        record = {**c, "output": str(path), "processed_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"[batch] done: {ok}/{len(clips)} clips -> {out_dir}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
