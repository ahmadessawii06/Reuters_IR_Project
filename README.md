# Reuters archive — Smart Spatio-Temporal Document Retrieval

Information Retrieval course project, Fall 2026–2027. Python + Elasticsearch 8.17 + spaCy + Sentence Transformers. Source: **Reuters-21578, Distribution 1.0** (research/teaching only; original archive and license/readme are in `data/`). The system returns ranked news articles, not an LLM-generated answer.

## Delivery status

The implementation, dataset, mapping, API, browser UI, evaluation scripts and documentation drafts are included. Verify the complete index and run human-judged evaluation before submission. Report only measured results and disclose AI assistance as required by the course handout.

## 1. Windows setup (native Elasticsearch, no containers)

Install Git and download [Elasticsearch 8.17.4 for Windows (ZIP)](https://www.elastic.co/downloads/past-releases/elasticsearch-8-17-4). Extract it so that `$HOME\elasticsearch-8.17.4\bin\elasticsearch.bat` exists. Elasticsearch includes its own JDK. Keep several GB of free disk space and sufficient RAM. Internet is needed for initial downloads and optional map tiles.

From the repository root in PowerShell, run the existing setup script once:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

This installs Python 3.12.10 using uv, creates `.venv`, installs dependencies using `requirements-lock.txt`, and checks the NLP and embedding models. Keep `.python-version`, `requirements.txt` and the lock file in the repository. Ensure `data/data-project-IR.zip` exists.

In terminal 1 (repository root), start Elasticsearch and leave it running:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-elasticsearch.ps1
```

For a different installation directory, append `-EsHome 'D:\elasticsearch-8.17.4'` to that command. The script uses a 1 GB JVM heap and binds only to loopback. Security is disabled for local demonstration only; never expose this instance publicly. Stop any existing Elasticsearch instance using port 9200 before starting it. Check readiness at http://127.0.0.1:9200 or run `Invoke-RestMethod http://127.0.0.1:9200` in another terminal.

In terminal 2 (repository root), activate the Python environment:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Alternatively, use `.\.venv\Scripts\python.exe` in place of `python` in the commands below. Full enrichment can take considerable time on CPU. GeoNamesCache is an offline subset, not a complete street-level gazetteer.

## 2. Parse, test, and build

```sh
python -m ir.parser
python -m pytest -q
# Optional destructive smoke run, creates a 100-document index:
python -m ir.indexer --limit 100
# Full build: replaces the smoke index with all articles:
python -m ir.indexer
# If enrichment completed but Elasticsearch failed, reuse the full cached file:
# python -m ir.indexer --reuse-enriched
# If you only want to run NLP first:
# python -m ir.indexer --enrich-only
```

Parser output: `outputs/parsed.jsonl`, `outputs/parser_stats.json`. Enrichment output: `outputs/enriched.jsonl`, `geo_cache.json`, `enrichment_stats.json`. Bulk indexing uses 500-document batches and reports `index_stats.json`, `index_failures.jsonl`, and `analyze.json`. **Indexing deletes/recreates the configured index**, so do not point it at an unrelated Elasticsearch index. Verify count = 21,578 and failed = 0 before evaluation. A smoke index is not suitable for final evaluation. If interrupted during enrichment, rerun; only complete enrichment is moved to the final file.

Observed parsing results (actual full-corpus run): 22 files; 21,578 unique IDs; missing source title 737, body 2,535, dateline 2,535; after UNPROC recovery 1,799 documents lack content. One source timestamp (ID 17192) contains `605:12:19.12`, so it is retained as 1987-03-31 at midnight and flagged `publication_day_only`, rather than inventing a time. The date bounds are 1987-02-26 to 1987-10-20. See `outputs/parser_stats.json` and `outputs/test_results.txt`.

Check the index in PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:9200/reuters21578/_count
```

If the count is 21,578 and the index is current, skip rebuilding on subsequent launches. An index from a previous container installation is not automatically available to native Elasticsearch; rebuild from the dataset or a verified complete enriched file. Never use a partial enrichment file for final evaluation.

## 3. Launch the demo

```sh
python -m uvicorn ir.api:app --host 127.0.0.1 --port 8000
```

For subsequent sessions, start Elasticsearch in terminal 1, activate the environment in terminal 2, and run the Uvicorn command above. Setup and indexing are not required every time.

Open **http://127.0.0.1:8000**. The interactive API documentation is at http://127.0.0.1:8000/docs. Type `co`, `coc`, `cocao`, `opec oil`; select Q1–Q5 or enter any combination of text, date expression, place. Switch A/B/C/D to compare ranking. Use Top places for the map and two count tables; Timeline plots days across the full corpus. Map tiles/Leaflet CDN need internet; if unavailable, the UI falls back to geographic coordinate listings. Results are escaped as text in the browser.

| Endpoint | Parameters | Task |
|---|---|---|
| `/autocomplete` | `q` | 5a |
| `/search` | `text`, `temporal`, `place`, `variant`, `size`, `reference` | 5b |
| `/analytics/places` | none | 5c |
| `/analytics/timeline` | optional `text`, `temporal`, `place`, `reference` | 5d |
| `/health` | none | count |

Relative query dates use 1987-10-20 by default (corpus end); override `reference=1987-03-31` through the API. Article expressions always use the article date. The timeline applies a lexical match, hard date interval and 500 km location radius when supplied, unlike the soft ranking decay; explain this interpretation in your report. `ES_URL`, `IR_INDEX`, and `IR_NLP_MODEL` environment variables can override defaults.

## 4. Evaluate — actual human judgments required

Run with the complete index and full enrichment file. Do not fabricate grades or use automatically generated relevance labels as human judgments.

```sh
python -m ir.evaluate extract-prepare
# Complete outputs/temporal_gold.json (50 articles; gold=[] only if no expression).
python -m ir.evaluate temporal-score
python -m ir.evaluate train-pool
# Read train_pool_articles.json and fill every grade in train_judgments.csv.
python -m ir.evaluate train-score
python -m ir.evaluate test-pool
# Read test_pool_articles.json and fill every grade in test_judgments.csv.
python -m ir.evaluate test-score
python -m ir.evaluate demo
```

- **Geography:** 500 randomly selected articles with nonempty Reuters PLACES labels, seed 42. Country predictions come from extracted entities only, not the fallback geopoint or editorial labels. `geo_metrics.json` reports micro precision/recall/F1; unknown labels count as misses. Historical labels are approximated using present-day country codes (e.g. USSR→RU, Czechoslovakia→CZ); disclose the limitation. Reuters labels are not exhaustive mention annotations.
- **Time:** annotate every distinct surface expression with inclusive ISO start `value` and `end` (e.g. `{ "text": "the week ended February 22", "value": "1987-02-16", "end": "1987-02-22" }`). Use the publication date. Keep `gold: null` until reviewed; no-expression documents use `[]`. The script refuses incomplete annotations, compares distinct surfaces, and reports both detection and correct normalization.
- **Training:** three training queries separate from the 15 tests. Pool top 20 from seven preset weight/scale candidates. For each query/document pair, assign 0 (not relevant), 1 (partly relevant), 2 (fully relevant to all supplied fields). The candidate with greatest mean nDCG@10 is saved in `chosen_weights.json`; it is then frozen for test evaluation. Keep your rationale in the report. Initial default weights = .40/.30/.15/.15; 7 days and 500 km.
- **Test:** 15 tuples including Q1–Q5, pool top 20 from A, B, C and D. Judge each unique article once per query. Grades 1 and 2 count as relevant for binary measures. `test_metrics.json` reports P@10, pooled MAP@20 and nDCG@10, plus per-query scores. The AP denominator is the number of relevant articles in the pooled judgments, and retrieval is truncated at 20; this is an explicitly pooled approximation to collection-wide MAP. Do not tune on test data. Analyze three real failures and compare D vs A.
- **Demo:** `demo_results.json` exports required autocomplete examples, Q1–Q5 results for all variants, top places, whole and filtered timelines. Copy observed analyzer outputs, tables, top-ten results and screenshots to the draft report and slides.

## 5. Implementation decisions and file map

| File | Purpose |
|---|---|
| `ir/parser.py` | Latin-1 SGML blocks; cleaning, IDs, authors, missing fields |
| `ir/temporal.py` | spaCy DATE + rules + dateparser; inclusive date intervals |
| `ir/geo.py` | spaCy GPE/LOC/FAC; offline GeoNames + CountryInfo; context-aware matching/cache |
| `mapping.json` | explicit analyzers, nested objects, dates, geo points, 384-D vectors |
| `ir/indexer.py` | batched NLP and embeddings, repeatable bulk indexing |
| `ir/search.py` | autocomplete, exact four-signal ranking, nested/reverse-nested and timeline aggregations |
| `ir/api.py`, `web/index.html` | FastAPI and web interface |
| `ir/evaluate.py` | samples, pooling, training, metrics, demo export |
| `tests/test_core.py` | local unit and API-contract tests; no live ES dependency |
| `docs/` | report and presentation drafts, Arabic walkthrough |

Ranking D = weighted sum of BM25 / (BM25 + 5), (cosine + 1)/2, Gaussian time closeness and Gaussian spatial closeness (great-circle distance). The four values are approximately on a common scale; weights are re-normalized across available query signals. A is raw BM25; B is lexical+semantic; C is lexical+time+place. For a missing text, A has no lexical evidence and ties by ID; B also has no semantic evidence. Missing representative locations contribute zero when the query has a spatial signal. The date interval midpoint is the decay center; scale is sigma. The exact Elasticsearch script_score scans all root documents for B/C/D, an intentional small-collection choice instead of ANN candidate filtering. The same embedding model and preprocessing are used for documents and query. Long article text can be truncated by the model, which should be discussed as a limitation. The publication date and representative geopoint provide decay (nested signals are optional in the handout).

Geopoint order: dateline city → most frequent body entity → first editorial country centroid → null. Gazetteer ambiguity uses explicit country mentions, city exact-name match, population, and special handling for Georgia and Salvador; unmatched entities are omitted. Offline country and regional centroids are approximations. Historical country boundaries are not reconstructed. Dates with year/month precision are ranges; early/mid/late are approximated to day 5/15/25. Unrecognized expressions are omitted. No claimed perfect extraction.

## 6. Git and submission checklist

Create a private team Git repository: `git init`, `git add .`, `git commit -m "Implement Reuters IR project"`; add the remote according to your team's policy. The raw data is supplied for teaching; check its redistribution license before publishing a public repository. Do not commit giant derived files or publish another team's code. Complete the human evaluation and contribution section, verify all 21,578 articles indexed, add actual result tables and screenshots, rehearse the live demo, disclose AI assistance, then submit the repository, mapping JSON, final 8–12 page report, and 10-minute slides. The drafts in this package are not final experimental evidence.

## References

- Course project handout, Hamed Abdelhaq, 29 November 2026; Week 10 RAG/vector database slides.
- Reuters-21578, Distribution 1.0 (David D. Lewis; original README in supplied archive).
- Elasticsearch documentation: https://www.elastic.co/guide/en/elasticsearch/reference/8.17/index.html
- spaCy: https://spacy.io/ ; dateparser: https://dateparser.readthedocs.io/
- Sentence Transformers: https://www.sbert.net/ ; model: https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2
- GeoNames: https://www.geonames.org/ ; geonamescache: https://pypi.org/project/geonamescache/ ; CountryInfo: https://pypi.org/project/countryinfo/
- FastAPI: https://fastapi.tiangolo.com/ ; Leaflet: https://leafletjs.com/ ; map data © OpenStreetMap contributors.
