$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
function Import-Function([string]$Path, [string[]]$Names) {
    $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseFile($Path, [ref]$null, [ref]$errors)
    if ($errors.Count) { throw 'HARNESS_TEST_PARSE_FAILED' }
    foreach ($name in $Names) {
        $matches = @($ast.FindAll({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq $name }.GetNewClosure(), $true))
        if ($matches.Count -ne 1) { throw 'HARNESS_TEST_FUNCTION_INVALID' }
        . ([scriptblock]::Create($matches[0].Extent.Text.Replace("function $name", "function script:$name")))
    }
}
Import-Function (Join-Path $repo 'scripts/test-core18-runtime.ps1') @('Assert-AppIdentity','Remove-OwnedApp','Invoke-OwnedApp')
$scope = 'synthetic-scope'
$runToken = 'synthetic-run'
$testId = 'a' * 64
$ownedApps = [Collections.Generic.List[object]]::new()
$script:removed = 0
$script:exitCode = 0
$script:wrongIdentity = $false
$script:keepRunning = $false
$script:failLogs = $false
$script:events = [Collections.Generic.List[string]]::new()
function Invoke-DockerOutput([string[]]$Arguments) {
    if ($Arguments[0] -eq 'create') { return $testId }
    if ($Arguments[0] -eq 'inspect' -and $Arguments[2].Contains('.State.Running')) {
        if ($script:keepRunning) { return 'true|0' }
        return "false|$script:exitCode"
    }
    if ($Arguments[0] -eq 'inspect') {
        $identityRun = if ($script:wrongIdentity) { 'someone-else' } else { $runToken }
        return "$testId|/test-app|$identityRun|$scope"
    }
    throw 'HARNESS_TEST_UNEXPECTED_QUERY'
}
function Invoke-Docker([string[]]$Arguments) {
    if ($Arguments[0] -eq 'logs') {
        $script:events.Add('logs:' + ($Arguments -join '|'))
        if ($script:failLogs) { throw 'SYNTHETIC_LOG_FAILURE' }
        if (-not $script:keepRunning) { return }
        return ('x' * 20000) + 'LAST_SYNTHETIC_TEST'
    }
    if ($Arguments[0] -eq 'rm') { $script:removed++; $script:events.Add('rm') }
    elseif ($Arguments[0] -notin @('start','logs')) { throw 'HARNESS_TEST_UNEXPECTED_COMMAND' }
}
Invoke-OwnedApp @('create') 'test-app'
if ($script:removed -ne 1 -or -not $ownedApps[0].Removed) { throw 'HARNESS_TEST_SUCCESS_CLEANUP_FAILED' }
$script:exitCode = 1
$caught = $false
try { Invoke-OwnedApp @('create') 'test-app' } catch { $caught = $_.Exception.Message -eq 'CORE18_APP_TEST_FAILED' }
if (-not $caught -or $script:removed -ne 2) { throw 'HARNESS_TEST_FAILURE_CLEANUP_FAILED' }
$script:wrongIdentity = $true
$caught = $false
try { Remove-OwnedApp ([pscustomobject]@{ Id=$testId; Name='test-app'; Removed=$false }) } catch { $caught = $_.Exception.Message -eq 'CORE18_APP_OWNERSHIP_AMBIGUOUS' }
if (-not $caught -or $script:removed -ne 2) { throw 'HARNESS_TEST_FOREIGN_REMOVAL' }
$script:wrongIdentity = $false
$script:keepRunning = $true
$script:events.Clear()
$caught = $false
$timeoutOutput = [Collections.Generic.List[string]]::new()
try { Invoke-OwnedApp @('create') 'test-app' 1 | ForEach-Object { $timeoutOutput.Add([string]$_) } } catch { $caught = $_.Exception.Message -eq 'CORE18_APP_TIMEOUT' }
if (-not $caught -or $script:removed -ne 3) { throw 'HARNESS_TEST_APP_TIMEOUT_CLEANUP_FAILED' }
if ($script:events.Count -ne 2 -or $script:events[0] -cne "logs:logs|--tail|80|$testId" -or
    $script:events[1] -cne 'rm' -or $timeoutOutput.Count -ne 3 -or
    $timeoutOutput[1].Length -ne 16384 -or !$timeoutOutput[1].EndsWith('LAST_SYNTHETIC_TEST') -or
    $timeoutOutput[0] -cne 'CORE18_APP_TIMEOUT_LOG_BEGIN tail=80 max_chars=16384' -or
    $timeoutOutput[2] -cne 'CORE18_APP_TIMEOUT_LOG_END') { throw 'HARNESS_TEST_TIMEOUT_LOG_NOT_RETAINED' }
$script:failLogs = $true
$caught = $false
$timeoutOutput.Clear()
try { Invoke-OwnedApp @('create') 'test-app' 1 | ForEach-Object { $timeoutOutput.Add([string]$_) } } catch { $caught = $_.Exception.Message -eq 'CORE18_APP_TIMEOUT' }
if (-not $caught -or $script:removed -ne 4 -or
    !$timeoutOutput.Contains('CORE18_APP_TIMEOUT_LOG_UNAVAILABLE')) { throw 'HARNESS_TEST_LOG_FAILURE_MASKED_TIMEOUT_OR_CLEANUP' }
$script:failLogs = $false

# Run the production outer finally with synthetic uncertain-create outcomes.
$errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $repo 'scripts/test-core18-runtime.ps1'), [ref]$null, [ref]$errors)
$outerTry = @($ast.EndBlock.Statements | Where-Object { $_ -is [Management.Automation.Language.TryStatementAst] })
if ($outerTry.Count -ne 1) { throw 'HARNESS_TEST_FINALLY_INVALID' }
. ([scriptblock]::Create('function script:Invoke-TestCleanup ' + $outerTry[0].Finally.Extent.Text))
$network = 'test-network'
$database = 'test-db'
$volume = 'test-volume'
$postgresImage = 'sha256:' + ('b' * 64)
$createdNetwork = $true
$createdDatabase = $true
$createdVolume = $true
$ownedApps.Clear()
$script:missing = $false
$script:foreign = $false
$script:resourceRemovals = 0
$failed = $null
function Invoke-DockerOutput([string[]]$Arguments) {
    $identityRun = if ($script:foreign) { 'foreign-run' } else { $runToken }
    if ($Arguments[0] -eq 'ps') { if (-not $script:missing) { return $testId }; return }
    if ($Arguments[1] -eq 'ls') {
        if ($script:missing) { return }
        if ($Arguments[0] -eq 'volume') { return $volume }
        return $testId
    }
    if ($Arguments[0] -eq 'inspect') { return "$testId|/$database|$postgresImage|$identityRun|$scope" }
    if ($Arguments[0] -eq 'volume') { return "$volume|$identityRun|$scope" }
    if ($Arguments[0] -eq 'network') { return "$testId|$network|true|$identityRun|$scope" }
    throw 'HARNESS_TEST_CLEANUP_QUERY'
}
function Invoke-Docker([string[]]$Arguments) { $script:resourceRemovals++ }
Invoke-TestCleanup
if ($script:resourceRemovals -ne 3) { throw 'HARNESS_TEST_UNCERTAIN_CREATE_CLEANUP' }
$script:missing = $true
Invoke-TestCleanup
if ($script:resourceRemovals -ne 3) { throw 'HARNESS_TEST_MISSING_CREATE_CLEANUP' }
$script:missing = $false
$script:foreign = $true
Invoke-TestCleanup
if ($script:resourceRemovals -ne 3) { throw 'HARNESS_TEST_FOREIGN_RESOURCE_REMOVAL' }

Import-Function (Join-Path $repo 'scripts/export-approved-html-template-v2.ps1') @('Fail-Export','Invoke-LocalGet')
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
public sealed class Core20StalledStream : MemoryStream {
    public override async Task<int> ReadAsync(byte[] buffer, int offset, int count, CancellationToken token) {
        await Task.Delay(5000, token);
        return 0;
    }
}
public sealed class Core20SyntheticHandler : HttpMessageHandler {
    public bool Stall;
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token) {
        var response = new HttpResponseMessage(HttpStatusCode.OK);
        response.Content = Stall ? new StreamContent(new Core20StalledStream()) : new ByteArrayContent(new byte[]{1,2,3});
        response.Content.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue("image/jpeg");
        return Task.FromResult(response);
    }
}
'@
$baseUri = [Uri]'http://127.0.0.1:18085/'
$handler = [Core20SyntheticHandler]::new()
$client = [Net.Http.HttpClient]::new($handler)
try {
    $result = Invoke-LocalGet $client $baseUri $false
    if ($result.Bytes.Length -ne 3) { throw 'HARNESS_TEST_EXPORT_BYTES' }
    $handler.Stall = $true
    $deadline = [Threading.CancellationTokenSource]::new(100)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        $caught = $false
        try { Invoke-LocalGet $client $baseUri $false $deadline | Out-Null } catch { $caught = $_.Exception.Message -eq 'TEMPLATE2_HTTP_TIMEOUT' }
        if (-not $caught -or $clock.Elapsed.TotalSeconds -gt 2) { throw 'HARNESS_TEST_BODY_TIMEOUT_FAILED' }
    }
    finally { $deadline.Dispose(); $clock.Stop() }
}
finally { $client.Dispose(); $handler.Dispose() }
'CORE20_HARNESS_BOUNDARIES_OK cases=10 network=0 docker=0'
