$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$workspace = Split-Path (Split-Path $project -Parent) -Parent
$python = Join-Path $workspace 'work\.venv\Scripts\python.exe'
$manage = Join-Path $project 'manage.py'
if (-not (Test-Path -LiteralPath $python)) { throw 'Python environment missing. Run setup.ps1 first.' }
$connection = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
if ($connection) {
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($connection[0].OwningProcess)"
    if ($owner.CommandLine -and $owner.CommandLine.Contains($manage)) {
        Write-Output 'Shop is already running: http://127.0.0.1:8001/'
        exit 0
    }
    throw 'Port 8001 is occupied by another application. It has not been stopped.'
}
Write-Output 'Starting local store: http://127.0.0.1:8001/'
Write-Output 'Dashboard: http://127.0.0.1:8001/dashboard/'
Write-Output 'Keep this server window open. Use Ctrl+C or stop.cmd to stop the store.'
# Keep the server as the main process. A detached child can be cleaned up when
# an agent command exits, even when the initial readiness request succeeded.
$logs = Join-Path $project 'logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$mailpit = Join-Path $workspace 'work\tools\mailpit\mailpit.exe'
$mailDatabase = Join-Path $project 'data\mailpit.sqlite3'
$startedMailpit = $false
try {
    if (-not (Test-Path -LiteralPath $mailpit)) { throw 'Mailpit is missing. Run install_mail_dependencies.py using the project Python environment.' }
    $ownedMailPortCount = 0
    foreach ($mailPort in @(1025, 8025)) {
        $existingMailListener = Get-NetTCPConnection -LocalPort $mailPort -State Listen -ErrorAction SilentlyContinue
        if ($existingMailListener) {
            $existingMailOwner = Get-CimInstance Win32_Process -Filter "ProcessId=$($existingMailListener[0].OwningProcess)"
            if (-not $existingMailOwner.CommandLine -or -not $existingMailOwner.CommandLine.Contains($mailDatabase)) {
                throw "Port $mailPort belongs to another application. It has not been stopped."
            }
            $ownedMailPortCount += 1
        }
    }
    if ($ownedMailPortCount -eq 1) { throw 'The local inbox is only partially running. Use stop.cmd, then start.cmd to restart the store.' }
    if (-not (Get-NetTCPConnection -LocalPort 8025 -State Listen -ErrorAction SilentlyContinue)) {
        # Keep this test inbox independent of any global Mailpit relay/forward
        # configuration. Environment changes affect this script process only.
        $mailpitEnvironment = @{}
        Get-ChildItem Env: | Where-Object { $_.Name.StartsWith('MP_') } | ForEach-Object {
            $mailpitEnvironment[$_.Name] = $_.Value
            Remove-Item -LiteralPath ('Env:' + $_.Name)
        }
        try {
            $mailpitProcess = Start-Process -FilePath $mailpit -ArgumentList @('--database', ('"' + $mailDatabase + '"'), '--listen', '127.0.0.1:8025', '--smtp', '127.0.0.1:1025', '--allowed-hosts', '127.0.0.1,localhost', '--disable-version-check', '--ignore-duplicate-ids', '--label', 'DAYFORM-local-test') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'mailpit.log') -RedirectStandardError (Join-Path $logs 'mailpit-error.log')
        } finally {
            foreach ($mailpitVariable in $mailpitEnvironment.Keys) { Set-Item -LiteralPath ('Env:' + $mailpitVariable) -Value $mailpitEnvironment[$mailpitVariable] }
        }
        $startedMailpit = $true
    }
    $mailReady = $false
    for ($mailAttempt = 0; $mailAttempt -lt 20; $mailAttempt++) {
        if ((Get-NetTCPConnection -LocalPort 1025 -State Listen -ErrorAction SilentlyContinue) -and (Get-NetTCPConnection -LocalPort 8025 -State Listen -ErrorAction SilentlyContinue)) { $mailReady = $true; break }
        Start-Sleep -Milliseconds 200
    }
    if (-not $mailReady) { throw 'Local inbox startup failed. Read logs/mailpit-error.log.' }
    $worker = Start-Process -FilePath $python -ArgumentList @('-X', 'utf8', ('"' + $manage + '"'), 'run_payment_worker') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'paypal-worker.log') -RedirectStandardError (Join-Path $logs 'paypal-worker-error.log')
    $emailWorker = Start-Process -FilePath $python -ArgumentList @('-X', 'utf8', ('"' + $manage + '"'), 'run_email_worker') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'email-worker.log') -RedirectStandardError (Join-Path $logs 'email-worker-error.log')
    Write-Output 'PayPal recovery and email workers started. Local test inbox: http://127.0.0.1:8025/'
    & $python -X utf8 $manage runserver 127.0.0.1:8001 --noreload
    if ($LASTEXITCODE -ne 0) { throw 'Shop exited. Read the server output above for details.' }
} finally {
    # Windows venv launchers may have a second python child. Stop both owned
    # processes so Ctrl+C does not leave a recovery worker behind.
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and $_.CommandLine.Contains($manage) -and ($_.CommandLine.Contains('run_payment_worker') -or $_.CommandLine.Contains('run_email_worker'))
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($startedMailpit) { Stop-Process -Id $mailpitProcess.Id -Force -ErrorAction SilentlyContinue }
}
