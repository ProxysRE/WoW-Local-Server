# Windows PowerShell 5.1+. No passwords are printed or put on command lines.
param(
    [Parameter(Mandatory=$true)][string]$ServerPath,
    [Parameter(Mandatory=$true)][string]$ClientPath
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Update-Common.ps1')
$server = Resolve-BMServerRoot $ServerPath
$client = (Resolve-Path -LiteralPath $ClientPath).Path
Assert-BMStopped $server $client
Write-Host "Target server: $server"
Write-Host "Target client: $client"
if ($server -eq $client -or $server -eq $PSScriptRoot -or $client -eq $PSScriptRoot) { throw 'Payload, client and server must be separate folders' }
$world = Join-Path $server 'configs/worldserver.conf'
$auth = Join-Path $server 'configs/authserver.conf'
$bots = Join-Path $server 'configs/modules/playerbots.conf'
foreach ($path in @($world,$auth,$bots,(Join-Path $client 'WoW.exe'))) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required existing file is missing: $path" }
}
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Update-Manifest.json') -Encoding UTF8 -Raw | ConvertFrom-Json
if ($manifest.format -ne 'blademaster.update/1') { throw 'Unsupported update manifest' }
if ((Get-FileHash -LiteralPath (Join-Path $client 'WoW.exe') -Algorithm SHA256).Hash -ne $manifest.client_exe_sha256) {
    throw 'The client executable differs from the reviewed 12340 profile. Nothing installed.'
}
$data = Resolve-BMSettingPath $server (Get-BMOption $world 'DataDir' '.')
$sourceSetting = Get-BMOption $world 'SourceDirectory' ''
if ([string]::IsNullOrWhiteSpace($sourceSetting)) { throw 'SourceDirectory is empty; the native updater would use the old build-machine path. No files installed.' }
$source = Resolve-BMSettingPath $server $sourceSetting
if (-not (Test-Path -LiteralPath (Join-Path $data 'dbc'))) { throw 'Configured DataDir has no existing dbc directory' }
if (-not (Test-Path -LiteralPath (Join-Path $source 'data/sql'))) { throw 'Configured SourceDirectory has no existing SQL tree' }
if (([int](Get-BMOption $world 'Updates.EnableDatabases' '7') -band 4) -eq 0) { throw 'The native world SQL updater is disabled' }
$connections = [ordered]@{
    Auth = Get-BMConnection $world 'LoginDatabaseInfo'
    World = Get-BMConnection $world 'WorldDatabaseInfo'
    Characters = Get-BMConnection $world 'CharacterDatabaseInfo'
    Playerbots = Get-BMConnection $bots 'PlayerbotsDatabaseInfo'
}
$authConnection = Get-BMConnection $auth 'LoginDatabaseInfo'
if ($authConnection.Database -ne $connections.Auth.Database -or $authConnection.Host -ne $connections.Auth.Host -or $authConnection.Port -ne $connections.Auth.Port) {
    throw 'Authserver and worldserver use different login databases'
}
$dumpTool = Join-Path $PSScriptRoot 'Tools/mysqldump.exe'
if (-not (Test-Path -LiteralPath $dumpTool)) { throw 'The update archive is incomplete: mysqldump is missing' }
$plan = New-Object Collections.ArrayList
$destinations = @{}
foreach ($file in $manifest.files) {
    $relative = [string]$file.path
    if ($relative -match '(^[\\/]|:|(^|[\\/])\.\.([\\/]|$))') { throw 'Invalid payload path' }
    $inputFile = Join-Path $PSScriptRoot $relative
    if (-not (Test-Path -LiteralPath $inputFile -PathType Leaf)) { throw "Missing payload: $relative" }
    if ((Get-FileHash -LiteralPath $inputFile -Algorithm SHA256).Hash -ne $file.sha256) { throw "Payload checksum mismatch: $relative" }
    $destination = $null
    switch ($file.role) {
        'server' {
            if (-not $relative.StartsWith('Server/')) { throw 'Invalid server payload path' }
            $tail = $relative.Substring(7)
            if ($tail.StartsWith('Source/')) { $destination = Join-Path $source $tail.Substring(7) }
            else { $destination = Join-Path $server $tail }
        }
        'dbc' { $destination = Join-Path $data ('dbc/' + [IO.Path]::GetFileName($relative)) }
        'sql' { $destination = Join-Path $source ('data/sql/custom/db_world/2026_12_09_00_blademaster_' + [IO.Path]::GetFileName($relative)) }
        'client' {
            if (-not $relative.StartsWith('Client/')) { throw 'Invalid client payload path' }
            $destination = Join-Path $client $relative.Substring(7)
            if ($relative.EndsWith('.MPQ') -and (Test-Path -LiteralPath $destination)) {
                $current = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash
                if ($current -ne $file.sha256 -and $current -notin @($manifest.previous_class_mpq_sha256)) {
                    throw 'An unknown client patch already uses this filename. Nothing installed; preserve it for a merge.'
                }
            }
        }
        'tool' { continue }
        default { throw 'Unsupported payload role' }
    }
    if ($destination) {
        $destination = [IO.Path]::GetFullPath($destination)
        if ($destinations.ContainsKey($destination)) { throw 'Duplicate payload destination' }
        $destinations[$destination] = $true
        if (Test-Path -LiteralPath $destination -PathType Container) { throw 'A payload destination is occupied by a directory' }
        if ([IO.Path]::GetExtension($destination) -eq '.conf') { throw 'Active config replacement is not permitted' }
        [void]$plan.Add(@{ Input=$inputFile; Destination=$destination; Hash=$file.sha256 })
    }
}
$dbcCount = @($manifest.files | Where-Object role -eq 'dbc').Count
$sqlCount = @($manifest.files | Where-Object role -eq 'sql').Count
if (-not (($dbcCount -in @(18,19) -and $sqlCount -eq 11) -or ($dbcCount -eq 21 -and $sqlCount -eq 12))) { throw 'Incomplete class DBC/SQL payload' }
foreach ($required in @('Server/authserver.exe','Server/worldserver.exe','Client/Data/ruRU/patch-ruRU-B.MPQ','Client/Interface/AddOns/ACBlademaster/ACBlademaster.toc','Client/Interface/AddOns/ACBlademaster/Cost.lua','Client/Interface/AddOns/ACBlademaster/Data.lua','Tools/mysql.exe','Tools/mysqldump.exe')) {
    if ($required -notin @($manifest.files.path)) { throw "Missing manifest entry: $required" }
}
$backup = Join-Path $server ('UpdateBackups/Blademaster-' + [DateTime]::Now.ToString('yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $backup | Out-Null
Protect-BMDirectory $backup
Copy-Item -LiteralPath (Join-Path $server 'configs') -Destination (Join-Path $backup 'Configs') -Recurse
New-Item -ItemType Directory -Path (Join-Path $backup 'Databases') | Out-Null
New-Item -ItemType Directory -Path (Join-Path $backup 'Files') | Out-Null
$state = @{ Format='blademaster.backup/1'; Server=$server; Client=$client; Complete=$false; DatabaseBackupComplete=$false; Files=@(); Databases=@() }
Write-BMState $backup $state
foreach ($role in $connections.Keys) {
    $path = Join-Path $backup ('Databases/' + $role + '.sql')
    Write-Host "Backing up database: $role"
    Invoke-BMDatabase $dumpTool $connections[$role] $path
    $state.Databases += @{ Role=$role; Path=('Databases/' + $role + '.sql'); Hash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash }
    Write-BMState $backup $state
}
$state.DatabaseBackupComplete=$true
Write-BMState $backup $state
try {
    foreach ($item in $plan) {
        $existed = Test-Path -LiteralPath $item.Destination -PathType Leaf
        $record = @{ Destination=$item.Destination; Existed=$existed; Backup=('Files/' + $state.Files.Count + '.bin'); OriginalHash=''; InstalledHash=$item.Hash }
        if ($existed) {
            Copy-Item -LiteralPath $item.Destination -Destination (Join-Path $backup $record.Backup)
            $record.OriginalHash=(Get-FileHash -LiteralPath (Join-Path $backup $record.Backup) -Algorithm SHA256).Hash
        }
        $state.Files += $record
        Write-BMState $backup $state
        New-Item -ItemType Directory -Path (Split-Path -Parent $item.Destination) -Force | Out-Null
        Copy-Item -LiteralPath $item.Input -Destination $item.Destination -Force
        if ((Get-FileHash -LiteralPath $item.Destination -Algorithm SHA256).Hash -ne $item.Hash) { throw 'Installed file checksum mismatch' }
    }
    $state.Complete=$true
    Write-BMState $backup $state
}
catch {
    Undo-BMFiles $backup $state
    throw
}
Write-Host "Update installed. Configs preserved. Complete database/file backup: $backup"
Write-Host 'Start the server normally; its native updater will apply the class SQL. No SQL import has run yet.'
