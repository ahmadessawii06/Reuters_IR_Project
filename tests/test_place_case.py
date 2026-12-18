import json
from ir.config import ROOT


def test_place_aggregation_fields_have_lowercase_normalizer():
    mapping = json.loads((ROOT / "mapping.json").read_text(encoding="utf-8"))
    normalizer = mapping["settings"]["analysis"]["normalizer"]["place_lowercase"]
    assert normalizer["filter"] == ["lowercase"]
    props = mapping["mappings"]["properties"]
    for field in (props["places"], props["georeferences"]["properties"]["text"]):
        assert field["fields"]["lower"]["normalizer"] == "place_lowercase"
