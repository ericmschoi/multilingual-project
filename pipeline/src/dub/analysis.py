"""Turn a vocal track into sentences with a prosody map."""

from __future__ import annotations

import re

import numpy as np
from dub_eval import signal as sig

from .audio import RATE, cut
from .types import Analysis, NonVerbal, ProsodyMap, Segment, VoiceProfile, Word

SENTENCE_END = re.compile(r"[.?!…。？！]['\"”’)]*$")
FILLER = re.compile(r"^(음+|어+|아+|에+|으+음*|흠+)[,.…~]*$")
MAX_SECONDS = 14.0
MIN_SECONDS = 1.0


def split_sentences(words: list[Word], gap: float = 0.6) -> list[list[Word]]:
    """Split at sentence punctuation or a long pause, then limit the length."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for i, word in enumerate(words):
        current.append(word)
        following = words[i + 1] if i + 1 < len(words) else None
        pause = following.start - word.end if following else 0
        if following is None or SENTENCE_END.search(word.text.strip()) or pause >= gap:
            groups.append(current)
            current = []
    merged: list[list[Word]] = []
    for group in groups:
        short = group[-1].end - group[0].start < MIN_SECONDS
        close = merged and group[0].start - merged[-1][-1].end < gap
        if short and close and group[-1].end - merged[-1][0].start <= MAX_SECONDS:
            merged[-1] = merged[-1] + group
        else:
            merged.append(group)
    return [part for group in merged for part in _split_long(group)]


def _split_long(group: list[Word]) -> list[list[Word]]:
    if group[-1].end - group[0].start <= MAX_SECONDS or len(group) < 4:
        return [group]
    total = group[-1].end - group[0].start

    def quality(i: int) -> float:
        balance = abs((group[i].start - group[0].start) / total - 0.5)
        comma = 0.3 if group[i - 1].text.strip().endswith((",", "、")) else 0.0
        return group[i].start - group[i - 1].end + comma - balance

    at = max(range(2, len(group) - 1), key=quality)
    return _split_long(group[:at]) + _split_long(group[at:])


def snap(start: float, end: float, spans: list[tuple[float, float]]) -> tuple[float, float]:
    """Remove silence that the transcriber attached to the first or last word."""
    touching = [(a, b) for a, b in spans if b > start and a < end]
    if not touching:
        return start, end
    first, last = touching[0][0], touching[-1][1]
    return max(start, first - 0.05), min(end + 0.15, max(last + 0.05, start + 0.2))


def syllables(text: str) -> int:
    return len(re.findall(r"[가-힣]", text)) + 2 * len(re.findall(r"[A-Za-z]+|\d+", text))


def prosody_map(voice: np.ndarray, segment: Segment, median_hz: float | None) -> ProsodyMap:
    clip = cut(voice, segment.start, segment.end)
    f0 = sig.f0_track(clip, RATE)
    voiced = f0[f0 > 0]
    median = float(np.median(voiced)) if len(voiced) else None
    base = median_hz or median
    line = sig.f0_contour(f0, base) if base else None
    return ProsodyMap(
        f0_median_hz=median,
        f0_semitones=[] if line is None else [round(float(v), 2) for v in line],
        loudness_db=[round(float(v), 1) for v in sig.contour(sig.rms_db(clip, RATE))],
        lufs=sig.lufs(clip, RATE),
        syllables_per_second=round(syllables(segment.text) / max(segment.duration, 0.1), 2),
    )


def mark_emphasis(voice: np.ndarray, segment: Segment) -> None:
    """Mark up to two words that stand out in level and pitch within their sentence."""
    if len(segment.words) < 4:
        return
    clip = cut(voice, segment.start, segment.end)
    level, f0 = sig.rms_db(clip, RATE), sig.f0_track(clip, RATE)
    rows = []
    for word in segment.words:
        a = max(0, int((word.start - segment.start) / sig.FRAME_S))
        b = max(a + 1, int((word.end - segment.start) / sig.FRAME_S))
        pitch = f0[a:b][f0[a:b] > 0]
        rows.append(
            (
                level[a:b].max() if len(level[a:b]) else -100.0,
                12 * np.log2(np.percentile(pitch, 90)) if len(pitch) > 3 else np.nan,
            )
        )
    table = np.array(rows)
    if np.isnan(table[:, 1]).all():
        return
    table[:, 1] = np.where(np.isnan(table[:, 1]), np.nanmean(table[:, 1]), table[:, 1])
    z = ((table - table.mean(axis=0)) / (table.std(axis=0) + 1e-6)).mean(axis=1)
    for i in np.argsort(z)[::-1][:2]:
        if z[i] > 1.0:
            segment.words[i].emphasized = True


def find_nonverbal(
    voice: np.ndarray, segments: list[Segment], spans: list[tuple[float, float]]
) -> list[NonVerbal]:
    """Breaths and other vocal sounds between sentences, and filler words."""
    found = [
        NonVerbal(kind="filler", start=w.start, end=w.end)
        for s in segments
        for w in s.words
        if FILLER.match(w.text.strip())
    ]
    level = sig.rms_db(voice, RATE)
    floor = np.percentile(level, 5)
    speech = np.percentile(level, 80)
    edges = [0.0] + [t for s in segments for t in (s.start, s.end)] + [len(voice) / RATE]
    for a, b in zip(edges[::2], edges[1::2], strict=True):
        i, j = int((a + 0.02) / sig.FRAME_S), int((b - 0.02) / sig.FRAME_S)
        if j <= i:
            continue
        on = level[i:j] > max(floor + 8, -70)
        start = None
        for k, loud in enumerate(np.append(on, False)):
            if loud and start is None:
                start = k
            elif not loud and start is not None:
                t0, t1 = (i + start) * sig.FRAME_S, (i + k) * sig.FRAME_S
                peak = level[i + start : i + k].max()
                start = None
                if not 0.12 <= t1 - t0 <= 4:
                    continue
                f0 = sig.f0_track(cut(voice, t0, t1), RATE)
                voiced = float((f0 > 0).mean())
                if voiced < 0.3 and peak < speech - 8 and t1 - t0 <= 1.2:
                    found.append(NonVerbal(kind="breath", start=round(t0, 3), end=round(t1, 3)))
                elif voiced >= 0.3 and t1 - t0 >= 0.3 and peak > speech - 25:
                    # The part of this gap that the voice detector calls speech.
                    talk = [(max(a, c), min(b, d)) for c, d in spans if d > t0 and c < t1]
                    if any(d - c > 0.8 for c, d in talk):
                        continue  # likely Korean speech that the transcriber missed
                    found.append(NonVerbal(kind="laugh", start=round(t0, 3), end=round(t1, 3)))
    return sorted(found, key=lambda n: n.start)


def reference_is_usable(voice: np.ndarray, background: np.ndarray, segment: Segment) -> bool:
    """A reference needs enough voiced speech that is well above the background."""
    clip = cut(voice, segment.start, segment.end)
    if segment.duration < 2.0 or np.mean(np.abs(clip) > 0.985) > 0.001:
        return False
    if (sig.f0_track(clip, RATE) > 0).mean() < 0.2:
        return False
    noise = float((cut(background, segment.start, segment.end) ** 2).mean())
    return float((clip**2).mean()) > 4 * noise


def analyze_voice(
    voice: np.ndarray,
    background: np.ndarray,
    words: list[Word],
    spans: list[tuple[float, float]],
    profile: VoiceProfile | None,
) -> Analysis:
    segments: list[Segment] = []
    total = len(voice) / RATE
    groups = split_sentences(words)
    for group, following in zip(groups, [*groups[1:], None], strict=True):
        text = "".join(w.text for w in group).strip()
        start, end = snap(group[0].start, group[-1].end, spans)
        if segments:
            start = max(start, segments[-1].end)
        if following:
            end = min(end, max(group[-1].end, following[0].start))
        end = min(end, total)  # the transcriber can place words after the end
        if not text or end - start < 0.15:
            continue
        segments.append(
            Segment(
                id=len(segments), start=round(start, 3), end=round(end, 3), text=text, words=group
            )
        )
    for i, s in enumerate(segments):
        s.end = min(s.end, total)
        s.prosody = prosody_map(voice, s, profile.f0_median_hz if profile else None)
        s.prosody.pause_before = round(s.start - (segments[i - 1].end if i else 0), 3)
        after = segments[i + 1].start if i + 1 < len(segments) else total
        s.prosody.pause_after = round(max(0.0, after - s.end), 3)
        s.prosody.energy = _energy(s.prosody, profile)
        s.reference_ok = reference_is_usable(voice, background, s)
        mark_emphasis(voice, s)
    return Analysis(
        duration=total, segments=segments, nonverbal=find_nonverbal(voice, segments, spans)
    )


def _energy(p: ProsodyMap, profile: VoiceProfile | None) -> str:
    if profile is None or p.lufs is None or p.f0_median_hz is None:
        return "neutral"
    lift = 12 * np.log2(p.f0_median_hz / profile.f0_median_hz)
    rate = p.syllables_per_second / max(profile.syllables_per_second, 0.1)
    arousal = (p.lufs - profile.lufs) / 3 + lift / 2 + (rate - 1) * 3
    return "excited" if arousal > 1.5 else "calm" if arousal < -1.5 else "neutral"
