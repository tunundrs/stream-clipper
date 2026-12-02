from __future__ import annotations

from pathlib import Path


def download(url: str, workdir: Path) -> tuple[Path, dict]:
    """Download a clip/VOD with yt-dlp and return (path, metadata)."""
    import yt_dlp

    workdir.mkdir(parents=True, exist_ok=True)
    opts = {
        "outtmpl": str(workdir / "source.%(ext)s"),
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    path: Path | None = None
    for item in info.get("requested_downloads") or []:
        candidate = item.get("filepath")
        if candidate and Path(candidate).exists():
            path = Path(candidate)
            break
    if path is None:
        prepared = Path(ydl.prepare_filename(info))
        if prepared.exists():
            path = prepared
    if path is None:
        candidates = sorted(
            workdir.glob("source.*"), key=lambda p: p.stat().st_size, reverse=True
        )
        if not candidates:
            raise RuntimeError("yt-dlp finished but no file was produced")
        path = candidates[0]

    meta = {
        "id": info.get("id"),
        "title": info.get("title") or info.get("description") or "",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration"),
        "url": info.get("webpage_url") or url,
        "extractor": info.get("extractor_key"),
    }
    return path, meta
