import numpy as np
import pytest
from dub_eval import metrics as m
from dub_eval import signal as sig
from dub_eval.types import SegmentMetrics

SR = 16000


def voice(seconds=2.0, base=140.0, swing=0.2, gain=0.2, sr=SR):
    t = np.arange(int(seconds * sr)) / sr
    f0 = base * 2 ** (swing * np.sin(2 * np.pi * 0.7 * t))
    phase = 2 * np.pi * np.cumsum(f0) / sr
    tone = sum(np.sin(k * phase) / k for k in range(1, 12))
    return (gain * tone / 2).astype(np.float32)


def test_f0_track_recovers_pitch():
    f0 = sig.f0_track(voice(swing=0.0), SR)
    assert np.median(f0[f0 > 0]) == pytest.approx(140, rel=0.02)


def test_identical_audio_is_a_perfect_match():
    x = voice()
    r = m.signal_metrics(x, SR, x, SR)
    assert r.f0_correlation == pytest.approx(1)
    assert r.pitch_range_ratio == pytest.approx(1)
    assert r.loudness_diff_lu == pytest.approx(0)
    assert r.ltas_distance_db == pytest.approx(0)
    assert r.pause_match == 1


def test_monotone_and_quiet_output_is_detected():
    r = m.signal_metrics(voice(), SR, voice(swing=0.02, gain=0.1), SR)
    assert r.pitch_range_ratio < 0.3
    assert r.loudness_diff_lu == pytest.approx(-6.02, abs=0.3)


@pytest.mark.parametrize("bad", [np.zeros(0, np.float32), np.zeros(SR, np.float32)])
def test_empty_and_silent_output_never_raise(bad):
    r = m.signal_metrics(voice(), SR, bad, SR)
    assert r.f0_correlation is None and r.pause_match is None
    assert m.candidate_score(r) < 0.2


def test_pause_positions():
    gap = np.zeros(int(0.4 * SR), np.float32)
    x = np.concatenate([voice(1.0), gap, voice(1.0)])
    found = m.pauses(x, SR)
    assert len(found) == 1 and found[0] == pytest.approx(0.5, abs=0.03)
    assert m.pause_match(found, []) == 0


def test_error_rate_uses_characters_for_cjk():
    assert m.error_rate("今天很好。", "今天很好", "zh") == 0
    assert m.error_rate("Hello, world", "hello word", "en") == 0.5
    assert m.error_rate("L'été", "l été", "fr") == 0
    assert m.error_rate("...", "x", "en") is None


def test_error_rate_ignores_number_spelling():
    assert m.error_rate("fifty-five cases", "55 cases", "en") == 0
    assert m.error_rate("cinquante-cinq affaires", "55 affaires", "fr") == 0
    assert m.error_rate("第二段階", "第2段階", "ja") == 0


def test_unintelligible_candidate_loses():
    base = dict(speaker_similarity=0.7, mos=4.0, f0_correlation=0.5, pitch_range_ratio=1.0)
    clear = m.candidate_score(SegmentMetrics(**base, error_rate=0.0))
    garbled = m.candidate_score(SegmentMetrics(**base, error_rate=0.8))
    assert clear > 2 * garbled


def test_fit_score_bounds():
    top = m.fit_score("en", SegmentMetrics(speaker_similarity=0.9, mos=5, pitch_range_ratio=1))
    assert top.score == 100
    assert m.fit_score("en", SegmentMetrics()).score == 0
