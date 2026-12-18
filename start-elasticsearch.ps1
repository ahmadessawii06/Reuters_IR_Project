param(
    [string]$EsHome = (Join-Path $HOME 'elasticsearch-8.17.4')
)

$ErrorActionPreference = 'Stop'

# Find the Elasticsearch folder
$EsHome = (Resolve-Path -LiteralPath $EsHome).Path

# Find the Windows launcher
$launcher = Join-Path $EsHome 'bin\elasticsearch.bat'

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Elasticsearch not found: $launcher"
}

# Allocate memory for Elasticsearch
$env:ES_JAVA_OPTS = '-Xms1g -Xmx1g'

# Start Elasticsearch locally
Push-Location -LiteralPath $EsHome
try {
    & $launcher '-Ediscovery.type=single-node' `
        '-Expack.security.enabled=false' `
        '-Enetwork.host=127.0.0.1' `
        '-Ehttp.port=9200'

    if ($LASTEXITCODE -ne 0) {
        throw "Elasticsearch exited with code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}