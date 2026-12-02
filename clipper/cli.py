from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clipper",
        description="Twitch/Kick clip -> vertical 1080x1920 video with burned subtitles.",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="clip or VOD URL (Twitch, Kick, YouTube, ...)")
    src.add_argument("--input", type=Path, help="local video file")

    p.add_argument("--out", type=Path, default=None, help="output directory")
    p.add_argument("--start", type=float, default=None, help="trim start, seconds")
    p.add_argument("--end", type=float, default=None, help="trim end, seconds")

    p.add_argument("--fit", choices=["blur", "cover"], default="blur")
    p.add_argument("--focus", type=float, default=0.5, help="0..1 horizontal crop focus (cover mode)")
    p.add_argument("--zoom", action="store_true", help="slow push-in for extra motion")
    p.add_argument("--no-subs", action="store_true", help="skip transcription")
    p.add_argument("--model", default="small", help="whisper model: tiny/base/small/medium/large-v3")
    p.add_argument("--lang", default=None, help="force language, e.g. ru or en")
    p.add_argument("--banner", type=Path, default=None, help="PNG overlay for the bottom of the frame")
    p.add_argument("--keep-temp", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)

    run_pipeline(
        url=args.url,
        input_file=args.input,
        out_dir=args.out,
        start=args.start,
        end=args.end,
        fit=args.fit,
        focus=args.focus,
        zoom=args.zoom,
        subtitles=not args.no_subs,
        model=args.model,
        language=args.lang,
        banner=args.banner,
        keep_temp=args.keep_temp,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
