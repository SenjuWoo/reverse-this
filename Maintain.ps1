# Keep the local Reverse THIS! kit healthy without touching user work.
# Dry-run by default; -Apply removes only explicitly owned disposable files.
[CmdletBinding()]
param(
    [string]$Root,
    [string]$PointerPath,
    [switch]$Apply,
    [switch]$UpdateTools,
    [switch]$Test,
    [switch]$All,
    # The newest rollback of a tool is also removed once it is this old and the tool's current
    # install still verifies against its receipt. 0 keeps the newest rollback forever.
    [int]$RollbackDays = 14
)

$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 started from a PowerShell 7 shell (install.cmd from a pwsh terminal, an
# agent's pwsh tool) inherits 7's module folders first and then cannot load Get-FileHash. Drop
# those entries so 5.1 resolves its own modules; PowerShell 7 itself is left alone.
if ($PSVersionTable.PSEdition -ne 'Core' -and $env:PSModulePath) {
    $env:PSModulePath = (@($env:PSModulePath -split ';' | Where-Object { $_ -and $_ -notmatch '\\PowerShell\\|\\microsoft\.powershell_[^\\]*\\' }) -join ';')
}
if (-not $Root) { $Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
$Root = [IO.Path]::GetFullPath($Root).TrimEnd('\')
if (-not $PointerPath) { $PointerPath = Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json' }
$sandbox = Join-Path $Root 'sandbox'
$statePath = Join-Path $sandbox 'installed.json'
$stale = New-Object System.Collections.ArrayList
$failures = New-Object System.Collections.ArrayList
$ownerMismatch = $false

function Get-Normalized { param([string]$Path) return [IO.Path]::GetFullPath($Path).TrimEnd('\') }
function Test-UnderRoot {
    param([string]$Path, [string]$Parent)
    $p = Get-Normalized $Path
    $r = (Get-Normalized $Parent) + '\'
    return $p.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)
}

# A junction or symlink is never a disposable target, even when its name looks owned.
function Test-ReparsePoint {
    param([string]$Path)
    $p = Get-Normalized $Path
    while ($p) {
        if (Test-Path -LiteralPath $p) {
            if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { return $true }
        }
        $parent = Split-Path -Parent $p
        if (-not $parent -or $parent -eq $p) { break }
        $p = $parent
    }
    return $false
}

# `<tool-id>-<guid>` from the installer and `source-<version>-<guid>` from the updater:
# every source rollback is one group, whatever version it came from.
function Get-RollbackGroup {
    param([string]$Name)
    $group = if ($Name -match '^(.*?)-[0-9a-f]{8,}$') { $Matches[1] } else { $Name }
    if ($group -match '^source-\d+\.\d+\.\d+$') { return 'source' }
    return $group
}

# Only these paths can be deleted; target work, tools and manual payloads are excluded.
function Test-CleanupAllowed {
    param([string]$Path)
    $p = Get-Normalized $Path
    foreach ($base in @((Join-Path $sandbox 'tmp'), (Join-Path $sandbox 'backups'), (Join-Path $sandbox 'work\runtime-smoke'))) {
        if (Test-UnderRoot $p $base) { return $true }
    }
    if ((Split-Path -Parent $p) -eq (Get-Normalized $sandbox) -and (Split-Path -Leaf $p) -match '^installed\.json\.pre-.*\.json$') { return $true }
    if ((Split-Path -Parent $p) -eq (Get-Normalized (Split-Path -Parent $PointerPath)) -and (Split-Path -Leaf $p) -match '^kit\.json\.pre-.*$') { return $true }
    # Leftover audit transcripts that no run writes any more.
    if ((Split-Path -Parent $p) -eq (Get-Normalized (Join-Path $sandbox 'log')) -and (Split-Path -Leaf $p) -like 'audit-*') { return $true }
    if ((Split-Path -Leaf $p) -eq '__pycache__') {
        foreach ($base in @((Join-Path $Root 'scripts'), (Join-Path $Root 'tests'), (Join-Path $Root 'kit'))) {
            if (Test-UnderRoot $p $base) { return $true }
        }
    }
    return $false
}

function Add-Stale {
    param([string]$Path, [string]$Reason)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    if (-not (Test-CleanupAllowed $Path)) { [void]$failures.Add("refused non-owned cleanup target: $Path"); return }
    if (Test-ReparsePoint $Path) { [void]$failures.Add("refused linked cleanup target: $Path"); return }
    $item = Get-Item -LiteralPath $Path -Force
    $bytes = $item.Length
    if ($item.PSIsContainer) {
        # Windows PowerShell 5.1 deletes through a junction nested in the tree, so one link refuses the whole target.
        $children = @(Get-ChildItem -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue)
        if ($children | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) { [void]$failures.Add("refused cleanup target containing a link: $Path"); return }
        $bytes = ($children | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum
    }
    [void]$stale.Add([pscustomobject]@{ Path = $Path; Reason = $Reason; Bytes = [int64]$(if ($null -eq $bytes) { 0 } else { $bytes }) })
}

function Remove-Stale {
    param($Items)
    foreach ($item in $Items) {
        try {
            # Revalidate immediately before the destructive operation.
            if (-not (Test-CleanupAllowed $item.Path) -or (Test-ReparsePoint $item.Path)) { throw 'cleanup target changed ownership or became a link' }
            Remove-Item -LiteralPath $item.Path -Recurse -Force -ErrorAction Stop
            Write-Host ("removed {0} ({1})" -f $item.Path, $item.Reason)
        } catch {
            [void]$failures.Add("$($item.Path): $($_.Exception.Message)")
        }
    }
}

# Why the newest rollback of a tool must stay, or $null when it may go: the tool's current install
# has to verify against its receipt (every bound file present with its recorded SHA-256), and a
# rollback holding the only copy of the tool's portable data (catalog `portable_data`) is kept.
function Get-RollbackKeepReason {
    param([string]$Id, [string]$Backup)
    if ($Id -eq 'source') { return 'kit source rollback (no receipt to verify against)' }
    if (-not $script:MaintainState) { return 'no readable installed manifest' }
    $row = $script:MaintainState.tools.$Id
    if (-not $row) { return 'the tool is not in the installed manifest' }
    if (-not $row.dir -or $row.owned -eq $false) { return 'no owned install to verify' }
    $toolDir = Join-Path $Root ([string]$row.dir)
    $files = @(if ($row.files) { $row.files.PSObject.Properties })
    if (-not $files.Count) { return 'the current install has no file receipt' }
    foreach ($file in $files) {
        $path = Join-Path $toolDir $file.Name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return "the current install is missing $($file.Name)" }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne [string]$file.Value) { return "the current $($file.Name) does not match its receipt" }
    }
    $tool = @($script:MaintainCatalog | Where-Object { $_.id -eq $Id }) | Select-Object -First 1
    if ($tool -and $tool.portable_data) {
        $carried = [string]$tool.portable_data
        if ((Test-Path -LiteralPath (Join-Path $Backup $carried)) -and -not (Test-Path -LiteralPath (Join-Path $toolDir $carried))) {
            return "it holds the only copy of $carried"
        }
    }
    return $null
}

function Write-AtomicText {
    param([string]$Path, [string]$Text)
    $temp = $Path + '.new'
    [IO.File]::WriteAllText($temp, $Text, (New-Object Text.UTF8Encoding $false))
    $replacing = Test-Path -LiteralPath $Path
    if ($replacing) {
        # Antivirus and indexers can briefly hold the old file on Windows.
        foreach ($attempt in 1..3) {
            try { [IO.File]::Replace($temp, $Path, [NullString]::Value); return }
            catch { if ($attempt -eq 3) { throw }; Start-Sleep -Milliseconds 50 }
        }
    } else { [IO.File]::Move($temp, $Path) }
}

# Repair either owner record, or both, from the current checkout. A pointer that
# names another existing kit, or a manifest that is not a usable owner, is ambiguous.
function Repair-Owner {
    $pointerExists = Test-Path -LiteralPath $PointerPath -PathType Leaf
    $stateExists = Test-Path -LiteralPath $statePath -PathType Leaf
    if (-not $pointerExists -and -not $stateExists) { return }

    $receipt = $null
    $state = $null
    if ($pointerExists) {
        try { $receipt = Get-Content -LiteralPath $PointerPath -Raw -Encoding UTF8 | ConvertFrom-Json }
        catch { throw "owner pointer is unreadable: $PointerPath" }
    }
    if ($stateExists) {
        try {
            $state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($state.schema -ne 1 -or -not $state.tools -or -not @($state.tools.PSObject.Properties).Count) { throw 'installed state is not a usable owner manifest' }
        } catch { throw "owner repair refused: $($_.Exception.Message)" }
    } else {
        # A fresh clone or a removed sandbox owns no tools here, so there is nothing to repair.
        # The installer replaces a pointer to a deleted kit; a live owner elsewhere stays registered.
        Write-Host "no installed manifest at $statePath; owner records left unchanged"
        return
    }

    if ($pointerExists -and (Test-ReparsePoint $PointerPath)) {
        throw "owner pointer is a reparse point; refusing to write through it: $PointerPath"
    }
    if (Test-ReparsePoint $statePath) {
        throw "installed manifest is a reparse point; refusing to write through it: $statePath"
    }
    $pointerParent = Split-Path -Parent $PointerPath
    if (Test-Path -LiteralPath $pointerParent -PathType Container) {
        if (Test-ReparsePoint $pointerParent) { throw "owner pointer parent is a reparse point: $pointerParent" }
    } else {
        New-Item -ItemType Directory -Force -Path $pointerParent | Out-Null
    }

    $needPointer = -not $pointerExists -or (
        -not $receipt.kit_root -or (Get-Normalized ([string]$receipt.kit_root)) -ne $Root -or
        -not $receipt.installed_json -or (Get-Normalized ([string]$receipt.installed_json)) -ne $statePath -or
        -not $receipt.bin -or (Get-Normalized ([string]$receipt.bin)) -ne (Join-Path $Root 'sandbox\bin')
    )
    $stateOwner = [string]$state.kit_root
    $needState = -not $stateOwner -or (Get-Normalized $stateOwner) -ne $Root

    if ($needPointer -and $receipt.kit_root -and (Get-Normalized ([string]$receipt.kit_root)) -ne $Root -and
        (Test-Path -LiteralPath ([string]$receipt.kit_root) -PathType Container)) {
        Write-Host "owner pointer names another existing kit; leaving both records untouched: $($receipt.kit_root)"
        throw "owner pointer names another existing kit: $($receipt.kit_root)"
    }
    if ($needState -and $stateOwner -and (Get-Normalized $stateOwner) -ne $Root -and
        (Test-Path -LiteralPath $stateOwner -PathType Container)) {
        Write-Host "installed manifest names another existing kit; leaving both records untouched: $stateOwner"
        throw "installed manifest names another existing kit: $stateOwner"
    }
    if (-not $needPointer -and -not $needState) { return }

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $stateBackup = "$statePath.pre-move-$stamp.json"
    $pointerBackup = if ($pointerExists) { "$PointerPath.pre-move-$stamp" } else { $null }
    Copy-Item -LiteralPath $statePath -Destination $stateBackup
    if ($pointerExists) { Copy-Item -LiteralPath $PointerPath -Destination $pointerBackup }
    try {
        if ($needState) {
            $state.kit_root = $Root
            Write-AtomicText -Path $statePath -Text ($state | ConvertTo-Json -Depth 100)
        }
        if ($needPointer -or $needState) {
            $new = [ordered]@{
                java_home = if ($receipt) { $receipt.java_home } else { $state.java_home }
                bin = (Join-Path $Root 'sandbox\bin')
                installed_json = $statePath
                kit_root = $Root
            }
            Write-AtomicText -Path $PointerPath -Text ($new | ConvertTo-Json)
        }
        $readState = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
        $readPointer = Get-Content -LiteralPath $PointerPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ((Get-Normalized $readState.kit_root) -ne $Root -or (Get-Normalized $readPointer.kit_root) -ne $Root) { throw 'repaired owner records did not read back consistently' }
        Write-Host "repaired owner records: $Root (state backup: $stateBackup; pointer backup: $pointerBackup)"
    } catch {
        Copy-Item -LiteralPath $stateBackup -Destination $statePath -Force -ErrorAction SilentlyContinue
        if ($pointerExists) {
            Copy-Item -LiteralPath $pointerBackup -Destination $PointerPath -Force -ErrorAction SilentlyContinue
        } elseif (Test-Path -LiteralPath $PointerPath) {
            Remove-Item -LiteralPath $PointerPath -Force -ErrorAction SilentlyContinue
        }
        throw "owner repair rolled back: $($_.Exception.Message)"
    }
}

function Get-ValidationPython {
    foreach ($candidate in @($env:UABS_PYTHON, (Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source))) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { return $candidate }
    }
    return $null
}

function Test-Packaged {
    $catalog = Get-Content -LiteralPath (Join-Path $Root 'catalog\tools.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $catalog.tools -or -not @($catalog.tools).Count) { throw 'catalog/tools.json has no tools' }
    $version = (Get-Content -LiteralPath (Join-Path $Root 'VERSION') -Raw -Encoding UTF8).Trim()
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'VERSION is not semantic' }
    foreach ($name in @('Maintain.ps1', 'maintain.cmd', 'Install-Modkit.ps1', 'catalog\tools.json')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $name))) { throw "packaged file missing: $name" }
    }
    Write-Host "packaged checks ok: $version, $($catalog.tools.Count) tools"
}

function Test-Local {
    $tests = Join-Path $Root 'tests'
    if (Test-Path -LiteralPath (Join-Path $tests 'test_catalog.py') -PathType Leaf) {
        $python = Get-ValidationPython
        if ($python) {
            & $python (Join-Path $tests 'test_catalog.py')
            if ($LASTEXITCODE -ne 0) { throw 'catalog test failed' }
            & $python (Join-Path $tests 'test_encyclopedia.py')
            if ($LASTEXITCODE -ne 0) { throw 'encyclopedia test failed' }
            return
        }
    }
    Test-Packaged
}

if (-not (Test-Path -LiteralPath $sandbox -PathType Container)) {
    if ($UpdateTools) {
        # The installer creates the sandbox; no cleanup or repair can run before it exists.
    } elseif ($Apply -or $All) {
        Write-Host "No installed kit state under $Root; nothing to clean."
        exit 0
    } else {
        Test-Packaged
        exit 0
    }
} else {
    if (Test-Path -LiteralPath $statePath -PathType Leaf) {
        try {
            $state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            $stateOwner = [string]$state.kit_root
            if ($stateOwner -and (Get-Normalized $stateOwner) -ne $Root) {
                $ownerMismatch = $true
                Write-Host "owner state points at $stateOwner; -Apply validates and repairs both records."
            }
        } catch { Write-Host "installed state is unreadable: $statePath" }
    }
}

if ($All) { $Apply = $true; $UpdateTools = $true; $Test = $true }
if (Test-Path -LiteralPath $sandbox -PathType Container) {
    $cleanupLock = $null
    if ($Apply) {
        $lockPath = Join-Path $sandbox '.install.lock'
        try { $cleanupLock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
        catch { throw 'Another installer is using this kit; maintenance was not started.' }
    }
    try {
        if ($Apply) { Repair-Owner }
        # The newest rollback payload of each tool and the newest state snapshot are the
        # recovery floor (the installer applies the same rule after each run). Past -RollbackDays
        # the newest one goes too, but only while the tool it would restore still verifies.
        $script:MaintainState = $null
        $script:MaintainCatalog = @()
        try { $script:MaintainState = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json } catch { }
        try { $script:MaintainCatalog = @((Get-Content -LiteralPath (Join-Path $Root 'catalog\tools.json') -Raw -Encoding UTF8 | ConvertFrom-Json).tools) } catch { }
        $backups = Join-Path $sandbox 'backups'
        if (Test-Path -LiteralPath $backups) {
            $groups = Get-ChildItem -LiteralPath $backups -Directory -Force -ErrorAction SilentlyContinue |
                Group-Object { Get-RollbackGroup $_.Name }
            foreach ($group in $groups) {
                $sorted = @($group.Group | Sort-Object LastWriteTime -Descending)
                $sorted | Select-Object -Skip 1 | ForEach-Object { Add-Stale $_.FullName 'old tool rollback' }
                if ($RollbackDays -gt 0 -and $sorted[0].LastWriteTime -lt (Get-Date).AddDays(-$RollbackDays)) {
                    $keep = Get-RollbackKeepReason -Id $group.Name -Backup $sorted[0].FullName
                    if ($keep) { Write-Host ("  kept rollback {0}: {1}" -f $sorted[0].Name, $keep) }
                    else { Add-Stale $sorted[0].FullName ("rollback older than {0} days; the current tool verifies" -f $RollbackDays) }
                }
            }
        }
        $logs = Join-Path $sandbox 'log'
        if (Test-Path -LiteralPath $logs) {
            Get-ChildItem -LiteralPath $logs -File -Filter 'audit-*' -Force -ErrorAction SilentlyContinue |
                ForEach-Object { Add-Stale $_.FullName 'stale audit transcript' }
        }
        Get-ChildItem -LiteralPath $sandbox -File -Filter 'installed.json.pre-*.json' -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -Skip 1 |
            ForEach-Object { Add-Stale $_.FullName 'old installed-state snapshot' }
        if (Test-Path -LiteralPath $PointerPath) {
            Get-ChildItem -LiteralPath (Split-Path -Parent $PointerPath) -File -Filter 'kit.json.pre-*' -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime -Descending | Select-Object -Skip 3 |
                ForEach-Object { Add-Stale $_.FullName 'old owner-pointer backup' }
        }
        $tmp = Join-Path $sandbox 'tmp'
        if (Test-Path -LiteralPath $tmp) {
            Get-ChildItem -LiteralPath $tmp -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.LastWriteTime -lt (Get-Date).AddHours(-24) -or (Test-ReparsePoint $_.FullName) } |
                ForEach-Object { Add-Stale $_.FullName 'installer temp older than 24h or linked entry' }
        }
        $smoke = Join-Path $sandbox 'work\runtime-smoke'
        if (Test-Path -LiteralPath $smoke) {
            Get-ChildItem -LiteralPath $smoke -Directory -Filter 'run-*' -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime -Descending | Select-Object -Skip 1 |
                ForEach-Object { Add-Stale $_.FullName 'old smoke run' }
        }
        # Only source/test caches; never sandbox/work, sandbox/manual or third-party tools.
        foreach ($base in @((Join-Path $Root 'scripts'), (Join-Path $Root 'tests'), (Join-Path $Root 'kit'))) {
            if (Test-Path -LiteralPath $base) {
                Get-ChildItem -LiteralPath $base -Recurse -Directory -Filter '__pycache__' -Force -ErrorAction SilentlyContinue |
                    ForEach-Object { Add-Stale $_.FullName 'generated Python cache' }
            }
        }
        $bytes = [int64](($stale | Measure-Object -Property Bytes -Sum).Sum | ForEach-Object { if ($null -eq $_) { 0 } else { $_ } })
        Write-Host ("{0}: {1} stale item(s), {2:N1} MB" -f $Root, $stale.Count, ($bytes / 1MB))
        $stale | ForEach-Object { Write-Host ("  {0}  {1:N1} MB  {2}" -f $_.Reason, ($_.Bytes / 1MB), $_.Path) }
        if ($Apply -and $stale.Count) { Remove-Stale $stale }
    } finally { if ($cleanupLock) { $cleanupLock.Dispose() } }
}

if ($UpdateTools) {
    $hostExe = (Get-Process -Id $PID).Path
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'Install-Modkit.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'tool update failed' }
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'Install-Modkit.ps1') -Doctor
    if ($LASTEXITCODE -ne 0) { throw 'doctor failed' }
}
if ($Test) { Test-Local }
# Write-Error under $ErrorActionPreference = 'Stop' throws on the first record, so only the first
# failure was ever reported; write every one to stderr, then fail.
if ($failures.Count) { foreach ($failure in $failures) { [Console]::Error.WriteLine("maintain: $failure") }; exit 1 }
if (-not $Apply -and -not $Test -and ($stale.Count -or $ownerMismatch)) { Write-Host 'Report only. Re-run with -Apply to repair or remove kit-owned leftovers.'; exit 1 }
exit 0
