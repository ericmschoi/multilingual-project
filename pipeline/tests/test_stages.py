import numpy as np
import pytest
from dub import audio as au
from dub.analysis import analyze_voice, find_nonverbal, mark_emphasis, snap, split_sentences
from dub.engines.translate import (
    LocalLLM,
    keeps_currency,
    max_units,
    parse,
    right_language,
    spoken_seconds,
)
from dub.pipeline import srt
from dub.testing import tone
from dub.types import Lang, Segment, Word
from dub_eval import signal as sig
from scipy.signal import butter, sosfilt

SR = au.RATE


def words(*items):
    return [Word(text=t, start=a, end=b) for t, a, b in items]


def test_split_on_punctuation_and_pause():
    w = words(("안녕하세요.", 0, 1.2), (" 오늘은", 1.3, 1.9), (" 좋다", 1.9, 2.6), (" 네", 4, 5.2))
    assert [len(g) for g in split_sentences(w)] == [1, 2, 1]


def test_long_sentence_is_split_and_no_word_is_lost():
    w = words(*[(f" 단어{i}", i * 0.5, i * 0.5 + 0.45) for i in range(80)])
    groups = split_sentences(w)
    assert all(g[-1].end - g[0].start <= 14 for g in groups)
    assert [x for g in groups for x in g] == w


def test_snap_removes_leading_silence():
    assert snap(0.0, 5.0, [(0.77, 4.9)])[0] == pytest.approx(0.72)
    assert snap(0.0, 1.0, []) == (0.0, 1.0)


def test_words_after_the_end_are_dropped():
    x = tone(2, SR)
    late = words((" 하나.", 0, 1.9), (" 둘.", 3.5, 4.5))
    found = analyze_voice(x, np.zeros_like(x), late, [(0, 2)], None).segments
    assert [s.text for s in found] == ["하나."]


def test_breath_between_sentences_is_found():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1e-4, 6 * SR).astype(np.float32)
    x[: 2 * SR] += tone(2, SR)
    x[4 * SR :] += tone(2, SR)
    x[int(3.4 * SR) : int(3.8 * SR)] += rng.normal(0, 0.004, int(0.4 * SR)).astype(np.float32)
    segments = [Segment(id=0, start=0, end=2, text="가"), Segment(id=1, start=4, end=6, text="나")]
    found = find_nonverbal(x, segments, [])
    assert [n.kind for n in found] == ["breath"]
    assert found[0].start == pytest.approx(3.4, abs=0.05)


def test_missed_speech_is_not_kept_as_a_laugh():
    x = np.concatenate([tone(2, SR), np.zeros(SR), tone(2, SR), np.zeros(SR), tone(2, SR)])
    x = (x + np.random.default_rng(0).normal(scale=1e-4, size=len(x))).astype(np.float32)
    segments = [Segment(id=i, start=a, end=a + 2, text="네") for i, a in enumerate((0, 6))]
    assert [n.kind for n in find_nonverbal(x, segments, [(0, 2), (6, 8)])] == ["laugh"]
    assert find_nonverbal(x, segments, [(0, 2), (3, 5), (6, 8)]) == []
    x[int(3.4 * SR) : int(4.6 * SR)] = 0  # two short bursts inside one passage of speech
    assert find_nonverbal(x, segments, [(0, 2), (3, 5), (6, 8)]) == []


def test_sentence_ends_where_the_next_one_starts():
    x = tone(4, SR)
    w = words(("네.", 0, 2.0), (" 좋아요.", 2.0, 4.0))
    found = analyze_voice(x, np.zeros_like(x), w, [(0, 4)], None).segments
    assert [(s.start, s.end) for s in found] == [(0, 2), (2, 4)]


def test_louder_word_is_emphasized():
    x = tone(4, SR, gain=0.05)
    x[2 * SR : 3 * SR] *= 4
    s = Segment(id=0, start=0, end=4, text="", words=words(*[(str(i), i, i + 1) for i in range(4)]))
    mark_emphasis(x, s)
    assert [w.emphasized for w in s.words] == [False, False, True, False]


def test_stretch_and_pitch_shift():
    x = tone(2, SR)
    assert len(au.stretch(x, 1.1)) == pytest.approx(len(x) / 1.1, rel=0.03)
    y = au.shift_pitch(x, 1.0)
    assert len(y) == pytest.approx(len(x), rel=0.03)
    a, b = (np.median(f[f > 0]) for f in (sig.f0_track(x, SR), sig.f0_track(y, SR)))
    assert 12 * np.log2(b / a) == pytest.approx(1.0, abs=0.25)


def test_eq_moves_spectrum_toward_reference():
    x = tone(3, SR)
    dull = au.match_eq(x, np.convolve(x, np.ones(12) / 12, mode="same").astype(np.float32))
    reference = np.convolve(x, np.ones(12) / 12, mode="same")
    before = np.abs(sig.ltas(x, SR) - sig.ltas(reference, SR)).mean()
    assert np.abs(sig.ltas(dull, SR) - sig.ltas(reference, SR)).mean() < 0.7 * before


def test_eq_keeps_a_phone_call_narrow():
    rng = np.random.default_rng(1)
    wide = rng.normal(scale=0.1, size=4 * SR).astype(np.float32)
    phone = sosfilt(butter(8, 3400, fs=SR, output="sos"), wide).astype(np.float32)

    def high(x):
        return (sosfilt(butter(8, 4500, "high", fs=SR, output="sos"), x) ** 2).mean()

    assert high(au.match_eq(wide, phone)) < high(wide) / 100


def test_limit_never_clips():
    assert np.abs(au.limit(np.linspace(-5, 5, 1000))).max() <= 0.97


def test_reply_parsing():
    reply = 'Sure!\n[{"id": 1, "text": "Hi *there*", "register": "casual"}, {"id": 9, "text": "x"}]'
    assert parse(reply, {1}, Lang.EN)[1]["text"] == "Hi there"
    broken = '[{"id": 1, "text": "ok"}, {"id": 2, "text": '
    assert set(parse(broken, {1, 2}, Lang.EN)) == {1}
    assert parse('[{"id": 1, "text": "안녕 hello"}]', {1}, Lang.EN) == {}
    assert parse("no json", {1}, Lang.EN) == {}


def test_wrong_language_is_rejected():
    english = "So, I went to a cafe and ran into an old friend."
    assert right_language(english, Lang.EN) and not right_language(english, Lang.FR)
    french = "Du coup, je suis allé dans un café et j'ai croisé une amie."
    assert right_language(french, Lang.FR) and not right_language(french, Lang.EN)
    assert not right_language("今日はいい日です", Lang.ZH)
    assert not right_language("今天真是个好日子啊", Lang.JA)
    assert not right_language("Hey, something funny happened yesterday.", Lang.FR)
    assert right_language("Merci !", Lang.FR)
    assert right_language("Merci beaucoup mon ami.", Lang.FR)
    assert right_language("Venez nous voir demain matin.", Lang.FR)
    for line in ("Minji a gagné.", "Paul a raison.", "Allons manger quelque chose."):
        assert right_language(line, Lang.FR)
    assert right_language("Faites attention aux marches.", Lang.FR)
    assert right_language("His son left.", Lang.EN) and right_language("Pour water.", Lang.EN)
    assert right_language("OK!", Lang.JA) and right_language("OK!", Lang.ZH)
    assert not right_language("I went to a cafe.", Lang.JA)


def test_a_doubtful_line_is_used_when_nothing_better_comes():
    replies = iter(['[{"id": 0, "text": "It cost ten yen."}]', "no", "no"])
    model = LocalLLM()
    model._ask = lambda *_: next(replies)
    found = model.translate([Segment(id=0, start=0, end=2, text="10원이다.")], Lang.EN, {0: 2.0})
    assert found[0].text == "It cost ten yen."


def test_reply_with_odd_ids():
    reply = '[{"id": "1", "text": "Yes."}, {"id": [2], "text": "No."}, {"id": 9, "text": "So."}]'
    assert parse(reply, {1, 2}, Lang.EN) == {1: {"id": "1", "text": "Yes."}}


def test_won_does_not_become_another_currency():
    korean = "55건을 수임 14억여 원을 벌어들인 것으로 나타났다."
    assert keeps_currency(korean, "It earned about 1.4 billion won.", Lang.EN)
    assert keeps_currency(korean, "十四億ウォンを稼いだ。", Lang.JA)
    assert keeps_currency(korean, "获利约十四亿韩元。", Lang.ZH)
    assert not keeps_currency(korean, "It earned about 1.4 billion yen.", Lang.EN)
    assert not keeps_currency(korean, "十四億円を稼いだ。", Lang.JA)
    assert not keeps_currency(korean, "获利约十四亿元。", Lang.ZH)
    assert not keeps_currency(korean, "Environ 1,4 milliard d'euros.", Lang.FR)
    both = "만 원을 달러로 바꿨다."
    assert keeps_currency(both, "I changed ten thousand won into dollars.", Lang.EN)
    assert keeps_currency(korean, "元旦那天获利约十四亿韩元。", Lang.ZH)
    assert keeps_currency("병원 원장이 100 달러를 냈다.", "He paid 100 dollars.", Lang.EN)


def test_length_budget():
    assert max_units(5, Lang.EN) == 17
    assert spoken_seconds("今日は本当にいい日です。", Lang.JA) == pytest.approx(11 / 6.5)


def test_srt_format():
    assert srt([(0, 3661.5, "Hi")]) == "1\n00:00:00,000 --> 01:01:01,500\nHi\n\n"
    assert srt([(0, 1, "a\n\nb")]).endswith("\na b\n\n")
