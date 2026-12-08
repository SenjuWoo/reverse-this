# Offline safety tests for the optional scheduled maintenance wrapper.
# Uses -WhatIf only; it never creates, changes, or removes a real scheduled task.
$ErrorActionPreference = 'Stop'
$hostExe = (Get-Process -Id $PID).Path
$root = Join-Path ([IO.Path]::GetTempPath()) ('rt-register-' + [guid]::NewGuid().ToString('N') + " Operator's Kit & " + [char]0xFC)  # u-umlaut, kept ASCII: 5.1 reads a BOM-less script as ANSI
$register = Join-Path $PSScriptRoot '../Register-Maintenance.ps1'
New-Item -ItemType Directory -Force -Path $root | Out-Null
try {
    # A fake child would create ran.txt if -WhatIf failed to block execution.
    Set-Content -LiteralPath (Join-Path $root 'Maintain.ps1') -Encoding ASCII -Value @'
param([switch]$All)
Set-Content -LiteralPath (Join-Path $PSScriptRoot 'ran.txt') -Value 'ran'
exit 0
'@

    $global:LASTEXITCODE = 0
    $output = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $register -Root $root -RunNow -WhatIf 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "-RunNow -WhatIf failed: $output" }
    if (Test-Path -LiteralPath (Join-Path $root 'ran.txt')) { throw '-RunNow -WhatIf executed Maintain.ps1' }
    if ($output -notmatch 'What if:') { throw '-RunNow -WhatIf did not report a preview' }

    $taskName = 'ReverseThis-Maintenance-Test-' + [guid]::NewGuid().ToString('N')
    $global:LASTEXITCODE = 0
    $removeOutput = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $register -Remove -TaskName $taskName -WhatIf 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "-Remove -WhatIf failed: $removeOutput" }
    if ($removeOutput -match 'removed scheduled task') { throw '-Remove -WhatIf falsely reported removal' }
    if ($removeOutput -notmatch 'What if:') { throw '-Remove -WhatIf did not report a preview' }

    $registerOutput = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $register -Root $root -TaskName $taskName -WhatIf 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "-register -WhatIf failed: $registerOutput" }
    if ($registerOutput -notmatch 'What if:') { throw '-register -WhatIf did not report a preview' }
    if ($registerOutput -match 'registered ReverseThis-Maintenance') { throw '-register -WhatIf falsely reported registration' }

    $global:LASTEXITCODE = 0
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $badTime = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $register -Root $root -At '25:00' -WhatIf 2>&1 | Out-String
    $ErrorActionPreference = $oldPreference
    if ($LASTEXITCODE -eq 0) { throw 'invalid -At was accepted' }
    if ($badTime -notmatch 'HH:mm') { throw "invalid -At was refused without naming the format: $badTime" }

    $bareRoot = Join-Path ([IO.Path]::GetTempPath()) ('rt-register-bare-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $bareRoot | Out-Null
    try {
        $global:LASTEXITCODE = 0
        $bareRemove = & $hostExe -NoProfile -ExecutionPolicy Bypass -File $register -Root $bareRoot -Remove -TaskName $taskName -WhatIf 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { throw "-Remove without Maintain.ps1 failed: $bareRemove" }
    } finally {
        Remove-Item -LiteralPath $bareRoot -Recurse -Force -ErrorAction SilentlyContinue
    }

    # Exercise the ownership predicate without creating a scheduled task.
    $tokens = $null; $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($register, [ref]$tokens, [ref]$parseErrors)
    foreach ($node in $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true)) {
        . ([scriptblock]::Create($node.Extent.Text))
    }
    $decoded = "& 'C:\Kit\Maintain.ps1' -All *>> 'C:\log\maintenance.log'"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($decoded))
    $owned = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-NoProfile -ExecutionPolicy Bypass -EncodedCommand ' + $encoded }) }
    if (-not (Test-ReverseThisTask $owned 'C:\Kit')) { throw 'valid encoded Reverse THIS! task was rejected' }
    if (Test-ReverseThisTask $owned 'C:\Other') { throw 'removal accepted another owner root' }
    $legacy = [pscustomobject]@{ Description = 'Reverse THIS! weekly cleanup, tool update, and local checks. Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-File C:\Kit\Maintain.ps1 -All' }) }
    if (-not (Test-ReverseThisTask $legacy 'C:\Kit')) { throw 'valid legacy task was rejected' }
    $foreign = [pscustomobject]@{ Description = 'Unrelated task'; Actions = @([pscustomobject]@{ Execute = 'cmd.exe'; Arguments = '/c calc.exe' }) }
    if (Test-ReverseThisTask $foreign) { throw 'foreign task was accepted' }
    $wrongExe = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'cmd.exe'; Arguments = '-EncodedCommand ' + $encoded }) }
    if (Test-ReverseThisTask $wrongExe) { throw 'wrong executable was accepted' }
    $extra = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + $encoded }, [pscustomobject]@{ Execute = 'cmd.exe'; Arguments = '/c calc.exe' }) }
    if (Test-ReverseThisTask $extra) { throw 'multi-action task was accepted' }
    $comment = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes("Write-Output 'unrelated'; # Maintain.ps1 -All")) }) }
    if (Test-ReverseThisTask $comment) { throw 'comment-only command was accepted' }
    $stringOnly = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes("Write-Output 'Maintain.ps1 -All'")) }) }
    if (Test-ReverseThisTask $stringOnly) { throw 'string-only command was accepted' }
    $appended = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Kit'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes("$decoded; Write-Output 'unrelated'")) }) }
    if (Test-ReverseThisTask $appended) { throw 'appended command was accepted' }
    $wrongOwner = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: C:\Other'; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + $encoded }) }
    if (Test-ReverseThisTask $wrongOwner) { throw 'script path different from owner was accepted' }
    $specialRoot = "C:\Kit O'Brien & " + [char]0xFC
    $specialScript = "& '" + $specialRoot.Replace("'", "''") + "\Maintain.ps1' -All *>> 'C:\log\maintenance.log'"
    $special = [pscustomobject]@{ Description = 'Reverse THIS! maintenance; Owner: ' + $specialRoot; Actions = @([pscustomobject]@{ Execute = 'powershell.exe'; Arguments = '-EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($specialScript)) }) }
    if (-not (Test-ReverseThisTask $special)) { throw 'special-character owner path was rejected' }

    Write-Output 'scheduled maintenance preview checks ok'
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
