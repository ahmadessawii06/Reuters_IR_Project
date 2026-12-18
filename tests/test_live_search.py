"""Optional read-only checks against the running project index."""
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("IR_LIVE_TESTS") != "1",
    reason="Set IR_LIVE_TESTS=1 to test the running Elasticsearch index",
)


@pytest.fixture(scope="module")
def es():
    from ir.config import client

    connection = client()
    yield connection
    connection.close()


def test_full_index_and_mapping(es):
    from ir.config import INDEX, DIM

    assert es.count(index=INDEX)["count"] == 21578
    mapping = es.indices.get_mapping(index=INDEX)[INDEX]["mappings"]["properties"]
    assert mapping["content_vector"]["dims"] == DIM
    assert mapping["places"]["fields"]["lower"]["normalizer"] == "place_lowercase"


def test_live_search_variants():
    from ir.search import search

    for variant in "ABCD":
        result = search("oil prices", "June 1987", "London", variant=variant, size=3)
        assert result["variant"] == variant
        assert 0 < len(result["hits"]) <= 3
        assert all("score" in hit for hit in result["hits"])


def test_live_analytics_and_autocomplete():
    from ir.search import autocomplete, histogram, top_places

    assert autocomplete("co") == []
    assert 0 < len(autocomplete("cocoa")) <= 10
    assert top_places()["georeferences"]
    days = histogram()["days"]
    assert sum(day["count"] for day in days) == 21578
