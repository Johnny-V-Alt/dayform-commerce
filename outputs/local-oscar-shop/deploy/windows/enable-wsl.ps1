#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$project = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$report = Join-Path $project 'evidence/linux'
New-Item -ItemType Directory -Path $report -Force | Out-Null
$feature = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
$before = @{ VirtualMachinePlatform = $feature.State.ToString(); AutomaticRestart = $false }
$before | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'wsl-before.json') -Encoding UTF8
# Microsoft's documented installer. No Linux distro is registered here, and
# this script deliberately contains no Restart-Computer or shutdown command.
try {
    $offline = Join-Path $project 'deploy/.linux-lab/downloads/wsl.3.0.5.0.x64.msi'
    if (Test-Path -LiteralPath $offline) {
        $signature = Get-AuthenticodeSignature -LiteralPath $offline
        $digest = (Get-FileHash -LiteralPath $offline -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Microsoft Corporation' -or $digest -ne '2313efc5873e3f8552f42e77f950fabd913c0289078fa89d2100f3421a525eaa') { throw 'WSL MSI signature or publisher checksum verification failed.' }
        $restartNeeded = $false
        if ($feature.State -ne 'Enabled') {
            $enabled = Enable-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -All -NoRestart
            $restartNeeded = [bool]$enabled.RestartNeeded
        }
        $arguments = @('/i', ('"' + $offline + '"'), '/quiet', '/norestart', '/L*v', ('"' + (Join-Path $report 'wsl-msi.log') + '"'))
        $msi = Start-Process -FilePath "$env:WINDIR\System32\msiexec.exe" -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
        if ($msi.ExitCode -notin @(0,3010)) { throw ('Microsoft WSL MSI returned ' + $msi.ExitCode) }
        $code = if ($restartNeeded -or $msi.ExitCode -eq 3010) { 3010 } else { 0 }
        @{ InstallerExitCode = $code; Source = 'Microsoft official signed MSI'; Signature = $signature.Status.ToString(); RestartRequired = ($code -eq 3010); AutomaticRestart = $false; CompletedAt = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'wsl-install-result.json') -Encoding UTF8
        exit $code
    }
    # Windows PowerShell 5 treats native progress on stderr as a terminating
    # NativeCommandError with ErrorAction=Stop. Let the OS process own its output.
    $installer = Start-Process -FilePath "$env:WINDIR\System32\wsl.exe" -ArgumentList @('--install','--no-distribution','--web-download') -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput (Join-Path $report 'wsl-install.log') -RedirectStandardError (Join-Path $report 'wsl-install-error.log')
    $installExit = $installer.ExitCode
    @{ InstallerExitCode = $installExit; AutomaticRestart = $false; CompletedAt = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'wsl-install-result.json') -Encoding UTF8
    exit $installExit
} catch {
    @{ InstallerExitCode = 1; Error = $_.Exception.Message; AutomaticRestart = $false } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'wsl-install-result.json') -Encoding UTF8
    exit 1
}
