$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '../../work/.venv/Scripts/python.exe'
Push-Location $PSScriptRoot
try {
    & $python -X utf8 deploy/rehearsal.py stop
    if ($LASTEXITCODE -ne 0) { throw 'Inspect deploy/.runtime/logs before retrying.' }
} finally { Pop-Location }
