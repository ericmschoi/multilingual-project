"""Signal measurements that need no model weights."""

from __future__ import annotations

import warnings

import numpy as np
import pyloudnorm
import pyworld
from scipy.ndimage import uniform_filter1d
from scipy.signal import resample_poly, welch

F0_RATE = 16000
FRAME_S = 0.01
EPS = 1e-10
MIN_S = 0.05  # shorter clips carry no measurable pitch or loudness


def check_audio(audio: np.ndarray) -> None:
    """Reject input that would give wrong numbers instead of failing."""
    if audio.ndim != 1 or not np.issubdtype(audio.dtype, np.floating):
        raise ValueError(f"expected mono float audio, got {audio.dtype} with shape {audio.shape}")


def resample(audio: np.ndarray, sr: int, target: int) -> np.ndarray:
    if sr == target or len(audio) == 0:
        return audio.astype(np.float32)
    g = np.gcd(sr, target)
    return resample_poly(audio, target // g, sr // g).astype(np.float32)


def f0_track(audio: np.ndarray, sr: int, lo: float = 60.0, hi: float = 500.0) -> np.ndarray:
    """F0 in Hz every 10 ms; 0 where unvoiced."""
    x = resample(audio, sr, F0_RATE).astype(np.float64)
    if len(x) < MIN_S * F0_RATE or np.max(np.abs(x)) < 1e-4:
        return np.zeros(max(1, int(len(x) / F0_RATE / FRAME_S)))
    f0, t = pyworld.harvest(x, F0_RATE, f0_floor=lo, f0_ceil=hi, frame_period=FRAME_S * 1000)
    f0 = pyworld.stonemask(x, f0, t, F0_RATE)
    level = rms_db(x, F0_RATE)
    n = min(len(f0), len(level))
    f0 = f0[:n]
    f0[level[:n] < level.max() - 35] = 0.0
    return f0


def rms_db(audio: np.ndarray, sr: int) -> np.ndarray:
    """Level in dBFS every 10 ms over a 30 ms window."""
    if len(audio) == 0:
        return np.full(1, -100.0)
    # Mirrored edges avoid a false dip at both ends; exact frame times avoid drift at 22.05 kHz.
    frames = np.arange(0, len(audio) * 100, sr) // 100
    power = uniform_filter1d(audio.astype(np.float64) ** 2, int(sr * 0.03), mode="reflect")[frames]
    return 10 * np.log10(np.maximum(power, EPS))


def lufs(audio: np.ndarray, sr: int) -> float | None:
    """Integrated loudness. Clips under 400 ms are repeated; silence or under 50 ms is None."""
    if len(audio) < MIN_S * sr:
        return None
    need = int(0.4 * sr) + 1
    if len(audio) < need:
        audio = np.tile(audio, need // len(audio) + 1)[:need]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        value = pyloudnorm.Meter(sr).integrated_loudness(audio.astype(np.float64))
    return float(value) if np.isfinite(value) else None


def active(audio: np.ndarray, sr: int, below_peak: float = 35.0) -> np.ndarray:
    """Boolean speech activity every 10 ms."""
    level = rms_db(audio, sr)
    return level > max(level.max() - below_peak, -60.0)


LTAS_BANDS = np.geomspace(80, 7600, 33)


def ltas(audio: np.ndarray, sr: int) -> np.ndarray | None:
    """Long-term average spectrum of the voiced material in 32 log bands, mean-removed dB."""
    x = resample(audio, sr, 16000)
    mask = np.repeat(active(x, 16000), 160)[: len(x)]
    x = x[: len(mask)][mask]
    if len(x) < 4096:
        return None
    x = x / np.sqrt(np.mean(x.astype(np.float64) ** 2))  # keeps EPS relative to the clip level
    freq, power = welch(x, 16000, nperseg=2048)
    bands = [
        power[(freq >= a) & (freq < b)].mean() if ((freq >= a) & (freq < b)).any() else np.nan
        for a, b in zip(LTAS_BANDS[:-1], LTAS_BANDS[1:], strict=True)
    ]
    db = 10 * np.log10(np.array(bands) + EPS)
    good = np.isfinite(db)
    db = np.interp(np.arange(len(db)), np.flatnonzero(good), db[good])
    return db - db.mean()


def contour(values: np.ndarray, points: int = 48) -> np.ndarray:
    """Resample a contour to a fixed number of points over normalized time."""
    if len(values) == 0:
        return np.zeros(points)
    return np.interp(np.linspace(0, len(values) - 1, points), np.arange(len(values)), values)


def f0_contour(f0: np.ndarray, median_hz: float, points: int = 48) -> np.ndarray | None:
    """Semitones relative to the speaker median, interpolated over unvoiced frames."""
    voiced = np.flatnonzero(f0 > 0)
    if len(voiced) < 8:
        return None
    st = 12 * np.log2(f0[voiced] / median_hz)
    inside = np.arange(voiced[0], voiced[-1] + 1)
    line = np.interp(inside, voiced, st)
    kernel = np.ones(9) / 9
    if len(line) > 9:
        line = np.convolve(np.pad(line, 4, mode="edge"), kernel, mode="valid")
    return contour(line, points)
