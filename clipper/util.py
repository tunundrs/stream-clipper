from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"


def _find_exe(name: str) -> str:
    env = os.environ.get(f"{name.upper()}_PATH")
    if env and Path(env).exists():
        return env
    local = TOOLS / "ffmpeg"
    if local.exists():
        for p in local.rglob(f"{name}.exe"):
            return str(p)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(
        f"{name} not found. Put a static build into {local} or set {name.upper()}_PATH."
    )


_cache: dict[str, str] = {}


def ffmpeg() -> str:
    if "ffmpeg" not in _cache:
        _cache["ffmpeg"] = _find_exe("ffmpeg")
    return _cache["ffmpeg"]


def ffprobe() -> str:
    if "ffprobe" not in _cache:
        _cache["ffprobe"] = _find_exe("ffprobe")
    return _cache["ffprobe"]


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
        raise RuntimeError("command failed:\n  " + " ".join(cmd) + "\n" + "\n".join(tail))
    return proc


def probe(path: Path) -> dict:
    out = run(
        [
            ffprobe(),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    ).stdout
    data = json.loads(out)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    result = {
        "duration": duration,
        "width": int(video["width"]) if video else 0,
        "height": int(video["height"]) if video else 0,
        "has_video": video is not None,
        "has_audio": audio is not None,
    }
    if video and video.get("avg_frame_rate"):
        num, _, den = video["avg_frame_rate"].partition("/")
        try:
            result["fps"] = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            result["fps"] = 0.0
    return result


def slugify(text: str, fallback: str = "clip") -> str:
    text = (text or "").strip().lower()
    text = re.sub(r"[^a-z0-9а-яё]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text[:60] or fallback


def fmt_ts(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"
