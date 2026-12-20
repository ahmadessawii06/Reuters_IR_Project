# Smart Spatio-Temporal Document Retrieval (Reuters-21578)

Search engine over the Reuters-21578 news collection (21,578 articles, Feb-Oct 1987).
It combines Elasticsearch BM25, semantic vectors, and date/place understanding:
dates and places are extracted from the articles and from the query, and used for ranking.

Team: Ahmad, Waseem, Mojahed.

## Quick start (Windows PowerShell)

Requirements: Windows, Git, internet for the first run, at least 10 GB free disk space
(Elasticsearch stops allocating shards when the disk is almost full).

**Important:** keep the project in a short English path that is not inside OneDrive,
for example `C:\IR\Reuters_IR_Project`. Elasticsearch failed to start from a OneDrive folder
whose path contained Arabic letters.

1. Put the course archive at `data\data-project-IR.zip` (keep it zipped).
2. From the project root:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1
```

`run.ps1` does everything: installs Python and dependencies (first time), downloads
and starts Elasticsearch 8.17.4, parses the data, runs the tests, indexes the
21,578 documents, and starts the website at http://127.0.0.1:8000.

Individual steps:

| Command | What it does |
|---|---|
| `.\run.ps1 setup` | Python 3.12 venv, dependencies, spaCy and embedding models |
| `.\run.ps1 es` | Download (first time) and start Elasticsearch on port 9200 |
| `.\run.ps1 index` | Parse, test, and index (skipped if the index is complete; `-Force` to rebuild) |
| `.\run.ps1 api` | Start the website and API on port 8000 |
| `.\run.ps1 stop` | Stop Elasticsearch |

Check the index: `Invoke-RestMethod http://127.0.0.1:9200/reuters21578/_count` (expected 21578).

## Method

- **Parsing** (`ir/parser.py`): SGML files to JSON documents (title, body, dateline, PLACES, topics, authors).
- **Dates** (`ir/temporal.py`): regex plus spaCy DATE entities, resolved against the publication date
  (e.g. "last week", "March 5").
- **Places** (`ir/geo.py`): spaCy entities matched against an offline GeoNames gazetteer, with
  ambiguity handling (e.g. Salvador, Georgia). Documents get a `geopoint` (dateline, country centroid, or body).
- **Index** (`mapping.json`, `ir/indexer.py`): strict mapping, BM25 text fields, 384-d embeddings
  (`all-MiniLM-L6-v2`), date ranges, geo points.
- **Ranking** (`ir/search.py`), via `script_score`: lexical (saturated BM25) + semantic (cosine) +
  temporal (Gaussian decay from the query interval) + spatial (Gaussian decay on distance).
  Weights are normalised over the signals that are active in the query.
  Variants: A = BM25, B = BM25 + semantic, C = BM25 + time + place, D = all four.
- **Website/API** (`ir/api.py`, `web/index.html`): search, autocomplete, place statistics, timeline.

## Evaluation

Results and judgments are in `evaluation/`.

```powershell
python -m ir.evaluate extract-prepare   # geo metrics + temporal annotation sample
python -m ir.evaluate temporal-score    # after filling outputs\temporal_gold.json
python -m ir.evaluate train-pool        # pools for the training queries
python -m ir.judge_export train         # adds text columns to outputs\train_judgments.csv
python -m ir.evaluate train-score       # picks weights, writes outputs\chosen_weights.json
python -m ir.evaluate test-pool
python -m ir.judge_export test
python -m ir.evaluate test-score        # variants A-D on the test queries
python -m ir.evaluate demo              # writes outputs\demo_results.json
```

Judgments use graded relevance 0/1/2 (2 = text, time and place all match).
Metrics: P@10 (relevant = grade >= 1), pooled MAP@20, nDCG@10.

Note on the collection: it has no documents in May, July, August or September 1987
(see the report), so queries were chosen from months that exist.

## Tests

```powershell
python -m pytest -q
$env:IR_LIVE_TESTS = "1"; python -m pytest tests\test_live_search.py   # needs Elasticsearch running
```

## Faster start with the pre-computed enrichment (optional)

Enrichment (NER, geocoding, embeddings) takes about an hour. If you already have the file
`outputs\enriched.jsonl` (about 213 MB, too large for GitHub), copy it into the project's
`outputs` folder and run these commands, each on its own line:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1 setup
.\run.ps1 es
.\.venv\Scripts\Activate.ps1
python -m ir.indexer --reuse-enriched
.\run.ps1 api
```

Without the file, `.\run.ps1` builds everything from the raw data (slower).

## AI assistance

Claude (Anthropic) was used for code review, the operational scripts, and first-pass relevance
judgments and temporal annotations. The team reviewed this output; see the report for details.
