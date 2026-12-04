$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'work\.venv\Scripts\python.exe'
$app = Join-Path $PSScriptRoot 'outputs\local-oscar-shop'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run 01-setup.cmd and setup-product-agents.ps1 first.' }
$env:DJANGO_SETTINGS_MODULE = 'shop.settings_handover'
$env:STOREFRONT_DATA_DIR = Join-Path $app 'data'
$env:DO_NOT_TRACK = 'true'
$env:LITELLM_LOCAL_MODEL_COST_MAP = 'True'
& $python -X utf8 (Join-Path $app 'manage.py') run_product_agent_worker
if ($LASTEXITCODE -ne 0) { throw 'Product Agent worker stopped with an error.' }
