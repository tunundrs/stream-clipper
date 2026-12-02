from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from . import rules
from .util import ROOT, ffmpeg, run, slugify


def description_text(entry: dict) -> str:
    caption = rules.caption_for(entry)
    lines = [caption] if caption else []
    tags = " ".join(entry.get("tags") or [])
    if tags and not all(tag.casefold() in caption.casefold() for tag in entry.get("tags") or []):
        lines.append(tags)
    if entry.get("submit"):
        lines.append(f"Сдача на выплату: {entry['submit']}")
    lines.append(f"Источник правил: {entry.get('source') or '—'}")
    return "\n".join(line for line in lines if line).strip() + "\n"


def write_description(video_path: Path, entry: dict) -> Path:
    """Put a ready-to-paste description next to the approved clip."""
    path = video_path.with_suffix(".description.txt")
    path.write_text(description_text(entry), encoding="utf-8")
    return path


def make_package(video_path: Path, entry: dict, out_dir: Path | None = None) -> Path:
    """Build a ready-to-post folder: video, description, cover and metadata."""
    root = (out_dir or (ROOT / "out" / "publish")).resolve()
    package = root / slugify(entry["name"]) / slugify(video_path.stem)
    package.mkdir(parents=True, exist_ok=True)

    video_out = package / "video.mp4"
    shutil.copy2(video_path, video_out)
    (package / "description.txt").write_text(
        description_text(entry), encoding="utf-8"
    )

    cover = package / "cover.jpg"
    try:
        run(
            [
                ffmpeg(),
                "-y",
                "-loglevel",
                "error",
                "-ss",
                "0.4",
                "-i",
                str(video_out),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(cover),
            ]
        )
    except Exception:
        cover = None

    meta = {
        "streamer": entry["name"],
        "source_platform": entry.get("platform", ""),
        "source_login": entry.get("login", ""),
        "tiers": entry.get("tiers") or [],
        "tags": entry.get("tags") or [],
        "caption": rules.caption_for(entry),
        "submit": entry.get("submit", ""),
        "source": entry.get("source", ""),
        "source_file": entry.get("source_file", ""),
        "status": entry.get("status", ""),
        "video": video_out.name,
        "description": "description.txt",
        "cover": cover.name if cover else "",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (package / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return package


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="clipper.publish")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--streamer", required=True)
    parser.add_argument("--package", action="store_true", help="make a full publish package")
    args = parser.parse_args(argv)

    entry = rules.by_name(args.streamer) or rules.by_login(args.streamer)
    if not entry:
        parser.error(f"unknown streamer: {args.streamer}")
    if args.package:
        print(make_package(args.video.resolve(), entry))
    else:
        print(write_description(args.video.resolve(), entry))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
