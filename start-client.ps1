$ErrorActionPreference = 'Stop'
$app = Join-Path $PSScriptRoot 'outputs\local-oscar-shop'
$marker = Join-Path $app 'data\handover-bootstrap.json'
if (-not (Test-Path -LiteralPath $marker)) { throw 'Run 01-setup.cmd first.' }
if ((Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).status -ne 'complete') { throw 'Setup is incomplete. Run 01-setup.cmd again.' }
# Only this launcher process is configured; no machine-wide environment changes.
$env:DJANGO_SETTINGS_MODULE = 'shop.settings_handover'
Remove-Item -LiteralPath 'Env:DJANGO_SECRET_KEY' -ErrorAction SilentlyContinue
$env:STOREFRONT_DATA_DIR = Join-Path $app 'data'
$env:STOREFRONT_CHECKOUT_MODE = 'demo'
$env:STOREFRONT_EMAIL_MODE = 'local'
$env:PAYPAL_ENVIRONMENT = 'sandbox'
foreach ($name in @('PAYPAL_CLIENT_ID','PAYPAL_CLIENT_SECRET','PAYPAL_WEBHOOK_ID','PAYPAL_MERCHANT_ID','EASYPOST_API_KEY','STOREFRONT_SMTP_HOST','STOREFRONT_SMTP_USER','STOREFRONT_SMTP_PASSWORD')) { Set-Item -LiteralPath ('Env:' + $name) -Value '' }
Set-Location -LiteralPath $app
& (Join-Path $app 'start.ps1')
