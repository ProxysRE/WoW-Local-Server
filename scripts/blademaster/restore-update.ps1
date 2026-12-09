param([Parameter(Mandatory=$true)][string]$BackupPath)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Update-Common.ps1')
$backup = (Resolve-Path -LiteralPath $BackupPath).Path
$state = Get-Content -LiteralPath (Join-Path $backup 'state.json') -Encoding UTF8 -Raw | ConvertFrom-Json
if ($state.Format -ne 'blademaster.backup/1' -or -not $state.DatabaseBackupComplete) { throw 'A complete database backup is required' }
Assert-BMStopped $state.Server $state.Client
# Restore returns ALL four databases to the installation-time snapshot.
foreach ($db in $state.Databases) {
    $path = Join-Path $backup $db.Path
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $db.Hash) { throw 'Database backup checksum mismatch' }
}
foreach ($record in $state.Files) {
    if ($record.Existed -and (Get-FileHash -LiteralPath (Join-Path $backup $record.Backup) -Algorithm SHA256).Hash -ne $record.OriginalHash) { throw 'File backup checksum mismatch' }
}
$world = Join-Path $backup 'Configs/worldserver.conf'
$connections = @{
    Auth = Get-BMConnection $world 'LoginDatabaseInfo'
    World = Get-BMConnection $world 'WorldDatabaseInfo'
    Characters = Get-BMConnection $world 'CharacterDatabaseInfo'
    Playerbots = Get-BMConnection (Join-Path $backup 'Configs/modules/playerbots.conf') 'PlayerbotsDatabaseInfo'
}
foreach ($db in $state.Databases) {
    Invoke-BMDatabase (Join-Path $PSScriptRoot 'Tools/mysql.exe') $connections[$db.Role] (Join-Path $backup $db.Path) -Restore
}
Undo-BMFiles $backup $state
Write-Host 'Database snapshots and pre-update files restored. Configs were not overwritten.'
