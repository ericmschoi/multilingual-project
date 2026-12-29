import pytest
from dub.types import Candidate, DubbedSegment, Progress, Translation
from dub_eval.types import SegmentMetrics
from pydantic import ValidationError


def test_register_round_trips_under_its_public_name():
    t = Translation.model_validate({"text": "Hi", "register": "casual"})
    assert t.register_ == "casual"
    assert t.model_dump(by_alias=True)["register"] == "casual"


def test_chosen_candidate_follows_selection():
    c = Candidate(id="a", file="a.wav", seed=1, duration=1, score=0.5, metrics=SegmentMetrics())
    d = DubbedSegment(segment_id=0, translation=Translation(text="Hi"), candidates=[c])
    assert d.chosen is None
    d.selected = "a"
    assert d.chosen is c


def test_progress_is_bounded():
    with pytest.raises(ValidationError):
        Progress(stage="asr", fraction=1.2)
