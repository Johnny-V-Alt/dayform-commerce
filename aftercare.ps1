param(
  [ValidateSet('Setup','Web','Worker','FixtureWorker','Test','Index')][string]$Action = 'Web',
  [string]$Python = '',
  [string]$DataDir = ''
)
$ErrorActionPreference = 'Stop'
$app = Join-Path $PSScriptRoot 'outputs\local-oscar-shop'
if (-not $DataDir) { $DataDir = Join-Path $PSScriptRoot 'work\aftercare\data' }
if (-not $Python) {
  $Python = Join-Path $PSScriptRoot 'work\aftercare\.venv\Scripts\python.exe'
  if ($Action -eq 'Setup' -and -not (Test-Path -LiteralPath $Python)) {
    python -m venv (Join-Path $PSScriptRoot 'work\aftercare\.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 is required.' }
  }
}
if (-not (Test-Path -LiteralPath $Python)) { throw 'Run ./aftercare.ps1 -Action Setup first.' }
$env:DJANGO_SETTINGS_MODULE = 'shop.settings_handover'
$env:STOREFRONT_DATA_DIR = [IO.Path]::GetFullPath($DataDir)
$env:DO_NOT_TRACK = 'true'
$env:LITELLM_LOCAL_MODEL_COST_MAP = 'True'
function Invoke-Care([string[]]$CareArguments) {
  & $Python -X utf8 (Join-Path $app 'manage.py') @CareArguments
  if ($LASTEXITCODE -ne 0) { throw 'Aftercare command failed. See output above.' }
}
switch ($Action) {
  'Setup' {
    & $Python -m pip install -r (Join-Path $app 'requirements-aftercare.lock.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    $config = Join-Path $DataDir 'aftercare.env'
    if (-not (Test-Path -LiteralPath $config)) {
      Copy-Item -LiteralPath (Join-Path $app 'aftercare.env.example') -Destination $config
    }
    Invoke-Care -CareArguments @('migrate','--noinput')
    Invoke-Care -CareArguments @('seed_aftercare_demo')
    Write-Output "Ready. Demo login: $DataDir\aftercare-demo-login.json. Model disabled until configured."
  }
  'Web' { Invoke-Care -CareArguments @('runserver','127.0.0.1:8006','--noreload') }
  'Worker' { Invoke-Care -CareArguments @('run_aftercare_worker') }
  'FixtureWorker' { $env:AFTERCARE_LOCAL_FIXTURE = '1'; Invoke-Care -CareArguments @('run_aftercare_fixture') }
  'Test' { Invoke-Care -CareArguments @('evaluate_aftercare','--all-store','--output',(Join-Path $DataDir 'evaluation.json')) }
  'Index' { Invoke-Care -CareArguments @('index_aftercare') }
}
