#Requires -Version 5.1
<#
.SYNOPSIS
  Install the Reverse THIS! modkit into stable paths under this repo.

.DESCRIPTION
  Downloads the current official Windows build of each tool in catalog/tools.json
  into sandbox\tools and writes shims in sandbox\bin. A later chat reads
  sandbox\installed.json or %LOCALAPPDATA%\ReverseThis\kit.json.
  It does not search the disk for tools you already installed somewhere else.
#>
[CmdletBinding()]
param(
    [switch]$Plan,
    [switch]$SelfTest,
    [switch]$Doctor,
    [switch]$Json,
    [switch]$DebugLog,
    [switch]$Force,
    [switch]$NoUpdate,
    [switch]$Offline,
    [switch]$Refresh,
    [double]$ResolveTtlHours = 12,
    [string]$InstallRoot,
    [string[]]$ToolDirectories,
    [string[]]$Only
)

$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 started from a PowerShell 7 shell (install.cmd from a pwsh terminal, an
# agent's pwsh tool) inherits 7's module folders first and then cannot load Get-FileHash. Drop
# those entries so 5.1 resolves its own modules; PowerShell 7 itself is left alone.
if ($PSVersionTable.PSEdition -ne 'Core' -and $env:PSModulePath) {
    $env:PSModulePath = (@($env:PSModulePath -split ';' | Where-Object { $_ -and $_ -notmatch '\\PowerShell\\|\\microsoft\.powershell_[^\\]*\\' }) -join ';')
}
$KitRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SourceRoot = $KitRoot
$CatalogPath = Join-Path $KitRoot 'catalog\tools.json'
$FixturePath = Join-Path $KitRoot 'catalog\asset-pattern-fixtures.json'
$Sandbox = Join-Path $KitRoot 'sandbox'
$BinDir = Join-Path $Sandbox 'bin'
$ToolsDir = Join-Path $Sandbox 'tools'
$TmpDir = Join-Path $Sandbox 'tmp'
$LogDir = Join-Path $Sandbox 'log'
$LogPath = Join-Path $LogDir 'modkit.log'
$StatePath = Join-Path $Sandbox 'installed.json'
$ResolveCachePath = Join-Path $Sandbox 'cache\resolve.json'
$PointerDir = Join-Path $env:LOCALAPPDATA 'ReverseThis'
$PointerPath = Join-Path $PointerDir 'kit.json'

# Compare stable numeric versions; unknown release labels require an exact match.
function Compare-ToolVersion {
    param([string]$Left, [string]$Right)
    if ($Left -eq $Right) { return 0 }
    $a = [regex]::Match($Left, '^v?(\d+(?:\.\d+){1,3})(?:-stable)?$')
    $b = [regex]::Match($Right, '^v?(\d+(?:\.\d+){1,3})(?:-stable)?$')
    if (-not $a.Success -or -not $b.Success) { return $null }
    $av = [version](($a.Groups[1].Value.Split('.') + @('0','0','0','0'))[0..3] -join '.')
    $bv = [version](($b.Groups[1].Value.Split('.') + @('0','0','0','0'))[0..3] -join '.')
    return $av.CompareTo($bv)
}

# A checkout consumes the registered owner's tools; only an explicit root creates another installation.
function Resolve-OwnerRoot {
    param([string]$Source, [string]$ExplicitRoot, [string]$Pointer)
    if ($ExplicitRoot) {
        $full = [IO.Path]::GetFullPath($ExplicitRoot)
        if (-not [IO.Path]::IsPathRooted($ExplicitRoot) -or $full -eq [IO.Path]::GetPathRoot($full)) { throw 'InstallRoot must be an absolute non-root directory.' }
        return $full.TrimEnd('\')
    }
    if (-not (Test-Path -LiteralPath $Pointer -PathType Leaf)) { return $Source }
    $receipt = Get-Content -LiteralPath $Pointer -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $receipt.kit_root -or -not [IO.Path]::IsPathRooted($receipt.kit_root)) { throw 'Invalid Reverse THIS! owner pointer: kit_root must be absolute.' }
    $owner = [IO.Path]::GetFullPath($receipt.kit_root).TrimEnd('\')
    # A deleted kit, or this checkout before its sandbox existed again, leaves a pointer that names
    # no other owner. Install here; Save-State backs the old pointer up before rewriting it.
    # Another existing folder with a broken receipt stays ambiguous and still fails below.
    $sourceFull = [IO.Path]::GetFullPath($Source).TrimEnd('\')
    if ($owner -eq $sourceFull -or -not (Test-Path -LiteralPath $owner -PathType Container)) {
        $expectedState = Join-Path $owner 'sandbox\installed.json'
        if (-not (Test-Path -LiteralPath $expectedState -PathType Leaf)) {
            if ($owner -ne $sourceFull) { Write-Host "Owner pointer names a kit that no longer exists ($owner); this checkout becomes the owner." }
            return $sourceFull
        }
    }
    $expectedState = Join-Path $owner 'sandbox\installed.json'
    $expectedBin = Join-Path $owner 'sandbox\bin'
    if ($receipt.installed_json -ne $expectedState -or $receipt.bin -ne $expectedBin -or
        -not (Test-Path -LiteralPath $expectedState -PathType Leaf)) { throw 'Invalid Reverse THIS! owner pointer: manifest/bin do not match the registered root.' }
    $state = Get-Content -LiteralPath $expectedState -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($state.schema -ne 1 -or -not $state.kit_root -or $state.kit_root.TrimEnd('\') -ne $owner -or -not $state.tools) { throw 'Invalid Reverse THIS! installed owner receipt.' }
    if ((Get-Item -LiteralPath $owner -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing a linked owner root.' }
    $ancestor = Split-Path -Parent $owner
    while ($ancestor) {
        if ((Test-Path -LiteralPath $ancestor) -and ((Get-Item -LiteralPath $ancestor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Refusing a linked owner ancestor: $ancestor" }
        $parent = Split-Path -Parent $ancestor
        if ($parent -eq $ancestor) { break }
        $ancestor = $parent
    }
    return $owner
}

# App-owned and virtual-environment interpreters must never become shared prerequisites.
function Test-PrivateRuntimePath {
    param([string]$Path)
    return $Path -match '(?i)[\\/](\.cache[\\/]codex-runtimes|OpenAI[\\/]Codex[\\/]runtimes|AnthropicClaude[\\/]app-[^\\/]+|hermes-agent[\\/]venv|hermes[\\/](tools|installs)|node_modules)[\\/]'
}

# Probe the base interpreter rather than trusting a Windows Store alias or launcher name.
function Test-SharedPython {
    param([string]$Executable, [string[]]$Prefix = @())
    try {
        if (Test-PrivateRuntimePath $Executable) { return $null }
        # Not $args: that is PowerShell's automatic variable for unbound arguments.
        $probeArgs = @($Prefix) + @('-I','-c','import json,sys,venv; print(json.dumps(dict(exe=sys.executable,base=sys.base_prefix,prefix=sys.prefix,version=list(sys.version_info[:3]))))')
        $json = (& $Executable @probeArgs 2>$null | Out-String).Trim() | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0 -or $json.base -ne $json.prefix -or (Test-PrivateRuntimePath $json.exe) -or
            [version]($json.version -join '.') -lt $(if ($script:MinimumPython) { $script:MinimumPython } else { [version]'3.10' }) -or -not (Test-Path -LiteralPath $json.exe -PathType Leaf)) { return $null }
        return [string]$json.exe
    } catch { return $null }
}

# Honor explicit process/user bindings before PATH and the Python manager's documented user locations.
function Find-SharedPython {
    foreach ($scope in @('Process','User')) {
        $binding = [Environment]::GetEnvironmentVariable('UABS_PYTHON', $scope)
        if ($binding) {
            $found = Test-SharedPython $binding
            if (-not $found) { throw "UABS_PYTHON ($scope) is not a compatible shared base Python with venv: $binding" }
            return $found
        }
    }
    foreach ($name in @('python','python3')) {
        foreach ($command in @(Get-Command $name -All -CommandType Application -ErrorAction SilentlyContinue)) {
            $found = Test-SharedPython $command.Source
            if ($found) { return $found }
        }
    }
    foreach ($command in @(Get-Command py -All -CommandType Application -ErrorAction SilentlyContinue)) {
        $found = Test-SharedPython $command.Source @('-3')
        if ($found) { return $found }
    }
    foreach ($pattern in @('Python\pythoncore-*\python.exe','Programs\Python\Python*\python.exe')) {
        foreach ($file in @(Get-Item -Path (Join-Path $env:LOCALAPPDATA $pattern) -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)) {
            $found = Test-SharedPython $file.FullName
            if ($found) { return $found }
        }
    }
    return $null
}

# Only the official exact winget package is invoked; failing setup never masquerades as success.
function Install-RuntimePackage {
    param([string]$Id, [switch]$Upgrade)
    $winget = Get-Command winget -CommandType Application -ErrorAction SilentlyContinue
    if (-not $winget) { throw "Missing prerequisite $Id; winget is unavailable. Install that official package and retry." }
    $verb = if ($Upgrade) { 'upgrade' } else { 'install' }
    & $winget.Source $verb --id $Id -e --accept-package-agreements --accept-source-agreements --disable-interactivity | ForEach-Object { Write-KitLog -Detail "winget: $_" }
    # winget's documented no-applicable-upgrade status is a successful current installation.
    if ($LASTEXITCODE -ne 0 -and (-not $Upgrade -or $LASTEXITCODE -ne -1978335189)) { throw "winget $Id $verb failed ($LASTEXITCODE)" }
}

# Reuse one user Python; the manager installs a base only when no suitable base exists.
function Initialize-SharedPython {
    if ($script:PythonExe) { return $script:PythonExe }
    $found = Find-SharedPython
    $pythonChecked = Get-CachedResolution -Kind 'runtime-update' -Parts @('python')
    if ($found -and -not $NoUpdate -and -not $pythonChecked -and $found -match '(?i)[\\/]Python[\\/]pythoncore-(\d+\.\d+)-[^\\/]+[\\/]python.exe$') {
        $feature = $Matches[1]
        $manager = Get-Command pymanager -CommandType Application -ErrorAction SilentlyContinue
        if ($manager) {
            & $manager.Source install --update --yes $feature | ForEach-Object { Write-KitLog -Detail "pymanager: $_" }
            # A failed patch update keeps the working base (same rule as Node).
            if ($LASTEXITCODE -ne 0) { Write-KitLog "WARN Python manager patch update failed ($LASTEXITCODE); keeping $found" }
            $found = Find-SharedPython
            if (-not $found) { throw 'Shared Python was unavailable after its manager update.' }
        } else { Write-KitLog 'Shared Python retained; its Python manager is not callable for patch updates.' }
        Set-CachedResolution -Kind 'runtime-update' -Parts @('python') -Value 'checked'
    }
    if (-not $found) {
        $manager = Get-Command pymanager -CommandType Application -ErrorAction SilentlyContinue
        if (-not $manager) {
            Install-RuntimePackage 'Python.PythonInstallManager'
            $manager = Get-Command pymanager -CommandType Application -ErrorAction SilentlyContinue
            if (-not $manager) {
                $candidate = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\pymanager.exe'
                if (Test-Path -LiteralPath $candidate) { $manager = [pscustomobject]@{ Source=$candidate } }
            }
        }
        if (-not $manager) { throw 'Python install manager installed but pymanager was not found.' }
        & $manager.Source install --yes default | ForEach-Object { Write-KitLog -Detail "pymanager: $_" }
        if ($LASTEXITCODE -ne 0) { throw "Python manager install failed ($LASTEXITCODE)" }
        $found = Find-SharedPython
            if (-not $found) { throw 'Python manager completed but no compatible shared base Python was found.' }
    }
    $script:PythonExe = $found
    Write-KitLog "shared Python $found"
    return $found
}

# The REA package's actual engine range is narrower than the ASAR minimum.
function Test-CompatibleNodeVersion {
    param([string]$Version, [bool]$Rea)
    try { $v = [version]$Version.Trim().TrimStart('v') } catch { return $false }
    if (-not $Rea) { return $v -ge [version]'22.12.0' }
    return ($v.Major -eq 22 -and $v -ge [version]'22.23.4') -or
        ($v.Major -eq 24 -and $v -ge [version]'24.22.1') -or $v -ge [version]'26.12.1'
}

# Probe only Node, never GUI applications; npm must belong to the same installation.
function Find-SharedNode {
    param([bool]$Rea, [switch]$AllowIncompatible)
    $paths = @(@(Get-Command node -All -CommandType Application -ErrorAction SilentlyContinue) | ForEach-Object Source)
    $paths += Join-Path $env:ProgramFiles 'nodejs\node.exe'
    foreach ($path in @($paths | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Test-PrivateRuntimePath $path)) { continue }
        try {
            $version = (& $path --version 2>$null | Out-String).Trim()
            if ($LASTEXITCODE -ne 0 -or (-not $AllowIncompatible -and -not (Test-CompatibleNodeVersion $version $Rea))) { continue }
            $npm = Join-Path (Split-Path -Parent $path) 'npm.cmd'
            if (-not (Test-Path -LiteralPath $npm -PathType Leaf)) {
                if ($AllowIncompatible) { return [pscustomobject]@{node=$path; npm=$null; version=$version} }
                continue
            }
            return [pscustomobject]@{ node=$path; npm=$npm; version=$version }
        } catch { }
    }
    return $null
}

# A suitable Node/npm pair is kept; only missing or incompatible shared Node requests winget.
function Initialize-SharedNode {
    param([bool]$Rea)
    if ($script:Node -and (Test-CompatibleNodeVersion $script:Node.version $Rea)) { return $script:Node }
    $found = Find-SharedNode $Rea
    $existing = if ($found) { $found } else { Find-SharedNode $Rea -AllowIncompatible }
    # A compatible Node whose patch level was checked inside the resolve window needs no winget query.
    $nodeChecked = $found -and ($NoUpdate -or (Get-CachedResolution -Kind 'runtime-update' -Parts @('node')))
    if ($existing -and -not $nodeChecked) {
        $winget = Get-Command winget -CommandType Application -ErrorAction SilentlyContinue
        $managed = $false
        if ($winget -and $existing.node -eq (Join-Path $env:ProgramFiles 'nodejs\node.exe')) {
            try {
                & $winget.Source list --id OpenJS.NodeJS.LTS -e --accept-source-agreements --disable-interactivity 2>$null | Out-Null
                $managed = $LASTEXITCODE -eq 0
            } catch { Write-KitLog "Node owner query failed; existing runtime retained: $($_.Exception.Message)" }
        }
        if ($managed -and -not $NoUpdate) {
            # A patch upgrade is optional while a compatible Node already works: an
            # unanswered UAC prompt (winget 0x8A15010C) keeps that runtime instead of
            # failing every npm tool. Re-detect afterwards, because a half-done MSI may
            # have removed it; only then is the failure fatal.
            try { Install-RuntimePackage 'OpenJS.NodeJS.LTS' -Upgrade }
            catch {
                if (-not $found) { throw }
                Write-KitLog "WARN Node upgrade did not complete; keeping $($found.version): $($_.Exception.Message)"
            }
            $found = Find-SharedNode $Rea
        }
        if ($found -and -not $NoUpdate) { Set-CachedResolution -Kind 'runtime-update' -Parts @('node') -Value 'checked' }
        if (-not $found) { throw "Existing Node/npm $($existing.version) is incompatible and was preserved at $($existing.node). Update it through its owner; no parallel Node was installed." }
    }
    if (-not $found) {
        Install-RuntimePackage 'OpenJS.NodeJS.LTS'
        $found = Find-SharedNode $Rea
        if (-not $found) { throw 'Official Node LTS completed but a compatible shared Node/npm pair was not found. Restart the shell if PATH changed, or install a supported REA Node version.' }
    }
    $script:Node = $found
    Write-KitLog "shared Node $($found.version) $($found.node)"
    return $found
}

# Registry metadata resolves only packages this catalog owns; pins remain authoritative.
function Resolve-PackageVersion {
    param($Tool)
    # Every unpinned package tool follows its registry. capa is excluded: Install-One locks it to the
    # mandiant/capa release tag so the package matches its rules and signatures.
    if ($NoUpdate -or $Tool.package_version -or -not $Tool.package -or $Tool.id -eq 'capa') { return }
    if ($Tool.method -notin @('pip-venv', 'npm-tool', 'dotnet-tool')) { return }
    $parts = @([string]$Tool.method, [string]$Tool.package)
    $cached = Get-CachedResolution -Kind 'registry' -Parts $parts
    if ($cached -and [string]$cached.version -match '^\d+(\.\d+){1,3}$') {
        if ($Tool.method -eq 'npm-tool') { $Tool | Add-Member -NotePropertyName npm_integrity -NotePropertyValue ([string]$cached.npm_integrity) -Force }
        $Tool | Add-Member -NotePropertyName package_version -NotePropertyValue ([string]$cached.version) -Force
        return
    }
    if ($Tool.method -eq 'pip-venv') {
        $metadata = Invoke-RestMethod -Uri ('https://pypi.org/pypi/' + $Tool.package + '/json') -UseBasicParsing
        $version = [string]$metadata.info.version
    } elseif ($Tool.method -eq 'npm-tool') {
        $metadata = Invoke-RestMethod -Uri ('https://registry.npmjs.org/' + [Uri]::EscapeDataString($Tool.package) + '/latest') -UseBasicParsing
        $version = [string]$metadata.version
        $Tool | Add-Member -NotePropertyName npm_integrity -NotePropertyValue ([string]$metadata.dist.integrity) -Force
    } elseif ($Tool.method -eq 'dotnet-tool') {
        $metadata = Invoke-RestMethod -Uri ('https://api.nuget.org/v3-flatcontainer/' + $Tool.package.ToLowerInvariant() + '/index.json') -UseBasicParsing
        $version = @($metadata.versions | Where-Object { $_ -match '^\d+(\.\d+){1,3}$' } | Sort-Object { [version]$_ })[-1]
    } else { return }
    if (-not $version -or $version -notmatch '^\d+(\.\d+){1,3}$') { throw "Invalid stable package version for $($Tool.package): $version" }
    $Tool | Add-Member -NotePropertyName package_version -NotePropertyValue $version -Force
    Set-CachedResolution -Kind 'registry' -Parts $parts -Value ([pscustomobject]@{ version = [string]$version; npm_integrity = [string]$Tool.npm_integrity })
}

# Explicit existing owner receipts authorize reuse/update at their current location; no disk search is involved.
function Initialize-ExternalTools {
    param($Catalog)
    $script:ToolReceipts = @{}
    $directories = @($ToolDirectories)
    foreach ($root in @($env:UABS_TOOL_ROOTS -split ';' | Where-Object { $_ })) {
        $directories += $root
        foreach ($tool in $Catalog.tools) {
            $directories += Join-Path $root $tool.id
            $directories += Join-Path $root ('sandbox\tools\' + $tool.id)
        }
    }
    foreach ($directory in @($directories | Where-Object { $_ } | Select-Object -Unique)) {
        $full = [IO.Path]::GetFullPath($directory).TrimEnd('\')
        if (-not [IO.Path]::IsPathRooted($directory) -or $full -eq [IO.Path]::GetPathRoot($full).TrimEnd('\')) { throw 'ToolDirectories requires explicit non-root absolute directories.' }
        $receiptPath = Join-Path $full '.kit-record.json'
        if (-not (Test-Path -LiteralPath $receiptPath)) {
            if ($directory -in $ToolDirectories) { throw "Missing explicit owner receipt: $receiptPath" }
            continue
        }
        $row = Get-Content -LiteralPath $receiptPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($row.owner -ne 'reverse-this' -or $row.id -notin $Catalog.tools.id -or -not $row.version -or -not $row.files -or -not @($row.files.PSObject.Properties).Count) {
            if ($directory -in $ToolDirectories) { throw "Not a verified Reverse THIS! owner receipt: $receiptPath" }
            Write-Host "Unverified external receipt retained without adoption: $receiptPath"
            continue
        }
        if ($script:ToolReceipts.ContainsKey($row.id)) { throw "Duplicate tool receipt: $($row.id)" }
        foreach ($file in $row.files.PSObject.Properties) {
            if ([IO.Path]::IsPathRooted($file.Name) -or $file.Name -match ':|(^|[\\/])\.\.([\\/]|$)') { throw "Invalid external receipt path: $($file.Name)" }
            $target = [IO.Path]::GetFullPath((Join-Path $full $file.Name))
            if (-not $target.StartsWith($full + '\', [StringComparison]::OrdinalIgnoreCase) -or $file.Value -notmatch '^[a-fA-F0-9]{64}$' -or
                -not (Test-Path -LiteralPath $target -PathType Leaf) -or (Get-Sha256Hex $target) -ne $file.Value) { throw "Invalid external receipt file: $($file.Name)" }
        }
        $script:ToolReceipts[$row.id] = [pscustomobject]@{ directory=$full; record=$row }
        Assert-OwnedToolPath $full
    }
}

# Every installer, doctor and rollback resolves the same explicit owner location.
function Get-ToolDirectory {
    param([string]$Id)
    if ($script:ToolReceipts -and $script:ToolReceipts.ContainsKey($Id)) { return $script:ToolReceipts[$Id].directory }
    return Join-Path $ToolsDir $Id
}

# Verify the files bound by an existing receipt before reusing a cached tool.
# Unknown/corrupt receipts and changed bytes are not trusted evidence.
function Get-ToolReceiptStatus {
    param($Row, [string]$Directory, [string]$ToolId)
    if (-not $Row -or $Row.id -ne $ToolId) { return 'missing' }
    if (-not $Row.PSObject.Properties['files'] -or -not @($Row.files.PSObject.Properties).Count) { return 'missing' }
    $root = [IO.Path]::GetFullPath($Directory).TrimEnd('\')
    foreach ($file in $Row.files.PSObject.Properties) {
        if ([IO.Path]::IsPathRooted($file.Name) -or $file.Name -match ':|(^|[\\/])\.\.([\\/]|$)') { return 'corrupt' }
        $target = [IO.Path]::GetFullPath((Join-Path $root $file.Name))
        if (-not $target.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) { return 'corrupt' }
        if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { return 'changed' }
        if ((Get-Item -LiteralPath $target -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { return 'linked' }
        if ($file.Value -notmatch '^[a-fA-F0-9]{64}$' -or (Get-Sha256Hex $target) -ne $file.Value) { return 'changed' }
    }
    return 'ok'
}

# Bind shims and representative package/source metadata to installed bytes without executing GUI tools.
function Get-ShimStatus {
    param($Tool, $Row)
    $hashes = $null
    if ($Row -and $Row.PSObject.Properties['shim_sha256']) { $hashes = $Row.shim_sha256 }
    $legacy = $false
    $shims = @(ConvertTo-Array $Tool.shims)
    if (-not $shims.Count) { return 'ok' }
    foreach ($shim in $shims) {
        $path = Join-Path $BinDir ($shim.name + '.cmd')
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return "missing:$($shim.name)" }
        if ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { return "linked:$($shim.name)" }
        if (-not $hashes) { $legacy = $true; continue }
        $hasKey = if ($hashes -is [System.Collections.IDictionary]) { $hashes.ContainsKey($shim.name) } else { $null -ne $hashes.PSObject.Properties[$shim.name] }
        if (-not $hasKey) { $legacy = $true; continue }
        $expected = if ($hashes -is [System.Collections.IDictionary]) { $hashes[$shim.name] } else { $hashes.($shim.name) }
        if ((Get-Sha256Hex $path) -ne [string]$expected) { return "changed:$($shim.name)" }
    }
    if ($legacy) { return 'legacy' }
    return 'ok'
}

function Set-ShimReceipt {
    param($Tool, $Row)
    $shimHashes = @{}
    foreach ($shim in (ConvertTo-Array $Tool.shims)) {
        $shimPath = Join-Path $BinDir ($shim.name + '.cmd')
        if (Test-Path -LiteralPath $shimPath -PathType Leaf) { $shimHashes[$shim.name] = Get-Sha256Hex $shimPath }
    }
    $Row | Add-Member -NotePropertyName shim_sha256 -NotePropertyValue $shimHashes -Force
    return $Row
}

function Add-ToolReceipt {
    param($Tool, $Row, [string]$Directory)
    $files = @{}
    foreach ($shim in (ConvertTo-Array $Tool.shims)) {
        $file = Find-ToolFile -Root $Directory -Glob $shim.exe_glob -Prefer $shim.prefer_path
        if ($file) { $files[$file.FullName.Substring($Directory.TrimEnd([IO.Path]::DirectorySeparatorChar).Length + 1)] = Get-Sha256Hex $file.FullName }
    }
    foreach ($name in @('package-lock.json','Scripts\python.exe')) {
        $file = Join-Path $Directory $name
        if (Test-Path -LiteralPath $file -PathType Leaf) { $files[$name] = Get-Sha256Hex $file }
    }
    if (-not $files.Count) {
        $file = Get-ChildItem -LiteralPath $Directory -Recurse -File | Where-Object { $_.Name -notlike '.kit-*' } | Select-Object -First 1
        if ($file) { $files[$file.FullName.Substring($Directory.TrimEnd([IO.Path]::DirectorySeparatorChar).Length + 1)] = Get-Sha256Hex $file.FullName }
    }
    $Row | Add-Member -NotePropertyName owner -NotePropertyValue 'reverse-this' -Force
    $Row | Add-Member -NotePropertyName files -NotePropertyValue $files -Force
    return Set-ShimReceipt -Tool $Tool -Row $Row
}

# Keep a numerically newer owned release rather than replacing it with an older channel's artifact.
function Get-NewerReleaseRecord {
    param($Tool, [string]$Directory, [string]$Version)
    $path = Join-Path $Directory '.kit-record.json'
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $row = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    $comparison = Compare-ToolVersion $row.version $Version
    if ($null -eq $comparison -or $comparison -le 0) { return $null }
    $marker = Join-Path $Directory '.kit-ok'
    if ((Test-Path -LiteralPath $marker) -and (Test-AlreadyInstalled -Dest $Directory -Marker ((Get-Content -LiteralPath $marker -Raw).Trim()))) { return $script:CachedRecord }
    return $null
}

function Write-KitLog {
    param([string]$Message, [switch]$Detail)
    if ($Detail -and -not $DebugLog) { return }
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Write-Host $line
    if (Test-Path $LogDir) {
        Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
    }
}

function Get-Catalog {
    return (Get-Content -LiteralPath $CatalogPath -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function ConvertTo-Array {
    param($Value)
    if ($null -eq $Value) { return @() }
    return @($Value)
}

function Get-ReleaseApiUrl {
    param([string]$Repo, [string]$Release)
    if ($Release) {
        return 'https://api.github.com/repos/{0}/releases/tags/{1}' -f $Repo, $Release
    }
    return 'https://api.github.com/repos/{0}/releases/latest' -f $Repo
}

function Get-RenderDocZipUrl {
    param([string]$Tag)
    if ($Tag -notmatch '^v(\d+\.\d+)$') {
        throw "RenderDoc tag '$Tag' is not a stable vMAJOR.MINOR tag"
    }
    $version = $Matches[1]
    return 'https://renderdoc.org/stable/{0}/RenderDoc_{0}_64.zip' -f $version
}

function Test-AllowedDownloadUrl {
    param([string]$Url)
    $uri = [Uri]$Url
    if ($uri.Scheme -ne 'https') { return $false }
    if ($uri.Host -eq 'github.com') { return $true }
    if ($uri.Host -eq 'objects.githubusercontent.com') { return $true }
    if ($uri.Host -eq 'release-assets.githubusercontent.com') { return $true }
    if ($uri.Host -eq 'renderdoc.org' -and $uri.AbsolutePath.StartsWith('/stable/')) { return $true }
    if ($uri.Host -eq 'virtualltek.com') {
        $path = $uri.AbsolutePath
        if ($path -eq '/download' -or $path -eq '/download/') { return $true }
        if ($path.StartsWith('/community/')) { return $true }
        if ($path.StartsWith('/wp-content/uploads/') -and $path.EndsWith('.zip')) { return $true }
        return $false
    }
    return $false
}

function Get-GitHubArchiveUrl {
    param([string]$Repo, [string]$Kind, [string]$Ref)
    if ($Repo -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw "bad repo $Repo" }
    if ($Ref -notmatch '^[A-Za-z0-9._+-]+$') { throw "bad ref $Ref" }
    if ($Kind -eq 'tag') { return "https://github.com/$Repo/archive/refs/tags/$Ref.zip" }
    if ($Kind -eq 'branch') { return "https://github.com/$Repo/archive/refs/heads/$Ref.zip" }
    if ($Kind -eq 'commit' -and $Ref -match '^[0-9a-f]{40}$') { return "https://github.com/$Repo/archive/$Ref.zip" }
    throw "bad archive kind $Kind"
}

function Resolve-FighterFactoryZipUrl {
    param([string]$DownloadHtml, [string]$TopicHtml)
    if (-not $DownloadHtml) {
        $DownloadHtml = Get-WebText 'https://virtualltek.com/download/'
    }
    $topic = [regex]::Match($DownloadHtml, 'href="(/community/[^"]*winport[^"]*)"')
    if (-not $topic.Success) { throw 'Fighter Factory download page has no Windows portable topic' }
    $topicPath = $topic.Groups[1].Value
    if ($topicPath -notmatch '^/community/[A-Za-z0-9][A-Za-z0-9./_-]*winport/?$') {
        throw "Fighter Factory topic path rejected: $topicPath"
    }
    if (-not $TopicHtml) {
        $TopicHtml = Get-WebText ('https://virtualltek.com' + $topicPath)
    }
    $found = [regex]::Matches($TopicHtml, 'https://virtualltek\.com/wp-content/uploads/[A-Za-z0-9_./-]+\.zip')
    $urls = @($found | ForEach-Object { $_.Value } | Select-Object -Unique)
    if ($urls.Count -ne 1) { throw "Fighter Factory portable zip count is $($urls.Count)" }
    if (-not (Test-AllowedDownloadUrl $urls[0])) { throw "refusing download URL $($urls[0])" }
    return [string]$urls[0]
}

function Select-OneAsset {
    param($Assets, [string]$Pattern)
    $regex = New-Object System.Text.RegularExpressions.Regex $Pattern
    $hits = @(ConvertTo-Array $Assets | Where-Object { $regex.IsMatch([string]$_.name) })
    if ($hits.Count -ne 1) {
        $names = (@($hits | ForEach-Object { $_.name })) -join ', '
        throw "pattern [$Pattern] matched $($hits.Count) assets: $names"
    }
    return $hits[0]
}

function Invoke-SelfTest {
    $failed = @()
    # Every receipt check hashes files; a host that lost Get-FileHash (an inherited PowerShell 7
    # module path) would report every installed tool as broken. First, before any other cmdlet
    # of that module loads it from the right place.
    try {
        $cmdletHash = (Get-FileHash -LiteralPath $CatalogPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($cmdletHash -notmatch '^[0-9a-f]{64}$') { $failed += 'Get-FileHash returned no digest' }
        elseif ((Get-Sha256Hex $CatalogPath) -ne $cmdletHash) { $failed += 'the receipt hasher disagrees with Get-FileHash' }
    } catch { $failed += "this PowerShell cannot hash files: $($_.Exception.Message)" }
    $catalog = Get-Catalog
    $fixture = Get-Content -LiteralPath $FixturePath -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($tool in (ConvertTo-Array $catalog.tools)) {
        if ($tool.method -eq 'github-release') {
            $row = $fixture.($tool.id)
            if ($null -eq $row) { $failed += "$($tool.id) has no fixture"; continue }
            $assets = @(ConvertTo-Array $row.assets | ForEach-Object { [pscustomobject]@{ name = [string]$_ } })
            try {
                $hit = Select-OneAsset -Assets $assets -Pattern $tool.asset_pattern
                if ($hit.name -ne $row.expect) {
                    $failed += "$($tool.id) matched $($hit.name), expected $($row.expect)"
                }
            } catch {
                $failed += "$($tool.id) $($_.Exception.Message)"
            }
        } elseif ($tool.method -eq 'github-files') {
            $row = $fixture.($tool.id)
            $have = @(ConvertTo-Array $row.assets)
            foreach ($file in (ConvertTo-Array $tool.files)) {
                if ($have -notcontains $file) { $failed += "$($tool.id) fixture lacks $file" }
            }
        }
    }
    $url = Get-RenderDocZipUrl -Tag 'v1.46'
    if ($url -ne 'https://renderdoc.org/stable/1.46/RenderDoc_1.46_64.zip') {
        $failed += "renderdoc url drifted: $url"
    }
    $bad = $false
    try { Get-RenderDocZipUrl -Tag 'nightly' | Out-Null; $bad = $true } catch { }
    if ($bad) { $failed += 'renderdoc url builder accepted a bad tag' }
    $ue = ConvertTo-Array $catalog.tools | Where-Object { $_.id -eq 'ue4ss' } | Select-Object -First 1
    $api = Get-ReleaseApiUrl -Repo $ue.repo -Release $ue.release
    if ($api -notlike '*/releases/tags/experimental-latest') {
        $failed += "ue4ss api url is $api"
    }
    $ffExpect = 'https://virtualltek.com/wp-content/uploads/wpforo/default_attachments/1/1707418391-375_windows_port.zip'
    $ffDownload = Get-Content -LiteralPath (Join-Path $KitRoot 'catalog\selftest\fighter-factory-download.html') -Raw -Encoding UTF8
    $ffTopic = Get-Content -LiteralPath (Join-Path $KitRoot 'catalog\selftest\fighter-factory-topic.html') -Raw -Encoding UTF8
    try {
        $ffZip = Resolve-FighterFactoryZipUrl -DownloadHtml $ffDownload -TopicHtml $ffTopic
        if ($ffZip -ne $ffExpect) { $failed += "fighter factory zip is $ffZip" }
    } catch {
        $failed += "fighter factory $($_.Exception.Message)"
    }
    $archiveUrl = Get-GitHubArchiveUrl -Repo 'SDmodding/SDK' -Kind 'branch' -Ref 'theory'
    if ($archiveUrl -ne 'https://github.com/SDmodding/SDK/archive/refs/heads/theory.zip') {
        $failed += "archive url drifted: $archiveUrl"
    }
    $tagUrl = Get-GitHubArchiveUrl -Repo 'risk-of-thunder/R2API' -Kind 'tag' -Ref '4.4.0'
    if ($tagUrl -ne 'https://github.com/risk-of-thunder/R2API/archive/refs/tags/4.4.0.zip') {
        $failed += "tag archive url drifted: $tagUrl"
    }
    $badArchive = $false
    try { Get-GitHubArchiveUrl -Repo 'SDmodding/SDK' -Kind 'branch' -Ref '../main' | Out-Null; $badArchive = $true } catch { }
    if ($badArchive) { $failed += 'archive url builder accepted a bad ref' }
    if (-not (Test-AllowedDownloadUrl $ffExpect)) { $failed += 'fighter factory zip was refused' }
    if (-not (Test-AllowedDownloadUrl 'https://virtualltek.com/download/')) { $failed += 'virtualltek download page was refused' }
    if (-not (Test-AllowedDownloadUrl 'https://virtualltek.com/community/3-7-5-studio/ff-375-winport')) { $failed += 'virtualltek topic was refused' }
    if (Test-AllowedDownloadUrl 'https://virtualltek.com/wp-content/uploads/setup.exe') { $failed += 'virtualltek exe was allowed' }
    if (Test-AllowedDownloadUrl 'https://mega.nz/file/game') { $failed += 'mega.nz was allowed' }
    if ($failed.Count -gt 0) {
        $failed | ForEach-Object { Write-Host "FAIL $_" }
        exit 1
    }
    Write-Host 'selftest ok'
    exit 0
}

function Invoke-Plan {
    $catalog = Get-Catalog
    foreach ($tool in (ConvertTo-Array $catalog.tools)) {
        $detail = $tool.method
        if ($tool.repo) { $detail = "$detail $($tool.repo)" }
        if ($tool.release) { $detail = "$detail tag=$($tool.release)" }
        if ($tool.asset_pattern) { $detail = "$detail $($tool.asset_pattern)" }
        Write-Host ("{0}`t{1}" -f $tool.id, $detail)
    }
    exit 0
}

$kitVersion = (Get-Content -LiteralPath (Join-Path $KitRoot 'VERSION') -Raw -Encoding UTF8).Trim()

function Save-Url {
    param([string]$Url, [string]$Dest)
    if (-not (Test-AllowedDownloadUrl $Url)) { throw "refusing download URL $Url" }
    $parent = Split-Path -Parent $Dest
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path -LiteralPath $Dest) { Remove-Item -LiteralPath $Dest -Force }
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path -LiteralPath $curl)) { throw 'curl.exe is not in System32' }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # Without these a stalled connection hangs the whole run. A stall (under 1 byte/s for 2 minutes)
    # or a 30 s connect failure is a transient error that --retry repeats; slow links still finish.
    & $curl -sS -L --proto '=https' --proto-redir '=https' --fail --retry 3 --retry-delay 2 --connect-timeout 30 --speed-limit 1 --speed-time 120 -A 'reverse-this' -o $Dest $Url
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $Dest)) {
        throw "download failed ($code) $Url"
    }
    if ((Get-Item -LiteralPath $Dest -Force).Length -le 0) { throw "empty download $Url" }
}

function Get-Sha256Hex {
    param([string]$Path)
    # While one tool is checked without changes (Use-ToolCaches), a file hashed for its receipt is
    # not hashed again for the new receipt; any write to the tool drops the memo (Reset-ToolCaches).
    $item = Get-Item -LiteralPath $Path -Force
    if ($null -eq $script:HashMemo) { return Get-FileSha256 $item.FullName }
    $key = '{0}|{1}|{2}' -f $item.FullName, $item.Length, $item.LastWriteTimeUtc.Ticks
    if (-not $script:HashMemo.ContainsKey($key)) { $script:HashMemo[$key] = Get-FileSha256 $item.FullName }
    return $script:HashMemo[$key]
}

# The same SHA-256 as Get-FileHash, read through the CryptoAPI provider with a 1 MB buffer: about
# twice as fast under Windows PowerShell 5.1, whose default SHA256 class is the managed one. A no-op
# run re-hashes every receipt-bound file (1.5 GB on a full kit), so this is most of its time.
function Get-FileSha256 {
    param([string]$FullName)
    try { $algorithm = New-Object System.Security.Cryptography.SHA256CryptoServiceProvider }
    catch { $algorithm = [Security.Cryptography.SHA256]::Create() }
    try {
        $stream = New-Object System.IO.FileStream ($FullName, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read, 1MB)
        try { $bytes = $algorithm.ComputeHash($stream) } finally { $stream.Dispose() }
    } finally { $algorithm.Dispose() }
    return ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}

# Install runs read each tool tree once while it is unchanged; every step that writes into a tool
# folder calls Reset-ToolCaches first, so a check after a write always reads the disk again.
function Use-ToolCaches {
    $script:ToolTreeCache = @{}
    $script:HashMemo = @{}
}

function Reset-ToolCaches {
    $script:ToolTreeCache = $null
    $script:HashMemo = $null
}

function Get-GitHubHeaders {
    $headers = @{
        'User-Agent' = 'reverse-this'
        'Accept' = 'application/vnd.github+json'
        'X-GitHub-Api-Version' = '2022-11-28'
    }
    if (-not $script:GitHubTokenChecked) {
        $script:GitHubTokenChecked = $true
        $script:GitHubToken = $null
        $gh = Get-Command gh -ErrorAction SilentlyContinue
        if ($gh) {
            $prev = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            $tok = (& gh auth token 2>&1 | Out-String).Trim()
            $code = $LASTEXITCODE
            $ErrorActionPreference = $prev
            if ($code -eq 0 -and $tok -match '^(gho_|github_pat_|ghp_)') {
                $script:GitHubToken = $tok
            }
        }
        # Without gh, anonymous API calls cap at 60/hour, fewer than one full catalog run needs.
        if (-not $script:GitHubToken) {
            foreach ($candidate in @($env:GH_TOKEN, $env:GITHUB_TOKEN)) {
                if ($candidate -and $candidate.Trim() -match '^[A-Za-z0-9_]+$') { $script:GitHubToken = $candidate.Trim(); break }
            }
        }
    }
    if ($script:GitHubToken) { $headers.Authorization = 'Bearer ' + $script:GitHubToken }
    return $headers
}

# Which release is current is cached for -ResolveTtlHours (see Get-CachedResolution). The cache
# never replaces a check: a download still verifies the published digest, a skip still re-hashes
# its receipt. -Refresh or -Force looks every release up again.
function Get-GitHubRelease {
    param([string]$Repo, [string]$Release, [string]$AssetPattern)
    $parts = @($Repo, [string]$Release, [string]$AssetPattern)
    $cached = Get-CachedResolution -Kind 'github-release' -Parts $parts
    if ($cached -and $cached.tag_name) { return $cached }
    $found = Find-GitHubRelease -Repo $Repo -Release $Release -AssetPattern $AssetPattern
    Set-CachedResolution -Kind 'github-release' -Parts $parts -Value (ConvertTo-ReleaseRecord $found)
    return $found
}

# Only the fields the installer reads: the tag, and each asset's name, URL and published digest.
function ConvertTo-ReleaseRecord {
    param($Release)
    $assets = @(ConvertTo-Array $Release.assets | ForEach-Object {
        [pscustomobject]@{ name = [string]$_.name; browser_download_url = [string]$_.browser_download_url; digest = [string]$_.digest }
    })
    return [pscustomobject]@{ tag_name = [string]$Release.tag_name; assets = $assets }
}

function Find-GitHubRelease {
    param([string]$Repo, [string]$Release, [string]$AssetPattern)
    $url = Get-ReleaseApiUrl -Repo $Repo -Release $Release
    $latest = Invoke-GitHubApi -ApiPath $url
    if ($Release -or -not $AssetPattern) { return $latest }
    if (@($latest.assets | Where-Object { $_.name -cmatch $AssetPattern }).Count) {
        Select-OneAsset -Assets $latest.assets -Pattern $AssetPattern | Out-Null
        return $latest
    }
    # A source-only release is not an installable update; never substitute for an explicit pin.
    for ($page = 1; ; $page++) {
        $releases = @(ConvertTo-Array (Invoke-GitHubApi -ApiPath "repos/$Repo/releases?per_page=100&page=$page"))
        if (-not $releases.Count) { throw "$Repo has no stable release with asset pattern [$AssetPattern]" }
        foreach ($candidate in $releases) {
            if ($candidate.draft -or $candidate.prerelease) { continue }
            if (@($candidate.assets | Where-Object { $_.name -cmatch $AssetPattern }).Count) {
                Select-OneAsset -Assets $candidate.assets -Pattern $AssetPattern | Out-Null
                Write-KitLog "WARN $Repo latest $($latest.tag_name) lacks [$AssetPattern]; using installable stable release $($candidate.tag_name)"
                return $candidate
            }
        }
    }
}

function Invoke-GitHubApi {
    param([string]$ApiPath)
    $url = if ($ApiPath -like 'https://*') { $ApiPath } else { 'https://api.github.com/' + $ApiPath.TrimStart('/') }
    return Invoke-RestMethod -Headers (Get-GitHubHeaders) -Uri $url
}

function Invoke-GitHubGraphQL {
    param([string]$Query)
    $body = [pscustomobject]@{ query = $Query } | ConvertTo-Json -Compress
    return Invoke-RestMethod -Method Post -Headers (Get-GitHubHeaders) -Uri 'https://api.github.com/graphql' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -ContentType 'application/json'
}

# ---- resolution cache: sandbox\cache\resolve.json ------------------------------------------
# One entry per lookup (a release, a registry version, a runtime patch check), keyed by a hash of
# what was asked, with the time it was answered. An entry younger than -ResolveTtlHours (default
# 12) is reused, so a no-op run inside that window makes no network calls. An unreadable file is
# ignored and rewritten; writes are atomic (Write-AtomicJson).
function Get-ResolveKey {
    param([string[]]$Parts)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $bytes = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($Parts -join "`n"))) } finally { $sha.Dispose() }
    return (-join ($bytes[0..11] | ForEach-Object { $_.ToString('x2') }))
}

function Import-ResolveCache {
    if ($null -ne $script:ResolveCache) { return }
    $script:ResolveCache = @{}
    if (-not $ResolveCachePath -or -not (Test-Path -LiteralPath $ResolveCachePath -PathType Leaf)) { return }
    try {
        $doc = Get-Content -LiteralPath $ResolveCachePath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($doc.schema -ne 1 -or -not $doc.entries) { throw 'unknown cache schema' }
        foreach ($property in $doc.entries.PSObject.Properties) { $script:ResolveCache[$property.Name] = $property.Value }
    } catch {
        $script:ResolveCache = @{}
        Write-KitLog "WARN resolve cache ignored and rebuilt: $($_.Exception.Message)"
    }
}

function Get-CachedResolution {
    param([string]$Kind, [string[]]$Parts, [switch]$Peek)
    if ($Force -or $Refresh -or -not ($ResolveTtlHours -gt 0)) { return $null }
    Import-ResolveCache
    $entry = $script:ResolveCache[(Get-ResolveKey (@($Kind) + $Parts))]
    if (-not $entry -or $entry.kind -ne $Kind -or $null -eq $entry.checked_unix -or $null -eq $entry.value) { return $null }
    $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - [int64]$entry.checked_unix
    if ($age -lt 0 -or $age -ge ($ResolveTtlHours * 3600)) { return $null }
    if (-not $Peek) { $script:ResolveHits = [int]$script:ResolveHits + 1 }
    return $entry.value
}

function Set-CachedResolution {
    param([string]$Kind, [string[]]$Parts, $Value)
    Import-ResolveCache
    $script:ResolveFetched = [int]$script:ResolveFetched + 1
    $script:ResolveCache[(Get-ResolveKey (@($Kind) + $Parts))] = [pscustomobject]@{
        kind = $Kind; key = ($Parts -join '|'); checked_unix = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); value = $Value
    }
    $script:ResolveDirty = $true
}

function Save-ResolveCache {
    if (-not $script:ResolveDirty -or -not $ResolveCachePath -or $null -eq $script:ResolveCache) { return }
    # Entries a week past their check are dropped; nothing else ages the file.
    $oldest = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - 7 * 86400
    $entries = [ordered]@{}
    foreach ($key in @($script:ResolveCache.Keys | Sort-Object)) {
        $entry = $script:ResolveCache[$key]
        if ($entry -and [int64]$entry.checked_unix -ge $oldest) { $entries[$key] = $entry }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ResolveCachePath) | Out-Null
    Write-AtomicJson -Path $ResolveCachePath -Text ([pscustomobject]@{ schema = 1; entries = $entries } | ConvertTo-Json -Depth 10 -Compress)
    $script:ResolveDirty = $false
}

# The GitHub lookups a tool needs: (repo, release pin, asset pattern) as Get-GitHubRelease keys them.
function Get-ReleaseLookups {
    param($Tool)
    $all = @()
    switch ([string]$Tool.method) {
        'github-release' { $all += ,@([string]$Tool.repo, [string]$Tool.release, [string]$Tool.asset_pattern) }
        'github-files' { $all += ,@([string]$Tool.repo, [string]$Tool.release, '') }
        'renderdoc-stable-zip' { $all += ,@([string]$Tool.repo, '', '') }
        'github-archive' { if ($Tool.ref -eq 'release') { $all += ,@([string]$Tool.repo, [string]$Tool.release, '') } }
    }
    if ($Tool.id -eq 'capa') { $all += ,@('mandiant/capa', '', '') }
    return ,$all
}

# A cold run resolves every uncached GitHub release in one GraphQL query instead of one REST call
# per tool. Anything the batch cannot answer exactly as REST would (no token, a missing release,
# an asset list over 100, a latest release without the wanted asset) is left to the REST path.
function Initialize-ReleaseBatch {
    param($Tools)
    if ($NoUpdate -or $Force -or $Refresh -or -not ($ResolveTtlHours -gt 0)) { return }
    $lookups = [ordered]@{}
    foreach ($tool in @(ConvertTo-Array $Tools)) {
        foreach ($p in (Get-ReleaseLookups $tool)) {
            if ($p[0] -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' -or ($p[1] -and $p[1] -notmatch '^[A-Za-z0-9._+-]+$')) { continue }
            if (Get-CachedResolution -Kind 'github-release' -Parts $p -Peek) { continue }
            $lookups[($p -join "`n")] = $p
        }
    }
    if ($lookups.Count -lt 2) { return }
    Get-GitHubHeaders | Out-Null
    if (-not $script:GitHubToken) { return }
    $pending = @($lookups.Values)
    $answered = 0
    for ($start = 0; $start -lt $pending.Count; $start += 50) {
        $chunk = @($pending[$start..([Math]::Min($start + 49, $pending.Count - 1))])
        $fields = 'tagName isDraft isPrerelease releaseAssets(first: 100) { totalCount nodes { name downloadUrl digest } }'
        $aliases = for ($i = 0; $i -lt $chunk.Count; $i++) {
            $owner, $name = $chunk[$i][0] -split '/', 2
            $what = if ($chunk[$i][1]) { 'release(tagName: "' + $chunk[$i][1] + '")' } else { 'latestRelease' }
            'r{0}: repository(owner: "{1}", name: "{2}") {{ {3} {{ {4} }} }}' -f $i, $owner, $name, $what, $fields
        }
        try { $reply = Invoke-GitHubGraphQL -Query ('query { ' + ($aliases -join ' ') + ' }') }
        catch { Write-KitLog "WARN release batch failed; each tool asks GitHub on its own: $($_.Exception.Message)"; return }
        for ($i = 0; $i -lt $chunk.Count; $i++) {
            $repository = if ($reply -and $reply.data) { $reply.data.("r$i") } else { $null }
            $release = $null
            if ($repository) { $release = if ($chunk[$i][1]) { $repository.release } else { $repository.latestRelease } }
            if (-not $release -or $release.isDraft -or (-not $chunk[$i][1] -and $release.isPrerelease)) { continue }
            if ([int]$release.releaseAssets.totalCount -gt 100) { continue }
            $assets = @(ConvertTo-Array $release.releaseAssets.nodes | ForEach-Object {
                [pscustomobject]@{ name = [string]$_.name; browser_download_url = [string]$_.downloadUrl; digest = [string]$_.digest }
            })
            if ($chunk[$i][2] -and -not @($assets | Where-Object { $_.name -cmatch $chunk[$i][2] }).Count) { continue }
            Set-CachedResolution -Kind 'github-release' -Parts $chunk[$i] -Value ([pscustomobject]@{ tag_name = [string]$release.tagName; assets = $assets })
            $answered++
        }
    }
    Write-KitLog "resolve: $answered of $($pending.Count) release lookup(s) answered by one GraphQL batch"
}

function Get-WebText {
    param([string]$Url)
    if (-not (Test-AllowedDownloadUrl $Url)) { throw "refusing download URL $Url" }
    $dest = Join-Path $TmpDir ('page-' + [guid]::NewGuid().ToString('N') + '.html')
    Save-Url -Url $Url -Dest $dest
    try {
        return (Get-Content -LiteralPath $dest -Raw -Encoding UTF8)
    } finally {
        Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
    }
}

function Get-PublishedHash {
    param($Release, [string]$AssetName)
    $selected = @(ConvertTo-Array $Release.assets | Where-Object { $_.name -ceq $AssetName })
    if ($selected.Count -eq 1 -and $selected[0].digest -match '^sha256:([a-fA-F0-9]{64})$') {
        return @{ hash = $Matches[1].ToLowerInvariant(); source = 'github-digest' }
    }
    $siblingName = "$AssetName.sha256"
    $sibling = @(ConvertTo-Array $Release.assets | Where-Object { $_.name -eq $siblingName })
    if ($sibling.Count -eq 1) {
        $hashFile = Join-Path $TmpDir $siblingName
        try {
            Save-Url -Url $sibling[0].browser_download_url -Dest $hashFile
            $text = Get-Content -LiteralPath $hashFile -Raw -Encoding UTF8
        } finally {
            # The .sha256 sibling is read once; it used to stay in sandbox\tmp after every install.
            Remove-Item -LiteralPath $hashFile -Force -ErrorAction SilentlyContinue
        }
        $match = [regex]::Match($text, '(?i)\b[a-f0-9]{64}\b')
        if (-not $match.Success) { throw "could not read hash from $siblingName" }
        return @{ hash = $match.Value.ToLowerInvariant(); source = 'asset' }
    }
    return $null
}

# One pass over a tool tree: its files (for executable lookups) and the first link, if any.
# .NET reads attributes from the directory listing; three Get-ChildItem walks per tool made
# Doctor take minutes on a full kit. Links are reported, never entered. Doctor is read-only,
# so it caches each tree ($script:ToolTreeCache); install runs always read the disk again.
function Get-ToolTree {
    param([string]$Root)
    $key = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    if ($script:ToolTreeCache -and $script:ToolTreeCache.ContainsKey($key)) { return $script:ToolTreeCache[$key] }
    $files = New-Object 'System.Collections.Generic.List[System.IO.FileInfo]'
    $link = $null
    try {
        $pending = New-Object 'System.Collections.Generic.Stack[System.IO.DirectoryInfo]'
        $pending.Push((New-Object System.IO.DirectoryInfo $key))
        while ($pending.Count) {
            foreach ($entry in $pending.Pop().EnumerateFileSystemInfos()) {
                if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { if (-not $link) { $link = $entry.FullName }; continue }
                if ($entry -is [IO.DirectoryInfo]) { $pending.Push($entry) } else { $files.Add($entry) }
            }
        }
    } catch {
        # A path this API cannot read (too long for .NET Framework): the provider walk decides.
        # A subtree nothing can read stays an error, as it was before this function existed.
        $files.Clear()
        $link = $null
        foreach ($entry in @(Get-ChildItem -LiteralPath $key -Recurse -Force -ErrorAction Stop)) {
            if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { if (-not $link) { $link = $entry.FullName } }
            elseif (-not $entry.PSIsContainer) { $files.Add($entry) }
        }
    }
    $tree = [pscustomobject]@{ Files = $files; Link = $link }
    if ($script:ToolTreeCache) { $script:ToolTreeCache[$key] = $tree }
    return $tree
}

function Assert-OwnedToolPath {
    param([string]$Path)
    $root = [IO.Path]::GetFullPath($ToolsDir).TrimEnd('\') + '\'
    $full = [IO.Path]::GetFullPath($Path)
    $registered = $script:ToolReceipts -and @($script:ToolReceipts.Values | Where-Object { $_.directory -eq $full }).Count -eq 1
    if (-not $registered -and (-not $full.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Parent $full) -ne $root.TrimEnd('\'))) { throw "not an owned tool directory: $Path" }
    if (Test-Path -LiteralPath $Path) {
        if (((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or (Get-ToolTree $Path).Link) {
            throw "refusing linked tool directory: $Path"
        }
    }
    $ancestor = Split-Path -Parent $full
    while ($ancestor) {
        if ((Test-Path -LiteralPath $ancestor) -and ((Get-Item -LiteralPath $ancestor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "refusing linked tool ancestor: $Path" }
        $parent = Split-Path -Parent $ancestor
        if ($parent -eq $ancestor) { break }
        $ancestor = $parent
    }
}

# pip writes each console launcher (Scripts\*.exe) with an absolute #!"...python.exe"
# line. After the kit folder moves, those launchers still name the old folder and
# fail silently, while python.exe and the receipts look fine. Returns the first
# foreign interpreter path, or $null when every launcher points into this venv.
function Get-StaleVenvLauncher {
    param([string]$Dest)
    # Compare the folder: a windowed entry point (pyghidraw) names pythonw.exe, not python.exe.
    $own = [IO.Path]::GetFullPath((Join-Path $Dest 'Scripts'))
    foreach ($exe in @(Get-ChildItem -LiteralPath (Join-Path $Dest 'Scripts') -Filter '*.exe' -File -ErrorAction SilentlyContinue)) {
        if ($exe.Name -match '^pythonw?(\d|_d)?\.exe$') { continue }
        $stream = [IO.File]::OpenRead($exe.FullName)
        try {
            $count = [int][Math]::Min(4096, $stream.Length)
            [void]$stream.Seek(-$count, [IO.SeekOrigin]::End)
            $buffer = New-Object byte[] $count
            [void]$stream.Read($buffer, 0, $count)
        } finally { $stream.Dispose() }
        $text = [Text.Encoding]::UTF8.GetString($buffer)
        if ($text -match '#!"([^"]+)"' -and ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($Matches[1])) -ne $own)) { return $Matches[1] }
    }
    return $null
}

function Assert-ToolPayload {
    param($Tool, [string]$Dest)
    if (-not (Test-Path -LiteralPath $Dest -PathType Container)) { throw "missing tool directory: $Dest" }
    $payload = $false
    foreach ($candidate in (Get-ToolTree $Dest).Files) { if ($candidate.Name -notlike '.kit-*') { $payload = $true; break } }
    if (-not $payload) { throw "$($Tool.id) has no payload files" }
    if ($Tool.method -eq 'pip-venv') {
        if (-not (Test-Path -LiteralPath (Join-Path $Dest 'Scripts\python.exe'))) { throw "$($Tool.id) missing Python interpreter" }
        $metadata = @(Get-ChildItem -Path (Join-Path $Dest 'Lib\site-packages') -Directory -Filter (($Tool.package -replace '-', '_') + '-*.dist-info') -ErrorAction SilentlyContinue)
        if (-not $metadata.Count) { throw "$($Tool.id) missing package metadata" }
        $stale = Get-StaleVenvLauncher $Dest
        if ($stale) { throw "$($Tool.id) launchers still point at $stale (the kit folder moved); re-run Install-Modkit.ps1 -Only $($Tool.id) to rebuild its venv" }
    }
    if ($Tool.id -eq 'capa-source') {
        $signatures = @(Get-ChildItem -LiteralPath (Join-Path $Dest 'sigs') -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Length -gt 0 -and $_.Name -match '\.(sig|pat|pat\.gz)$' } | Select-Object -First 1)
        if (-not $signatures.Count) { throw 'capa-source missing library signatures under sigs' }
    } elseif ($Tool.id -eq 'capa-rules') {
        $rules = @(Get-ChildItem -LiteralPath $Dest -Recurse -File -Force -Filter '*.yml' | Where-Object {
            $relative = $_.FullName.Substring($Dest.TrimEnd('\').Length).TrimStart('\')
            $_.Length -gt 0 -and $relative -match '^[^\\]+\\' -and $relative -notmatch '(^|\\)\.'
        } | Select-Object -First 1)
        if (-not $rules.Count) { throw 'capa-rules missing capability rules under category directories' }
    }
    foreach ($shim in (ConvertTo-Array $Tool.shims)) {
        $file = Find-ToolFile -Root $Dest -Glob $shim.exe_glob -Prefer $shim.prefer_path
        if (-not $file) { throw "$($Tool.id) missing required executable $($shim.exe_glob)" }
        if ($shim.require_path -and $file.FullName -notmatch $shim.require_path) {
            throw "$($Tool.id) shim $($shim.name) resolved to $($file.FullName)"
        }
    }
}

function Move-FlattenedStage {
    param([string]$Stage, [string]$Dest)
    Reset-ToolCaches
    $fresh = Join-Path $TmpDir ('fresh-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $fresh | Out-Null
    try {
        $items = @(Get-ChildItem -LiteralPath $Stage -Force)
        $dirs = @($items | Where-Object { $_.PSIsContainer })
        $files = @($items | Where-Object { -not $_.PSIsContainer })
        $source = $Stage
        if ($dirs.Count -eq 1 -and $files.Count -eq 0) { $source = $dirs[0].FullName }
        Get-ChildItem -LiteralPath $source -Force | ForEach-Object {
            Move-Item -LiteralPath $_.FullName -Destination $fresh
        }
        $produced = @(Get-ChildItem -LiteralPath $fresh -Force -Recurse -File)
        if ($produced.Count -eq 0) { throw 'extract produced no files' }
        Assert-OwnedToolPath $Dest
        Assert-ToolPayload -Tool $script:CurrentTool -Dest $fresh
        $backup = Join-Path $Sandbox ('backups/' + (Split-Path -Leaf $Dest) + '-' + [guid]::NewGuid().ToString('N'))
        if (Test-Path -LiteralPath $Dest) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $backup) | Out-Null
            Move-Item -LiteralPath $Dest -Destination $backup
            # A rename keeps the folder's old times; the newest rollback is the one set aside last.
            (Get-Item -LiteralPath $backup -Force).LastWriteTime = Get-Date
            $script:PromotedBackup = $backup
        }
        try { Move-Item -LiteralPath $fresh -Destination $Dest } catch {
            if (Test-Path -LiteralPath $backup) { Move-Item -LiteralPath $backup -Destination $Dest }
            throw
        }
    } finally {
        Reset-ToolCaches
        if (Test-Path -LiteralPath $fresh) { Remove-Item -LiteralPath $fresh -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Restore-PortableData {
    <#
      A portable tool keeps its settings, project index and engine store in a folder
      beside its exe (the catalog names it `portable_data`). Replacing the tool folder
      used to leave that folder in the rollback copy, so the new version started with
      defaults and re-downloaded its engines. Carry it forward instead; never overwrite
      a folder the new version shipped with.
    #>
    param([string]$Name, [string]$Backup, [string]$Dest)
    if (-not $Name -or -not $Backup -or -not (Test-Path -LiteralPath $Backup)) { return $false }
    $source = Join-Path $Backup $Name
    $target = Join-Path $Dest $Name
    if (-not (Test-Path -LiteralPath $source)) { return $false }
    if (Test-Path -LiteralPath $target) { return $false }
    Reset-ToolCaches
    Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
    Write-KitLog "carried $Name forward from the replaced tool folder"
    return $true
}

function Expand-FlattenedZip {
    param([string]$Zip, [string]$Dest)
    $stage = Join-Path $TmpDir ('stage-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::OpenRead($Zip)
        try {
            $stageRoot = [IO.Path]::GetFullPath($stage).TrimEnd('\') + '\'
            foreach ($entry in $archive.Entries) {
                $entryPath = [IO.Path]::GetFullPath((Join-Path $stage $entry.FullName))
                if (-not $entryPath.StartsWith($stageRoot, [StringComparison]::OrdinalIgnoreCase) -or
                    (($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) {
                    throw "unsafe ZIP entry: $($entry.FullName)"
                }
            }
        } finally { $archive.Dispose() }
        $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
        if (-not (Test-Path -LiteralPath $tar)) { throw 'tar.exe is not in System32' }
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $tar -xf $Zip -C $stage
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) { throw "tar extract failed ($code)" }
        Move-FlattenedStage -Stage $stage -Dest $Dest
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Get-JavaMajor {
    param([string]$JavaExe)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & $JavaExe -version 2>&1 | Out-String
    $ErrorActionPreference = $prev
    if ($out -match 'version "1\.(\d+)') { return [int]$Matches[1] }
    if ($out -match 'version "(\d+)') { return [int]$Matches[1] }
    return 0
}

function Find-JdkHome {
    param([int]$Major)
    $homes = @()
    if ($env:JAVA_HOME) { $homes += @(Get-Item -LiteralPath $env:JAVA_HOME -Force -ErrorAction SilentlyContinue) }
    $javaCmd = Get-Command java -ErrorAction SilentlyContinue
    if ($javaCmd) { $homes += @(Get-Item -LiteralPath (Split-Path -Parent (Split-Path -Parent $javaCmd.Source)) -ErrorAction SilentlyContinue) }
    foreach ($n in $Major..40) {
        $homes += @(Get-Item -Path (Join-Path $env:ProgramFiles "Microsoft\jdk-$n*") -ErrorAction SilentlyContinue)
        $homes += @(Get-Item -Path (Join-Path $env:ProgramFiles "Eclipse Adoptium\jdk-$n*") -ErrorAction SilentlyContinue)
        $homes += @(Get-Item -Path (Join-Path $env:ProgramFiles "Java\jdk-$n*") -ErrorAction SilentlyContinue)
        $homes += @(Get-Item -Path (Join-Path $env:LOCALAPPDATA "Programs\Eclipse Adoptium\jdk-$n*") -ErrorAction SilentlyContinue)
    }
    foreach ($jdkDir in $homes) {
        $exe = Join-Path $jdkDir.FullName 'bin\java.exe'
        if ((Test-Path -LiteralPath $exe) -and (Get-JavaMajor $exe) -ge $Major) {
            return $jdkDir.FullName
        }
    }
    return $null
}

function Install-Jdk {
    param([int]$Major)
    $found = Find-JdkHome -Major $Major
    if ($found) { return $found }
    # One attempt per run: every Java tool calls this, and an unanswered UAC prompt
    # waits about 30 minutes each time. Later tools fail fast with the first reason.
    if (-not $script:JdkFailure) { $script:JdkFailure = @{} }
    if ($script:JdkFailure.ContainsKey($Major)) { throw "JDK $Major unavailable; not retried this run: $($script:JdkFailure[$Major])" }
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) { $script:JdkFailure[$Major] = 'winget is not available'; throw "JDK $Major is missing and winget is not available" }
    Write-KitLog "installing Microsoft.OpenJDK.$Major via winget"
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & winget install --id "Microsoft.OpenJDK.$Major" -e --accept-package-agreements --accept-source-agreements --disable-interactivity | ForEach-Object { Write-KitLog -Detail "winget: $_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) { $script:JdkFailure[$Major] = "winget Microsoft.OpenJDK.$Major failed ($code)"; throw $script:JdkFailure[$Major] }
    $found = Find-JdkHome -Major $Major
    if (-not $found) { throw "JDK $Major installed but its home was not found" }
    return $found
}

function Find-ToolFile {
    param([string]$Root, [string]$Glob, [string]$Prefer)
    if (-not $Glob -or -not (Test-Path -LiteralPath $Root -PathType Container)) { return $null }
    $pattern = New-Object System.Management.Automation.WildcardPattern ($Glob, [System.Management.Automation.WildcardOptions]::IgnoreCase)
    # A loop, not Where-Object: a tool tree can hold 20,000 files and the pipeline costs seconds.
    $hits = New-Object System.Collections.Generic.List[System.IO.FileInfo]
    foreach ($candidate in (Get-ToolTree $Root).Files) {
        if ($pattern.IsMatch($candidate.Name) -and -not ($candidate.Attributes -band [IO.FileAttributes]::Hidden)) { $hits.Add($candidate) }
    }
    if ($hits.Count -eq 0) { return $null }
    if ($Prefer) {
        $preferred = @($hits | Where-Object { $_.FullName -match $Prefer })
        if ($preferred.Count -eq 1) { return $preferred[0] }
        if ($preferred.Count -gt 1) { throw "ambiguous executable $Glob under $Root" }
    }
    # Portable archives can also contain helpers for another architecture.
    $rootFull = (Get-Item -LiteralPath $Root -Force).FullName
    $direct = @($hits | Where-Object { $_.DirectoryName -eq $rootFull })
    if ($direct.Count -eq 1) { return $direct[0] }
    if ($hits.Count -gt 1) { throw "ambiguous executable $Glob under $Root" }
    return $hits[0]
}

function Write-Utf8 {
    param([string]$Path, [string]$Text)
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText($Path, $Text, $utf8)
}

function Write-Shim {
    param(
        [string]$Name,
        [string]$Target,
        [string]$JavaHome,
        [bool]$JavaJar = $false,
        [string]$DotNetHome,
        [string]$NodeHome,
        [string]$PythonExe,
        [bool]$PythonScript = $false,
        [bool]$GhidraEnv = $false
    )
    $rel = (Resolve-Path -LiteralPath $Target).Path
    # rea-mcp is rea plus `mcp`: the single command every agent registers.
    $isRea = $Name -in @('rea', 'rea-mcp')
    # A tool that runs the kit Ghidra (catalog ghidra_env: REA, ghidriff) needs the JDK selected
    # for Ghidra (catalog needs_jdk), not the caller's possibly older JAVA_HOME.
    if ($isRea) { $GhidraEnv = $true }
    if ($GhidraEnv -and -not $JavaHome) {
        $JavaHome = if ($script:JavaHome) { $script:JavaHome } else { Find-JdkHome 25 }
    }
    $from = (Resolve-Path -LiteralPath $BinDir).Path
    if (-not $from.EndsWith('\')) { $from = $from + '\' }
    $base = New-Object System.Uri $from
    $to = New-Object System.Uri $rel
    $relative = [Uri]::UnescapeDataString($base.MakeRelativeUri($to).ToString()) -replace '/', '\'
    $relative = $relative.Replace('%', '%%')
    # REA's npm shim runs `endLocal`; invoke it in a child cmd so its scope
    # cannot discard GHIDRA_INSTALL_DIR/JAVA_HOME set here, and keep this
    # wrapper's own setlocal so the caller's environment is not modified.
    $lines = @('@echo off', 'setlocal DisableDelayedExpansion')
    if ($JavaHome) {
        $lines += 'set "JAVA_HOME=' + $JavaHome.Replace('%', '%%') + '"'
        $lines += 'set "PATH=%JAVA_HOME%\bin;%PATH%"'
    }
    if ($DotNetHome) {
        $lines += 'set "DOTNET_ROOT=' + $DotNetHome.Replace('%', '%%') + '"'
        $lines += 'set "DOTNET_ROOT_X64=%DOTNET_ROOT%"'
    }
    if ($NodeHome) { $lines += 'set "PATH=' + $NodeHome.Replace('%', '%%') + ';%PATH%"' }
    if ($GhidraEnv) {
        # These tools find Ghidra only through GHIDRA_INSTALL_DIR. The kit Ghidra is the default;
        # a caller who set the variable keeps its own choice.
        $lines += 'if not defined GHIDRA_INSTALL_DIR set "GHIDRA_INSTALL_DIR=%~dp0..\tools\ghidra"'
    }
    if ($Name -eq 'rea-mcp') {
        # Every family is 274 tools (~413 KB of tools/list); the native set is 111 (~139 KB).
        # A caller or client registration that sets its own families wins.
        $lines += 'if not defined REA_MCP_TOOL_FAMILIES set "REA_MCP_TOOL_FAMILIES=direct,native,session"'
    }
    # Chain batch targets directly; CALL expands percent signs in paths a second time.
    $call = ''
    if ($PythonScript) { $call = '"' + $PythonExe.Replace('%', '%%') + '" ' }
    elseif ($JavaJar) { $call = '"%JAVA_HOME%\bin\java.exe" -jar ' }
    $arguments = if ($Name -eq 'rea-mcp') { 'mcp %*' } elseif ($Name -eq 'capa') { '-r "' + (Get-ToolDirectory 'capa-rules').Replace('%','%%') + '" -s "' + (Join-Path (Get-ToolDirectory 'capa-source') 'sigs').Replace('%','%%') + '" %*' } else { '%*' }
    $lines += $call + '"%~dp0' + $relative + '" ' + $arguments
    if ($isRea) {
        # cmd /c gives REA its own environment scope; the outer setlocal still
        # prevents PATH/JAVA_HOME/GHIDRA_INSTALL_DIR from leaking to the caller.
        $lines[-1] = 'cmd /d /c ""%~dp0' + $relative + '" ' + $arguments + '"'
    }
    $lines += 'exit /b %errorlevel%'
    $dest = Join-Path $BinDir ($Name + '.cmd')
    foreach ($guard in @($BinDir, (Split-Path -Parent $BinDir), $dest, (Join-Path $BinDir $Name))) {
        if (Test-Path -LiteralPath $guard) {
            if ((Get-Item -LiteralPath $guard -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "refusing to write a shim through a reparse point: $guard"
            }
        }
    }
    if ($PythonScript) {
        # Git Bash hands a .cmd to cmd.exe with its quotes stripped, so a kit path with a space and one
        # quoted argument fail there. The kit's own scripts get a twin without extension for sh.
        $twin = Join-Path $BinDir $Name
        $sh = "#!/bin/sh`nexec `"" + ($PythonExe -replace '\\', '/') + "`" `"`$(dirname `"`$0`")/" + ($relative.Replace('%%', '%') -replace '\\', '/') + "`" `"`$@`"`n"
        if (-not (Test-Path -LiteralPath $twin -PathType Leaf) -or [IO.File]::ReadAllText($twin) -cne $sh) { Write-Utf8 -Path $twin -Text $sh }
    }
    $text = ($lines -join "`r`n") + "`r`n"
    # An unchanged shim is left alone: no write, and its time stays the install time.
    if ((Test-Path -LiteralPath $dest -PathType Leaf) -and [IO.File]::ReadAllText($dest) -ceq $text) { return $dest }
    Write-Utf8 -Path $dest -Text $text
    return $dest
}

function Get-RelativeKitPath {
    param([string]$FullPath)
    $root = (Resolve-Path -LiteralPath $KitRoot).Path.TrimEnd('\')
    $full = (Resolve-Path -LiteralPath $FullPath).Path
    if ($full.StartsWith($root + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        return ($full.Substring($root.Length).TrimStart('\') -replace '\\', '/')
    }
    return $full
}

function Test-AlreadyInstalled {
    param([string]$Dest, [string]$Marker)
    $markerPath = Join-Path $Dest '.kit-ok'
    # Whatever follows a failed check writes into the tool folder, so it must read the disk again.
    if ($Force -or -not (Test-Path -LiteralPath $markerPath)) { Reset-ToolCaches; return $false }
    # Caches that exist are current: every write into a tool folder drops them first.
    if ($null -eq $script:ToolTreeCache) { Use-ToolCaches }
    $verified = Test-InstalledPayload -Dest $Dest -Marker $Marker -MarkerPath $markerPath
    if (-not $verified) { Reset-ToolCaches }
    return $verified
}

function Test-InstalledPayload {
    param([string]$Dest, [string]$Marker, [string]$MarkerPath)
    $markerPath = $MarkerPath
    $have = (Get-Content -LiteralPath $markerPath -Raw -Encoding UTF8).Trim()
    if ($have -ne $Marker) { return $false }
    $recordPath = Join-Path $Dest '.kit-record.json'
    $row = $null
    if (Test-Path -LiteralPath $recordPath) {
        try { $row = Get-Content -LiteralPath $recordPath -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $false }
    } elseif ($script:InstallState) {
        $row = $script:InstallState.tools.($script:CurrentTool.id)
    }
    if (-not $row -or $row.id -ne $script:CurrentTool.id) { return $false }
    $receiptStatus = Get-ToolReceiptStatus -Row $row -Directory $Dest -ToolId $script:CurrentTool.id
    if ($receiptStatus -ne 'ok') {
        Write-KitLog -Detail "cached $($script:CurrentTool.id) rejected: receipt $receiptStatus"
        return $false
    }
    if ($script:CurrentTool.method -eq 'github-archive' -and $row.asset -like '*/archive/refs/heads/*') { return $false }
    $comparison = if ($script:CurrentTool.package_version -and -not $NoUpdate) { Compare-ToolVersion $row.version $script:CurrentTool.package_version } else { 0 }
    if ($null -eq $comparison -or $comparison -lt 0) { return $false }
    try {
        Assert-ToolPayload -Tool $script:CurrentTool -Dest $Dest
        if ($script:CurrentTool.method -eq 'npm-tool') {
            $expected = if ($NoUpdate -or $comparison -gt 0) { [pscustomobject]@{package=$script:CurrentTool.package; package_version=$row.version; npm_integrity=$row.npm_integrity} } else { $script:CurrentTool }
            Assert-NpmIntegrity -Tool $expected -Dest $Dest
        }
    } catch { return $false }
    $row.shims = Install-Shims -Tool $script:CurrentTool -Dest $Dest
    $row.dir = Get-RelativeKitPath $Dest
    if ($row.version -eq 'pip') {
        $pythonExe = Join-Path $Dest 'Scripts\python.exe'
        $row.version = (& $pythonExe -c "import importlib.metadata; print(importlib.metadata.version('$($script:CurrentTool.package)'))" | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or -not $row.version) { return $false }
    } elseif ($row.version -eq 'dotnet-tool') {
        if (-not $script:DotNetExe) { Initialize-DotNet10 | Out-Null }
        $packageRows = @(& $script:DotNetExe tool list --tool-path $Dest)
        $versionRows = @($packageRows | Where-Object { $_ -match ('^' + [regex]::Escape($script:CurrentTool.package) + '\s+') })
        if ($LASTEXITCODE -ne 0 -or $versionRows.Count -ne 1) { return $false }
        $row.version = ($versionRows[0] -split '\s+')[1]
    }
    $script:CachedRecord = Set-ShimReceipt -Tool $script:CurrentTool -Row $row
    return $true
}

function Write-Marker {
    param([string]$Dest, [string]$Marker)
    Write-Utf8 -Path (Join-Path $Dest '.kit-ok') -Text ($Marker + "`n")
}

function Save-State {
    param($State)
    $json = $State | ConvertTo-Json -Depth 8
    Write-AtomicJson -Path $StatePath -Text $json
    if (-not $PointerPath) { return }
    $pointer = [pscustomobject]@{}
    if (Test-Path -LiteralPath $PointerPath) {
        if ((Get-Item -LiteralPath $PointerPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "refusing linked owner pointer: $PointerPath" }
        $pointer = Get-Content -LiteralPath $PointerPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $backup = $PointerPath + '.pre-' + $kitVersion
        if (-not (Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $PointerPath -Destination $backup }
    }
    $owned = @{ kit_root = $KitRoot; installed_json = $StatePath; bin = $BinDir; java_home = $State.java_home }
    foreach ($key in $owned.Keys) { $pointer | Add-Member -NotePropertyName $key -NotePropertyValue $owned[$key] -Force }
    Write-AtomicJson -Path $PointerPath -Text ($pointer | ConvertTo-Json -Depth 100)
}

function Write-AtomicJson {
    param([string]$Path, [string]$Text)
    $Text | ConvertFrom-Json | Out-Null
    # The same document is not written again (a no-op run used to rewrite every record and the
    # 125 KB manifest once per tool on a hard disk).
    if ((Test-Path -LiteralPath $Path -PathType Leaf) -and [IO.File]::ReadAllText($Path) -ceq $Text) { return }
    $temp = $Path + '.new'
    Write-Utf8 -Path $temp -Text $Text
    $replacing = Test-Path -LiteralPath $Path
    for ($attempt = 0; $attempt -lt 6; $attempt++) {
        try {
            if ($replacing) { [IO.File]::Replace($temp, $Path, [NullString]::Value) }
            else { [IO.File]::Move($temp, $Path) }
            return
        } catch {
            $ioError = $_.Exception
            while ($ioError -and $ioError -isnot [IO.IOException]) { $ioError = $ioError.InnerException }
            $win32 = if ($ioError) { $ioError.HResult -band 0xFFFF } else { 0 }
            # Sharing/lock violations and ReplaceFile's unchanged-files error are safe to retry.
            # Errors 1176/1177 can move the old file; never retry those or delete the good target.
            if ($attempt -eq 5 -or $win32 -notin @(32, 33, 1175) -or
                -not (Test-Path -LiteralPath $temp) -or
                ($replacing -and -not (Test-Path -LiteralPath $Path))) { throw }
            Write-KitLog -Detail "atomic JSON retry $($attempt + 1)/5: Win32=$win32 path=$Path"
            Start-Sleep -Milliseconds (100 * ($attempt + 1))
        }
    }
}

function New-State {
    if (Test-Path -LiteralPath $StatePath) {
        $existing = Get-Content -LiteralPath $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($existing.tools) {
            foreach ($property in @($existing.tools.PSObject.Properties)) {
                # Old installers captured native stdout alongside the record.
                $rows = @($property.Value | Where-Object { $_ -isnot [string] -and $_.id -eq $property.Name })
                if ($rows.Count -ne 1) { throw "invalid installed record: $($property.Name)" }
                $property.Value = $rows[0]
            }
            return $existing
        }
    }
    return [pscustomobject]@{
        schema = 1
        kit_version = $kitVersion
        kit_root = $KitRoot
        java_home = $null
        tools = [pscustomobject]@{}
    }
}

$script:JavaHome = $null
$script:ExtraInstalled = @()

function Install-Shims {
    param($Tool, [string]$Dest)
    $made = @{}
    foreach ($shim in (ConvertTo-Array $Tool.shims)) {
        $file = Find-ToolFile -Root $Dest -Glob $shim.exe_glob -Prefer $shim.prefer_path
        if ($null -eq $file) {
            throw "$($Tool.id) shim $($shim.name) did not find $($shim.exe_glob)"
        }
        $java = $null
        if ($Tool.needs_jdk) { $java = $script:JavaHome }
        $dotnet = if ($Tool.method -eq 'dotnet-tool') { $script:DotNetHome } else { $null }
        $nodeHome = if ($Tool.method -eq 'npm-tool') { Split-Path -Parent (Initialize-SharedNode ($Tool.id -eq 'rea')).node } else { $null }
        $pythonExe = $null
        if ($shim.python_script) {
            if ($Tool.python -and $Tool.python -ne 'shared') {
                $pythonExe = Join-Path (Get-ToolDirectory ([string]$Tool.python)) 'Scripts\python.exe'
                if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
                    throw "$($Tool.id) python runtime $($Tool.python) is not installed"
                }
            } else {
                $pythonExe = Initialize-SharedPython
            }
        }
        if ($shim.require_path -and ($file.FullName -notmatch $shim.require_path)) {
            throw "$($Tool.id) shim $($shim.name) resolved to $($file.FullName)"
        }
        $cmd = Write-Shim -Name $shim.name -Target $file.FullName -JavaHome $java -JavaJar ([bool]$shim.java_jar) -DotNetHome $dotnet -NodeHome $nodeHome -PythonExe $pythonExe -PythonScript ([bool]$shim.python_script) -GhidraEnv ([bool]$shim.ghidra_env)
        $made[$shim.name] = Get-RelativeKitPath $cmd
    }
    return $made
}

function Install-LocalScriptTool {
    param($Tool)
    $source = Join-Path $SourceRoot ([string]$Tool.script)
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "missing local script $($Tool.script)" }
    # extra_scripts land beside the main script (rethis.py and its MCP bridge forge_mcp.py).
    $extras = @(foreach ($rel in (ConvertTo-Array $Tool.extra_scripts)) {
        $path = Join-Path $SourceRoot ([string]$rel)
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "missing local script $rel" }
        $path
    })
    $dest = Get-ToolDirectory $Tool.id
    $hash = Get-Sha256Hex $source
    $bundleHash = $hash
    foreach ($extra in $extras) { $bundleHash += '|' + (Get-Sha256Hex $extra) }
    if ($extras.Count) {
        $bundleHash = -join ([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::ASCII.GetBytes($bundleHash)) | ForEach-Object { $_.ToString('x2') })
    }
    $marker = 'local|{0}|{1}' -f $kitVersion, $bundleHash.Substring(0, 16)
    if (Test-AlreadyInstalled -Dest $dest -Marker $marker) {
        Write-KitLog "skip $($Tool.id) $marker"
        return $script:CachedRecord
    }
    $stage = Join-Path $TmpDir ('local-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    try {
        Copy-Item -LiteralPath $source -Destination $stage
        foreach ($extra in $extras) { Copy-Item -LiteralPath $extra -Destination $stage }
        Move-FlattenedStage -Stage $stage -Dest $dest
    } finally {
        # Move-FlattenedStage empties the stage; the folder itself used to stay in sandbox\tmp after every run.
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $marker
    return [pscustomobject]@{
        id = $Tool.id
        version = $kitVersion
        asset = [string]$Tool.script
        sha256 = $hash
        hash_source = 'local'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Install-GitHubZipTool {
    param($Tool)
    $release = Get-GitHubRelease -Repo $Tool.repo -Release $Tool.release -AssetPattern $Tool.asset_pattern
    $asset = Select-OneAsset -Assets (ConvertTo-Array $release.assets) -Pattern $Tool.asset_pattern
    if ([string]$asset.name -notmatch '^[A-Za-z0-9._+ -]+$') { throw "unsafe asset filename: $($asset.name)" }
    $dest = Get-ToolDirectory $Tool.id
    $marker = '{0}|{1}' -f $release.tag_name, $asset.name
    if ($Tool.needs_jdk -and -not $script:JavaHome) {
        $script:JavaHome = Install-Jdk -Major ([int]$Tool.needs_jdk)
        Write-KitLog "jdk home $($script:JavaHome)"
    }
    $newer = Get-NewerReleaseRecord -Tool $Tool -Directory $dest -Version $release.tag_name
    if ($newer) { return $newer }
    if (Test-AlreadyInstalled -Dest $dest -Marker $marker) {
        Write-KitLog "skip $($Tool.id) $marker"
        return $script:CachedRecord
    }
    $zip = Join-Path $TmpDir $asset.name
    Write-KitLog "get $($Tool.id) $($release.tag_name) $($asset.name)"
    try {
        Save-Url -Url $asset.browser_download_url -Dest $zip
        $actual = Get-Sha256Hex $zip
        $published = Get-PublishedHash -Release $release -AssetName $asset.name
        $hashSource = 'computed'
        if ($published) {
            if ($published.hash -ne $actual) {
                throw "$($Tool.id) hash mismatch published=$($published.hash) actual=$actual"
            }
            $hashSource = $published.source
            Write-KitLog "hash ok $($Tool.id) $hashSource"
        }
        switch ([string]$Tool.unpack) {
            'msi-admin' { Expand-MsiAdmin -Msi $zip -Dest $dest }
            'nsis-app64' { Expand-NsisApp64 -Installer $zip -Dest $dest }
            '7z' { Expand-WithSevenZip -Archive $zip -Dest $dest }
            'raw' {
                $rawStage = Join-Path $TmpDir ('raw-' + [guid]::NewGuid().ToString('N'))
                New-Item -ItemType Directory -Path $rawStage | Out-Null
                Copy-Item -LiteralPath $zip -Destination (Join-Path $rawStage $asset.name)
                try { Move-FlattenedStage -Stage $rawStage -Dest $dest }
                finally { Remove-Item -LiteralPath $rawStage -Recurse -Force }
            }
            default { Expand-FlattenedZip -Zip $zip -Dest $dest }
        }
        Restore-PortableData -Name ([string]$Tool.portable_data) -Backup $script:PromotedBackup -Dest $dest | Out-Null
    } finally {
        # A failed download, hash check or extract used to leave the archive in sandbox\tmp.
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
    }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $marker
    return [pscustomobject]@{
        id = $Tool.id
        version = [string]$release.tag_name
        asset = [string]$asset.name
        sha256 = $actual
        hash_source = $hashSource
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Install-GitHubFilesTool {
    param($Tool)
    $release = Get-GitHubRelease -Repo $Tool.repo -Release $Tool.release
    $names = @(ConvertTo-Array $Tool.files)
    $dest = Get-ToolDirectory $Tool.id
    $newer = Get-NewerReleaseRecord -Tool $Tool -Directory $dest -Version $release.tag_name
    if ($newer) { return $newer }
    $marker = '{0}|{1}' -f $release.tag_name, ($names -join '+')
    if (Test-AlreadyInstalled -Dest $dest -Marker $marker) {
        Write-KitLog "skip $($Tool.id) $marker"
        return $script:CachedRecord
    }
    $fresh = Join-Path $TmpDir ('files-' + $Tool.id)
    if (Test-Path $fresh) { Remove-Item $fresh -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $fresh | Out-Null
    $hashes = @{}
    foreach ($name in $names) {
        $asset = @(ConvertTo-Array $release.assets | Where-Object { $_.name -eq $name })
        if ($asset.Count -ne 1) { throw "$($Tool.id) release is missing $name" }
        $file = Join-Path $fresh $name
        Write-KitLog "get $($Tool.id) $($release.tag_name) $name"
        Save-Url -Url $asset[0].browser_download_url -Dest $file
        $actual = Get-Sha256Hex $file
        $published = Get-PublishedHash -Release $release -AssetName $name
        if ($published -and $published.hash -ne $actual) {
            throw "$($Tool.id) $name hash mismatch"
        }
        $hashes[$name] = $actual
    }
    Move-FlattenedStage -Stage $fresh -Dest $dest
    Remove-Item -LiteralPath $fresh -Force
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $marker
    return [pscustomobject]@{
        id = $Tool.id
        version = [string]$release.tag_name
        asset = ($names -join '+')
        sha256 = $hashes
        hash_source = 'per-file'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Install-RenderDocTool {
    param($Tool)
    $release = Get-GitHubRelease -Repo $Tool.repo -Release $null
    $url = Get-RenderDocZipUrl -Tag ([string]$release.tag_name)
    $dest = Get-ToolDirectory $Tool.id
    $newer = Get-NewerReleaseRecord -Tool $Tool -Directory $dest -Version $release.tag_name
    if ($newer) { return $newer }
    $marker = [string]$release.tag_name
    if (Test-AlreadyInstalled -Dest $dest -Marker $marker) {
        Write-KitLog "skip $($Tool.id) $marker"
        return $script:CachedRecord
    }
    $zip = Join-Path $TmpDir ("RenderDoc_" + $release.tag_name + "_64.zip")
    Write-KitLog "get renderdoc $url"
    try {
        Save-Url -Url $url -Dest $zip
        $actual = Get-Sha256Hex $zip
        Expand-FlattenedZip -Zip $zip -Dest $dest
    } finally {
        # A failed download, hash check or extract used to leave the archive in sandbox\tmp.
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
    }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $marker
    return [pscustomobject]@{
        id = $Tool.id
        version = [string]$release.tag_name
        asset = $url
        sha256 = $actual
        hash_source = 'computed'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Test-DotNet10 {
    param([string]$Executable)
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) { return $false }
    $prev = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $sdks = @(& $Executable --list-sdks 2>&1)
        if ($LASTEXITCODE -ne 0 -or -not ($sdks -match '^10\.\d+\.\d+\s+\[')) { return $false }
        $runtimes = @(& $Executable --list-runtimes 2>&1)
        return ($LASTEXITCODE -eq 0 -and [bool]($runtimes -match '^Microsoft\.NETCore\.App 10\.\d+\.\d+\s+\['))
    } catch { return $false }
    finally { $ErrorActionPreference = $prev }
}

function Find-DotNet10 {
    $candidates = @()
    foreach ($root in @($env:DOTNET_ROOT_X64, $env:DOTNET_ROOT)) {
        if ($root) { $candidates += Join-Path $root 'dotnet.exe' }
    }
    $command = Get-Command dotnet -CommandType Application -ErrorAction SilentlyContinue
    if ($command) { $candidates += $command.Source }
    foreach ($root in @($env:ProgramW6432, $env:ProgramFiles)) {
        if ($root) { $candidates += Join-Path $root 'dotnet\dotnet.exe' }
    }
    foreach ($candidate in @($candidates | Select-Object -Unique)) {
        if (Test-DotNet10 $candidate) { return $candidate }
    }
    return $null
}

function Initialize-DotNet10 {
    $found = Find-DotNet10
    if (-not $found) {
        $winget = Get-Command winget -CommandType Application -ErrorAction SilentlyContinue
        if (-not $winget) { throw 'This kit requires a .NET 10 SDK and runtime for ilspycmd; winget is unavailable. Install Microsoft.DotNet.SDK.10, then rerun the installer.' }
        Write-KitLog 'installing Microsoft.DotNet.SDK.10 via winget'
        $prev = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $winget.Source install --id Microsoft.DotNet.SDK.10 -e --accept-package-agreements --accept-source-agreements --disable-interactivity | ForEach-Object { Write-KitLog -Detail "winget: $_" }
            $code = $LASTEXITCODE
        } finally { $ErrorActionPreference = $prev }
        if ($code -ne 0) { throw "winget Microsoft.DotNet.SDK.10 failed ($code)" }
        $found = Find-DotNet10
        if (-not $found) { throw 'Microsoft.DotNet.SDK.10 completed but a stable .NET 10 SDK and runtime were not found. Check its installation and rerun.' }
    }
    $script:DotNetExe = $found
    $script:DotNetHome = Split-Path -Parent $found
    return $found
}

function Install-DotNetTool {
    param($Tool)
    $dotnet = Initialize-DotNet10
    $dest = Get-ToolDirectory $Tool.id
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    if ((Test-AlreadyInstalled -Dest $dest -Marker 'present') -and (Get-ChildItem -LiteralPath $dest -Filter ($Tool.shims[0].exe_glob) -Recurse -ErrorAction SilentlyContinue)) {
        Write-KitLog "skip $($Tool.id)"
        return $script:CachedRecord
    }
    Reset-ToolCaches
    $prev = $ErrorActionPreference
    $versionArgs = if ($Tool.package_version) { @('--version', $Tool.package_version) } else { @() }
    try {
        $ErrorActionPreference = 'Continue'
        & $dotnet tool install $Tool.package --tool-path $dest --framework net10.0 @versionArgs | ForEach-Object { Write-KitLog -Detail "dotnet: $_" }
        if ($LASTEXITCODE -ne 0) {
            & $dotnet tool update $Tool.package --tool-path $dest --framework net10.0 @versionArgs | ForEach-Object { Write-KitLog -Detail "dotnet: $_" }
        }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    if ($code -ne 0) { throw "dotnet tool $($Tool.package) failed ($code)" }
    $packageRows = @(& $dotnet tool list --tool-path $dest)
    if ($LASTEXITCODE -ne 0) { throw "dotnet tool list failed ($LASTEXITCODE): $($Tool.package)" }
    $versionRow = @($packageRows | Where-Object { $_ -match ('^' + [regex]::Escape($Tool.package) + '\s+') })
    if ($versionRow.Count -ne 1) { throw "cannot read installed version: $($Tool.package)" }
    $packageVersion = ($versionRow[0] -split '\s+')[1]
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker 'present'
    return [pscustomobject]@{
        id = $Tool.id
        version = $packageVersion
        asset = [string]$Tool.package
        sha256 = $null
        hash_source = 'nuget'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Install-PipVenv {
    param($Tool)
    $basePython = Initialize-SharedPython
    if ($Tool.needs_jdk -and -not $script:JavaHome) { $script:JavaHome = Install-Jdk -Major ([int]$Tool.needs_jdk) }
    $dest = Get-ToolDirectory $Tool.id
    $exe = Join-Path $dest 'Scripts\python.exe'
    $relocated = (Test-Path -LiteralPath $exe) -and (Get-StaleVenvLauncher $dest)
    if (-not $relocated -and (Test-AlreadyInstalled -Dest $dest -Marker 'present') -and (Test-Path -LiteralPath $exe)) {
        Write-KitLog "skip $($Tool.id)"
        return $script:CachedRecord
    }
    Reset-ToolCaches
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # --clear rewrites a moved venv; pip would otherwise keep its stale launchers.
    $venvArgs = if ($relocated) { @('-m', 'venv', '--clear', $dest) } else { @('-m', 'venv', $dest) }
    & $basePython @venvArgs | ForEach-Object { Write-KitLog -Detail "python: $_" }
    if ($LASTEXITCODE -ne 0) { $ErrorActionPreference = $prev; throw "venv failed ($LASTEXITCODE)" }
    $pyexe = Join-Path $dest 'Scripts\python.exe'
    $packageSpec = if ($Tool.package_version) { $Tool.package + '==' + $Tool.package_version } else { $Tool.package }
    & $pyexe -m pip install --upgrade --disable-pip-version-check $packageSpec | ForEach-Object { Write-KitLog -Detail "pip: $_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) { throw "pip install $($Tool.package) failed ($code)" }
    $packageVersion = (& $pyexe -c "import importlib.metadata; print(importlib.metadata.version('$($Tool.package)'))" | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $packageVersion) { throw "cannot read installed version: $($Tool.package)" }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker 'present'
    return [pscustomobject]@{
        id = $Tool.id
        version = $packageVersion
        asset = [string]$Tool.package
        sha256 = $null
        hash_source = 'pypi'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

# Reuse a matching global REA without taking ownership or changing its settings.
function Get-ExternalRea {
    param($Tool)
    if ($Tool.id -ne 'rea' -or $Force) { return $null }
    $unmanaged = @()
    foreach ($command in @(Get-Command rea.cmd -All -CommandType Application -ErrorAction SilentlyContinue)) {
        if ($command.Source.StartsWith($BinDir.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        $version = (& $command.Source --version 2>$null | Out-String).Trim()
        $match = [regex]::Match($version, '(?<![0-9.])(\d+\.\d+\.\d+)(?![0-9.])')
        if ($LASTEXITCODE -ne 0 -or -not $match.Success) { $unmanaged += $command.Source; continue }
        $comparison = Compare-ToolVersion $match.Value $Tool.package_version
        if ($null -eq $comparison -or $comparison -lt 0 -or ([version]$match.Value).Major -ne ([version]$Tool.package_version).Major) { $unmanaged += ($command.Source + ' version ' + $match.Value); continue }
        $nodeHome = if ($script:Node) { Split-Path -Parent $script:Node.node } else { $null }
        $shim = Write-Shim -Name 'rea' -Target $command.Source -NodeHome $nodeHome
        # Doctor checks every catalog shim, so the reused REA also gets the agent launcher.
        $mcpShim = Write-Shim -Name 'rea-mcp' -Target $command.Source -NodeHome $nodeHome
        return [pscustomobject]@{ id='rea'; version=$match.Value; source='existing-path'; owned=$false; command=$command.Source; command_sha256=(Get-Sha256Hex $command.Source); dir=$null; shims=@{rea=(Get-RelativeKitPath $shim); 'rea-mcp'=(Get-RelativeKitPath $mcpShim)} }
    }
    if ($unmanaged.Count) { throw "Existing unowned REA needs its owner's update or compatibility verification: $($unmanaged -join ', '). It was preserved; no duplicate was installed. A verified owner tool receipt can be supplied with -ToolDirectories." }
    return $null
}

function Assert-NpmIntegrity {
    param($Tool, [string]$Dest)
    if (-not $Tool.npm_integrity) { return }
    $text = [IO.File]::ReadAllText((Join-Path $Dest 'package-lock.json'))
    # npm has an empty root key; PS5.1's PSCustomObject converter rejects it.
    if ($PSVersionTable.PSVersion.Major -ge 6) { $lock = ConvertFrom-Json -InputObject $text -AsHashtable }
    else {
        Add-Type -AssemblyName System.Web.Extensions
        $json = New-Object System.Web.Script.Serialization.JavaScriptSerializer
        $json.MaxJsonLength=16777216
        $lock=$json.DeserializeObject($text)
    }
    $row = $lock['packages']['node_modules/' + $Tool.package]
    if (-not $row -or $row['version'] -ne $Tool.package_version -or $row['integrity'] -cne $Tool.npm_integrity) { throw "npm integrity/version mismatch: $($Tool.package)" }
}

function Install-NpmTool {
    param($Tool)
    $dest = Get-ToolDirectory $Tool.id
    if (Test-AlreadyInstalled -Dest $dest -Marker 'present') { return $script:CachedRecord }
    $node = Initialize-SharedNode ($Tool.id -eq 'rea')
    if ($Tool.needs_jdk -and -not $script:JavaHome) {
        $script:JavaHome = Install-Jdk -Major ([int]$Tool.needs_jdk)
        Write-KitLog "jdk home $($script:JavaHome)"
    }
    Reset-ToolCaches
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $savedNodePath = $env:PATH
    try {
        $env:PATH = (Split-Path -Parent $node.node) + ';' + $env:PATH
        & $node.npm install --prefix $dest --no-audit --no-fund --ignore-scripts --engine-strict ($Tool.package + '@' + $(if ($Tool.package_version) { $Tool.package_version } else { 'latest' })) | ForEach-Object { Write-KitLog -Detail "npm: $_" }
    } finally { $env:PATH = $savedNodePath }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) { throw "npm install $($Tool.package) failed ($code)" }
    $packageJson = Join-Path $dest ('node_modules/' + $Tool.package + '/package.json')
    $packageVersion = (Get-Content -LiteralPath $packageJson -Raw -Encoding UTF8 | ConvertFrom-Json).version
    if (-not $packageVersion) { throw "cannot read installed version: $($Tool.package)" }
    Assert-NpmIntegrity -Tool $Tool -Dest $dest
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker 'present'
    return [pscustomobject]@{
        npm_integrity = $Tool.npm_integrity
        id = $Tool.id; version = $packageVersion; asset = $Tool.package
        sha256 = $null; hash_source = 'npm-lock-integrity'
        dir = Get-RelativeKitPath $dest; shims = $shims
    }
}

function New-SpacelessDirectory {
    $bases = @()
    if ($env:TEMP -and $env:TEMP -notmatch ' ') { $bases += $env:TEMP }
    $winTemp = Join-Path $env:SystemRoot 'Temp'
    if ($winTemp -notmatch ' ') { $bases += $winTemp }
    foreach ($base in $bases) {
        $dir = Join-Path $base ('rt7z' + [guid]::NewGuid().ToString('N'))
        try {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
            return $dir
        } catch { }
    }
    throw '7-Zip installer needs a temp directory with no spaces'
}

function Invoke-SevenZip {
    param([string]$SevenZip, [string[]]$ArgumentList)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $SevenZip @ArgumentList | ForEach-Object { Write-KitLog -Detail "7z: $_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) { throw "7z failed ($code)" }
}

function Expand-MsiAdmin {
    param([string]$Msi, [string]$Dest)
    $stage = New-SpacelessDirectory
    $extract = Join-Path $stage 'out'
    $localMsi = Join-Path $stage 'pkg.msi'
    New-Item -ItemType Directory -Force -Path $extract | Out-Null
    Copy-Item -LiteralPath $Msi -Destination $localMsi
    try {
        $msiexec = Join-Path $env:SystemRoot 'System32\msiexec.exe'
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $proc = Start-Process -FilePath $msiexec -ArgumentList @('/a', $localMsi, '/qn', ('TARGETDIR=' + $extract)) -WindowStyle Hidden -Wait -PassThru
        $code = $proc.ExitCode
        $ErrorActionPreference = $prev
        if ($code -ne 0 -and $code -ne 3010) { throw "msiexec /a failed ($code)" }
        $payload = Join-Path $extract 'Files\7-Zip'
        if (-not (Test-Path -LiteralPath (Join-Path $payload '7z.exe')) -or -not (Test-Path -LiteralPath (Join-Path $payload '7z.dll'))) {
            throw '7-Zip MSI did not contain 7z.exe and 7z.dll'
        }
        Move-FlattenedStage -Stage $payload -Dest $Dest
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Get-SevenZip {
    $exe = Join-Path (Get-ToolDirectory '7zip') '7z.exe'
    $dll = Join-Path (Get-ToolDirectory '7zip') '7z.dll'
    if ((Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $dll)) { return $exe }
    $catalog = Get-Catalog
    $tool = ConvertTo-Array $catalog.tools | Where-Object { $_.id -eq '7zip' } | Select-Object -First 1
    if (-not $tool) { throw 'catalog has no 7zip tool' }
    if ([string]$tool.unpack -ne 'msi-admin') { throw '7zip tool must unpack with msi-admin' }
    $parentTool = $script:CurrentTool
    $parentCached = $script:CachedRecord
    $parentBackup = $script:PromotedBackup
    try { $row = Install-One $tool } finally {
        Reset-ToolCaches
        $script:CurrentTool = $parentTool
        $script:CachedRecord = $parentCached
        $script:PromotedBackup = $parentBackup
    }
    if ($row) { $script:ExtraInstalled += @($row) }
    if (-not (Test-Path -LiteralPath $exe) -or -not (Test-Path -LiteralPath $dll)) {
        throw '7zip install did not produce 7z.exe and 7z.dll'
    }
    return $exe
}

function Expand-WithSevenZip {
    param([string]$Archive, [string]$Dest)
    $seven = Get-SevenZip
    $stage = Join-Path $TmpDir ('stage-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    try {
        Invoke-SevenZip -SevenZip $seven -ArgumentList @('x', '-y', "-o$stage", $Archive)
        Move-FlattenedStage -Stage $stage -Dest $Dest
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Expand-NsisApp64 {
    param([string]$Installer, [string]$Dest)
    $seven = Get-SevenZip
    $outer = Join-Path $TmpDir ('nsis-' + [guid]::NewGuid().ToString('N'))
    $innerStage = Join-Path $TmpDir ('app64-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $outer, $innerStage | Out-Null
    try {
        Invoke-SevenZip -SevenZip $seven -ArgumentList @('e', '-y', "-o$outer", $Installer, '$PLUGINSDIR\app-64.7z')
        $packed = @(Get-ChildItem -LiteralPath $outer -Filter 'app-64.7z' -File)
        if ($packed.Count -ne 1) { throw "nsis app-64.7z count $($packed.Count)" }
        Invoke-SevenZip -SevenZip $seven -ArgumentList @('x', '-y', "-o$innerStage", $packed[0].FullName)
        $payload = @(Get-ChildItem -LiteralPath $innerStage -Filter 'LDtk.exe' -File)
        if ($payload.Count -ne 1) { throw "LDtk.exe count $($payload.Count)" }
        Move-FlattenedStage -Stage $innerStage -Dest $Dest
    } finally {
        if (Test-Path -LiteralPath $outer) { Remove-Item -LiteralPath $outer -Recurse -Force -ErrorAction SilentlyContinue }
        if (Test-Path -LiteralPath $innerStage) { Remove-Item -LiteralPath $innerStage -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Install-GitHubArchive {
    param($Tool)
    $repo = [string]$Tool.repo
    if ($Tool.ref -eq 'release') {
        $release = Get-GitHubRelease -Repo $repo -Release $Tool.release
        $refName = [string]$release.tag_name
        $url = Get-GitHubArchiveUrl -Repo $repo -Kind 'tag' -Ref $refName
        $marker = 'tag|' + $refName
        $version = $refName
    } else {
        $sha = [string](Get-CachedResolution -Kind 'github-head' -Parts @($repo))
        if ($sha -notmatch '^[0-9a-f]{40}$') {
            $meta = Invoke-GitHubApi -ApiPath ("repos/" + $repo)
            $branch = [string]$meta.default_branch
            if (-not $branch) { throw "$($Tool.id) has no default branch" }
            $commit = Invoke-GitHubApi -ApiPath ("repos/" + $repo + "/commits/" + $branch)
            $sha = [string]$commit.sha
            if ($sha -notmatch '^[0-9a-f]{40}$') { throw "$($Tool.id) commit sha was not a sha" }
            Set-CachedResolution -Kind 'github-head' -Parts @($repo) -Value $sha
        }
        $url = Get-GitHubArchiveUrl -Repo $repo -Kind 'commit' -Ref $sha
        $marker = 'commit|' + $sha
        $version = $sha.Substring(0, 12)
    }
    $dest = Get-ToolDirectory $Tool.id
    if (Test-AlreadyInstalled -Dest $dest -Marker $marker) {
        Write-KitLog "skip $($Tool.id) $marker"
        return $script:CachedRecord
    }
    $zip = Join-Path $TmpDir ($Tool.id + '-src.zip')
    Write-KitLog "get $($Tool.id) $url"
    try {
        Save-Url -Url $url -Dest $zip
        $actual = Get-Sha256Hex $zip
        Expand-FlattenedZip -Zip $zip -Dest $dest
    } finally {
        # A failed download, hash check or extract used to leave the archive in sandbox\tmp.
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
    }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $marker
    return [pscustomobject]@{
        id = $Tool.id
        version = $version
        asset = $url
        sha256 = $actual
        hash_source = 'computed'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Install-FighterFactory {
    param($Tool)
    $url = [string](Get-CachedResolution -Kind 'web-page' -Parts @('fighter-factory'))
    if (-not $url -or -not (Test-AllowedDownloadUrl $url)) {
        $url = Resolve-FighterFactoryZipUrl
        Set-CachedResolution -Kind 'web-page' -Parts @('fighter-factory') -Value $url
    }
    $name = [IO.Path]::GetFileName(([Uri]$url).AbsolutePath)
    if ($name -notmatch '^[A-Za-z0-9._-]+\.zip$') { throw "bad fighter factory file name $name" }
    $dest = Get-ToolDirectory $Tool.id
    if (Test-AlreadyInstalled -Dest $dest -Marker $url) {
        Write-KitLog "skip $($Tool.id) $url"
        return $script:CachedRecord
    }
    $zip = Join-Path $TmpDir $name
    Write-KitLog "get fighter-factory $url"
    try {
        Save-Url -Url $url -Dest $zip
        $actual = Get-Sha256Hex $zip
        Expand-FlattenedZip -Zip $zip -Dest $dest
    } finally {
        # A failed download, hash check or extract used to leave the archive in sandbox\tmp.
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
    }
    $shims = Install-Shims -Tool $Tool -Dest $dest
    Write-Marker -Dest $dest -Marker $url
    return [pscustomobject]@{
        id = $Tool.id
        version = $name
        asset = $url
        sha256 = $actual
        hash_source = 'computed'
        dir = Get-RelativeKitPath $dest
        shims = $shims
    }
}

function Select-InstallTools {
    param($Selected, $Catalog)
    $groupIds = @('capa-rules', 'capa-source', 'capa')
    $groupAdded = $false
    foreach ($tool in (ConvertTo-Array $Selected)) {
        if ($tool.id -notin $groupIds) { $tool; continue }
        if ($groupAdded) { continue }
        $parent = @(ConvertTo-Array $Catalog.tools | Where-Object { $_.id -eq 'capa' })
        if ($parent.Count -ne 1) { throw 'The capa dependency group requires exactly one capa catalog entry.' }
        $parent[0]
        $groupAdded = $true
    }
}

function Install-One {
    param($Tool)
    $script:CurrentTool = $Tool
    # Fresh caches per tool: the ownership check, the skip check and the receipt share one read of
    # the tree and one hash per file until something writes into the folder (Reset-ToolCaches).
    Use-ToolCaches
    $dest = Get-ToolDirectory $Tool.id
    # Explicit no-update mode reuses valid bytes before any release or registry lookup. The kit's
    # own scripts are not upstream releases: they belong to this kit version, need no lookup, and
    # Install-LocalScriptTool skips them itself when the installed copy is current. Reusing them
    # here kept the previous kit's re-triage and pe-recon after an update run with -NoUpdate.
    if ($NoUpdate -and -not $Tool.requires -and $Tool.method -ne 'local-script' -and (Test-Path -LiteralPath (Join-Path $dest '.kit-ok'))) {
        if ($Tool.needs_jdk -and -not $script:JavaHome) { $script:JavaHome = Install-Jdk -Major ([int]$Tool.needs_jdk) }
        if ($Tool.method -eq 'dotnet-tool') { Initialize-DotNet10 | Out-Null }
        $marker = if ($Tool.id -in @('capa-rules','capa-source') -and $Tool.release) { 'tag|' + $Tool.release } else { (Get-Content -LiteralPath (Join-Path $dest '.kit-ok') -Raw).Trim() }
        if (Test-AlreadyInstalled -Dest $dest -Marker $marker) { return $script:CachedRecord }
    }
    Resolve-PackageVersion $Tool
    $capaTag = $null
    if ($Tool.id -eq 'capa') {
        $currentCapa = Join-Path $dest '.kit-record.json'
        $current = if (Test-Path -LiteralPath $currentCapa) { Get-Content -LiteralPath $currentCapa -Raw | ConvertFrom-Json } else { $null }
        $capaTag = if ($NoUpdate -and $current.version -match '^v?\d+\.\d+\.\d+$') { 'v' + $current.version.TrimStart('v') } else { [string](Get-GitHubRelease -Repo 'mandiant/capa').tag_name }
        if ($capaTag -notmatch '^v\d+\.\d+\.\d+$') { throw "invalid capa release version: $capaTag" }
        if (Test-Path -LiteralPath $currentCapa) {
            if ((Compare-ToolVersion $current.version $capaTag) -gt 0) { $capaTag = 'v' + $current.version.TrimStart('v') }
        }
        $Tool | Add-Member -NotePropertyName package_version -NotePropertyValue $capaTag.Substring(1) -Force
    }
    Write-KitLog -Detail "resolved $($Tool.id): method=$($Tool.method) directory=$dest force=$Force"
    Assert-OwnedToolPath $dest
    $savedShims = @{}
    foreach ($shim in (ConvertTo-Array $Tool.shims)) {
        if ($shim.name -notmatch '^[A-Za-z0-9-]+$') { throw "unsafe shim name: $($shim.name)" }
        $shimPath = Join-Path $BinDir ($shim.name + '.cmd')
        $savedShims[$shimPath] = if (Test-Path -LiteralPath $shimPath) { [IO.File]::ReadAllBytes($shimPath) } else { $null }
    }
    $packageBackup = $null
    $parentStarted = $false
    $dependencyChanges = @()
    $previousExtra = @($script:ExtraInstalled)
    try {
    $external = if (-not (Test-Path -LiteralPath $dest)) { Get-ExternalRea -Tool $Tool } else { $null }
    if ($external) { return $external }
    foreach ($id in (ConvertTo-Array $Tool.requires)) {
        $dependency = @(ConvertTo-Array (Get-Catalog).tools | Where-Object { $_.id -eq $id })
        if ($dependency.Count -ne 1) { throw "unknown dependency: $id" }
        $change = $null
        if ($capaTag) {
            $dependency[0] | Add-Member -NotePropertyName release -NotePropertyValue $capaTag -Force
            $change = [pscustomobject]@{
                dir = Get-ToolDirectory $id
                existed = Test-Path -LiteralPath (Get-ToolDirectory $id)
                backup = $null
            }
            $dependencyChanges += $change
        }
        $script:PromotedBackup = $null
        try { $script:ExtraInstalled += @(Install-One $dependency[0]) }
        finally { if ($change) { $change.backup = $script:PromotedBackup } }
    }
    $script:CurrentTool = $Tool
    $script:CachedRecord = $null
    $script:PromotedBackup = $null
    $parentStarted = $true
    if ($Tool.method -eq 'dotnet-tool') { Initialize-DotNet10 | Out-Null }
    if ($Tool.method -in @('pip-venv', 'dotnet-tool', 'npm-tool') -and (Test-Path -LiteralPath $dest)) {
        $relocated = $Tool.method -eq 'pip-venv' -and (Get-StaleVenvLauncher $dest)
        if ($relocated) { Write-KitLog "rebuild $($Tool.id): venv launchers name another folder" }
        if (-not $relocated -and (Test-AlreadyInstalled -Dest $dest -Marker 'present')) {
            $script:CachedRecord = Add-ToolReceipt -Tool $Tool -Row $script:CachedRecord -Directory $dest
            Write-AtomicJson -Path (Join-Path $dest '.kit-record.json') -Text ($script:CachedRecord | ConvertTo-Json -Depth 8)
            return $script:CachedRecord
        }
        Reset-ToolCaches
        $backupCandidate = Join-Path $Sandbox ('backups/' + $Tool.id + '-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $backupCandidate) | Out-Null
        Copy-Item -LiteralPath $dest -Destination $backupCandidate -Recurse
        $packageBackup = $backupCandidate
    }
    $row = switch ($Tool.method) {
        'github-release' { Install-GitHubZipTool $Tool }
        'github-files' { Install-GitHubFilesTool $Tool }
        'renderdoc-stable-zip' { Install-RenderDocTool $Tool }
        'dotnet-tool' { Install-DotNetTool $Tool }
        'pip-venv' { Install-PipVenv $Tool }
        'npm-tool' { Install-NpmTool $Tool }
        'github-archive' { Install-GitHubArchive $Tool }
        'virtualltek-portable' { Install-FighterFactory $Tool }
        'local-script' { Install-LocalScriptTool $Tool }
        default { throw "unknown method $($Tool.method)" }
    }
    if ($row -is [array] -or -not $row -or $row.id -ne $Tool.id) { throw "invalid install result: $($Tool.id)" }
    # A verified skip keeps its tree and hashes; anything installed is read from disk again.
    if (-not ($script:CachedRecord -and [object]::ReferenceEquals($row, $script:CachedRecord))) { Reset-ToolCaches }
    Assert-ToolPayload -Tool $Tool -Dest $dest
    $row = Add-ToolReceipt -Tool $Tool -Row $row -Directory $dest
    Write-AtomicJson -Path (Join-Path $dest '.kit-record.json') -Text ($row | ConvertTo-Json -Depth 8)
    return $row
    } catch {
        $failure = $_
        Reset-ToolCaches
        $rollbackErrors = @()
        if ($capaTag) { $script:ExtraInstalled = $previousExtra }
        $rollback = if ($packageBackup) { $packageBackup } elseif ($parentStarted) { $script:PromotedBackup } else { $null }
        try {
            if ($rollback -and (Test-Path -LiteralPath $rollback)) {
                Assert-OwnedToolPath $dest
                if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
                Move-Item -LiteralPath $rollback -Destination $dest
                Write-KitLog "restored last-good $($Tool.id)"
            }
        } catch { $rollbackErrors += $_.Exception.Message }
        for ($index = $dependencyChanges.Count - 1; $index -ge 0; $index--) {
            $change = $dependencyChanges[$index]
            try {
                Assert-OwnedToolPath $change.dir
                if ($change.backup -and (Test-Path -LiteralPath $change.backup)) {
                    if (Test-Path -LiteralPath $change.dir) { Remove-Item -LiteralPath $change.dir -Recurse -Force }
                    Move-Item -LiteralPath $change.backup -Destination $change.dir
                } elseif (-not $change.existed -and (Test-Path -LiteralPath $change.dir)) {
                    Remove-Item -LiteralPath $change.dir -Recurse -Force
                }
            } catch { $rollbackErrors += $_.Exception.Message }
        }
        foreach ($shimPath in $savedShims.Keys) {
            try {
                if ($null -ne $savedShims[$shimPath]) { [IO.File]::WriteAllBytes($shimPath, $savedShims[$shimPath]) }
                elseif (Test-Path -LiteralPath $shimPath) { Remove-Item -LiteralPath $shimPath -Force }
            } catch { $rollbackErrors += $_.Exception.Message }
        }
        if ($rollbackErrors.Count) { throw "Install failed: $($failure.Exception.Message). Rollback incomplete: $($rollbackErrors -join '; ')" }
        throw $failure
    }
}

function Merge-ExtraInstalled {
    param($State)
    foreach ($extra in @($script:ExtraInstalled)) {
        if ($extra -and $extra.id) {
            $State.tools | Add-Member -NotePropertyName $extra.id -NotePropertyValue $extra -Force
        }
    }
    $script:ExtraInstalled = @()
}

# Retention after a run: the newest rollback payload of each tool and the newest
# pre-update manifest. A tool that failed in this run keeps every copy. Maintain.ps1 reports with
# the same rule; nothing outside sandbox\backups and the manifest snapshots is ever a candidate.
function Remove-OldRollback {
    param([string[]]$FailedIds = @())
    $removed = 0
    $bytes = [int64]0
    $stale = @()
    $backups = Join-Path $Sandbox 'backups'
    if ((Test-Path -LiteralPath $backups -PathType Container) -and
        -not ((Get-Item -LiteralPath $backups -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        $groups = Get-ChildItem -LiteralPath $backups -Directory -Force | Group-Object {
            $name = if ($_.Name -match '^(.*?)-[0-9a-f]{8,}$') { $Matches[1] } else { $_.Name }
            if ($name -match '^source-\d+\.\d+\.\d+$') { 'source' } else { $name }
        }
        foreach ($group in $groups) {
            if ($FailedIds -contains $group.Name) { continue }
            $stale += @($group.Group | Sort-Object LastWriteTime -Descending | Select-Object -Skip 1)
        }
    }
    $stale += @(Get-ChildItem -LiteralPath $Sandbox -File -Filter 'installed.json.pre-*.json' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -Skip 1)
    foreach ($item in $stale) {
        try {
            $size = $item.Length
            if ($item.PSIsContainer) {
                # Windows PowerShell 5.1 deletes through a junction nested in the tree: one link keeps the whole copy.
                $children = @(Get-ChildItem -LiteralPath $item.FullName -Recurse -Force)
                if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
                    ($children | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint })) { throw 'contains a link' }
                $size = ($children | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum
            }
            Remove-Item -LiteralPath $item.FullName -Recurse -Force
            $removed++
            $bytes += [int64]$size
        } catch { Write-KitLog "WARN old rollback kept: $($item.FullName): $($_.Exception.Message)" }
    }
    if ($removed) { Write-KitLog ("pruned {0} old rollback item(s), {1:N1} MB (the newest rollback of each tool is kept)" -f $removed, ($bytes / 1MB)) }
}

# A shim binds the runtime found at install time. When that JDK, .NET, Node or Python is later
# upgraded or removed its folder is gone and the tool cannot start although its files verify.
# Returns the first bound runtime executable that no longer exists, or $null.
function Get-ShimRuntimeGap {
    param([string]$ShimPath)
    foreach ($line in [IO.File]::ReadAllLines($ShimPath)) {
        $probe = $null
        if ($line -match '^set "JAVA_HOME=(.+)"$') { $probe = Join-Path $Matches[1].Replace('%%', '%') 'bin\java.exe' }
        elseif ($line -match '^set "DOTNET_ROOT=([^%].*)"$') { $probe = Join-Path $Matches[1].Replace('%%', '%') 'dotnet.exe' }
        elseif ($line -match '^set "PATH=([^%;][^;]*);%PATH%"$') { $probe = Join-Path $Matches[1].Replace('%%', '%') 'node.exe' }
        elseif ($line -match '^"([A-Za-z]:\\[^"]+\.exe)" "') { $probe = $Matches[1].Replace('%%', '%') }
        if ($probe -and -not (Test-Path -LiteralPath $probe -PathType Leaf)) { return $probe }
    }
    return $null
}

# A venv keeps running only while the base interpreter named in pyvenv.cfg exists.
function Get-VenvBaseGap {
    param([string]$ConfigPath)
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) { return $null }
    foreach ($line in [IO.File]::ReadAllLines($ConfigPath)) {
        if ($line -match '^\s*home\s*=\s*(.+?)\s*$') {
            $base = Join-Path $Matches[1] 'python.exe'
            if (-not (Test-Path -LiteralPath $base -PathType Leaf)) { return $base }
        }
    }
    return $null
}

# Doctor text goes to the host; with -Json the only stdout is one JSON document and the
# lines other functions print are kept as notes.
function Write-DoctorLine {
    param([string]$Text)
    # Warnings that are not failures (a legacy shim, the changed file's name) stay visible as notes.
    if ($Json) { if ($Text -match '^(UNVERIFIED|CHANGED) ') { [void]$script:JsonNotes.Add($Text) }; return }
    Write-Host $Text
}
# With -Json a failure before the per-tool checks (bad owner pointer, unknown id) is still one
# JSON document; without it the error ends the script exactly as it would with no trap.
trap {
    if (-not $Json) { break }
    $cause = $_.Exception.Message
    $fix = if ($cause -match 'unknown tool id|Only matched nothing') { 'use an id that Install-Modkit.ps1 -Plan lists' }
        elseif ($cause -match '-Json applies') { 'Install-Modkit.ps1 -Doctor -Json' }
        elseif ($cause -match 'owner|pointer|Linked') { 'maintain.cmd -Apply repairs the owner records after a move; a linked path has to be replaced by a real folder' }
        else { 'run the same command without -Json for the full error' }
    $report = [ordered]@{ schema = 1; kit_version = $kitVersion; kit_root = $KitRoot; ok = $false
        counts = [ordered]@{ ok = 0; unverified = 0; failed = 0; not_installed = 0 }; tools = @(); not_installed = @()
        notes = @($script:JsonNotes | Where-Object { $_ })
        failures = @([ordered]@{ check = 'kit'; group = 'kit'; file = $KitRoot; cause = $cause; fix = $fix }) }
    [Console]::Out.WriteLine(($report | ConvertTo-Json -Depth 5))
    exit 1
}
if ($Json) {
    if (-not $Doctor -and -not $Offline) { throw '-Json applies to -Doctor. Example: Install-Modkit.ps1 -Doctor -Json' }
    $script:JsonNotes = New-Object System.Collections.ArrayList
    # Set through the function: drive so this override exists only in a -Json run.
    Set-Item -Path function:script:Write-Host -Value { [void]$script:JsonNotes.Add(($args | Where-Object { $_ -is [string] }) -join ' ') }
}

if ($SelfTest) { Invoke-SelfTest }
if ($Plan) { Invoke-Plan }
if ($Force -and $NoUpdate) { throw 'Force and NoUpdate are mutually exclusive.' }

# All read/write state belongs to the existing owner; isolated roots never rewrite its shared pointer.
if ($Offline) { $Doctor = $true }
$KitRoot = Resolve-OwnerRoot -Source $SourceRoot -ExplicitRoot $InstallRoot -Pointer $PointerPath
$Sandbox = Join-Path $KitRoot 'sandbox'
$BinDir = Join-Path $Sandbox 'bin'
$ToolsDir = Join-Path $Sandbox 'tools'
$TmpDir = Join-Path $Sandbox 'tmp'
$LogDir = Join-Path $Sandbox 'log'
$LogPath = Join-Path $LogDir 'modkit.log'
$StatePath = Join-Path $Sandbox 'installed.json'
$ResolveCachePath = Join-Path $Sandbox 'cache\resolve.json'
if ($InstallRoot) { $PointerPath = $null }
foreach ($path in @($KitRoot,$Sandbox,$BinDir,$ToolsDir,$TmpDir,$LogDir)) {
    if ((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Linked owner state path refused: $path" }
}

$catalog = Get-Catalog
$selected = @(ConvertTo-Array $catalog.tools)
if ($Only) {
    $wanted = @($Only | ForEach-Object { $_.Split(',') } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ })
    $unknown = @($wanted | Where-Object { $_ -notin $selected.id })
    if ($unknown.Count) { throw "unknown tool id: $($unknown -join ', ')" }
    $selected = @($selected | Where-Object { $wanted -contains $_.id })
    if ($selected.Count -eq 0) { throw "Only matched nothing: $($wanted -join ', ')" }
}
Initialize-ExternalTools $catalog
if ($Doctor) {
    $script:ToolTreeCache = @{}
    $unverified = 0
    $notInstalled = @()
    $rows = New-Object System.Collections.ArrayList
    $failures = New-Object System.Collections.ArrayList
    $state = New-State
    $script:Self = 'powershell -NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $SourceRoot 'Install-Modkit.ps1') + '"'
    foreach ($tool in $selected) {
        # The stage names the cause group of a failure: missing, dependency, external, payload, stale, shim, toolchain.
        $stage = 'missing'
        $where = Get-ToolDirectory $tool.id
        $row = $state.tools.($tool.id)
        # A tool named with -Only must be installed; an unselected catalog tool is optional, not broken.
        if (-not $row -and -not $Only) { $notInstalled += $tool.id; continue }
        try {
            $proof = ''
            if (-not $row) { throw 'not installed' }
            $stage = 'dependency'
            foreach ($id in (ConvertTo-Array $tool.requires)) {
                if (-not $state.tools.$id) { throw "missing dependency: $id" }
                $dependency = $catalog.tools | Where-Object { $_.id -eq $id }
                Assert-ToolPayload -Tool $dependency -Dest (Get-ToolDirectory $id)
            }
            if ($row.source -eq 'existing-path' -and $row.owned -eq $false) {
                $stage = 'external'
                $where = [string]$row.command
                if (-not (Test-Path -LiteralPath $row.command -PathType Leaf)) { throw 'external command missing' }
                if ($row.command_sha256 -and (Get-Sha256Hex $row.command) -ne $row.command_sha256) { throw 'external command hash changed' }
            } else {
                $stage = 'payload'
                $toolDir = Get-ToolDirectory $tool.id
                Assert-OwnedToolPath $toolDir
                Assert-ToolPayload -Tool $tool -Dest $toolDir
                # The kit executes these binaries against targets, so re-hash every file bound
                # in the install receipt; a changed one is never trusted as present.
                $receipt = @(if ($row.files) { $row.files.PSObject.Properties })
                if (-not $receipt.Count) { $proof = 'UNVERIFIED' }
                foreach ($file in $receipt) {
                    $path = Join-Path $toolDir $file.Name
                    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Sha256Hex $path) -ne [string]$file.Value) {
                        $where = $path
                        Write-DoctorLine "CHANGED $($tool.id): $($file.Name) differs from its install receipt; reinstall with -Only $($tool.id) -Force"
                        throw 'changed after install'
                    }
                }
                if (-not $proof) { $proof = "verified $($receipt.Count) file(s)" }
                # A kit script installed by an older kit version (an update run with -NoUpdate
                # before 1.26.0 kept it) verifies against its own receipt; compare it with the
                # copy this kit ships.
                if ($tool.method -eq 'local-script') {
                    foreach ($rel in @([string]$tool.script) + @(ConvertTo-Array $tool.extra_scripts)) {
                        $kitCopy = Join-Path $SourceRoot ([string]$rel)
                        $installedCopy = Join-Path $toolDir ([IO.Path]::GetFileName([string]$rel))
                        if ((Test-Path -LiteralPath $kitCopy -PathType Leaf) -and -not (Test-Path -LiteralPath $installedCopy -PathType Leaf)) {
                            $stage = 'stale'
                            $where = $installedCopy
                            throw "installed copy ($($row.version)) lacks this kit's $rel ($kitVersion)"
                        }
                        if ((Test-Path -LiteralPath $kitCopy -PathType Leaf) -and (Get-Sha256Hex $kitCopy) -ne (Get-Sha256Hex $installedCopy)) {
                            $stage = 'stale'
                            $where = $installedCopy
                            throw "installed copy ($($row.version)) differs from this kit's $rel ($kitVersion)"
                        }
                    }
                }
            }
            $stage = 'shim'
            foreach ($shim in (ConvertTo-Array $tool.shims)) {
                $where = Join-Path $BinDir ($shim.name + '.cmd')
                if (-not (Test-Path -LiteralPath $where)) { throw "missing shim $($shim.name)" }
            }
            $shimStatus = Get-ShimStatus -Tool $tool -Row $row
            if ($shimStatus -match '^(missing|changed|linked):(.+)$') { $where = Join-Path $BinDir ($Matches[2] + '.cmd') }
            if ($shimStatus -like 'missing:*') { throw "missing shim $($shimStatus.Substring(8))" }
            if ($shimStatus -like 'changed:*') { throw "changed shim $($shimStatus.Substring(8)); regenerate it with -Only $($tool.id) (no -Force needed)" }
            if ($shimStatus -like 'linked:*') { throw "linked shim $($shimStatus.Substring(7)); refusing a reparse-point shim" }
            if ($shimStatus -eq 'legacy') { Write-DoctorLine "UNVERIFIED shim $($tool.id): legacy state has no shim digest; regenerate with -Only $($tool.id)" }
            # Files and receipts can all verify while the JDK, .NET, Node or Python a shim was bound to is gone.
            $stage = 'toolchain'
            foreach ($shim in (ConvertTo-Array $tool.shims)) {
                $where = Join-Path $BinDir ($shim.name + '.cmd')
                $gone = Get-ShimRuntimeGap $where
                if ($gone) { throw "shim $($shim.name) is bound to a runtime that is gone: $gone" }
            }
            if ($tool.method -eq 'pip-venv' -and -not ($row.source -eq 'existing-path' -and $row.owned -eq $false)) {
                $where = Join-Path (Get-ToolDirectory $tool.id) 'pyvenv.cfg'
                $gone = Get-VenvBaseGap $where
                if ($gone) { $stage = 'venv'; throw "its virtual environment was built on a Python that is gone: $gone" }
            }
            if ($proof -eq 'UNVERIFIED') {
                Write-DoctorLine "UNVERIFIED $($tool.id) $($row.version): no file receipt; reinstall with -Only $($tool.id) -Force to record one"
                $unverified++
                [void]$rows.Add([ordered]@{ id = $tool.id; status = 'unverified'; version = [string]$row.version })
            } else {
                Write-DoctorLine ("OK $($tool.id) $($row.version)" + $(if ($proof) { " ($proof)" } else { '' }))
                [void]$rows.Add([ordered]@{ id = $tool.id; status = 'ok'; version = [string]$row.version })
            }
        } catch {
            $fix = switch ($stage) {
                'external' { "repair the external copy at $where, or drop its folder from -ToolDirectories / UABS_TOOL_ROOTS and run $script:Self -Only $($tool.id)" }
                'payload' { "$script:Self -Only $($tool.id) -Force" }
                'venv' { "$script:Self -Only $($tool.id) -Force" }
                default { "$script:Self -Only $($tool.id)" }
            }
            $group = if ($stage -eq 'venv') { 'toolchain' } else { $stage }
            Write-DoctorLine "FAIL $($tool.id): $($_.Exception.Message)"
            Write-DoctorLine "  cause: $group  fix: $fix"
            [void]$rows.Add([ordered]@{ id = $tool.id; status = 'failed'; version = [string]$row.version })
            [void]$failures.Add([ordered]@{ check = $tool.id; group = $group; file = $where; cause = $_.Exception.Message; fix = $fix })
        }
    }
    Write-DoctorLine 'Doctor re-hashes the files each install receipt binds (shimmed executables and key files), checks the rest for presence and that each bound runtime still exists; run the relevant tool on a lab sample for runtime proof.'
    if ($unverified) { Write-DoctorLine "$unverified tool(s) have no file receipt and were not digest-verified." }
    if ($notInstalled.Count -eq $selected.Count) {
        Write-DoctorLine 'FAIL: no catalog tool is installed in this kit; run install.cmd'
        [void]$failures.Add([ordered]@{ check = 'kit'; group = 'missing'; file = $StatePath; cause = 'no catalog tool is installed in this kit'; fix = $script:Self })
    }
    elseif ($notInstalled.Count) { Write-DoctorLine "NOT INSTALLED (optional) $($notInstalled.Count): $($notInstalled -join ', '). Add one with -Only <id>." }
    if ($Json) {
        $report = [ordered]@{
            schema = 1; kit_version = $kitVersion; kit_root = $KitRoot; ok = ($failures.Count -eq 0)
            counts = [ordered]@{ ok = @($rows | Where-Object { $_.status -eq 'ok' }).Count; unverified = $unverified; failed = @($rows | Where-Object { $_.status -eq 'failed' }).Count; not_installed = $notInstalled.Count }
            tools = @($rows); not_installed = @($notInstalled); notes = @($script:JsonNotes); failures = @($failures)
        }
        [Console]::Out.WriteLine(($report | ConvertTo-Json -Depth 5))
    }
    if ($failures.Count) { exit 1 }
    exit 0
}

$selected = @(Select-InstallTools -Selected $selected -Catalog $catalog)
$directories = @($BinDir, $ToolsDir, $TmpDir, $LogDir)
if ($PointerPath) { $directories += $PointerDir }
New-Item -ItemType Directory -Force -Path $directories | Out-Null
$lockPath = Join-Path $Sandbox '.install.lock'
try { $lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { throw 'Another installer is using this kit. Wait for it to finish.' }
try {
# The log explains the last failures, not the kit's whole life: past 2 MB the old part becomes modkit.log.1.
if ((Test-Path -LiteralPath $LogPath -PathType Leaf) -and (Get-Item -LiteralPath $LogPath -Force).Length -gt 2MB -and
    -not ((Get-Item -LiteralPath $LogPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    Move-Item -LiteralPath $LogPath -Destination ($LogPath + '.1') -Force
}
Write-KitLog "reverse-this $kitVersion  root=$KitRoot"
if (Test-Path -LiteralPath $StatePath) {
    $stateBackup = $StatePath + '.pre-' + $kitVersion + '.json'
    if (-not (Test-Path -LiteralPath $stateBackup)) { Copy-Item -LiteralPath $StatePath -Destination $stateBackup }
}
$state = New-State
$script:InstallState = $state
$state.kit_version = $kitVersion
$state.kit_root = $KitRoot
# Runtime owners get their patch updates even when every analysis package is already current.
$pythonTools = @($selected | Where-Object { $_.method -eq 'pip-venv' })
if ($pythonTools.Count) {
    $script:MinimumPython = if (@($pythonTools | Where-Object { $_.id -ne 'lief' }).Count) { [version]'3.10' } else { [version]'3.9' }
    Initialize-SharedPython | Out-Null
}
if (@($selected | Where-Object { $_.method -eq 'npm-tool' }).Count) { Initialize-SharedNode ($selected.id -contains 'rea') | Out-Null }
if (@($selected | Where-Object { $_.method -eq 'local-script' -and $_.python -eq 'shared' }).Count) { Initialize-SharedPython | Out-Null }
try { Initialize-ReleaseBatch $selected } catch { Write-KitLog "WARN release batch skipped: $($_.Exception.Message)" }
$ok = @()
$bad = @()
$index = 0
foreach ($tool in $selected) {
    $index += 1
    Write-KitLog ("[{0}/{1}] {2}" -f $index, $selected.Count, $tool.id)
    try {
        $previous = $state.tools.($tool.id)
        $before = if ($previous) { $previous | ConvertTo-Json -Depth 8 -Compress } else { '' }
        $row = Install-One $tool
        if ($row) {
            $state.tools | Add-Member -NotePropertyName $tool.id -NotePropertyValue $row -Force
        }
        $javaBefore = $state.java_home
        if ($script:JavaHome) { $state.java_home = $script:JavaHome }
        # The manifest is written after each changed tool (so a stopped run keeps what finished);
        # an unchanged tool does not rewrite it, and the end of the run writes it once regardless.
        $changed = $script:ExtraInstalled.Count -or $state.java_home -ne $javaBefore -or
            ($row -and ($row | ConvertTo-Json -Depth 8 -Compress) -ne $before)
        Merge-ExtraInstalled $state
        if ($changed) { Save-State $state }
        $ok += $tool.id
    } catch {
        Write-KitLog "FAIL $($tool.id): $($_.Exception.Message)"
        $bad += $tool.id
        Merge-ExtraInstalled $state
        Save-State $state
    }
}
Save-State $state
try { Remove-OldRollback -FailedIds $bad } catch { Write-KitLog "WARN rollback retention skipped: $($_.Exception.Message)" }
try { Save-ResolveCache } catch { Write-KitLog "WARN resolve cache not written: $($_.Exception.Message)" }
Write-KitLog ("resolve: {0} cached, {1} fetched (cache {2:g} h; -Refresh looks everything up)" -f [int]$script:ResolveHits, [int]$script:ResolveFetched, $ResolveTtlHours)
Write-KitLog ("done ok={0} failed={1}" -f $ok.Count, $bad.Count)
# Machine-readable result for callers (the bundle reports a partial run as degraded
# instead of parsing this log). Failed tools keep any previously installed version.
try {
    $lastRun = [ordered]@{ schema = 1; version = $kitVersion; finished_utc = (Get-Date).ToUniversalTime().ToString('o'); ok = @($ok); failed = @($bad) }
    [IO.File]::WriteAllText((Join-Path $Sandbox 'last-run.json'), ($lastRun | ConvertTo-Json -Depth 3), [Text.UTF8Encoding]::new($false))
} catch { Write-KitLog "WARN last-run.json not written: $($_.Exception.Message)" }
if ($bad.Count -gt 0) {
    Write-KitLog ("failed: " + ($bad -join ', '))
    Write-KitLog "log: $LogPath"
    exit 1
}
Write-KitLog "bin: $BinDir"
Write-KitLog "pointer: $PointerPath"
exit 0
} finally { $lock.Dispose() }
