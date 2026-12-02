from __future__ import annotations

import json
import re
import wave
from pathlib import Path

import numpy as np

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,{fontsize},&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _clean(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\\", "/").strip()


def load_wav(path: Path) -> np.ndarray:
    """Read a 16 kHz mono PCM wav into float32 in [-1, 1].

    faster-whisper otherwise decodes via PyAV, and the current PyAV release
    breaks that code path; we always feed it 16 kHz mono wav anyway.
    """
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    if channels != 1 or rate != 16000 or width != 2:
        raise ValueError(f"expected 16 kHz mono s16 wav, got {rate} Hz / {channels} ch / {width * 8} bit")
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(
    audio_path: Path,
    model_size: str = "medium",
    language: str | None = None,
) -> list[tuple[float, float, str]]:
    """Return word-level tuples (start, end, word)."""
    from faster_whisper import WhisperModel

    # medium/large-v3 are much better for Russian than small; int8 keeps CPU usable.
    resolved = model_size or "medium"
    model = WhisperModel(resolved, device="cpu", compute_type="int8")
    audio = load_wav(audio_path)
    lang = language or "ru"
    # initial_prompt nudges Whisper to Russian punctuation/lexicon.
    prompt = "Это русская речь со стрима. Пиши слова правильно, с пунктуацией." if lang.startswith("ru") else None
    segments, _info = model.transcribe(
        audio,
        language=lang,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
        beam_size=5,
        best_of=5,
        temperature=0,
        condition_on_previous_text=True,
        initial_prompt=prompt,
    )

    words: list[tuple[float, float, str]] = []
    for segment in segments:
        for word in segment.words or []:
            text = (word.word or "").strip()
            if text:
                words.append((float(word.start), float(word.end), text))
    return words


def group_cues(
    words: list[tuple[float, float, str]],
    max_words: int = 3,
    max_span: float = 2.0,
    max_gap: float = 0.7,
) -> list[tuple[float, float, str]]:
    cues: list[list[tuple[float, float, str]]] = []
    current: list[tuple[float, float, str]] = []

    for word in words:
        if current:
            too_many = len(current) >= max_words
            too_long = word[0] - current[0][0] > max_span
            too_gappy = word[0] - current[-1][1] > max_gap
            if too_many or too_long or too_gappy:
                cues.append(current)
                current = []
        current.append(word)
    if current:
        cues.append(current)

    result: list[tuple[float, float, str]] = []
    for cue in cues:
        start = cue[0][0]
        end = max(cue[-1][1], start + 0.45)
        text = _clean(" ".join(w[2] for w in cue)).upper()
        if text:
            result.append((start, end, text))

    # avoid overlapping dialogue lines
    for i in range(len(result) - 1):
        start, end, text = result[i]
        nxt = result[i + 1][0]
        if end > nxt:
            result[i] = (start, max(start + 0.2, nxt - 0.02), text)
    return result


def correct_cues(
    cues: list[tuple[float, float, str]], language: str = "ru"
) -> list[tuple[float, float, str]]:
    """Fix speech-recognition typos in cue text with a free LLM.

    Returns the original cues unchanged when no LLM is configured or the
    model answer cannot be parsed. Timestamps are never modified.
    """
    if not cues:
        return cues
    from . import llm_score

    if not llm_score.configured():
        return cues

    texts = [text for _, _, text in cues]
    prompt = (
        "Исправь ошибки распознавания речи в субтитрах на русском языке. "
        "Сохрани порядок и точное количество строк. Не меняй смысл, не добавляй "
        "и не удаляй строки. Верни ТОЛЬКО JSON-массив строк такой же длины.\n\n"
        + json.dumps(texts, ensure_ascii=False)
    )
    try:
        answer = llm_score.chat(
            [
                {"role": "system", "content": "Отвечай только валидным JSON-массивом строк."},
                {"role": "user", "content": prompt},
            ]
        )
        match = re.search(r"\[[\s\S]*\]", answer or "")
        if not match:
            return cues
        fixed = json.loads(match.group(0))
        if (
            isinstance(fixed, list)
            and len(fixed) == len(cues)
            and all(isinstance(item, str) and item.strip() for item in fixed)
        ):
            return [
                (start, end, fixed[index].strip() or text)
                for index, (start, end, text) in enumerate(cues)
            ]
    except Exception:
        return cues
    return cues


def write_ass(
    cues: list[tuple[float, float, str]],
    out_path: Path,
    width: int = 1080,
    height: int = 1920,
    fontsize: int = 84,
    margin_v: int = 380,
) -> Path:
    lines = [
        ASS_HEADER.format(
            width=width,
            height=height,
            fontsize=fontsize,
            outline=max(4, fontsize // 14),
            shadow=max(2, fontsize // 28),
            margin_v=margin_v,
        )
    ]
    for start, end, text in cues:
        lines.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,"
            f"{{\\fad(60,60)}}{text}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def extract_audio(
    video: Path,
    out_wav: Path,
    start: float | None = None,
    end: float | None = None,
) -> Path:
    from .util import ffmpeg, run

    cmd = [ffmpeg(), "-y"]
    if start is not None and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if end is not None and (start is None or end > start):
        cmd += ["-t", f"{end - (start or 0.0):.3f}"]
    cmd += [
        "-i",
        str(video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    run(cmd)
    return out_wav
