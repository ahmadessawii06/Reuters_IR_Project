<div align="center">

|     Articles     |       Date range       |   Signals   |    Embedding    | Test queries |     Date F1     |  Best nDCG@10  |
| :--------------: | :---------------------: | :---------: | :-------------: | :----------: | :-------------: | :-------------: |
| **21,578** | **Feb–Oct 1987** | **4** | **384-d** | **15** | **0.798** | **0.707** |

---

## 🎯 The Problem

A keyword engine matches words only. It cannot answer *“oil prices OPEC, last week of March 1987, near the Persian Gulf”*, because it ignores the **date** and the **place**.

Ask the Wire understands all three parts of a query and ranks articles by them together.

---

## 🖥️ The Interface

Three boxes: **What**, **When**, **Where**. A date or a place alone works too.

<img src="docs/images/interface.png" alt="Ask the Wire search page" width="100%">

---

## 📊 Dataset

|                         |                                                                  |
| ----------------------- | ---------------------------------------------------------------- |
| Collection              | Reuters-21578, 22 SGML files, latin-1 encoding                   |
| Articles                | 21,578 (all unique)                                              |
| Empty body              | 1,799 (kept in the index)                                        |
| Months with no articles | May, July, August, September (February has only the 26th)        |
| Place of an article     | dateline 84.6% · PLACES centroid 4.0% · body 2.2% · none 9.1% |

> 🔎 Month gaps were recounted from the raw files, so test queries use months that exist.

---

## ✨ Key Features

- 🔤 **Hybrid ranking:** BM25 + meaning + time decay + place decay in one score.
- 🕒 **Time:** finds dates in text and queries (“last week”) and resolves them to real dates.
- 📍 **Place:** spaCy entities matched to an offline GeoNames gazetteer, with ambiguity handling.
- ⌨️ **Autocomplete:** typo-tolerant, so `cocao` still finds BAHIA COCOA REVIEW.
- 📈 **Analytics:** timeline of matching articles, and top places versus the Reuters tags.
- ♻️ **Reproducible:** one script builds everything.

---

## ⚙️ How It Works

```
SGML files → Parse → Enrich (dates, places, vectors) → Elasticsearch → FastAPI search → Web page
```

| Stage                | File                               | Owner   |
| -------------------- | ---------------------------------- | ------- |
| Parse                | `ir/parser.py`                   | Ahmad   |
| Dates                | `ir/temporal.py`                 | Ahmad   |
| Places               | `ir/geo.py`                      | Ahmad   |
| Mapping and settings | `mapping.json`, `ir/config.py` | Waseem  |
| Indexing             | `ir/indexer.py`                  | Waseem  |
| Search and ranking   | `ir/search.py`                   | Mojahed |
| API and website      | `ir/api.py`, `web/`            | Mojahed |

The same extractors run on the **articles** when indexing and on the **query** when searching.

### Ranking

```
score = wL·BM25/(BM25+5) + wS·(cos+1)/2 + wT·exp(-½(Δdays/3)²) + wG·exp(-½(Δkm/250)²)
```

Weights are re-normalised over the signals the query actually uses. Final weights (set W6): **0.40 / 0.30 / 0.15 / 0.15**, time scale 3 days, place scale 250 km.

Variants evaluated: **A** BM25 · **B** + semantic · **C** + time and place · **D** all four.

---

## 🏆 Results

15 test queries, graded relevance 0/1/2.

| Variant                 |      P@10      |     nDCG@10     |     MAP@20     |
| ----------------------- | :-------------: | :-------------: | :-------------: |
| A — BM25               |      0.653      |      0.485      |      0.377      |
| B — + semantic         | **0.747** |      0.605      | **0.507** |
| C — + time, place      |      0.580      |      0.594      |      0.343      |
| **D — all four** |      0.707      | **0.707** |      0.396      |

| Extraction                      | Score |
| ------------------------------- | :---: |
| Date detection F1 (50 articles) | 0.798 |
| Date normalisation F1           | 0.728 |
| Place F1 (500 articles)         | 0.558 |

### 🤔 Why isn’t D best everywhere?

D has the best nDCG@10 and B has the best P@10 and MAP. Time and place improve the top of the ranking, but B, C and D score every document, so an article with none of the query words can still be returned. Without Q5 (no text part) D still leads: 0.686 against 0.520.

---

## 🚀 Getting Started

**Requirements:** Windows, Git, internet for the first run, 10 GB free disk.

```powershell
git clone https://github.com/ahmadessawii06/Reuters_IR_Project.git
cd Reuters_IR_Project
# put the course archive at data\data-project-IR.zip (keep it zipped)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1
```

`run.ps1` installs dependencies, starts Elasticsearch 8.17.4, parses the data, runs the tests, indexes 21,578 documents and starts the website at **http://127.0.0.1:8000**.

| Command             | What it does                                          |
| ------------------- | ----------------------------------------------------- |
| `.\run.ps1 setup` | Python venv, dependencies, spaCy and embedding models |
| `.\run.ps1 es`    | Download and start Elasticsearch on port 9200         |
| `.\run.ps1 index` | Parse, test and index (`-Force` to rebuild)         |
| `.\run.ps1 api`   | Start the website and API on port 8000                |
| `.\run.ps1 stop`  | Stop Elasticsearch                                    |

Check the index: `Invoke-RestMethod http://127.0.0.1:9200/reuters21578/_count` → `21578`

> ⏱️ Enrichment takes about an hour. Copy `outputs\enriched.jsonl` from a teammate and run `python -m ir.indexer --reuse-enriched` to skip it.

---

## 📁 Project Structure

```
Reuters_IR_Project/
├── ir/
│   ├── parser.py        # SGML to documents
│   ├── temporal.py      # dates in text and queries
│   ├── geo.py           # places and geopoint
│   ├── config.py        # settings
│   ├── indexer.py       # build the index
│   ├── search.py        # ranking and analytics
│   ├── api.py           # FastAPI endpoints
│   ├── evaluate.py      # metrics and evaluation
│   └── judge_export.py  # judgment sheets
├── mapping.json         # strict Elasticsearch mapping
├── web/                 # search page
├── tests/               # unit and live tests
├── evaluation/          # judgments, runs, metrics
├── run.ps1 · setup.ps1  # one-command setup
└── requirements*.txt
```

---

## ⚠️ Limitations

- Only 15 test and 3 training queries, no significance test: numbers are descriptive.
- Grades and date annotations were AI-drafted, then reviewed by us. No double annotation.
- Extracted dates are stored and shown, but ranking uses the publication date only.
- The timeline uses a hard 500 km place filter, so some queries give an empty timeline.
- Place recall is 0.482: Reuters tags name countries, datelines name cities.
- Embeddings read about 256 word pieces, so the end of long articles (≈12%) is not seen.

**Next:** require a text match first, then boost by time and place; entity linking for ambiguous place names.

---

## 🤖 AI Assistance

Claude (Anthropic) helped write and review code, write the operational scripts, and draft first-pass relevance judgments and date annotations. The team reviewed all of it and can explain every module.

---

## 👥 Meet the Developers

|                             | Role                        | GitHub                                                | Branch              |
| --------------------------- | --------------------------- | ----------------------------------------------------- | ------------------- |
| **Ahmad Essawii**     | Team leader · data and NLP | [@ahmadessawii06](https://github.com/ahmadessawii06)   | `ahmad/data-nlp`  |
| **Waseem Ibrahim**    | Index and mapping           | [@wwaseemmohammed](https://github.com/wwaseemmohammed) | `waseem/indexing` |
| **Mojahed Al-kayyal** | Search, API and web         | [@mojahedkayyal](https://github.com/mojahedkayyal)     | `mojahed/search`  |

---

## 🌱 Help Ask the Wire Grow

Found Ask the Wire useful? A ⭐ helps others discover it and tells us to keep building.

- ⭐ [Star the repo](https://github.com/ahmadessawii06/Reuters_IR_Project)
- 🐛 [Report a bug or suggest a feature](https://github.com/ahmadessawii06/Reuters_IR_Project/issues)
- 🔧 [Open a pull request](https://github.com/ahmadessawii06/Reuters_IR_Project/pulls)

*Ask a question. Find the date. Find the place.*

<div align="center">
