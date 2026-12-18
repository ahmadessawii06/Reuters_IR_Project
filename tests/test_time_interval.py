from datetime import datetime, timezone
from ir.search import interval_bounds, build_query


def test_inclusive_month_bounds():
    start, end = interval_bounds(["1987-06-01", "1987-06-30"])
    assert start == int(datetime(1987, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)
    assert end + 1 == int(datetime(1987, 7, 1, tzinfo=timezone.utc).timestamp() * 1000)


def test_single_day_and_query_parameters():
    query = {"text": "", "time_range": ["1987-06-15", "1987-06-15"], "place": None}
    params = build_query(query, "D")["script_score"]["script"]["params"]
    assert params["temporal"]
    assert params["end_ms"] - params["start_ms"] == 86400000 - 1


def test_no_time_bounds():
    assert interval_bounds(None) == (0, 0)
