import pytest
from ir import search


def test_a_and_b_ignore_unused_time_and_place(monkeypatch):
    class FakeClient:
        def search(self, **kwargs):
            return {"hits": {"hits": []}, "took": 1}

    monkeypatch.setattr(search, "client", lambda: FakeClient())
    for variant in ("A", "B"):
        result = search.search("", "1987-99-99", "unknown place", variant=variant)
        assert result["query"]["ignored_fields"] == ["temporal", "place"]
        assert result["query"]["time_range"] is None
        assert result["query"]["place"] is None


def test_c_still_validates_time():
    with pytest.raises(ValueError, match="Could not resolve date"):
        search.search(temporal="1987-99-99", variant="C")


def test_unknown_variant_rejected():
    with pytest.raises(ValueError, match="Unknown variant"):
        search.search(variant="Z")
