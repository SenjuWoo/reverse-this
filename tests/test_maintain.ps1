# Offline checks for Maintain.ps1 retention and pointer repair.
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:TEMP ('rt-maintain-' + [guid]::NewGuid().ToString('N'))
$sandbox = Join-Path $root 'sandbox'
$pointerDir = Join-Path $root 'pointer'
$pointer = Join-Path $pointerDir 'kit.json'
function Touch([string]$Path, [int]$DaysAgo) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    Set-Content -LiteralPath $Path -Value 'fixture' -Encoding ASCII
    (Get-Item -LiteralPath $Path).LastWriteTime = (Get-Date).AddDays(-$DaysAgo)
    (Get-Item -LiteralPath (Split-Path -Parent $Path)).LastWriteTime = (Get-Date).AddDays(-$DaysAgo)
}
try {
    New-Item -ItemType Directory -Path (Join-Path $sandbox 'tmp'), (Join-Path $sandbox 'work/runtime-smoke'), (Join-Path $sandbox 'backups'), $pointerDir -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Value '{"schema":1,"kit_root":"old-root","tools":{"probe":{"id":"probe"}}}' -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $sandbox 'work/keep.txt') -Value 'user work' -Encoding ASCII
    foreach ($n in 1..3) { Touch (Join-Path $sandbox "backups/tool-a-aaaaaaaa$n/file.txt") (10 - $n) }
    Touch (Join-Path $sandbox 'backups/tool-b-bbbbbbbb/file.txt') 1
    Touch (Join-Path $sandbox 'backups/tool-c-cccccccc/file.txt') 20
    foreach ($n in 1..2) { Touch (Join-Path $sandbox "backups/source-1.0.$n-dddddddd$n/file.txt") (5 - $n) }
    foreach ($n in 1..3) { Touch (Join-Path $sandbox "installed.json.pre-1.0.$n.json") (10 - $n) }
    foreach ($n in 1..4) { Touch (Join-Path $pointerDir "kit.json.pre-1.0.$n") (10 - $n) }
    Touch (Join-Path $sandbox 'tmp/old-install') 2
    Touch (Join-Path $sandbox 'tmp/new-install') 0
    Touch (Join-Path $sandbox 'work/runtime-smoke/run-old/x.txt') 3
    Touch (Join-Path $sandbox 'work/runtime-smoke/run-new/x.txt') 0
    Touch (Join-Path $sandbox 'scripts/__pycache__/x.pyc') 0
    Touch (Join-Path $sandbox 'work/__pycache__/keep.pyc') 0
    Touch (Join-Path $sandbox 'manual/__pycache__/keep.pyc') 0
    Touch (Join-Path $root 'tests/__pycache__/x.pyc') 0
    Set-Content -LiteralPath $pointer -Value ((@{ kit_root = (Join-Path $root 'gone'); installed_json = 'x'; bin = 'y' } | ConvertTo-Json)) -Encoding ASCII

    $hostExe = (Get-Process -Id $PID).Path
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 failed' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'backups/tool-a-aaaaaaaa3'))) { throw 'newest backup removed' }
    # One rollback per tool; a lone rollback whose tool cannot be verified (tool-c has no receipt)
    # is kept however old it is.
    foreach ($n in 1..2) { if (Test-Path -LiteralPath (Join-Path $sandbox "backups/tool-a-aaaaaaaa$n")) { throw "older backup $n kept" } }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'backups/tool-b-bbbbbbbb'))) { throw 'the only recent rollback was removed' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'backups/tool-c-cccccccc'))) { throw 'the only rollback of a tool was removed because it is old' }
    # Source rollbacks from different versions are one group.
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'backups/source-1.0.2-dddddddd2'))) { throw 'newest source rollback removed' }
    if (Test-Path -LiteralPath (Join-Path $sandbox 'backups/source-1.0.1-dddddddd1')) { throw 'older source rollback kept' }
    # The owner repair above wrote the newest snapshot (pre-move); every older one goes.
    $snapshots = @(Get-ChildItem -LiteralPath $sandbox -File -Filter 'installed.json.pre-*.json')
    if ($snapshots.Count -ne 1 -or $snapshots[0].Name -notlike 'installed.json.pre-move-*') { throw "state snapshots: expected only the newest, found $($snapshots.Name -join ', ')" }
    if (Test-Path -LiteralPath (Join-Path $sandbox 'tmp/old-install')) { throw 'old temp kept' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'tmp/new-install'))) { throw 'new temp removed' }
    if (Test-Path -LiteralPath (Join-Path $sandbox 'work/runtime-smoke/run-old')) { throw 'old smoke run kept' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'work/keep.txt'))) { throw 'user work removed' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'scripts/__pycache__/x.pyc'))) { throw 'protected sandbox cache removed' }
    if (Test-Path -LiteralPath (Join-Path $root 'tests/__pycache__')) { throw 'source cache kept' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'work/__pycache__/keep.pyc'))) { throw 'protected work cache removed' }
    if (-not (Test-Path -LiteralPath (Join-Path $sandbox 'manual/__pycache__/keep.pyc'))) { throw 'manual cache removed' }

    $lock = [IO.File]::Open((Join-Path $sandbox '.install.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    try {
        & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
        if ($LASTEXITCODE -eq 0) { throw 'cleanup ignored an active installer lock' }
    } finally { $lock.Dispose(); $global:LASTEXITCODE = 0 }
    $receipt = Get-Content -LiteralPath $pointer -Raw | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($receipt.kit_root) -ne [IO.Path]::GetFullPath($root)) { throw 'stale pointer not repaired' }
    $state = Get-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Raw | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($state.kit_root) -ne [IO.Path]::GetFullPath($root)) { throw 'stale installed manifest not repaired' }

    # A linked entry inside a disposable directory must be refused, not traversed.
    $outside = Join-Path $root 'outside'
    New-Item -ItemType Directory -Force -Path $outside | Out-Null
    Set-Content -LiteralPath (Join-Path $outside 'sentinel.txt') -Value 'outside' -Encoding ASCII
    $links = @((Join-Path $sandbox 'tmp/old-link'), (Join-Path $sandbox 'tmp/old-link-2'))
    $junctionMade = $false
    try { foreach ($link in $links) { New-Item -ItemType Junction -Path $link -Target $outside -ErrorAction Stop | Out-Null }; $junctionMade = $true } catch { }
    if ($junctionMade) {
        foreach ($link in $links) { (Get-Item -LiteralPath $link).LastWriteTime = (Get-Date).AddDays(-2) }
        # Every refusal is reported, not only the first (Write-Error under Stop used to end the loop).
        $errText = & {
            $ErrorActionPreference = 'Continue'
            & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply 2>&1 | ForEach-Object { "$_" }
        } | Out-String
        if ($LASTEXITCODE -eq 0) { throw 'a linked cleanup target was accepted' }
        $refused = @($errText -split '\r?\n' | Where-Object { $_ -match 'refused linked cleanup target: (.+)$' } | ForEach-Object { Split-Path -Leaf $Matches[1].Trim() })
        foreach ($link in $links) { if ($refused -notcontains (Split-Path -Leaf $link)) { throw "refusal for $link was not reported: $errText" } }
        if (-not (Test-Path -LiteralPath (Join-Path $outside 'sentinel.txt'))) { throw 'linked cleanup target changed its destination' }
        foreach ($link in $links) { & cmd.exe /d /c ('rmdir "' + $link + '"') }
        $global:LASTEXITCODE = 0
    }

    # Repair must also run when there are no cleanup candidates at all.
    $state.kit_root = 'old-root-again'
    Set-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Value ($state | ConvertTo-Json -Depth 8) -Encoding ASCII
    Set-Content -LiteralPath $pointer -Value ((@{ kit_root = (Join-Path $root 'gone-again'); installed_json = 'x'; bin = 'y' } | ConvertTo-Json)) -Encoding ASCII
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 failed without cleanup candidates' }
    $state = Get-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Raw | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($state.kit_root) -ne [IO.Path]::GetFullPath($root)) { throw 'manifest repair depended on stale cleanup' }

    # A partially repaired move: the pointer is current but the manifest is stale.
    $state.kit_root = 'old-root-partial'
    Set-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Value ($state | ConvertTo-Json -Depth 8) -Encoding ASCII
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 failed repairing a stale manifest with a current pointer' }
    $state = Get-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Raw | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($state.kit_root) -ne [IO.Path]::GetFullPath($root)) { throw 'stale manifest was not repaired independently' }

    # An intact manifest is enough evidence for -Apply to regenerate a missing pointer.
    Remove-Item -LiteralPath $pointer -Force
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 failed to regenerate a missing pointer' }
    if (-not (Test-Path -LiteralPath $pointer)) { throw 'missing pointer was not regenerated' }
    $receipt = Get-Content -LiteralPath $pointer -Raw | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($receipt.kit_root) -ne [IO.Path]::GetFullPath($root)) { throw 'regenerated pointer has the wrong owner' }
    # A missing pointer parent must be created safely, not treated as a failed repair.
    $nestedPointer = Join-Path $root 'missing/deep/kit.json'
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $nestedPointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 failed for a missing pointer parent' }
    if (-not (Test-Path -LiteralPath $nestedPointer)) { throw 'missing pointer parent was not created' }

    # An owner record naming another existing checkout is ambiguous and must fail.
    $otherKit = Join-Path $root 'other-kit'
    New-Item -ItemType Directory -Force -Path $otherKit | Out-Null
    $ambiguousState = Get-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Raw | ConvertFrom-Json
    $ambiguousState.kit_root = $otherKit
    Set-Content -LiteralPath (Join-Path $sandbox 'installed.json') -Value ($ambiguousState | ConvertTo-Json -Depth 8) -Encoding ASCII
    Set-Content -LiteralPath $pointer -Value ((@{ kit_root = $otherKit; installed_json = (Join-Path $sandbox 'installed.json'); bin = (Join-Path $root 'sandbox/bin') } | ConvertTo-Json)) -Encoding ASCII
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -Apply
    if ($LASTEXITCODE -eq 0) { throw 'ambiguous owner records were accepted' }

    # -All must not reach the installer after an ownership refusal.
    $fakeInstaller = Join-Path $root 'Install-Modkit.ps1'
    Set-Content -LiteralPath $fakeInstaller -Value "Set-Content -LiteralPath (Join-Path '$root' 'ran.txt') -Value 'ran'" -Encoding ASCII
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $root -PointerPath $pointer -All
    if ($LASTEXITCODE -eq 0) { throw '-All continued after an ownership refusal' }
    if (Test-Path -LiteralPath (Join-Path $root 'ran.txt')) { throw '-All ran the installer after an ownership refusal' }
    Remove-Item -LiteralPath $fakeInstaller -Force

    # A checkout with no installed manifest (fresh clone, deleted sandbox) has nothing to repair:
    # -Apply succeeds and leaves a pointer to a deleted kit for the next install to replace.
    $freshRoot = Join-Path $root 'fresh clone'
    New-Item -ItemType Directory -Force -Path (Join-Path $freshRoot 'sandbox\work') | Out-Null
    $gone = Join-Path $root 'deleted kit'
    $stalePointer = (@{ kit_root = $gone; installed_json = (Join-Path $gone 'sandbox\installed.json'); bin = (Join-Path $gone 'sandbox\bin') } | ConvertTo-Json)
    Set-Content -LiteralPath $pointer -Value $stalePointer -Encoding ASCII
    $before = (Get-FileHash -LiteralPath $pointer).Hash
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot '../Maintain.ps1') -Root $freshRoot -PointerPath $pointer -Apply
    if ($LASTEXITCODE -ne 0) { throw 'maintenance failed in a checkout without an installed manifest' }
    if ((Get-FileHash -LiteralPath $pointer).Hash -ne $before) { throw 'maintenance rewrote the pointer without an installed manifest' }

    # Age pruning of the newest rollback: only past -RollbackDays, only while the current tool still
    # verifies against its receipt, never the only copy of portable data. A dry run lists sizes and
    # removes nothing; stale audit transcripts go, the live installer log stays.
    $ageRoot = Join-Path $root 'age kit'
    $ageSandbox = Join-Path $ageRoot 'sandbox'
    $rows = [ordered]@{}
    foreach ($id in @('fresh', 'old', 'changed', 'carried')) {
        $dir = Join-Path $ageSandbox "tools/$id"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        Set-Content -LiteralPath (Join-Path $dir 'tool.exe') -Value "payload $id" -Encoding ASCII
        $hash = (Get-FileHash -LiteralPath (Join-Path $dir 'tool.exe') -Algorithm SHA256).Hash.ToLowerInvariant()
        $rows[$id] = [ordered]@{ id = $id; dir = "sandbox/tools/$id"; files = [ordered]@{ 'tool.exe' = $hash } }
    }
    Set-Content -LiteralPath (Join-Path $ageSandbox 'tools/changed/tool.exe') -Value 'changed after install' -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $ageSandbox 'installed.json') -Value ([ordered]@{ schema = 1; kit_root = $ageRoot; tools = $rows } | ConvertTo-Json -Depth 6) -Encoding ASCII
    New-Item -ItemType Directory -Force -Path (Join-Path $ageRoot 'catalog') | Out-Null
    Set-Content -LiteralPath (Join-Path $ageRoot 'catalog/tools.json') -Value '{"tools":[{"id":"carried","portable_data":"CarriedData"}]}' -Encoding ASCII
    Touch (Join-Path $ageSandbox 'backups/fresh-11111111/tool.exe') 2
    Touch (Join-Path $ageSandbox 'backups/old-22222222/tool.exe') 30
    Touch (Join-Path $ageSandbox 'backups/changed-33333333/tool.exe') 30
    Touch (Join-Path $ageSandbox 'backups/carried-44444444/CarriedData/settings.ini') 30
    (Get-Item -LiteralPath (Join-Path $ageSandbox 'backups/carried-44444444')).LastWriteTime = (Get-Date).AddDays(-30)
    Touch (Join-Path $ageSandbox 'log/audit-old-watch.log') 40
    Touch (Join-Path $ageSandbox 'log/modkit.log') 40
    $agePointer = Join-Path $ageRoot 'pointer/kit.json'
    $maintain = Join-Path $PSScriptRoot '../Maintain.ps1'
    $report = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $maintain -Root $ageRoot -PointerPath $agePointer -RollbackDays 0 | Out-String
    if ($report -match 'rollback older than') { throw "-RollbackDays 0 still aged out a rollback: $report" }
    $report = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $maintain -Root $ageRoot -PointerPath $agePointer | Out-String
    if ($LASTEXITCODE -ne 1) { throw 'a dry run with stale items did not report them (exit 1)' }
    if ($report -notmatch '(?s)rollback older than 14 days; the current tool verifies\s+[\d.]+ MB\s.*?old-22222222') { throw "the dry run did not list the old rollback with its size: $report" }
    if (($report -replace '\s+', ' ') -notmatch 'changed-33333333: the current tool\.exe does not match its receipt') { throw "a rollback of a changed tool was not explained: $report" }
    if (($report -replace '\s+', ' ') -notmatch 'carried-4444444 ?4: it holds the only copy of CarriedData') { throw "the only copy of portable data was not protected: $report" }
    if (-not (Test-Path -LiteralPath (Join-Path $ageSandbox 'backups/old-22222222'))) { throw 'a dry run removed a rollback' }
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File $maintain -Root $ageRoot -PointerPath $agePointer -Apply | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Maintain.ps1 -Apply failed on the age fixture' }
    if (Test-Path -LiteralPath (Join-Path $ageSandbox 'backups/old-22222222')) { throw 'an old rollback of a verified tool was kept' }
    foreach ($kept in @('fresh-11111111', 'changed-33333333', 'carried-44444444')) {
        if (-not (Test-Path -LiteralPath (Join-Path $ageSandbox "backups/$kept"))) { throw "rollback $kept was removed" }
    }
    if (Test-Path -LiteralPath (Join-Path $ageSandbox 'log/audit-old-watch.log')) { throw 'a stale audit transcript was kept' }
    if (-not (Test-Path -LiteralPath (Join-Path $ageSandbox 'log/modkit.log'))) { throw 'the installer log was removed' }
    $global:LASTEXITCODE = 0

    Write-Output 'maintenance checks ok'
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
exit 0
