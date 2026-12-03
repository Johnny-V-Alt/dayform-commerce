$ErrorActionPreference = 'Stop'
if ($PSScriptRoot.Length -gt 100) { throw 'Extract the package to a shorter writable path, then run setup again. Maximum package root path: 100 characters.' }
Set-Location -LiteralPath $PSScriptRoot
$app = Join-Path $PSScriptRoot 'outputs\local-oscar-shop'
$venv = Join-Path $PSScriptRoot 'work\.venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & (Join-Path $PSScriptRoot 'verify-package.ps1')
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    $arguments = @()
    if ($launcher) { $executable = $launcher.Source; $arguments = @('-3.11') } else {
        $launcher = Get-Command python.exe -ErrorAction SilentlyContinue
        if (-not $launcher) { throw 'Install Python 3.11 for Windows x64, then run 01-setup.cmd again.' }
        $executable = $launcher.Source
    }
    & $executable @arguments -c "import sys; assert sys.version_info[:2] == (3,11) and sys.maxsize > 2**32, 'Python 3.11 x64 is required'"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 x64 is required. Download it from python.org.' }
    & $executable @arguments -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the local Python environment.' }
}
& $python -m pip install --no-index --find-links (Join-Path $PSScriptRoot 'wheelhouse') --disable-pip-version-check -r (Join-Path $PSScriptRoot 'requirements-windows.txt')
if ($LASTEXITCODE -ne 0) { throw 'Offline dependency installation failed. Read the error above.' }
& $python -X utf8 (Join-Path $PSScriptRoot 'scripts\initialize_demo.py')
if ($LASTEXITCODE -ne 0) { throw 'Database/demo initialization failed. Existing data was not deleted.' }
Write-Output 'Setup complete. Run 02-start.cmd. Admin credentials: outputs\local-oscar-shop\data\local-admin.json'
