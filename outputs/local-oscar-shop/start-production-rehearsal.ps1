$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '../../work/.venv/Scripts/python.exe'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath 'deploy/.runtime/prepared.json')) {
        & $python -X utf8 deploy/setup_runtime.py
        if ($LASTEXITCODE -ne 0) { throw 'Runtime setup failed.' }
        & $python -X utf8 deploy/prepare_rehearsal.py
        if ($LASTEXITCODE -ne 0) { throw 'Rehearsal preparation failed.' }
    }
    & $python -X utf8 deploy/rehearsal.py supervise
} finally { Pop-Location }
