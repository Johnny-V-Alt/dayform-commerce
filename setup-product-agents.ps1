$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'work\.venv\Scripts\python.exe'
$app = Join-Path $PSScriptRoot 'outputs\local-oscar-shop'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run 01-setup.cmd first.' }
$env:DJANGO_SETTINGS_MODULE = 'shop.settings_handover'
$env:STOREFRONT_DATA_DIR = Join-Path $app 'data'
$env:DO_NOT_TRACK = 'true'
& $python -m pip install -r (Join-Path $app 'requirements-agents.txt')
if ($LASTEXITCODE -ne 0) { throw 'Optional Agent dependency installation failed.' }
& $python (Join-Path $app 'manage.py') migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Agent migration failed.' }
$example = Join-Path $app 'product-agents.env.example'
$config = Join-Path $app 'data\product-agents.env'
if (-not (Test-Path -LiteralPath $config)) { Copy-Item -LiteralPath $example -Destination $config }
Write-Output 'Agent setup complete. Configure data/product-agents.env locally; do not send keys in chat. Then run start-product-agents.ps1 and open /dashboard/product-agents/.'
