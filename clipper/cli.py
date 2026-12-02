from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import run_highlights, run_pipeline


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", type=Path, default=None, help="output directory")
    p.add_argument("--fit", choices=["blur", "cover"], default="blur")
    p.add_argument("--focus", type=float, default=0.5, help="0..1 horizontal crop focus (cover mode)")
    p.add_argument("--zoom", action="store_true", help="slow push-in for extra motion")
    p.add_argument("--model", default="medium", help="whisper model: tiny/base/small/medium/large-v3")
    p.add_argument("--lang", default="ru", help="language, e.g. ru or en")
    p.add_argument("--banner", type=Path, default=None, help="PNG overlay for the bottom of the frame")
    p.add_argument("--keep-temp", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clipper",
        description="Twitch/Kick/YouTube clip or stream -> vertical 1080x1920 video with burned subtitles.",
    )
    sub = p.add_subparsers(dest="command")

    clip = sub.add_parser("clip", help="render one clip/video into vertical format")
    src = clip.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="clip or VOD URL (Twitch, Kick, YouTube, ...)")
    src.add_argument("--input", type=Path, help="local video file")
    clip.add_argument("--start", type=float, default=None, help="trim start, seconds")
    clip.add_argument("--end", type=float, default=None, help="trim end, seconds")
    clip.add_argument("--no-subs", action="store_true", help="skip transcription")
    _add_common(clip)

    hl = sub.add_parser("highlights", help="auto-cut best moments from a stream/VOD")
    src2 = hl.add_mutually_exclusive_group(required=True)
    src2.add_argument("--url", help="stream/VOD URL")
    src2.add_argument("--input", type=Path, help="local video file")
    hl.add_argument("--top", type=int, default=3, help="number of moments")
    hl.add_argument("--length", type=float, default=25.0, help="target clip length, seconds")
    hl.add_argument("--max-minutes", type=float, default=60.0, help="analyze first N minutes")
    hl.add_argument("--llm", action="store_true", help="use LLM scoring when configured")
    _add_common(hl)

    # Legacy flat args (backward compat): treat as clip command.
    src0 = p.add_mutually_exclusive_group(required=False)
    src0.add_argument("--url", help=argparse.SUPPRESS)
    src0.add_argument("--input", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--start", type=float, default=None, help=argparse.SUPPRESS)
    p.add_argument("--end", type=float, default=None, help=argparse.SUPPRESS)
    p.add_argument("--no-subs", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--out", type=Path, default=None, help=argparse.SUPPRESS)
    p.add_argument("--fit", choices=["blur", "cover"], default="blur", help=argparse.SUPPRESS)
    p.add_argument("--focus", type=float, default=0.5, help=argparse.SUPPRESS)
    p.add_argument("--zoom", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--model", default="medium", help=argparse.SUPPRESS)
    p.add_argument("--lang", default="ru", help=argparse.SUPPRESS)
    p.add_argument("--banner", type=Path, default=None, help=argparse.SUPPRESS)
    p.add_argument("--keep-temp", action="store_true", help=argparse.SUPPRESS)
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    # Legacy: if no subcommand given but --url/--input present, treat as clip.
    if argv and argv[0] not in ("clip", "highlights", "-h", "--help"):
        argv = ["clip"] + argv
    elif not argv:
        argv = ["--help"]

    args = build_parser().parse_args(argv)
    cmd = args.command or "clip"

    if cmd == "highlights":
        run_highlights(
            url=args.url,
            input_file=args.input,
            out_dir=args.out,
            top=args.top,
            length=args.length,
            max_minutes=args.max_minutes,
            fit=args.fit,
            focus=args.focus,
            zoom=args.zoom,
            model=args.model,
            language=args.lang,
            banner=args.banner,
            keep_temp=args.keep_temp,
            llm=args.llm,
        )
        return 0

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
