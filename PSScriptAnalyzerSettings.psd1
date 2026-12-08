# PSScriptAnalyzer settings for the kit's PowerShell (scripts/lint.py runs it; tests use
# tests/PSScriptAnalyzerSettings.psd1). Parse errors, errors and warnings fail the lint check.
@{
    Severity     = @('ParseError', 'Error', 'Warning')
    ExcludeRules = @(
        'PSAvoidUsingWriteHost',                       # console tools: Write-Host is their user output
        'PSUseShouldProcessForStateChangingFunctions', # internal helpers; the scripts take -WhatIf where it matters
        'PSUseSingularNouns',                          # naming style only
        'PSAvoidUsingEmptyCatchBlock',                 # the remaining empty catches are deliberate capability probes
        'PSReviewUnusedParameter'                      # reports script parameters read inside functions
    )
    Rules        = @{
        # The scripts run under Windows PowerShell 5.1 and PowerShell 7 (CI runs both).
        PSUseCompatibleSyntax = @{ Enable = $true; TargetVersions = @('5.1', '7.4') }
        # Check function names against both hosts' built-in cmdlets, whichever host runs the lint.
        PSAvoidOverwritingBuiltInCmdlets = @{ PowerShellVersion = @('desktop-5.1.14393.206-windows', 'core-6.1.0-windows') }
    }
}
