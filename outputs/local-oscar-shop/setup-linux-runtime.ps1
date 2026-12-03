param([switch]$EnableWSL)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '../../work/.venv/Scripts/python.exe'
    & $python -X utf8 deploy/prepare_linux_lab.py
    if ($LASTEXITCODE -ne 0) { throw 'Linux lab preparation failed.' }
    & "$env:WINDIR\System32\wsl.exe" --version *> $null
    if ($LASTEXITCODE -ne 0) {
        if (-not $EnableWSL) { throw 'WSL is not installed. Use -EnableWSL to request the Windows administrator install step.' }
        $installer = Join-Path $PSScriptRoot 'deploy/windows/enable-wsl.ps1'
        $process = Start-Process -FilePath 'powershell.exe' -Verb RunAs -WindowStyle Hidden -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $installer + '"')) -Wait -PassThru
        if ($process.ExitCode -notin @(0,3010)) { throw 'WSL installation needs attention. Read evidence/linux/wsl-install.log.' }
        & "$env:WINDIR\System32\wsl.exe" --version *> $null
        if ($LASTEXITCODE -ne 0 -or $process.ExitCode -eq 3010) { throw 'Windows may require a manual restart to finish WSL. No restart was performed.' }
    }
    & $python -X utf8 deploy/prepare_linux_lab.py --download-image
    if ($LASTEXITCODE -ne 0) { throw 'Official Ubuntu image download/checksum failed.' }
    $distribution = 'CodexShopLinuxLab'
    $registered = (& "$env:WINDIR\System32\wsl.exe" --list --quiet) -replace "`0",''
    if ($registered -notcontains $distribution) {
        $image = Join-Path $PSScriptRoot 'deploy/.linux-lab/downloads/ubuntu-24.04.5-amd64.wsl'
        $location = Join-Path $PSScriptRoot 'deploy/.linux-lab/wsl'
        & "$env:WINDIR\System32\wsl.exe" --import $distribution $location $image --version 2
        if ($LASTEXITCODE -ne 0) { throw 'WSL2 distro import failed. A Windows restart or feature setup may be required.' }
    }
    $linuxScript = (& "$env:WINDIR\System32\wsl.exe" -d $distribution -u root -- wslpath -a (Join-Path $PSScriptRoot 'deploy/linux/install-docker-engine.sh')).Trim()
    & "$env:WINDIR\System32\wsl.exe" -d $distribution -u root -- bash $linuxScript
    if ($LASTEXITCODE -ne 0) { throw 'Docker Engine setup did not complete. No existing Windows shop was changed.' }
} finally { Pop-Location }
