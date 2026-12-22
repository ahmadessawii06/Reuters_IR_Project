from datetime import date

import pytest

from ir import search
from ir.temporal import resolve

REF = date(1987, 10, 20)


@pytest.mark.parametrize("plain, variant", [
    ("last week of March 1987", "the last week of March 1987"),
    ("first week of June 1987", "The first week of June 1987"),
    ("mid April 1987", "mid-April 1987"),
    ("late March", "late-March"),
    ("week ended February 22", "the week ended February 22"),
])
def test_same_date_with_the_or_hyphen(plain, variant):
    assert resolve(variant, REF) == resolve(plain, REF) is not None


def test_last_week_with_the_is_not_the_whole_month():
    expected = (date(1987, 3, 25), date(1987, 3, 31))
    assert resolve("the last week of March 1987", REF) == expected


def test_fresh_clone_uses_the_evaluated_weights(monkeypatch, tmp_path):
    monkeypatch.setattr(search, "OUT", tmp_path)  # no chosen_weights.json here
    weights = search.active_weights()
    assert (weights["days"], weights["km"]) == (3.0, 250.0)


def test_new_tuning_result_still_has_priority(monkeypatch, tmp_path):
    (tmp_path / "chosen_weights.json").write_text('{"days": 9.0}')
    monkeypatch.setattr(search, "OUT", tmp_path)
    assert search.active_weights() == {"days": 9.0}
