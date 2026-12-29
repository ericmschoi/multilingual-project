"""Audio input, output and processing. Working format: float32 at 48 kHz."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from dub_eval import signal as sig
from scipy.signal import fftconvolve, firwin2, welch

from .types import DubError

RATE = 48000
# Audio may start later than the picture or have gaps. Fill both with silence to stay in sync.
IN_SYNC = ("-af", "aresample=async=1:first_pts=0")


def run_ffmpeg(*args: str | Path | float, stdin: bytes | None = None) -> bytes:
    done = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-nostdin" if stdin is None else "-hide_banner"]
        + [str(a) for a in args],
        input=stdin,
        capture_output=True,
    )
    if done.returncode != 0:
        raise DubError("bad_audio", "The file could not be read as audio or video.")
    return done.stdout


def load_media(path: Path, max_seconds: float | None = None) -> np.ndarray:
    """Decode any audio or video file to (channels, samples), at most two channels."""
    if not path.is_file() or path.stat().st_size == 0:
        raise DubError("bad_audio", "The file is empty or missing.")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0"]
        + ["-show_entries", "stream=channels", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    channels = probe.stdout.strip().split("\n")[0].strip(",")
    if probe.returncode != 0 or not channels.isdigit():
        raise DubError("bad_audio", "The file has no readable audio track.")
    n = min(int(channels), 2)
    form = ("-ac", n, "-ar", RATE, "-f", "f32le", "-")
    length = () if max_seconds is None else ("-t", max_seconds)
    raw = run_ffmpeg("-i", path, "-map", "0:a:0", *IN_SYNC, *length, *form)
    audio = np.frombuffer(raw, dtype=np.float32).reshape(-1, n).T.copy()
    if audio.shape[1] == 0:
        raise DubError("bad_audio", "The audio track is empty.")
    return np.nan_to_num(audio)


def has_video(path: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "V:0"]
        + ["-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    return "video" in out.stdout


def replace_audio(video: Path, audio: Path, out: Path) -> None:
    """Write an MP4 with the picture of one file and the sound of another."""
    inputs = ("-i", video, "-i", audio, "-map", "0:V:0", "-map", "1:a:0")
    sound = ("-c:a", "aac", "-b:a", "192k", out)
    try:
        run_ffmpeg(*inputs, "-c:v", "copy", *sound)
    except DubError:  # MP4 cannot hold every codec, for example VP8 from browser recordings
        even = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        run_ffmpeg(*inputs, "-vf", even, "-c:v", "libx264", "-pix_fmt", "yuv420p", *sound)


def write_wav(path: Path, audio: np.ndarray, sr: int = RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.clip(audio.T if audio.ndim == 2 else audio, -1, 1), sr, subtype="PCM_16")


def read_wav(path: Path) -> np.ndarray:
    """Read a mono working file at 48 kHz."""
    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    return sig.resample(audio, sr, RATE)


def cut(audio: np.ndarray, start: float, end: float) -> np.ndarray:
    return audio[..., max(0, int(start * RATE)) : max(0, int(end * RATE))]


def trim(audio: np.ndarray, pad: float = 0.03) -> np.ndarray:
    """Remove leading and trailing silence."""
    on = np.flatnonzero(sig.active(audio, RATE))
    if not len(on):
        return audio[:0]
    hop = int(RATE * sig.FRAME_S)
    margin = int(pad * RATE)
    return audio[max(0, on[0] * hop - margin) : (on[-1] + 1) * hop + margin]


def fade(audio: np.ndarray, seconds: float = 0.012) -> np.ndarray:
    n = min(int(seconds * RATE), len(audio) // 2)
    if n < 1:
        return audio
    out = audio.copy()
    ramp = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def stretch(audio: np.ndarray, speed: float) -> np.ndarray:
    """Change tempo and keep pitch. speed > 1 is faster."""
    if abs(speed - 1) < 0.005 or len(audio) < RATE // 10:
        return audio
    raw = run_ffmpeg(
        *("-f", "f32le", "-ar", RATE, "-ac", 1, "-i", "pipe:0"),
        *("-af", f"atempo={speed:.4f}", "-f", "f32le", "-"),
        stdin=audio.astype(np.float32).tobytes(),
    )
    return np.frombuffer(raw, dtype=np.float32).copy()


def shift_pitch(audio: np.ndarray, semitones: float) -> np.ndarray:
    """Small pitch shift by resampling, with the tempo restored."""
    if abs(semitones) < 0.05 or len(audio) < RATE // 10:
        return audio
    factor = 2 ** (semitones / 12)
    positions = np.arange(0, len(audio) - 1, factor)
    raised = np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)
    return stretch(raised, 1 / factor)


def match_loudness(
    audio: np.ndarray, target_lufs: float | None, limit_db: float = 24
) -> np.ndarray:
    now = sig.lufs(audio, RATE)
    if now is None or target_lufs is None:
        return audio
    gain = 10 ** (np.clip(target_lufs - now, -limit_db, limit_db) / 20)
    return limit(audio * gain)


def limit(audio: np.ndarray, ceiling: float = 0.97) -> np.ndarray:
    """Soft-limit peaks above 80 % of the ceiling."""
    knee = 0.8 * ceiling
    over = np.abs(audio) > knee
    if not over.any():
        return audio
    out = audio.copy()
    room = ceiling - knee
    out[over] = np.sign(audio[over]) * (knee + room * np.tanh((np.abs(audio[over]) - knee) / room))
    return out


EQ_EDGES = np.geomspace(80, 20000, 31)


def _bands(audio: np.ndarray) -> np.ndarray | None:
    mask = np.repeat(sig.active(audio, RATE), int(RATE * sig.FRAME_S))[: len(audio)]
    x = audio[: len(mask)][mask]
    if len(x) < 8192:
        return None
    freq, power = welch(x, RATE, nperseg=4096)
    return np.array(
        [
            10 * np.log10(power[(freq >= a) & (freq < b)].mean() + 1e-14)
            for a, b in zip(EQ_EDGES[:-1], EQ_EDGES[1:], strict=True)
        ]
    )


def match_eq(audio: np.ndarray, reference: np.ndarray, amount: float = 0.7) -> np.ndarray:
    """Move the average spectrum toward the reference recording.

    Below 7.6 kHz the change is at most 6 dB. Above it, up to 30 dB may be removed so that a
    band-limited microphone still sounds band-limited. The same goes for bands above 3.4 kHz that
    the reference hardly contains, as in a phone call.
    """
    have, want = _bands(audio), _bands(reference)
    if have is None or want is None:
        return audio
    centers = np.sqrt(EQ_EDGES[:-1] * EQ_EDGES[1:])
    voice = (centers > 150) & (centers < 5000)
    diff = (want - want[voice].mean()) - (have - have[voice].mean())
    diff = np.convolve(np.pad(diff, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
    high = (centers > 7600) | ((centers > 3400) & (diff < -15))
    gain = np.where(high, np.clip(diff, -30, 3), np.clip(diff * amount, -6, 6))
    freqs = np.concatenate([[0], centers, [RATE / 2]]) / (RATE / 2)
    gains = 10 ** (np.concatenate([[gain[0]], gain, [gain[-1]]]) / 20)
    taps = firwin2(1025, freqs, gains)
    return fftconvolve(audio, taps, mode="full")[512 : 512 + len(audio)].astype(np.float32)


def noise_bed(track: np.ndarray, samples: int, seed: int = 0) -> np.ndarray:
    """Steady noise with the spectrum and level of the quietest parts of the track."""
    size = 2048
    frames = track[: len(track) // size * size].reshape(-1, size)
    if len(frames) < 4:
        return np.zeros(samples, np.float32)
    power = (frames**2).mean(axis=1)
    quiet = frames[power <= np.percentile(power, 8)]
    spectrum = np.sqrt((np.abs(np.fft.rfft(quiet * np.hanning(size), axis=1)) ** 2).mean(axis=0))
    level = np.sqrt((quiet**2).mean())
    if level < 1e-6 or level > 0.01:
        return np.zeros(samples, np.float32)
    kernel = np.fft.fftshift(np.fft.irfft(spectrum))
    noise = np.random.default_rng(seed).normal(size=samples)
    bed = fftconvolve(noise, kernel, mode="same")
    return (bed * level / (bed.std() + 1e-12)).astype(np.float32)
