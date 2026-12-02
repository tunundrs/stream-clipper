from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import run_highlights


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clipper.highlights",
        description="Find the hottest moments in a stream/clip and render them vertically.",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="clip or VOD URL")
    src.add_argument("--input", type=Path, help="local video file")

    p.add_argument("--top", type=int, default=3, help="how many moments")
    p.add_argument("--length", type=float, default=25.0, help="seconds per clip")
    p.add_argument("--max-minutes", type=float, default=30.0, help="analyze only this many minutes")
    p.add_argument("--model", default="small")
    p.add_argument("--lang", default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--fit", choices=["blur", "cover"], default="blur")
    p.add_argument("--banner", type=Path, default=None)
    p.add_argument("--no-zoom", action="store_true")
    p.add_argument("--llm", action="store_true", help="rerank moments with a free LLM")
    p.add_argument("--keep-temp", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    run_highlights(
        url=args.url,
        input_file=args.input,
        top=args.top,
        length=args.length,
        max_minutes=args.max_minutes,
        model=args.model,
        language=args.lang,
        out_dir=args.out,
        fit=args.fit,
        banner=args.banner,
        zoom=not args.no_zoom,
        keep_temp=args.keep_temp,
        llm=args.llm,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
