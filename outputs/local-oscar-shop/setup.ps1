$ErrorActionPreference = 'Stop'
$workspace = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$environment = Join-Path $workspace 'work\.venv'
$python = Join-Path $environment 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    py -3.11 -m venv $environment
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 is required.' }
}
& $python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
$mailpit = Join-Path $workspace 'work\tools\mailpit\mailpit.exe'
if (-not (Test-Path -LiteralPath $mailpit)) {
    & $python (Join-Path $PSScriptRoot 'install_mail_dependencies.py')
    if ($LASTEXITCODE -ne 0) { throw 'Mailpit installation or checksum verification failed.' }
}
& $python (Join-Path $PSScriptRoot 'manage.py') migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }
& $python (Join-Path $PSScriptRoot 'manage.py') seed_demo
if ($LASTEXITCODE -ne 0) { throw 'Demo initialization failed.' }
& $python (Join-Path $PSScriptRoot 'manage.py') prepare_checkout_demo
if ($LASTEXITCODE -ne 0) { throw 'Checkout demo initialization failed.' }
& $python (Join-Path $PSScriptRoot 'manage.py') update_index catalogue
if ($LASTEXITCODE -ne 0) { throw 'Search index initialization failed.' }
& $python (Join-Path $PSScriptRoot 'manage.py') check
if ($LASTEXITCODE -ne 0) { throw 'Django check failed.' }
Write-Output 'Setup complete. Run start.ps1 to start the shop.'
