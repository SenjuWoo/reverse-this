# PSScriptAnalyzer settings for the test scripts: the product rules, plus exclusions for what a
# test does on purpose (mock built-in cmdlets, load installer functions from source text, set
# variables that the dot-sourced installer functions read).
@{
    Severity     = @('ParseError', 'Error', 'Warning')
    ExcludeRules = @(
        'PSAvoidUsingWriteHost',
        'PSUseShouldProcessForStateChangingFunctions',
        'PSUseSingularNouns',
        'PSAvoidUsingEmptyCatchBlock',
        'PSReviewUnusedParameter',
        'PSAvoidOverwritingBuiltInCmdlets',
        'PSAvoidUsingInvokeExpression',
        'PSUseDeclaredVarsMoreThanAssignments'
    )
    Rules        = @{
        PSUseCompatibleSyntax = @{ Enable = $true; TargetVersions = @('5.1', '7.4') }
    }
}
