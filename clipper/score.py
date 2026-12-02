from __future__ import annotations

import numpy as np

from .transcribe import load_wav

REACTIONS = (
    "смех", "орёт", "орет", "ору", "ааа", "вау", "бля", "пиздец", "ого",
    "нихуя", "лол", "хаха", "жесть", "красава", "имба", "что", "как",
    "wow", "lol", "no way", "what", "insane", "crazy", "oh my",
)


def rms_curve(wav_path, hop: float = 0.5) -> tuple[np.ndarray, float]:
    data = load_wav(wav_path)
    sr = 16000
    win = max(1, int(sr * hop))
    n = len(data) // win
    if n == 0:
        return np.zeros(1, dtype=np.float32), hop
    frames = data[: n * win].reshape(n, win)
    return np.sqrt((frames ** 2).mean(axis=1)).astype(np.float32), hop


def _zscore(values: np.ndarray) -> np.ndarray:
    std = float(values.std())
    if std < 1e-6:
        return np.zeros_like(values)
    return (values - float(values.mean())) / std


def _smooth(values: np.ndarray, width: int) -> np.ndarray:
    width = max(1, int(width))
    kernel = np.ones(width, dtype=np.float32) / width
    return np.convolve(values, kernel, mode="same")


def find_windows(
    words: list[tuple[float, float, str]],
    rms: np.ndarray,
    hop: float,
    duration: float,
    top_n: int = 3,
    length: float = 25.0,
) -> list[tuple[float, float, float]]:
    """Pick the most energetic/speech-dense non-overlapping windows."""
    n = len(rms)
    if n == 0 or duration <= 1:
        return []

    length = max(5.0, min(length, duration))
    word_rate = np.zeros(n, dtype=np.float32)
    reactions = np.zeros(n, dtype=np.float32)

    for start, end, word in words:
        idx = min(n - 1, max(0, int(((start + end) / 2) / hop)))
        word_rate[idx] += 1.0
        low = word.lower()
        if any(key in low for key in REACTIONS):
            reactions[idx] += 1.0

    score = (
        0.50 * _zscore(_smooth(rms, 7))
        + 0.30 * _zscore(_smooth(word_rate, 9))
        + 0.20 * _zscore(_smooth(reactions, 5))
    )

    min_gap = max(1, int(length * 0.7 / hop))
    chosen: list[int] = []
    for idx in np.argsort(score)[::-1]:
        if score[idx] <= 0:
            break
        if any(abs(int(idx) - c) < min_gap for c in chosen):
            continue
        chosen.append(int(idx))
        if len(chosen) >= top_n:
            break

    windows: list[tuple[float, float, float]] = []
    for idx in chosen:
        center = idx * hop
        start = max(0.0, center - length * 0.35)
        end = min(duration, start + length)
        start = max(0.0, end - length)
        spoken = sum(1 for s, e, _ in words if s < end and e > start)
        if spoken < 3:
            continue
        windows.append((round(start, 2), round(end, 2), float(score[idx])))

    windows.sort(key=lambda w: w[0])
    return windows
