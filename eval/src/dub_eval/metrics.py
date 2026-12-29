"""Segment metrics, candidate scoring and the language fit score."""

from __future__ import annotations

import re
import unicodedata

import jiwer
import numpy as np

from . import signal as sig
from .types import FitScore, SegmentMetrics

CHARACTER_LANGS = {"ja", "zh", "ko"}


def correlation(a: np.ndarray | None, b: np.ndarray | None) -> float | None:
    if a is None or b is None or np.std(a) < 1e-6 or np.std(b) < 1e-6:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def pitch_range(f0: np.ndarray) -> float | None:
    """5th to 95th percentile pitch span in semitones."""
    voiced = f0[f0 > 0]
    if len(voiced) < 15:
        return None
    lo, hi = np.percentile(voiced, [5, 95])
    return float(12 * np.log2(hi / lo))


def pauses(audio: np.ndarray, sr: int, minimum: float = 0.15) -> list[float]:
    """Centers of internal pauses as a fraction of the spoken span."""
    on = sig.active(audio, sr)
    idx = np.flatnonzero(on)
    if len(idx) < 2:
        return []
    on = on[idx[0] : idx[-1] + 1]
    out, start = [], None
    for i, speaking in enumerate(on):
        if not speaking and start is None:
            start = i
        elif speaking and start is not None:
            if (i - start) * sig.FRAME_S >= minimum:
                out.append((start + i) / 2 / len(on))
            start = None
    return out


def pause_match(source: list[float], result: list[float], tolerance: float = 0.15) -> float:
    """F1 of pause positions in normalized time. Two pause-free clips match fully."""
    if not source and not result:
        return 1.0
    if not source or not result:
        return 0.0
    free, hits = list(result), 0
    for p in source:
        best = min(free, key=lambda q: abs(q - p), default=None)
        if best is not None and abs(best - p) <= tolerance:
            free.remove(best)
            hits += 1
    return 2 * hits / (len(source) + len(result))


def _spell_numbers(text: str, lang: str) -> str:
    """Make "55" and "fifty-five" comparable; CJK languages compare 二 with 2."""
    if lang in ("en", "fr"):
        from num2words import num2words

        text = re.sub(r"(?<=\d)[,\u00a0\u202f ](?=\d{3}\b)", "", text)
        # Longer runs of digits are recognition errors, and num2words fails on very long ones.
        return re.sub(
            r"(?<!\d)\d{1,15}(?!\d)", lambda m: f" {num2words(int(m[0]), lang=lang)} ", text
        )
    return text.translate(str.maketrans("〇零一二三四五六七八九", "00123456789"))


def normalize_text(text: str, lang: str) -> str:
    text = _spell_numbers(unicodedata.normalize("NFKC", text).lower(), lang)
    text = re.sub(r"['’]", " " if lang == "fr" else "", text)
    text = "".join(c if unicodedata.category(c)[0] in "LNM" else " " for c in text)
    return re.sub(r"\s+", "" if lang in CHARACTER_LANGS else " ", text).strip()


def error_rate(expected: str, heard: str, lang: str) -> float | None:
    """CER for Japanese, Chinese and Korean; WER otherwise."""
    ref, hyp = normalize_text(expected, lang), normalize_text(heard, lang)
    if not ref:
        return None
    return float(jiwer.cer(ref, hyp) if lang in CHARACTER_LANGS else jiwer.wer(ref, hyp))


def signal_metrics(
    source: np.ndarray, source_sr: int, result: np.ndarray, result_sr: int
) -> SegmentMetrics:
    """All metrics that need no model. Audio is mono float; other input raises ValueError."""
    sig.check_audio(source)
    sig.check_audio(result)
    f_src, f_out = sig.f0_track(source, source_sr), sig.f0_track(result, result_sr)

    def shape(f0: np.ndarray) -> np.ndarray | None:
        voiced = f0[f0 > 0]
        return sig.f0_contour(f0, float(np.median(voiced))) if len(voiced) else None

    def level(x: np.ndarray, sr: int) -> np.ndarray | None:
        on = np.flatnonzero(sig.active(x, sr))
        if len(on) < 10:
            return None
        db = sig.rms_db(x, sr)[on[0] : on[-1] + 1]
        padded = np.pad(np.maximum(db, db.max() - 40), 7, mode="edge")
        smooth = np.convolve(padded, np.ones(15) / 15, mode="valid")
        return sig.contour(smooth)

    r_src, r_out = pitch_range(f_src), pitch_range(f_out)
    l_src, l_out = sig.lufs(source, source_sr), sig.lufs(result, result_sr)
    s_src, s_out = sig.ltas(source, source_sr), sig.ltas(result, result_sr)
    spoken = sig.active(source, source_sr).any() and sig.active(result, result_sr).any()
    return SegmentMetrics(
        ltas_distance_db=None
        if s_src is None or s_out is None
        else float(np.sqrt(np.mean((s_src - s_out) ** 2))),
        f0_correlation=correlation(shape(f_src), shape(f_out)),
        loudness_correlation=correlation(level(source, source_sr), level(result, result_sr)),
        pause_match=pause_match(pauses(source, source_sr), pauses(result, result_sr))
        if spoken
        else None,
        pitch_range_ratio=r_out / r_src if r_src and r_out else None,
        loudness_diff_lu=None if l_src is None or l_out is None else l_out - l_src,
        duration_ratio=(len(result) / result_sr) / (len(source) / source_sr)
        if len(source)
        else None,
    )


def _unit(value: float | None, bad: float, good: float) -> float:
    """Map a metric to 0..1; a missing or non-finite value scores 0."""
    if value is None or not np.isfinite(value):
        return 0.0
    return float(np.clip((value - bad) / (good - bad), 0, 1))


def _octaves_off(ratio: float) -> float:
    return abs(float(np.log2(max(ratio, 0.05))))


def candidate_score(m: SegmentMetrics) -> float:
    """Rank candidates from 0 to 1. Unintelligible output cannot win on voice alone."""
    spread = None if m.pitch_range_ratio is None else _octaves_off(m.pitch_range_ratio)
    timing = None if m.duration_ratio is None else _octaves_off(m.duration_ratio)
    parts = (
        (0.28, _unit(m.speaker_similarity, 0.2, 0.75)),
        (0.22, _unit(m.mos, 2.0, 4.3)),
        (0.12, _unit(m.f0_correlation, -0.3, 0.7)),
        (0.08, _unit(m.loudness_correlation, 0.0, 0.8)),
        (0.05, _unit(m.pause_match, 0.0, 1.0)),
        (0.10, _unit(spread, 1.0, 0.0)),
        (0.07, _unit(m.ltas_distance_db, 10.0, 3.0)),
        (0.08, _unit(timing, 0.6, 0.0)),
    )
    clear = 1.0 if m.error_rate is None else _unit(m.error_rate, 0.6, 0.1)
    return round(sum(w * v for w, v in parts) * (0.25 + 0.75 * clear), 4)


def mean_metrics(items: list[SegmentMetrics]) -> SegmentMetrics:
    """Average each metric over the segments where it was measured.

    Loudness difference is averaged as a magnitude. Pitch range ratio becomes a match from 0 to 1.
    """
    out = {}
    for name in SegmentMetrics.model_fields:
        values = [v for i in items if (v := getattr(i, name)) is not None and np.isfinite(v)]
        if name == "loudness_diff_lu":
            values = [abs(v) for v in values]
        if name == "pitch_range_ratio" and values:
            # Report the typical distance from 1 so that 0.5 and 2 do not cancel out.
            out[name] = float(2 ** -np.mean([_octaves_off(v) for v in values]))
            continue
        out[name] = float(np.mean(values)) if values else None
    return SegmentMetrics(**out)


def fit_score(lang: str, m: SegmentMetrics) -> FitScore:
    """Combine speaker similarity, naturalness and pitch-range match for one language."""
    similarity = _unit(m.speaker_similarity, 0.2, 0.75)
    naturalness = _unit(m.mos, 2.0, 4.3)
    spread = None if m.pitch_range_ratio is None else _octaves_off(m.pitch_range_ratio)
    range_match = _unit(spread, 1.0, 0.0)
    labels = {
        "voice similarity": similarity,
        "naturalness": naturalness,
        "pitch range match": range_match,
    }
    best, worst = max(labels, key=labels.get), min(labels, key=labels.get)
    return FitScore(
        lang=lang,
        score=round(100 * (0.45 * similarity + 0.35 * naturalness + 0.20 * range_match), 1),
        similarity=round(similarity, 3),
        naturalness=round(naturalness, 3),
        range_match=round(range_match, 3),
        explanation=f"Strongest on {best} ({labels[best]:.0%}); weakest on {worst} "
        f"({labels[worst]:.0%}).",
    )
