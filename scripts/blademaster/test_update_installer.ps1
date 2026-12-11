# Actual Windows PowerShell 5.1 installer, isolated fake native database tools.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Join-Path ([IO.Path]::GetTempPath()) ('bm-fixtures-' + [Guid]::NewGuid().ToString('N'))
New-Item $root -ItemType Directory | Out-Null
function Put([string]$Path, [string]$Content) {
    New-Item (Split-Path -Parent $Path) -ItemType Directory -Force | Out-Null
    [IO.File]::WriteAllText($Path,$Content,(New-Object Text.UTF8Encoding($false)))
}
function Check([bool]$Condition,[string]$Message) { if (-not $Condition) { throw $Message } }
$fakeExe = Join-Path $root 'fake.exe'
Add-Type -OutputAssembly $fakeExe -OutputType ConsoleApplication -TypeDefinition @'
using System;
using System.IO;
class DatabaseFixture {
    static int Main(string[] values) {
        if (values.Length == 1 && values[0] == "--hold") { System.Threading.Thread.Sleep(120000); return 0; }
        string cnf = null, result = null;
        foreach (string value in values) {
            if (value.StartsWith("--defaults-extra-file=")) cnf = value.Substring(22);
            if (value.StartsWith("--result-file=")) result = value.Substring(14);
            if (value.Contains("secret")) return 80;
        }
        if (cnf == null || !File.Exists(cnf)) return 81;
        string config = File.ReadAllText(cnf);
        if (!config.Contains("password=\"secret\\\\quote\\\"pass\"")) return 82;
        string database = values[values.Length - 1];
        if (database == "acore_fail") return 23;
        if (result != null) {
            if (File.ReadAllText(Environment.GetEnvironmentVariable("BM_ORIGINAL_EXE")) != "old auth") return 83;
            File.WriteAllText(result, "-- synthetic database dump\n" + new string('x', 150));
        } else {
            string input = Console.In.ReadToEnd();
            if (!input.StartsWith("-- synthetic database dump")) { Console.Error.WriteLine("Unexpected fixture input prefix: " + BitConverter.ToString(System.Text.Encoding.UTF8.GetBytes(input.Substring(0, Math.Min(input.Length, 8))))); return 84; }
        }
        File.AppendAllText(Environment.GetEnvironmentVariable("BM_DB_LOG"), (result == null ? "restore:" : "dump:") + database + "\n");
        return 0;
    }
}
'@
function Fixture([string]$Name, [int]$DbcCount = 21) {
    $base = Join-Path $root $Name
    $server = Join-Path $base 'Server with spaces'
    $client = Join-Path $base 'Client with spaces'
    $payload = Join-Path $base 'Update'
    $data = Join-Path $base 'External Data'
    $source = Join-Path $base 'External Source'
    foreach ($path in @($server,$client,$payload,(Join-Path $data 'dbc'),(Join-Path $source 'data/sql'))) { New-Item $path -ItemType Directory -Force | Out-Null }
    Put (Join-Path $server 'authserver.exe') 'old auth'
    Put (Join-Path $server 'worldserver.exe') 'old world'
    Copy-Item $fakeExe (Join-Path $client 'WoW.exe')
    $connection = '127.0.0.1;3306;root;secret\quote"pass;'
    # Unquoted connection allows an embedded quote, as the core parser does.
    Put (Join-Path $server 'configs/worldserver.conf') (@(
        'LoginDatabaseInfo = ' + $connection + 'acore_auth'
        'WorldDatabaseInfo = ' + $connection + 'acore_world'
        'CharacterDatabaseInfo = ' + $connection + 'acore_characters'
        'DataDir = "' + $data + '"'
        'SourceDirectory = "' + $source + '"'
        'Updates.EnableDatabases = 7'
    ) -join "`n")
    Put (Join-Path $server 'configs/authserver.conf') ('LoginDatabaseInfo = ' + $connection + 'acore_auth')
    Put (Join-Path $server 'configs/modules/playerbots.conf') ('PlayerbotsDatabaseInfo = ' + $connection + 'acore_playerbots')
    Put (Join-Path $server 'configs/modules/bot_gear_progression.conf') 'existing settings retained'
    Copy-Item (Join-Path $PSScriptRoot 'install-update.ps1') (Join-Path $payload 'Install-Update.ps1')
    Copy-Item (Join-Path $PSScriptRoot 'restore-update.ps1') (Join-Path $payload 'Restore-Update.ps1')
    Copy-Item (Join-Path $PSScriptRoot 'update-common.ps1') (Join-Path $payload 'Update-Common.ps1')
    New-Item (Join-Path $payload 'Tools') -ItemType Directory | Out-Null
    Copy-Item $fakeExe (Join-Path $payload 'Tools/mysqldump.exe')
    Copy-Item $fakeExe (Join-Path $payload 'Tools/mysql.exe')
    $files = New-Object Collections.ArrayList
    foreach ($name in @('authserver.exe','worldserver.exe')) { Put (Join-Path $payload ('Server/' + $name)) ('new ' + $name) }
    Put (Join-Path $payload 'Server/Source/data/sql/updates/db_world/core.sql') 'core update'
    foreach ($i in 1..$DbcCount) { Put (Join-Path $payload "ServerData/dbc/Table$i.dbc") "new dbc $i" }
    Put (Join-Path $data 'dbc/Table1.dbc') 'old dbc'
    Put (Join-Path $data 'dbc/Preserved.dbc') 'unrelated dbc'
    $sqlCount = if ($DbcCount -eq 21) { 12 } else { 11 }
    foreach ($i in 1..$sqlCount) { Put (Join-Path $payload ("SQL/{0:D3}_class.sql" -f $i)) "SELECT $i;" }
    Put (Join-Path $payload 'Client/Data/ruRU/patch-ruRU-B.MPQ') 'class MPQ'
    foreach ($name in @('ACBlademaster.toc','Cost.lua','Data.lua')) { Put (Join-Path $payload ('Client/Interface/AddOns/ACBlademaster/' + $name)) 'class addon' }
    foreach ($file in Get-ChildItem $payload -Recurse -File | Where-Object Extension -ne '.ps1') {
        $relative = $file.FullName.Substring($payload.Length + 1).Replace('\','/')
        $role = switch ($relative.Split('/')[0]) { Server {'server'} ServerData {'dbc'} SQL {'sql'} Client {'client'} Tools {'tool'} }
        [void]$files.Add(@{path=$relative;role=$role;sha256=(Get-FileHash $file.FullName -Algorithm SHA256).Hash})
    }
    # Ensure a real earlier file write precedes a later locked-file failure.
    $files = @($files | Sort-Object path)
    @{format='blademaster.update/1';client_exe_sha256=(Get-FileHash (Join-Path $client 'WoW.exe') -Algorithm SHA256).Hash;previous_class_mpq_sha256=@();files=$files} |
        ConvertTo-Json -Depth 8 | Set-Content (Join-Path $payload 'Update-Manifest.json') -Encoding UTF8
    $env:BM_ORIGINAL_EXE = Join-Path $server 'authserver.exe'
    $env:BM_DB_LOG = Join-Path $base 'calls.log'
    return @{Server=$server;Client=$client;Payload=$payload;Data=$data;Source=$source;Log=$env:BM_DB_LOG}
}
function Install($F) { & (Join-Path $F.Payload 'Install-Update.ps1') -ServerPath $F.Server -ClientPath $F.Client }
function Must-Fail($F) {
    $failed = $false
    try { Install $F } catch { $failed=$true; Write-Host ('Expected rejection: ' + $_.Exception.Message) }
    Check $failed 'Installer unexpectedly succeeded'
    Check ((Get-Content (Join-Path $F.Server 'authserver.exe') -Raw) -eq 'old auth') 'Original executable changed on failure'
}
try {
    $f=Fixture ('success-' + [char]0x416)
    $config = Get-FileHash (Join-Path $f.Server 'configs/worldserver.conf') -Algorithm SHA256
    Install $f
    Check ((Get-Content (Join-Path $f.Server 'authserver.exe') -Raw) -eq 'new authserver.exe') 'Executable not installed'
    Check ((Get-FileHash (Join-Path $f.Server 'configs/worldserver.conf') -Algorithm SHA256).Hash -eq $config.Hash) 'Config changed'
    Check ((Get-Content (Join-Path $f.Data 'dbc/Preserved.dbc') -Raw) -eq 'unrelated dbc') 'Other DBC changed'
    Check (Test-Path (Join-Path $f.Source 'data/sql/custom/db_world/2026_12_09_00_blademaster_008_class.sql')) 'SQL not staged under configured SourceDirectory'
    Check (@(Get-Content $f.Log).Count -eq 4) 'Expected exactly four dumps and no SQL import'
    $backup = (Get-ChildItem (Join-Path $f.Server 'UpdateBackups') -Directory | Select-Object -First 1).FullName
    $state=Get-Content (Join-Path $backup 'state.json') -Encoding UTF8 -Raw | ConvertFrom-Json
    Check ($state.Complete -and $state.DatabaseBackupComplete) 'Backup state incomplete'
    & (Join-Path $f.Payload 'Restore-Update.ps1') -BackupPath $backup
    Check ((Get-Content (Join-Path $f.Server 'authserver.exe') -Raw) -eq 'old auth') 'Rollback failed'
    Check ((Get-Content (Join-Path $f.Data 'dbc/Table1.dbc') -Raw) -eq 'old dbc') 'DBC rollback failed'
    Check (-not (Test-Path (Join-Path $f.Client 'Data/ruRU/patch-ruRU-B.MPQ'))) 'New MPQ not removed on rollback'
    Check (@(Get-Content $f.Log).Count -eq 8) 'Four database restores required'
    Write-Host 'PASS: install, external paths, config preservation, database and file rollback'

    $f=Fixture 'legacy-eighteen' 18
    Install $f
    Check ((Get-Content (Join-Path $f.Data 'dbc/Table18.dbc') -Raw) -eq 'new dbc 18') 'Legacy DBC layout rejected'
    Write-Host 'PASS: legacy eighteen-table package remains supported'

    $f=Fixture 'legacy-nineteen' 19
    Install $f
    Check ((Get-Content (Join-Path $f.Data 'dbc/Table19.dbc') -Raw) -eq 'new dbc 19') 'Legacy nineteen-table layout rejected'
    Write-Host 'PASS: legacy nineteen-table package remains supported'

    $f=Fixture 'nested-root'
    $parent = Join-Path (Split-Path -Parent $f.Server) 'WoW Server'
    New-Item $parent -ItemType Directory | Out-Null
    $nested = Join-Path $parent 'Server'
    Move-Item $f.Server $nested
    $f.Server = $nested
    $env:BM_ORIGINAL_EXE = Join-Path $nested 'authserver.exe'
    Put (Join-Path $parent 'worldserver.exe') 'stray old binary'
    # A complete-looking backup must never be selected or touched.
    $decoy = Join-Path $nested 'UpdateBackups/old'
    New-Item $decoy -ItemType Directory -Force | Out-Null
    Copy-Item (Join-Path $nested 'configs') (Join-Path $decoy 'configs') -Recurse
    Put (Join-Path $decoy 'worldserver.exe') 'backup binary'
    $foreign = Join-Path $root 'WoW Forever/Wow.exe'
    New-Item (Split-Path -Parent $foreign) -ItemType Directory -Force | Out-Null
    Copy-Item $fakeExe $foreign
    $foreignProcess = Start-Process -FilePath $foreign -ArgumentList '--hold' -PassThru
    try {
        & (Join-Path $f.Payload 'Install-Update.ps1') -ServerPath $parent -ClientPath $f.Client
        Check ((Get-Content (Join-Path $nested 'authserver.exe') -Raw) -eq 'new authserver.exe') 'Nested server not installed'
        Check ((Get-Content (Join-Path $parent 'worldserver.exe') -Raw) -eq 'stray old binary') 'Parent stray executable changed'
        Check ((Get-Content (Join-Path $decoy 'worldserver.exe') -Raw) -eq 'backup binary') 'Backup directory changed'
        $backup=(Get-ChildItem (Join-Path $nested 'UpdateBackups') -Directory | Where-Object Name -like 'Blademaster-*' | Select-Object -First 1).FullName
        & (Join-Path $f.Payload 'Restore-Update.ps1') -BackupPath $backup
        Check (-not $foreignProcess.HasExited) 'Unrelated client was stopped'
    }
    finally { if (-not $foreignProcess.HasExited) { Stop-Process -Id $foreignProcess.Id -Force; $foreignProcess.WaitForExit() }; $foreignProcess.Dispose() }
    Write-Host 'PASS: parent Server layout, stray exe/backup preservation, foreign WoW during install and restore'

    $f=Fixture 'running-target'
    $targetProcess=Start-Process -FilePath (Join-Path $f.Client 'WoW.exe') -ArgumentList '--hold' -PassThru
    try {
        Must-Fail $f
        Check (-not (Test-Path $f.Log)) 'Database backup started while target client was running'
        Check (-not $targetProcess.HasExited) 'Installer stopped target client itself'
    }
    finally { if (-not $targetProcess.HasExited) { Stop-Process -Id $targetProcess.Id -Force; $targetProcess.WaitForExit() }; $targetProcess.Dispose() }
    Write-Host 'PASS: actual target client blocks update before any database or file changes'

    $f=Fixture 'bad-hash'
    Put (Join-Path $f.Payload 'SQL/001_class.sql') 'damaged'
    Must-Fail $f
    Check (-not (Test-Path $f.Log)) 'Dump ran before payload validation'
    Write-Host 'PASS: corrupt payload rejected before mutation'

    $f=Fixture 'foreign-mpq'
    Put (Join-Path $f.Client 'Data/ruRU/patch-ruRU-B.MPQ') 'foreign assets'
    Must-Fail $f
    Check (-not (Test-Path $f.Log)) 'Dump ran despite foreign MPQ conflict'
    Write-Host 'PASS: foreign client patch preserved'

    $f=Fixture 'dump-failure'
    $path=Join-Path $f.Server 'configs/worldserver.conf'
    Put $path ((Get-Content $path -Raw).Replace('acore_characters','acore_fail'))
    Must-Fail $f
    Check (-not (Test-Path (Join-Path $f.Client 'Data/ruRU/patch-ruRU-B.MPQ'))) 'Client changed after failed database backup'
    Write-Host 'PASS: failed database backup blocks every installed file write'

    $f=Fixture 'copy-failure'
    $locked=[IO.File]::Open((Join-Path $f.Server 'worldserver.exe'),[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    try { Must-Fail $f } finally { $locked.Dispose() }
    Check (-not (Test-Path (Join-Path $f.Client 'Data/ruRU/patch-ruRU-B.MPQ'))) 'Earlier client writes not rolled back'
    Check ((Get-Content (Join-Path $f.Data 'dbc/Table1.dbc') -Raw) -eq 'old dbc') 'Earlier DBC writes not rolled back'
    Write-Host 'PASS: locked destination triggers automatic rollback'
}
finally {
    Remove-Item Env:BM_ORIGINAL_EXE,Env:BM_DB_LOG -ErrorAction SilentlyContinue
    Remove-Item $root -Recurse -Force
}
