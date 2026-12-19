# One entry point for the whole project (Windows PowerShell).
#   .\run.ps1            -> setup + Elasticsearch + index (if needed) + website
#   .\run.ps1 setup      -> Python venv, packages, NLP models only
#   .\run.ps1 es         -> download (first time) and start Elasticsearch only
#   .\run.ps1 index      -> parse, test, enrich and index (add -Force to rebuild)
#   .\run.ps1 api        -> start the website at http://127.0.0.1:8000
#   .\run.ps1 stop       -> stop the Elasticsearch started by this script
param(
    [ValidateSet('all', 'setup', 'es', 'index', 'api', 'stop')]
    [string]$Action = 'all',
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'

$EsVersion = '8.17.4'
$EsHome = Join-Path $PSScriptRoot "elasticsearch-$EsVersion"
$EsUrl = "https://artifacts.elastic.co/downloads/elasticsearch/elasticsearch-$EsVersion-windows-x86_64.zip"
$EsPidFile = Join-Path $PSScriptRoot '.es.pid'
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Expected = 21578

function Step($text) { Write-Host "`n=== $text ===" -ForegroundColor Cyan }

function Test-Es {
    try { Invoke-RestMethod 'http://127.0.0.1:9200' -TimeoutSec 3 | Out-Null; return $true }
    catch { return $false }
}

function Invoke-Setup {
    Step 'Python environment and NLP models (setup.ps1)'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'setup.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'setup.ps1 failed.' }
}

function Start-Es {
    Step 'Elasticsearch'
    if (Test-Es) { Write-Host 'Elasticsearch is already running.'; return }

    if (-not (Test-Path -LiteralPath (Join-Path $EsHome 'bin\elasticsearch.bat'))) {
        $zip = Join-Path $PSScriptRoot "elasticsearch-$EsVersion.zip"
        Write-Host "Downloading Elasticsearch $EsVersion (about 600 MB, first time only)..."
        $ProgressPreference = 'SilentlyContinue'   # progress bar makes the download very slow
        Invoke-WebRequest -UseBasicParsing -Uri $EsUrl -OutFile $zip
        Write-Host 'Extracting...'
        Expand-Archive -LiteralPath $zip -DestinationPath $PSScriptRoot -Force
        Remove-Item -LiteralPath $zip
    }

    $env:ES_JAVA_OPTS = '-Xms1g -Xmx1g'
    $p = Start-Process -FilePath (Join-Path $EsHome 'bin\elasticsearch.bat') `
        -ArgumentList '-Ediscovery.type=single-node', '-Expack.security.enabled=false',
                      '-Enetwork.host=127.0.0.1', '-Ehttp.port=9200' `
        -WorkingDirectory $EsHome -WindowStyle Minimized -PassThru
    $p.Id | Set-Content -LiteralPath $EsPidFile

    Write-Host 'Waiting for Elasticsearch to answer (up to 3 minutes)...'
    for ($i = 0; $i -lt 90; $i++) {
        if (Test-Es) { Write-Host 'Elasticsearch is ready.' -ForegroundColor Green; return }
        Start-Sleep -Seconds 2
    }
    throw 'Elasticsearch did not start. Run .\run.ps1 stop, then try again.'
}

function Stop-Es {
    Step 'Stopping Elasticsearch'
    if (Test-Path -LiteralPath $EsPidFile) {
        $id = [int](Get-Content -LiteralPath $EsPidFile)
        # taskkill /T also stops the Java process started by the .bat file
        & taskkill.exe /PID $id /T /F | Out-Null
        Remove-Item -LiteralPath $EsPidFile
        Write-Host 'Stopped.'
    } else { Write-Host 'No Elasticsearch started by this script.' }
}

function Get-IndexCount {
    try { return [int](Invoke-RestMethod 'http://127.0.0.1:9200/reuters21578/_count').count }
    catch { return 0 }
}

function Invoke-Index {
    Step 'Parse, test and index'
    if (-not (Test-Path -LiteralPath $Python)) { throw 'Run .\run.ps1 setup first.' }
    if (-not (Test-Path -LiteralPath 'data\data-project-IR.zip')) { throw 'Missing data\data-project-IR.zip' }
    if (-not (Test-Es)) { Start-Es }
    if (-not $Force -and (Get-IndexCount) -eq $Expected) {
        Write-Host "Index already holds $Expected articles. Use -Force to rebuild."; return
    }
    & $Python -m ir.parser;      if ($LASTEXITCODE -ne 0) { throw 'Parser failed.' }
    & $Python -m pytest -q;      if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & $Python -m ir.indexer;     if ($LASTEXITCODE -ne 0) { throw 'Indexer failed.' }
    Write-Host "Documents in index: $(Get-IndexCount)" -ForegroundColor Green
}

function Start-Api {
    Step 'Website at http://127.0.0.1:8000  (Ctrl+C to stop)'
    if (-not (Test-Es)) { Start-Es }
    & $Python -m uvicorn ir.api:app --host 127.0.0.1 --port 8000
}

switch ($Action) {
    'setup' { Invoke-Setup }
    'es'    { Start-Es }
    'index' { Invoke-Index }
    'api'   { Start-Api }
    'stop'  { Stop-Es }
    'all'   {
        if (-not (Test-Path -LiteralPath $Python)) { Invoke-Setup }
        Start-Es
        Invoke-Index
        Start-Api
    }
}
