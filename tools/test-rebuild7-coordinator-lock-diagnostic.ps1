[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$source = Join-Path $repo 'scripts\rebuild7-local-restore.ps1'
$tokens = $null
$parseErrors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($source, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw 'R7_LOCK_DIAGNOSTIC_TEST_PARSE_FAILED' }

$functionAst = @($ast.FindAll({
    param($node)
    $node -is [Management.Automation.Language.FunctionDefinitionAst] -and
        $node.Name -ceq 'Get-CoordinatorLockCreateFailureCode'
}, $true))
if ($functionAst.Count -ne 1) { throw 'R7_LOCK_DIAGNOSTIC_TEST_FUNCTION_SHAPE_FAILED' }

Invoke-Expression $functionAst[0].Extent.Text

$directCases = @(
    @([UnauthorizedAccessException]::new('redacted'), 'R7_COORDINATOR_LOCK_ACCESS_DENIED'),
    @([IO.IOException]::new('redacted', -2147024816), 'R7_COORDINATOR_LOCK_RACE'),
    @([IO.IOException]::new('redacted', -2147024864), 'R7_COORDINATOR_LOCK_IN_USE'),
    @([IO.IOException]::new('redacted', -2147024809), 'R7_COORDINATOR_LOCK_IO'),
    @([Exception]::new('redacted'), 'R7_COORDINATOR_LOCK_UNEXPECTED')
)
$cases = @($directCases)
foreach ($case in $directCases) {
    $cases += ,@(
        [Management.Automation.MethodInvocationException]::new('redacted', $case[0]),
        $case[1]
    )
}

foreach ($case in $cases) {
    $actual = Get-CoordinatorLockCreateFailureCode $case[0]
    if ($actual -cne $case[1]) { throw 'R7_LOCK_DIAGNOSTIC_TEST_CLASSIFICATION_FAILED' }
}

$sourceText = [IO.File]::ReadAllText($source, [Text.Encoding]::UTF8)
if ($sourceText -notmatch "Fail-R7 'R7_COORDINATOR_LOCK_PRESENT'") {
    throw 'R7_LOCK_DIAGNOSTIC_TEST_PRESENT_BRANCH_MISSING'
}
if ($sourceText -notmatch 'Get-CoordinatorLockCreateFailureCode \$_.Exception') {
    throw 'R7_LOCK_DIAGNOSTIC_TEST_CREATE_BRANCH_MISSING'
}

Write-Output 'R7_LOCK_DIAGNOSTIC_TEST_PASS cases=10 safeCodes=exact5 wrapper=exact1'
