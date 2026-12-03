$ErrorActionPreference = 'Stop'
$base = [System.IO.Path]::GetFullPath($PSScriptRoot)
$manifest = Join-Path $base 'SHA256SUMS.txt'
foreach ($line in (Get-Content -LiteralPath $manifest -Encoding UTF8)) {
    if ($line -notmatch '^(?<digest>[a-f0-9]{64})  (?<name>.+)$') { throw 'Invalid package checksum manifest.' }
    $digest = $Matches.digest
    $relative = $Matches.name
    $file = [System.IO.Path]::GetFullPath((Join-Path $base $relative))
    if (-not $file.StartsWith($base + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe package manifest path.' }
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Package file is missing: $relative" }
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $digest) { throw "Package file changed: $relative" }
}
Write-Output 'Package checksum verification passed.'
