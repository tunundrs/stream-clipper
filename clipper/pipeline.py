from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from . import download, edit, llm_score, score, transcribe
from .util import ROOT, fmt_ts, probe, slugify


def _step(msg: str) -> None:
    print(f"[clipper] {msg}", flush=True)


def run_pipeline(
    *,
    url: str | None = None,
    input_file: Path | None = None,
    out_dir: Path | None = None,
    start: float | None = None,
    end: float | None = None,
    fit: str = "blur",
    focus: float = 0.5,
    zoom: bool = False,
    subtitles: bool = True,
    model: str = "medium",
    language: str | None = None,
    banner: Path | None = None,
    keep_temp: bool = False,
    name_hint: str | None = None,
    meta_out: dict | None = None,
) -> Path:
    out_dir = (out_dir or (ROOT / "out")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")

    if input_file is not None:
        source = input_file.resolve()
        if not source.exists():
            raise FileNotFoundError(source)
        meta = {"title": source.stem, "uploader": "", "duration": None}
        workdir = out_dir / f".work-{stamp}"
        workdir.mkdir(parents=True, exist_ok=True)
    else:
        if not url:
            raise ValueError("either url or input_file is required")
        workdir = out_dir / f".work-{stamp}"
        _step(f"downloading {url}")
        source, meta = download.download(url, workdir)
        _step(f"saved {source.name} ({source.stat().st_size / 1e6:.1f} MB)")

    info = probe(source)
    _step(
        f"source {info['width']}x{info['height']}, "
        f"{fmt_ts(info['duration'])}"
    )

    language = language or os.environ.get("WHISPER_LANG", "ru")
    subs_path: Path | None = None
    if subtitles:
        _step(f"transcribing (whisper {model}, lang={language})")
        wav = workdir / "audio.wav"
        transcribe.extract_audio(source, wav, start=start, end=end)
        words = transcribe.transcribe(wav, model_size=model, language=language)
        cues = transcribe.group_cues(words)
        cues = transcribe.correct_cues(cues, language=language)
        if cues:
            subs_path = transcribe.write_ass(cues, workdir / "subs.ass")
            _step(f"{len(cues)} subtitle cues")
        else:
            _step("no speech detected, skipping subtitles")

    name_bits = [slugify(meta.get("uploader") or ""), slugify(meta.get("title") or "clip")]
    if name_hint:
        name_bits = [slugify(name_hint, "clip")]
    name = "-".join(b for b in name_bits if b) or "clip"
    name = name[:90].strip("-") or "clip"
    out_path = out_dir / f"{name}-{stamp}.mp4"

    _step("rendering vertical video")
    edit.render(
        source,
        out_path,
        workdir=workdir,
        subtitles=subs_path,
        banner=banner,
        fit=fit,
        focus=focus,
        zoom=zoom,
        start=start,
        end=end,
    )
    _step(f"done: {out_path}")

    if meta_out is not None:
        meta_out.update(meta)
        meta_out.setdefault("url", url or "")
        meta_out["source_path"] = str(source)

    if not keep_temp:
        shutil.rmtree(workdir, ignore_errors=True)
    return out_path


def run_highlights(
    *,
    url: str | None = None,
    input_file: Path | None = None,
    out_dir: Path | None = None,
    top: int = 3,
    length: float = 25.0,
    max_minutes: float | None = 30.0,
    fit: str = "blur",
    focus: float = 0.5,
    zoom: bool = True,
    model: str = "medium",
    language: str | None = None,
    banner: Path | None = None,
    keep_temp: bool = False,
    name_hint: str | None = None,
    llm: bool = False,
) -> list[Path]:
    """Download once, transcribe once, then cut the N hottest moments.

    Returns the rendered files, ordered by position in the source.
    """
    out_dir = (out_dir or (ROOT / "out")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    workdir = out_dir / f".work-hl-{stamp}"
    workdir.mkdir(parents=True, exist_ok=True)

    if input_file is not None:
        source = input_file.resolve()
        if not source.exists():
            raise FileNotFoundError(source)
        meta = {"title": source.stem, "uploader": "", "duration": None}
    else:
        if not url:
            raise ValueError("either url or input_file is required")
        _step(f"downloading {url}")
        source, meta = download.download(url, workdir)
        _step(f"saved {source.name} ({source.stat().st_size / 1e6:.1f} MB)")

    info = probe(source)
    duration = float(info["duration"] or 0.0)
    if max_minutes and max_minutes > 0:
        duration = min(duration, max_minutes * 60.0)
    _step(f"analyzing {fmt_ts(duration)}")

    language = language or os.environ.get("WHISPER_LANG", "ru")
    wav = workdir / "audio.wav"
    transcribe.extract_audio(source, wav, start=0.0, end=duration)
    _step(f"transcribing (whisper {model}, lang={language})")
    words = transcribe.transcribe(wav, model_size=model, language=language)
    _step(f"{len(words)} words")

    rms, hop = score.rms_curve(wav)
    windows = score.find_windows(words, rms, hop, duration, top_n=top, length=length)
    if llm and len(windows) > 1:
        before = [w[0] for w in windows]
        windows = llm_score.rerank(windows, words, top_n=top)
        _step(f"LLM rerank: {before} -> {[w[0] for w in windows]}")
    if not windows:
        _step("no speech found, nothing to cut")
        if not keep_temp:
            shutil.rmtree(workdir, ignore_errors=True)
        return []

    base = slugify(name_hint or meta.get("title") or "highlight", "highlight")[:60]
    outputs: list[Path] = []
    for index, (start, end, value) in enumerate(windows, 1):
        segment_words = [
            (max(0.0, w_start - start), max(0.0, w_end - start), text)
            for w_start, w_end, text in words
            if w_start < end and w_end > start
        ]
        cues = transcribe.group_cues(segment_words)
        cues = transcribe.correct_cues(cues, language=language)
        subs_path = transcribe.write_ass(cues, workdir / f"subs-{index:02d}.ass") if cues else None

        out_path = out_dir / f"{base}-{index:02d}-{stamp}.mp4"
        _step(
            f"rendering {index}/{len(windows)}: {fmt_ts(start)}-{fmt_ts(end)} "
            f"(score {value:.2f})"
        )
        edit.render(
            source,
            out_path,
            workdir=workdir,
            subtitles=subs_path,
            banner=banner,
            fit=fit,
            focus=focus,
            zoom=zoom,
            start=start,
            end=end,
        )
        outputs.append(out_path)

    if not keep_temp:
        shutil.rmtree(workdir, ignore_errors=True)
    return outputs
