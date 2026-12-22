"""Four-signal retrieval over a single Elasticsearch index."""

import json
from datetime import date, datetime, time, timezone, timedelta
from functools import lru_cache
from .config import ROOT, INDEX, MODEL, OUT, WEIGHTS, DAY_SCALE, KM_SCALE, client
from .geo import Gazetteer
from .temporal import resolve

# Exact scoring is reasonable for 21,578 documents. BM25 is saturated to [0,1)
# to prevent its unbounded scale from overwhelming the three other signals.
SCRIPT = """
double s = 0.0;
if (params.lexical) { s += params.wl * (_score / (_score + 5.0)); }
if (params.semantic && doc['content_vector'].size() != 0) {
  double c = cosineSimilarity(params.vector, 'content_vector');
  s += params.ws * Math.max(0.0, Math.min(1.0, (c + 1.0) / 2.0));
}
if (params.temporal && doc['date'].size() != 0) {
  long d = doc['date'].value.toInstant().toEpochMilli();
  double t = 0.0;
  if (d < params.start_ms) { t = (params.start_ms - d) / 86400000.0; }
  else if (d > params.end_ms) { t = (d - params.end_ms) / 86400000.0; }
  s += params.wt * Math.exp(-0.5 * Math.pow(t / params.days, 2));
}
if (params.spatial && doc['geopoint'].size() != 0) {
  double g = doc['geopoint'].arcDistance(params.lat, params.lon) / 1000.0;
  s += params.wg * Math.exp(-0.5 * Math.pow(g / params.km, 2));
}
return s;
"""


@lru_cache(maxsize=1)
def embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL)


@lru_cache(maxsize=128)
def embed_query(text):
    return embedding_model().encode(text, normalize_embeddings=True).tolist()


@lru_cache(maxsize=1)
def gazetteer():
    return Gazetteer(OUT / "geo_cache.json")


def active_weights():
    # A fresh clone has no outputs/ folder, so fall back to the committed copy.
    for folder in (OUT, ROOT / "evaluation"):
        path = folder / "chosen_weights.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return WEIGHTS.copy()


def analyze(text="", temporal="", place="", reference="1987-10-20"):
    time_range = resolve(temporal, reference) if temporal.strip() else None
    if temporal.strip() and not time_range:
        raise ValueError("Could not resolve date: " + temporal)
    loc = gazetteer().lookup(place) if place.strip() else None
    if place.strip() and not loc:
        raise ValueError("Unknown place in offline gazetteer: " + place)
    return {
        "text": text.strip(),
        "time_range": [d.isoformat() for d in time_range] if time_range else None,
        "place": loc,
        "reference": reference,
    }


def lexical_query(text):
    return {
        "multi_match": {
            "query": text,
            "fields": ["title^3", "content"],
            "type": "best_fields",
        }
    }


def interval_bounds(time_range):
    """Return inclusive UTC millisecond bounds for the requested days."""
    if not time_range:
        return 0, 0
    start, end = (date.fromisoformat(x) for x in time_range)
    if end < start:
        raise ValueError("Invalid date interval")
    first = datetime.combine(start, time.min, tzinfo=timezone.utc)
    after = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return int(first.timestamp() * 1000), int(after.timestamp() * 1000) - 1


def build_query(a, variant="D", weights=None):
    text = a["text"]
    tm = a["time_range"]
    loc = a["place"]
    if variant not in "ABCD" or len(variant) != 1:
        raise ValueError("Unknown variant")
    # A uses pure BM25; with no text there is no lexical evidence, so tie by ID.
    if variant == "A":
        return lexical_query(text) if text else {"match_all": {}}
    w = weights or active_weights()
    flags = {
        "lexical": bool(text),
        "semantic": bool(text) and variant in "BD",
        "temporal": bool(tm) and variant in "CD",
        "spatial": bool(loc) and variant in "CD",
    }
    if not any(flags.values()):
        return {"match_all": {}}
    total = sum(w[k] for k, v in flags.items() if v)
    if total <= 0:
        raise ValueError("Active weights must be positive")
    base = {
        "bool": {
            "filter": [{"match_all": {}}],
            "should": [lexical_query(text)] if text else [],
            "minimum_should_match": 0,
        }
    }
    start_ms, end_ms = interval_bounds(tm)
    ll = loc["location"] if loc else {"lat": 0, "lon": 0}
    params = {
        **flags,
        "wl": w["lexical"] / total,
        "ws": w["semantic"] / total,
        "wt": w["temporal"] / total,
        "wg": w["spatial"] / total,
        "vector": embed_query(text) if flags["semantic"] else [],
        "start_ms": start_ms,
        "end_ms": end_ms,
        "days": w.get("days", DAY_SCALE),
        "km": w.get("km", KM_SCALE),
        **ll,
    }
    return {
        "script_score": {"query": base, "script": {"source": SCRIPT, "params": params}}
    }


def search(
    text="",
    temporal="",
    place="",
    reference="1987-10-20",
    variant="D",
    size=10,
    weights=None,
):
    if variant not in ("A", "B", "C", "D"):
        raise ValueError("Unknown variant")

    # A and B do not use time or place for ranking.
    use_spatiotemporal = variant in ("C", "D")
    a = analyze(
        text,
        temporal if use_spatiotemporal else "",
        place if use_spatiotemporal else "",
        reference,
    )
    if not use_spatiotemporal:
        a["ignored_fields"] = [
            name for name, value in (("temporal", temporal), ("place", place))
            if value.strip()
        ]
    q = build_query(a, variant, weights)
    result = client().search(
        index=INDEX,
        query=q,
        size=size,
        sort=[{"_score": "desc"}, {"id": "asc"}],
        source_excludes=["content_vector"],
        track_total_hits=False,
    )
    hits = [{"score": h["_score"], **h["_source"]} for h in result["hits"]["hits"]]
    return {"query": a, "variant": variant, "hits": hits, "took_ms": result["took"]}


def autocomplete(prefix):
    prefix = prefix.strip()
    if len(prefix) < 3:
        return []
    q = {
        "bool": {
            "should": [
                {
                    "match": {
                        "title.autocomplete": {
                            "query": prefix,
                            "operator": "and",
                            "fuzziness": "AUTO",
                            "boost": 3,
                        }
                    }
                },
                {
                    "match": {
                        "title": {
                            "query": prefix,
                            "operator": "and",
                            "fuzziness": "AUTO",
                        }
                    }
                },
            ],
            "minimum_should_match": 1,
        }
    }
    hits = client().search(
        index=INDEX,
        query=q,
        size=10,
        source_includes=["id", "title"],
        sort=[{"_score": "desc"}, {"id": "asc"}],
    )["hits"]["hits"]
    return [h["_source"] for h in hits if h["_source"]["title"]]


def top_places():
    aggs = {
        "refs": {
            "nested": {"path": "georeferences"},
            "aggs": {
                "names": {
                    "terms": {
                        "field": "georeferences.text.lower",
                        "size": 10,
                        "order": {"docs": "desc"},
                    },
                    "aggs": {
                        "docs": {"reverse_nested": {}},
                        "point": {"geo_centroid": {"field": "georeferences.location"}},
                    },
                }
            },
        },
        "labels": {"terms": {"field": "places.lower", "size": 10}},
    }
    r = client().search(index=INDEX, size=0, aggs=aggs)["aggregations"]
    return {
        "georeferences": [
            {
                "name": b["key"],
                "documents": b["docs"]["doc_count"],
                "mentions": b["doc_count"],
                "location": b["point"].get("location"),
            }
            for b in r["refs"]["names"]["buckets"]
        ],
        "reuters_labels": [
            {"name": b["key"], "documents": b["doc_count"]}
            for b in r["labels"]["buckets"]
        ],
    }


def heatmap(precision=2):
    """Bonus of task 5c: article density per geohash cell (geohash_grid)."""
    aggs = {
        "grid": {
            "geohash_grid": {"field": "geopoint", "precision": precision, "size": 2000},
            "aggs": {"centre": {"geo_centroid": {"field": "geopoint"}}},
        }
    }
    r = client().search(index=INDEX, size=0, aggs=aggs)["aggregations"]["grid"]
    return {
        "precision": precision,
        "cells": [
            {
                "cell": b["key"],
                "documents": b["doc_count"],
                "location": b["centre"].get("location"),
            }
            for b in r["buckets"]
        ],
    }


def histogram(text="", temporal="", place="", reference="1987-10-20"):
    a = analyze(text, temporal, place, reference)
    filters = [
        {
            "range": {
                "date": {"gte": "1987-02-26T00:00:00", "lte": "1987-10-20T23:59:59"}
            }
        }
    ]
    if a["text"]:
        filters.append(lexical_query(a["text"]))
    if a["time_range"]:
        lo, hi = a["time_range"]
        filters.append(
            {"range": {"date": {"gte": lo + "T00:00:00", "lte": hi + "T23:59:59"}}}
        )
    if a["place"]:
        filters.append(
            {
                "geo_distance": {
                    "distance": f"{KM_SCALE}km",
                    "geopoint": a["place"]["location"],
                }
            }
        )
    aggs = {
        "days": {
            "date_histogram": {
                "field": "date",
                "calendar_interval": "1d",
                "min_doc_count": 0,
                "extended_bounds": {
                    "min": "1987-02-26T00:00:00",
                    "max": "1987-10-20T00:00:00",
                },
            }
        }
    }
    r = client().search(
        index=INDEX, size=0, query={"bool": {"filter": filters}}, aggs=aggs
    )["aggregations"]["days"]["buckets"]
    return {
        "query": a,
        "filter_policy": "lexical match, exact date interval, representative location within 500 km",
        "days": [{"date": b["key_as_string"][:10], "count": b["doc_count"]} for b in r],
    }
