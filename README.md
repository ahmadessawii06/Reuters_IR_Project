## Windows Setup and Run

### Requirements

- Windows
- Git
- Internet connection for initial downloads
- Elasticsearch 8.17.4 (Windows ZIP)

### Get the Reuters dataset

The repository excludes local datasets. Before running the parser or tests,
copy the course-provided archive to `data/data-project-IR.zip`.
Ask a teammate or use the course download if it is not already on your computer.
Keep the ZIP intact. See `data/README.md` for the expected layout.

Check the file from PowerShell

```powershell
Test-Path .\data\data-project-IR.zip
```

The result should be `True`. The setup script installs dependencies and models;
it does not download the course dataset.

### 1. Install Python and dependencies

Run from the project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

This prepares Python 3.12.10, the virtual environment,
dependencies and NLP models.

### 2. Install Elasticsearch

Download Elasticsearch 8.17.4 Windows ZIP:

https://www.elastic.co/downloads/past-releases/elasticsearch-8-17-4

Extract the ZIP inside the project root.

Expected path:

elasticsearch-8.17.4\bin\elasticsearch.bat

### 3. Start Elasticsearch

In Terminal 1:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-elasticsearch.ps1 -EsHome ".\elasticsearch-8.17.4"
```

Keep this terminal open.

### 4. Verify Elasticsearch

In Terminal 2:

```powershell
Invoke-RestMethod http://127.0.0.1:9200
```

### 5. Prepare the project

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

For the first run:

```powershell
python -m ir.parser
python -m pytest -q
python -m ir.indexer
```

Indexing may take time.

Verify the document count:

```powershell
Invoke-RestMethod http://127.0.0.1:9200/reuters21578/_count
```

Expected count: 21578.

### 6. Start the website

```powershell
python -m uvicorn ir.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000

### Subsequent runs

Start Elasticsearch, activate the environment,
and start Uvicorn.

Repeat indexing only if the index is missing or needs rebuilding.
