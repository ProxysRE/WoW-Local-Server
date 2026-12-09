param([Parameter(Mandatory=$true)][string]$ClientPath)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$client=(Resolve-Path -LiteralPath $ClientPath).Path
$exe=Join-Path $client 'WoW.exe'
$target=Join-Path $client 'Data/ruRU/patch-ruRU-B.MPQ'
$payload=Join-Path $PSScriptRoot 'Client/Data/ruRU/patch-ruRU-B.MPQ'
$expected='f081aa042b513953480d6b8918c776dedc938a0746fde4ab5e63f51cf3543c4a'
$previous='539cb00f40ac7c1c9ba4edfe35b8274fcdcb0e7e0d22ee1b1a58cc3589414250'
foreach ($path in @($exe,$target,$payload)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required file missing: $path" }
}
if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne '5eaec99ad96c721e4c4b94e50fa05069d6b725f778432bd565e4c9c12ddc4b07') { throw 'Client executable differs from the reviewed profile. Nothing changed.' }
if ((Get-FileHash -LiteralPath $payload -Algorithm SHA256).Hash -ne $expected) { throw 'Client fix payload checksum mismatch. Nothing changed.' }
foreach ($runningProcess in @(Get-Process -Name Wow -ErrorAction SilentlyContinue)) {
    $path=$null
    try { $path=$runningProcess.Path } catch { }
    if ($path -and [IO.Path]::GetFullPath($path) -eq [IO.Path]::GetFullPath($exe)) { throw "Close this client first: $exe" }
}
# Also catches a target process whose executable path is not accessible.
$probe=$null
try { $probe=[IO.File]::Open($exe,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::None) }
catch { throw "Target client executable is in use or inaccessible: $exe" }
finally { if ($probe) { $probe.Dispose() } }
$current=(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
if ($current -eq $expected) { Write-Host 'Client layout fix is already installed.'; exit 0 }
if ($current -ne $previous) { throw 'Existing class MPQ is unknown. Nothing changed; preserve it for a merge.' }
$backup=Join-Path $client ('BlademasterBackups/ClientLayout-' + [DateTime]::Now.ToString('yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $backup | Out-Null
$original=Join-Path $backup 'patch-ruRU-B.MPQ'
Copy-Item -LiteralPath $target -Destination $original
if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash -ne $current) { throw 'Backup checksum mismatch. Nothing replaced.' }
try {
    Copy-Item -LiteralPath $payload -Destination $target -Force
    if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $expected) { throw 'Installed MPQ checksum mismatch' }
}
catch {
    Copy-Item -LiteralPath $original -Destination $target -Force
    throw
}
Write-Host "Client layout fix installed. Backup: $original"
Write-Host 'Start the client again. Server processes and databases were not changed.'
