$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '../../work/.venv/Scripts/python.exe'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath 'deploy/.staging/prepared.json')) {
        & $python -X utf8 deploy/prepare_staging.py
        if ($LASTEXITCODE -ne 0) { throw 'Staging preparation failed.' }
    }
    & $python -X utf8 deploy/staging.py start
} finally { Pop-Location }
