import time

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
    assert m.error_rate("hi", "1" * 400, "en") == 1  # num2words cannot spell this


def test_unintelligible_candidate_loses():
    base = dict(speaker_similarity=0.7, mos=4.0, f0_correlation=0.5, pitch_range_ratio=1.0)
    clear = m.candidate_score(SegmentMetrics(**base, error_rate=0.0))
    garbled = m.candidate_score(SegmentMetrics(**base, error_rate=0.8))
    assert clear > 2 * garbled


def test_mean_pitch_range_does_not_cancel_out():
    items = [SegmentMetrics(pitch_range_ratio=r) for r in (0.5, 2.0)]
    assert m.mean_metrics(items).pitch_range_ratio == pytest.approx(0.5)


def test_fit_score_bounds():
    top = m.fit_score("en", SegmentMetrics(speaker_similarity=0.9, mos=5, pitch_range_ratio=1))
    assert top.score == 100
    assert m.fit_score("en", SegmentMetrics()).score == 0


@pytest.mark.parametrize("samples", [1, 10, 100, 400, 799, 800, 801, 1600, 4000])
def test_very_short_output_never_raises(samples):
    r = m.signal_metrics(voice(), SR, voice()[:samples], SR)
    assert 0 <= m.candidate_score(r) <= 1
    if samples < 800:  # under 50 ms
        assert r.loudness_diff_lu is None and r.f0_correlation is None


@pytest.mark.parametrize("bad", [np.zeros(0, np.float32), np.zeros(SR, np.float32)])
def test_empty_or_silent_source_has_no_pause_match(bad):
    assert m.signal_metrics(bad, SR, voice(), SR).pause_match is None


@pytest.mark.parametrize("value", [np.nan, np.inf])
def test_corrupt_samples_are_unmeasured(value):
    x = voice()
    x[100] = value
    r = m.signal_metrics(voice(), SR, x, SR)
    assert r.pause_match is None and r.loudness_diff_lu is None and r.ltas_distance_db is None
    assert m.candidate_score(r) < 0.2


@pytest.mark.parametrize(
    "bad",
    [
        np.zeros((SR, 2), np.float32),
        np.zeros((2, SR), np.float32),
        np.zeros(SR, np.int16),
    ],
)
def test_stereo_and_integer_audio_are_rejected(bad):
    with pytest.raises(ValueError, match="mono float"):
        m.signal_metrics(voice(), SR, bad, SR)


@pytest.mark.parametrize("sr", [8000, 22050, 44100, 48000])
def test_sample_rate_does_not_change_metrics(sr):
    r = m.signal_metrics(voice(), SR, voice(sr=sr), sr)
    assert r.f0_correlation > 0.95 and r.loudness_correlation > 0.95
    assert r.pitch_range_ratio == pytest.approx(1, abs=0.02)
    assert r.loudness_diff_lu == pytest.approx(0, abs=0.1)
    assert r.ltas_distance_db < 1
    assert r.duration_ratio == pytest.approx(1)


@pytest.mark.parametrize("gain", [0.3, 0.1, 0.03])
def test_ltas_distance_ignores_level(gain):
    r = m.signal_metrics(voice(), SR, voice() * gain, SR)
    assert r.ltas_distance_db == pytest.approx(0, abs=0.1)


def test_opposite_loudness_contours_do_not_correlate():
    ramp = np.linspace(0.3, 1, 2 * SR, dtype=np.float32)
    x = voice(swing=0.0)
    assert m.signal_metrics(x * ramp, SR, x * ramp[::-1], SR).loudness_correlation < -0.8


def test_unvoiced_noise_has_no_pitch():
    noise = np.random.default_rng(0).normal(0, 0.1, 2 * SR).astype(np.float32)
    assert np.mean(sig.f0_track(noise, SR) > 0) < 0.05
    r = m.signal_metrics(voice(), SR, noise, SR)
    assert r.f0_correlation is None and r.pitch_range_ratio is None
    assert r.ltas_distance_db > 10
    assert abs(r.loudness_correlation) < 0.7


def test_frames_do_not_drift_at_fractional_hops():
    assert len(sig.rms_db(np.ones(22050 * 60, np.float32), 22050)) == 6000


def test_ten_minute_recording_is_measured_quickly():
    sr = 48000
    x = np.tile(voice(10.0, sr=sr), 60)
    start = time.process_time()
    assert len(sig.rms_db(x, sr)) == 60000
    assert sig.lufs(x, sr) is not None and sig.ltas(x, sr) is not None
    assert time.process_time() - start < 5


def test_non_finite_metrics_do_not_spread():
    bad = SegmentMetrics(speaker_similarity=0.7, mos=float("nan"))
    assert 0 < m.candidate_score(bad) < 1
    assert m.mean_metrics([bad, SegmentMetrics(mos=4.0)]).mos == 4.0


def test_error_rate_of_empty_transcript_is_total():
    assert m.error_rate("hello world", "", "en") == 1
    assert m.error_rate("今天", "", "zh") == 1
