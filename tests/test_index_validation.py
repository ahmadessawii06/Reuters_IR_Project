import json
import pytest
from ir.indexer import validate_enriched
from ir.config import DIM


def test_reject_incomplete_index_input(tmp_path):
    path = tmp_path / "enriched.jsonl"
    path.write_text(json.dumps({"id": "1", "content_vector": [0.1] * DIM}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected 2"):
        validate_enriched(path, 2)


def test_reject_duplicate_ids(tmp_path):
    path = tmp_path / "enriched.jsonl"
    row = json.dumps({"id": "1", "content_vector": [0.1] * DIM}) + "\n"
    path.write_text(row * 2, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        validate_enriched(path, 2)


def test_reject_wrong_vector_size(tmp_path):
    path = tmp_path / "enriched.jsonl"
    path.write_text(json.dumps({"id": "1", "content_vector": [0.1]}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="vector"):
        validate_enriched(path, 1)
