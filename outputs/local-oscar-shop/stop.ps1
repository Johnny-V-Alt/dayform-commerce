$ErrorActionPreference = 'Stop'
$manage = Join-Path $PSScriptRoot 'manage.py'
$connections = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
foreach ($processId in ($connections.OwningProcess | Select-Object -Unique)) {
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$processId"
    if (-not $owner.CommandLine -or -not $owner.CommandLine.Contains($manage)) {
        throw 'Port 8001 belongs to another application. No process was stopped.'
    }
    Stop-Process -Id $processId -Force
}
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains($manage) -and ($_.CommandLine.Contains('run_payment_worker') -or $_.CommandLine.Contains('run_email_worker'))
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$mailDatabase = Join-Path $PSScriptRoot 'data\mailpit.sqlite3'
Get-CimInstance Win32_Process -Filter "Name='mailpit.exe'" | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains($mailDatabase)
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Output 'Shop stopped. Database and uploaded images are preserved.'
