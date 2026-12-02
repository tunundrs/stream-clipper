from __future__ import annotations

from pathlib import Path

from .util import ffmpeg, probe, run

W, H = 1080, 1920


def _base_chain(fit: str, focus: float, fps: int) -> str:
    focus = min(1.0, max(0.0, focus))
    if fit == "cover":
        return (
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H}:(in_w-{W})*{focus:.3f}:0,setsar=1,fps={fps}[base]"
        )
    # blur-pad: full frame stays visible, background is a blurred cover crop
    return (
        f"[0:v]split=2[bgs][fgs];"
        f"[bgs]scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},gblur=sigma=28,eq=brightness=-0.10:saturation=0.85[bg];"
        f"[fgs]scale={W}:-2[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps}[base]"
    )


def render(
    src: Path,
    out: Path,
    *,
    workdir: Path,
    subtitles: Path | None = None,
    banner: Path | None = None,
    fit: str = "blur",
    focus: float = 0.5,
    zoom: bool = False,
    start: float | None = None,
    end: float | None = None,
    fps: int = 30,
    crf: int = 20,
    preset: str = "veryfast",
) -> Path:
    info = probe(src)
    if not info["has_video"]:
        raise RuntimeError(f"no video stream in {src}")

    parts: list[str] = [_base_chain(fit, focus, fps)]
    current = "base"

    if zoom:
        parts.append(
            f"[{current}]zoompan=z='min(1+0.0009*on,1.07)':d=1:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={fps}[zoomed]"
        )
        current = "zoomed"

    cmd: list[str] = [ffmpeg(), "-y"]
    if start is not None and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if end is not None and (start is None or end > start):
        span = end - (start or 0.0)
        cmd += ["-t", f"{span:.3f}"]
    cmd += ["-i", str(src)]

    banner_index = None
    # ffmpeg runs with cwd=workdir, so a relative banner path would break here.
    banner_path = banner.resolve() if banner is not None else None
    if banner_path is not None and banner_path.exists():
        banner_index = 1
        cmd += ["-i", str(banner_path)]
        parts.append(f"[{banner_index}:v]scale=880:-1[ban]")
        parts.append(
            f"[{current}][ban]overlay=(W-w)/2:H-h-56:format=auto[bannered]"
        )
        current = "bannered"

    if subtitles is not None and subtitles.exists():
        # subtitles filter runs with cwd=workdir, so a bare filename is safest on Windows
        parts.append(f"[{current}]subtitles={subtitles.name}[subbed]")
        current = "subbed"

    parts.append(f"[{current}]format=yuv420p[vout]")

    if info["has_audio"]:
        parts.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        audio_map = "[aout]"
    else:
        audio_map = None

    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
    if audio_map:
        cmd += ["-map", audio_map, "-c:a", "aac", "-b:a", "160k"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-r",
        str(fps),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out),
    ]

    out.parent.mkdir(parents=True, exist_ok=True)
    run(cmd, cwd=workdir)
    return out
