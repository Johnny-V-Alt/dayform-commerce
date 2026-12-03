$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '../../work/.venv/Scripts/python.exe'
Push-Location $PSScriptRoot
try { & $python -X utf8 deploy/staging.py stop } finally { Pop-Location }
