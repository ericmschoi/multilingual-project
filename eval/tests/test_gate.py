from dub_eval.gate import compare

BASE = {"languages": {"en": {"mos": 3.8, "error_rate": 0.05}}, "limits": {"mos": 3.0}}


def run(**values):
    return compare({"languages": {"en": values}}, BASE)


def test_small_changes_pass():
    assert run(mos=3.7, error_rate=0.08) == []


def test_drop_fails_in_the_right_direction():
    assert len(run(mos=3.5, error_rate=0.05)) == 1
    assert len(run(mos=4.5, error_rate=0.2)) == 1


def test_missing_values_and_limits_fail():
    assert any("missing" in p for p in run(mos=None, error_rate=0.05))
    assert any("limit" in p for p in run(mos=2.5, error_rate=0.05))
    assert compare({"languages": {}}, BASE) == ["en: not measured"]
