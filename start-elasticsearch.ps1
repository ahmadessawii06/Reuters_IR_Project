param([string]$EsHome = (Join-Path $HOME 'elasticsearch-8.17.4'))
$ErrorActionPreference = 'Stop'
$launcher = Join-Path $EsHome 'bin\elasticsearch.bat'
if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Elasticsearch not found at $EsHome. Extract the Windows ZIP there or pass -EsHome with the correct directory."
}
$env:ES_JAVA_OPTS = '-Xms1g -Xmx1g'
Push-Location -LiteralPath $EsHome
try {
    & $launcher '-Ediscovery.type=single-node' '-Expack.security.enabled=false' '-Enetwork.host=127.0.0.1' '-Ehttp.port=9200'
    if ($LASTEXITCODE -ne 0) { throw "Elasticsearch exited with code $LASTEXITCODE." }
} finally { Pop-Location }
