Set-StrictMode -Version Latest
function Get-BMOption([string]$Path, [string]$Name, [string]$Default = '') {
    $text = [IO.File]::ReadAllText($Path)
    $pattern = '(?m)^\s*' + [regex]::Escape($Name) + '\s*=\s*(?:"([^"\r\n]*)"|([^#\r\n]*))'
    $optionMatches = [regex]::Matches($text, $pattern)
    if ($optionMatches.Count -eq 0) { return $Default }
    if ($optionMatches.Count -ne 1) { throw "Ambiguous config option: $Name" }
    if ($optionMatches[0].Groups[1].Success) { return $optionMatches[0].Groups[1].Value }
    return $optionMatches[0].Groups[2].Value.Trim()
}
function Get-BMConnection([string]$Config, [string]$Key) {
    $parts = (Get-BMOption $Config $Key).Split(';')
    if ($parts.Count -ne 5 -or $parts[1] -notmatch '^\d+$' -or $parts[4] -notmatch '^[A-Za-z0-9_]+$') {
        throw "Unsupported or missing database connection: $Key"
    }
    return @{ Host=$parts[0]; Port=$parts[1]; User=$parts[2]; Password=$parts[3]; Database=$parts[4] }
}
function Resolve-BMSettingPath([string]$Root, [string]$Value) {
    if (-not [IO.Path]::IsPathRooted($Value)) { $Value = Join-Path $Root $Value }
    return [IO.Path]::GetFullPath($Value)
}
function Resolve-BMServerRoot([string]$Path) {
    $root = (Resolve-Path -LiteralPath $Path).Path
    # Only the explicit root and its conventional Server child are candidates.
    # Never recursively select UpdateBackups or a stray executable without configs.
    foreach ($candidate in @($root, (Join-Path $root 'Server'))) {
        $ready = $true
        foreach ($relative in @('worldserver.exe','configs/worldserver.conf','configs/authserver.conf','configs/modules/playerbots.conf')) {
            if (-not (Test-Path -LiteralPath (Join-Path $candidate $relative) -PathType Leaf)) { $ready=$false; break }
        }
        if ($ready) { return [IO.Path]::GetFullPath($candidate) }
    }
    throw "No configured server found at '$root' or its Server subfolder. Nothing installed."
}
function Assert-BMStopped([string]$Server, [string]$Client) {
    $targets = @((Join-Path $Server 'worldserver.exe'), (Join-Path $Server 'authserver.exe'), (Join-Path $Client 'WoW.exe')) |
        ForEach-Object { [IO.Path]::GetFullPath($_) }
    $unknownPath = $false
    foreach ($runningProcess in @(Get-Process -Name worldserver,authserver,Wow -ErrorAction SilentlyContinue)) {
        $executable = $null
        try { $executable = $runningProcess.Path } catch { $unknownPath=$true }
        if ([string]::IsNullOrWhiteSpace($executable)) { $unknownPath=$true; continue }
        if ([IO.Path]::GetFullPath($executable) -in $targets) {
            throw "Close the target process: $executable (PID $($runningProcess.Id)). Leave MySQL running."
        }
    }
    # A protected process may hide its path. Do not block unrelated installations;
    # instead verify that the actual target executables can be opened exclusively.
    if ($unknownPath) {
        foreach ($target in $targets) {
            if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { continue }
            $probe = $null
            try { $probe = [IO.File]::Open($target, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None) }
            catch { throw "Cannot verify that the target executable is stopped: $target. Nothing installed." }
            finally { if ($probe) { $probe.Dispose() } }
        }
    }
}
function Protect-BMDirectory([string]$Path) {
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $identities = @([Security.Principal.WindowsIdentity]::GetCurrent().User,
                   [Security.Principal.SecurityIdentifier]'S-1-5-18',
                   [Security.Principal.SecurityIdentifier]'S-1-5-32-544')
    foreach ($sid in $identities) {
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}
function Invoke-BMDatabase([string]$Tool, $Connection, [string]$File, [switch]$Restore) {
    $private = Join-Path ([IO.Path]::GetTempPath()) ('bm-db-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $private | Out-Null
    Protect-BMDirectory $private
    $cnf = Join-Path $private 'client.cnf'
    $lines = @('[client]')
    foreach ($entry in @(@('host','Host'),@('port','Port'),@('user','User'),@('password','Password'))) {
        $value = [string]$Connection[$entry[1]]
        $value = $value.Replace('\','\\').Replace('"','\"').Replace("`r",'\r').Replace("`n",'\n')
        $lines += ($entry[0] + '="' + $value + '"')
    }
    [IO.File]::WriteAllLines($cnf, $lines, (New-Object Text.UTF8Encoding($false)))
    try {
        $dbArguments = @(('--defaults-extra-file=' + $cnf), '--default-character-set=utf8mb4')
        if (-not $Restore) {
            $dbArguments += @('--single-transaction','--routines','--triggers','--events','--hex-blob',
                       '--no-tablespaces','--column-statistics=0','--set-gtid-purged=OFF',('--result-file=' + $File))
        }
        $dbArguments += [string]$Connection.Database
        $info = New-Object Diagnostics.ProcessStartInfo
        $info.FileName = $Tool
        $info.Arguments = (($dbArguments | ForEach-Object { '"' + $_.Replace('"','\"') + '"' }) -join ' ')
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardError = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardInput = [bool]$Restore
        $process = New-Object Diagnostics.Process
        $process.StartInfo = $info
        # .NET Framework uses Console.InputEncoding for redirected stdin. Its UTF-8
        # instance can emit a BOM before BaseStream writes; force a BOM-free instance.
        $previousInputEncoding = [Console]::InputEncoding
        try {
            if ($Restore) { [Console]::InputEncoding = New-Object Text.UTF8Encoding($false) }
            if (-not $process.Start()) { throw 'Cannot start database tool' }
        }
        finally { if ($Restore) { [Console]::InputEncoding = $previousInputEncoding } }
        $errors = $process.StandardError.ReadToEndAsync()
        $output = $process.StandardOutput.ReadToEndAsync()
        if ($Restore) {
            $stream = [IO.File]::OpenRead($File)
            try { $stream.CopyTo($process.StandardInput.BaseStream) }
            finally { $stream.Dispose(); $process.StandardInput.Close() }
        }
        $process.WaitForExit()
        $null = $errors.Result
        $null = $output.Result
        if ($process.ExitCode -ne 0) { throw "Database operation failed for $($Connection.Database) (exit $($process.ExitCode)); files were not considered backed up." }
        if (-not $Restore -and ((-not (Test-Path -LiteralPath $File)) -or (Get-Item -LiteralPath $File).Length -lt 100)) {
            throw 'Database dump is missing or unexpectedly empty'
        }
    }
    finally { Remove-Item -LiteralPath $private -Recurse -Force }
}
function Write-BMState([string]$Backup, $State) {
    $json = ConvertTo-Json -InputObject $State -Depth 10
    [IO.File]::WriteAllText((Join-Path $Backup 'state.json'), $json, (New-Object Text.UTF8Encoding($false)))
}
function Undo-BMFiles([string]$Backup, $State) {
    $records = @($State.Files)
    [array]::Reverse($records)
    foreach ($record in $records) {
        if ($record.Existed) {
            $original = Join-Path $Backup $record.Backup
            if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash -ne $record.OriginalHash) {
                throw 'Backup file checksum mismatch'
            }
            Copy-Item -LiteralPath $original -Destination $record.Destination -Force
        }
        elseif (Test-Path -LiteralPath $record.Destination) {
            Remove-Item -LiteralPath $record.Destination -Force
        }
    }
}
