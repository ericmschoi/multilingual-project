import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from dub import audio as au
from dub.engines import base
from dub.pipeline import _Attempt, write_text
from dub.testing import FakeTTS
from dub.types import Accent, DubError, Lang, Translation

SR = 48000


def conftest_speech(**kw):
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("fixtures", Path(__file__).with_name("conftest.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.speech(**kw)


@pytest.fixture
def job(tmp_path, pipeline, media, profile_dir):
    pipeline.analyze(media, tmp_path / "job", profile_dir)
    return tmp_path / "job"


def test_full_flow_in_four_languages(pipeline, job, profile_dir, media):
    seen = []
    for lang in Lang:
        r = pipeline.dub(job, profile_dir, lang, on_progress=seen.append)
        assert len(r.segments) == 3
        assert all(len(d.candidates) >= 3 and d.chosen for d in r.segments)
        assert r.fit and 0 <= r.fit.score <= 100
        for kind in ("wav", "mp3", "srt"):
            assert (job / r.files[kind]).stat().st_size > 0
        out, sr = sf.read(job / r.files["wav"])
        assert len(out) / sr == pytest.approx(sf.info(media).duration, abs=0.01)
        assert np.abs(out).max() <= 1
    assert "mp4" not in r.files
    assert seen[-1].fraction == 1


def test_each_sentence_keeps_its_loudness(pipeline, tmp_path, profile_dir):
    x = conftest_speech()
    x[int(3.6 * SR) : int(6.8 * SR)] *= 0.4
    sf.write(tmp_path / "uneven.wav", x, SR)
    pipeline.analyze(tmp_path / "uneven.wav", tmp_path / "job", profile_dir)
    r = pipeline.dub(tmp_path / "job", profile_dir, Lang.EN)
    assert r.metrics.loudness_diff_lu < 1.0


def test_video_input_gives_video_output(pipeline, tmp_path, media, profile_dir):
    video = tmp_path / "in.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=160x90:r=10", "-i", str(media)]
        + ["-shortest", "-pix_fmt", "yuv420p", str(video)],
        check=True,
    )
    pipeline.analyze(video, tmp_path / "job", profile_dir)
    r = pipeline.dub(tmp_path / "job", profile_dir, Lang.FR)
    assert au.has_video(tmp_path / "job" / r.files["mp4"])


def test_video_codec_that_mp4_cannot_hold(tmp_path, media):
    video, out = tmp_path / "in.webm", tmp_path / "out.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=161x91:r=10", "-i", str(media)]
        + ["-shortest", "-c:v", "libvpx", str(video)],
        check=True,
    )
    au.replace_audio(video, media, out)
    assert au.has_video(out)


def test_audio_that_starts_after_the_picture_stays_in_sync(tmp_path, media):
    video = tmp_path / "late.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=160x90:r=10:d=5"]
        + ["-itsoffset", "1.5", "-i", str(media), "-pix_fmt", "yuv420p", str(video)],
        check=True,
    )
    plain, late = au.load_media(media)[0], au.load_media(video)[0]
    assert len(late) - len(plain) == pytest.approx(1.5 * SR, abs=0.05 * SR)
    assert np.abs(late[: int(1.4 * SR)]).max() < 0.001


def test_other_voice_is_blocked(pipeline, tmp_path, profile_dir):
    sf.write(tmp_path / "other.wav", conftest_speech(hz=300), SR)
    with pytest.raises(DubError) as e:
        pipeline.analyze(tmp_path / "other.wav", tmp_path / "job", profile_dir)
    assert e.value.code == "voice_mismatch"
    assert not (tmp_path / "job").exists()


def test_other_voice_late_in_a_long_file_is_blocked(pipeline, tmp_path, profile_dir):
    own, other = conftest_speech(sentences=61), conftest_speech(hz=300, sentences=40)
    sf.write(tmp_path / "late.wav", np.concatenate([own, other]), SR)
    with pytest.raises(DubError) as e:
        pipeline.analyze(tmp_path / "late.wav", tmp_path / "job", profile_dir)
    assert e.value.code == "voice_mismatch"


def test_other_voice_in_part_of_a_file_is_not_cloned(pipeline, tmp_path, profile_dir):
    own, other = conftest_speech(sentences=9), conftest_speech(hz=300, sentences=3)
    sf.write(tmp_path / "mixed.wav", np.concatenate([own, other]), SR)
    found = pipeline.analyze(tmp_path / "mixed.wav", tmp_path / "job", profile_dir)
    border = len(own) / SR
    assert all(s.reference_ok == (s.end < border) for s in found.segments)
    assert any(s.start > border for s in found.segments)


def test_a_take_that_fits_beats_a_longer_one(pipeline, job, profile_dir):
    segment = pipeline._load_analysis(job).segments[0]
    clip = au.read_wav(pipeline._reference(job, segment.id))
    tries = [_Attempt(segment, 1, clip, 1.5, False), _Attempt(segment, 2, clip, 0.9, False)]
    profile = pipeline.load_profile(profile_dir)
    scored = pipeline._score(segment, Translation(text="Hi."), tries, job, profile, Lang.EN)
    assert scored.chosen.seed == 2


def test_speech_cut_by_the_end_of_the_file_fades_out(pipeline, job, profile_dir):
    pipeline._engines["tts"] = FakeTTS(seconds_per_character=0.5)
    pipeline.dub(job, profile_dir, Lang.EN)
    voice = au.read_wav(job / "en" / "voice.wav")
    assert np.abs(voice[-SR // 1000 :]).max() < 0.02 < np.abs(voice[-SR // 2 :]).max()


def test_length_limits(pipeline, tmp_path, media):
    pipeline.settings.max_input_seconds = 5
    assert au.load_media(media, 6).shape[1] == 6 * SR  # the rest is not decoded
    with pytest.raises(DubError) as e:
        pipeline.verify_consent(media, "", tmp_path)
    assert e.value.code == "too_long"
    pipeline.settings.max_input_seconds = 15  # one recording fits, two do not
    with pytest.raises(DubError) as e:
        pipeline.build_profile([media, media], tmp_path / "p")
    assert e.value.code == "too_long"


def test_crash_while_saving_keeps_the_previous_file(tmp_path, monkeypatch):
    write_text(tmp_path / "result.json", "old")
    monkeypatch.setattr(Path, "replace", lambda *_: (_ for _ in ()).throw(OSError("crash")))
    with pytest.raises(OSError):
        write_text(tmp_path / "result.json", "new")
    assert (tmp_path / "result.json").read_text() == "old"


def test_engine_that_cannot_be_built_does_not_block_the_next_one(pipeline):
    pipeline.config.tts.use = "dub.testing:Missing"
    with pytest.raises(AttributeError):
        pipeline._engine("tts")
    assert pipeline._engine("asr")


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("empty.wav", b"", "bad_audio"),
        ("text.mp4", b"this is not a video", "bad_audio"),
        ("missing.wav", None, "bad_audio"),
        ("silence.wav", np.zeros(SR * 3), "no_speech"),
    ],
)
def test_bad_input(pipeline, tmp_path, profile_dir, name, content, code):
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    elif content is not None:
        sf.write(path, content, SR)
    with pytest.raises(DubError) as e:
        pipeline.analyze(path, tmp_path / "job", profile_dir)
    assert e.value.code == code


def test_short_profile_is_refused(pipeline, tmp_path):
    sf.write(tmp_path / "v.wav", conftest_speech(sentences=1), SR)
    with pytest.raises(DubError) as e:
        pipeline.build_profile([tmp_path / "v.wav"], tmp_path / "p")
    assert e.value.code == "too_short"


def test_long_translation_is_shortened_and_never_overlaps(pipeline, job, profile_dir):
    pipeline._engines["tts"] = FakeTTS(seconds_per_character=0.2)
    r = pipeline.dub(job, profile_dir, Lang.EN)
    assert r.segments[0].translation.text == "Today is a rea"[:13]
    lines = (job / r.files["srt"]).read_text().split("\n\n")
    times = [line.split("\n")[1].split(" --> ") for line in lines if line.strip()]
    assert all(a[1] <= b[0] for a, b in zip(times, times[1:], strict=False))


def test_regenerate_edit_and_select(pipeline, job, profile_dir):
    before = pipeline.dub(job, profile_dir, Lang.EN).segments[1]
    same = pipeline.resynthesize(job, profile_dir, Lang.EN, 1, before.translation)
    assert len(same.candidates) == 6
    assert len({c.seed for c in same.candidates}) == 6
    edited = pipeline.resynthesize(
        job, profile_dir, Lang.EN, 1, Translation(text="A new line."), Accent.KEEP_KOREAN
    )
    assert len(edited.candidates) == 3
    pick = edited.candidates[-1].id
    r = pipeline.render(job, profile_dir, Lang.EN, {1: pick})
    assert r.segments[1].selected == pick
    assert "A new line." in (job / r.files["srt"]).read_text()
    with pytest.raises(DubError):
        pipeline.render(job, profile_dir, Lang.EN, {1: "gone"})


def test_consent_check(pipeline, media, profile_dir, tmp_path):
    said = "오늘은 정말 좋은 날입니다." * 3
    assert pipeline.verify_consent(media, said, profile_dir) == 1
    with pytest.raises(DubError) as e:
        pipeline.verify_consent(media, "제 목소리 사용에 동의합니다.", profile_dir)
    assert e.value.code == "consent_mismatch"


def test_engines_match_their_protocols(pipeline):
    kinds = {
        "asr": base.ASREngine,
        "separation": base.SeparationEngine,
        "vad": base.VADEngine,
        "translation": base.TranslationEngine,
        "tts": base.TTSEngine,
        "judge": base.JudgeEngine,
    }
    for name, protocol in kinds.items():
        assert isinstance(pipeline._engine(name), protocol)
