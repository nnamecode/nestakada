# AP09-FULL: preparation only until a separate owner runtime decision.
# No image pull, package manager, network, source publication or media access.
param()
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$image = 'mcr.microsoft.com/playwright@sha256:47b510dd9230bf0b9bfc9b20102241e577ea7a99334ab4c3ca19f19770e9b8ea'
$scope = 'ap09-full-editor-build'
$runToken = [guid]::NewGuid().ToString('N')
$containerName = 'nes-full-editor-build-' + $runToken.Substring(0, 12)
$containerId = $null
$imageId = $null
$failure = $null
$sourcePostAudit = 'NOT_RUN'
$cleanup = 'NOT_RUN'
$buildTmpfs = 'rw,exec,nosuid,nodev,size=268435456,mode=1777'
$diagnosticCapture = 'NOT_REQUESTED'
$driverFailurePhase = $null
$sourceDirectory = Join-Path $repoRoot 'src\modules\pages\static\pages'
$recipeDirectory = Join-Path $repoRoot 'environment\editor-package'
$cacheDirectory = Join-Path $repoRoot 'work\dev07-package-cache'
$driverPath = Join-Path $repoRoot 'tools\full_editor_build.mjs'
$outputParent = Join-Path $repoRoot 'work\full-editor-build'
$outputDirectory = Join-Path $outputParent $runToken
$sourceNames = @('full_editor_entry.mjs', 'full_editor_core.mjs', 'rich_profile.mjs', 'rich_history.mjs', 'table_editor.mjs', 'rich_source_metadata.mjs', 'full_editor_history.test.mjs')
$utf8 = [Text.UTF8Encoding]::new($false)

function Assert-PlainPath {
    param([string]$Path, [switch]$Directory)
    $absolute = [IO.Path]::GetFullPath($Path)
    $root = [IO.Path]::GetFullPath($repoRoot)
    if ($absolute -ne $root -and -not $absolute.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'BUILD_PATH_OUTSIDE_WORKSPACE'
    }
    $current = $absolute
    while ($true) {
        $item = Get-Item -LiteralPath $current -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'BUILD_REPARSE_POINT' }
        if ($current -eq $absolute -and $Directory -and -not $item.PSIsContainer) { throw 'BUILD_DIRECTORY_REQUIRED' }
        if ($current -eq $absolute -and -not $Directory -and $item.PSIsContainer) { throw 'BUILD_FILE_REQUIRED' }
        if ($current -eq $root) { break }
        $current = [IO.Path]::GetDirectoryName($current)
        if (-not $current) { throw 'BUILD_PATH_ROOT' }
    }
}
function Invoke-DockerResult {
    param([string[]]$Arguments, [int]$TimeoutSeconds = 30, [switch]$IncludeStderr)
    $processInfo = [Diagnostics.ProcessStartInfo]::new()
    $processInfo.FileName = $script:dockerPath
    $processInfo.UseShellExecute = $false
    $processInfo.CreateNoWindow = $true
    $processInfo.RedirectStandardOutput = $true
    $processInfo.RedirectStandardError = $true
    foreach ($argument in $Arguments) { [void]$processInfo.ArgumentList.Add($argument) }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $processInfo
    try {
        if (-not $process.Start()) { throw 'BUILD_DOCKER_START' }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            try { $process.Kill($true) } catch { }
            throw 'BUILD_DOCKER_TIMEOUT'
        }
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        if ($stdout.Length -gt 262144 -or $stderr.Length -gt 262144) { throw 'BUILD_DOCKER_OUTPUT_LIMIT' }
        if ($process.ExitCode -ne 0) { throw 'BUILD_DOCKER_EXIT' }
        return $(if ($IncludeStderr) { $stdout + $stderr } else { $stdout }).Trim()
    } finally { $process.Dispose() }
}
function Get-SourceSnapshot {
    $rows = [ordered]@{}
    foreach ($name in $sourceNames) {
        $target = Join-Path $sourceDirectory $name
        Assert-PlainPath -Path $target
        $rows['source/' + $name] = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    foreach ($relative in @('tools/full_editor_build.mjs', 'scripts/build-full-editor.ps1',
        'environment/editor-package/direct-pins.json', 'environment/editor-package/package.json',
        'environment/editor-package/pnpm-lock.yaml', 'work/dev07-package-cache/npm-artifacts.json',
        'work/dev07-package-cache/js/project/package.json')) {
        $target = Join-Path $repoRoot $relative
        Assert-PlainPath -Path $target
        $rows[$relative] = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $rows
}
function Assert-OwnedContainer {
    param([string]$Id)
    if ($Id -notmatch '^[a-f0-9]{64}$') { throw 'BUILD_CONTAINER_ID' }
    $facts = @(Invoke-DockerResult -Arguments @('inspect', $Id) | ConvertFrom-Json)
    if ($facts.Count -ne 1 -or $facts[0].Id -cne $Id -or $facts[0].Name -cne ('/' + $containerName) -or
        $facts[0].Image -cne $imageId -or $facts[0].Config.Labels.'nestakada.run' -cne $runToken -or
        $facts[0].Config.Labels.'nestakada.scope' -cne $scope -or
        $facts[0].HostConfig.NetworkMode -cne 'none' -or -not $facts[0].HostConfig.ReadonlyRootfs -or
        $facts[0].HostConfig.Tmpfs.'/tmp' -cne $buildTmpfs) {
        throw 'BUILD_CONTAINER_OWNERSHIP'
    }
    return $facts[0]
}

# The fixed output artifact directory is retained for review/promotion by hash.
# No recursive delete/move is used: ephemeral work is entirely inside container tmpfs.
Assert-PlainPath -Path (Join-Path $repoRoot 'work') -Directory
Assert-PlainPath -Path $sourceDirectory -Directory
Assert-PlainPath -Path $recipeDirectory -Directory
Assert-PlainPath -Path $cacheDirectory -Directory
Assert-PlainPath -Path $driverPath
if (Test-Path -LiteralPath $outputParent) { Assert-PlainPath -Path $outputParent -Directory }
else { [void](New-Item -ItemType Directory -Path $outputParent) }
if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($outputDirectory)) -cne [IO.Path]::GetFullPath($outputParent) -or
    (Test-Path -LiteralPath $outputDirectory)) { throw 'BUILD_OUTPUT_PATH' }
[void](New-Item -ItemType Directory -Path $outputDirectory)
Assert-PlainPath -Path $outputDirectory -Directory
$before = Get-SourceSnapshot
$beforeJson = $before | ConvertTo-Json -Compress
$dockerCommands = @(Get-Command docker.exe -CommandType Application -ErrorAction Stop)
if ($dockerCommands.Count -ne 1) { throw 'BUILD_DOCKER_PATH_AMBIGUOUS' }
$script:dockerPath = $dockerCommands[0].Source
try {
    # image inspect never pulls; missing approved image fails before execution.
    $imageId = Invoke-DockerResult -Arguments @('image', 'inspect', '--format', '{{.Id}}', $image)
    if ($imageId -notmatch '^sha256:[a-f0-9]{64}$') { throw 'BUILD_IMAGE_ID' }
    $arguments = @('create', '--pull', 'never', '--name', $containerName,
        '--label', "nestakada.run=$runToken", '--label', "nestakada.scope=$scope",
        '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
        '--user', '10001:10001', '--pids-limit', '64', '--memory', '1g', '--memory-swap', '1g', '--cpus', '1',
        '--ulimit', 'nofile=1024:1024', '--ulimit', 'core=0:0', '--ipc', 'none',
        '--tmpfs', ('/tmp:' + $buildTmpfs),
        '--env', 'NODE_OPTIONS=', '--env', 'NODE_PATH=', '--env', 'NODE_ENV=production',
        '--mount', "type=bind,source=$sourceDirectory,target=/source,readonly",
        '--mount', "type=bind,source=$recipeDirectory,target=/recipe,readonly",
        '--mount', "type=bind,source=$cacheDirectory,target=/cache,readonly",
        '--mount', "type=bind,source=$driverPath,target=/driver/full_editor_build.mjs,readonly",
        '--mount', "type=bind,source=$outputDirectory,target=/output",
        '--workdir', '/tmp', '--entrypoint', 'node', $image, '/driver/full_editor_build.mjs', $runToken)
    $containerId = Invoke-DockerResult -Arguments $arguments
    $created = Assert-OwnedContainer -Id $containerId
    $expectedMounts = @('/source', '/recipe', '/cache', '/driver/full_editor_build.mjs', '/output')
    if ($created.Mounts.Count -ne $expectedMounts.Count -or
        @($created.Mounts | Where-Object { $_.Destination -notin $expectedMounts -or $_.Type -cne 'bind' -or ($_.RW -and $_.Destination -cne '/output') }).Count -ne 0) {
        throw 'BUILD_CONTAINER_MOUNTS'
    }
    $summary = Invoke-DockerResult -Arguments @('start', '--attach', $containerId) -TimeoutSeconds 300
    $finished = Assert-OwnedContainer -Id $containerId
    if ($finished.State.Running -or $finished.State.ExitCode -ne 0) { throw 'BUILD_CONTAINER_RESULT' }
    $resultPath = Join-Path $outputDirectory 'result.json'
    Assert-PlainPath -Path $resultPath
    $result = Get-Content -LiteralPath $resultPath -Raw | ConvertFrom-Json
    if ($result.schema -cne 'estakada.full-editor-build-v1' -or $result.runToken -cne $runToken -or
        $result.status -cne 'PASS' -or $result.reproducibleBuilds -ne 2 -or -not $result.stagedOnly -or
        $result.sourcePostAudit -cne 'PASS' -or $result.bundle.path -cne 'full_editor.bundle.js') { throw 'BUILD_RECEIPT' }
    $bundlePath = Join-Path $outputDirectory 'full_editor.bundle.js'
    Assert-PlainPath -Path $bundlePath
    if ((Get-FileHash -LiteralPath $bundlePath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $result.bundle.sha256 -or
        (Get-Item -LiteralPath $bundlePath).Length -ne $result.bundle.bytes) { throw 'BUILD_OUTPUT_HASH' }
    $outputNames = @('full_editor.bundle.js', 'full_editor.metafile.json', 'full_editor.licenses.json', 'full_editor.tests.bundle.js', 'full_editor.tests.metafile.json')
    if ($result.outputs.Count -ne 5 -or @($result.outputs.path | Select-Object -Unique).Count -ne 5) { throw 'BUILD_OUTPUT_RECEIPTS' }
    foreach ($artifact in $result.outputs) {
        if ($artifact.path -cnotin $outputNames -or $artifact.bytes -lt 1 -or $artifact.bytes -gt 8388608 -or
            $artifact.sha256 -cnotmatch '^[a-f0-9]{64}$') { throw 'BUILD_OUTPUT_RECEIPTS' }
        $artifactPath = Join-Path $outputDirectory $artifact.path
        Assert-PlainPath -Path $artifactPath
        if ((Get-FileHash -LiteralPath $artifactPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $artifact.sha256 -or
            (Get-Item -LiteralPath $artifactPath).Length -ne $artifact.bytes) { throw 'BUILD_OUTPUT_HASH' }
    }
} catch {
    $failure = if ($_.Exception.Message -match '^BUILD_[A-Z0-9_]+$') { $_.Exception.Message } else { 'BUILD_RUN_FAILED' }
    # Capture the bounded build-only output before exact cleanup removes the
    # container. This runner has no database, owner credentials or media data.
    if ($containerId) {
        try {
            $failedContainer = Assert-OwnedContainer -Id $containerId
            $failureOutput = [string](Invoke-DockerResult -Arguments @('logs', '--tail', '40', $containerId) -IncludeStderr)
            $outputBytes = $utf8.GetBytes($failureOutput)
            $safeRows = @()
            foreach ($line in @($failureOutput -split '\r?\n' | Select-Object -Last 8)) {
                try {
                    if ($line.Length -gt 2048) { continue }
                    $row = $line | ConvertFrom-Json -ErrorAction Stop
                    if ($row.code -cmatch '^BUILD_[A-Z0-9_]+$' -and $row.phase -cmatch '^[a-z-]{1,80}$') {
                        $safeRows += [ordered]@{ code=$row.code; phase=$row.phase }
                    }
                } catch { } # Arbitrary output is hashed, never persisted as text.
            }
            $safeDiagnostic = [ordered]@{
                schema='estakada.full-editor-runner-diagnostic-v1'; exitCode=$failedContainer.State.ExitCode
                outputBytes=$outputBytes.Length; outputSha256=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($outputBytes)).ToLowerInvariant()
                driver=$safeRows
            }
            $diagnosticPath = Join-Path $outputDirectory 'build-runner-diagnostic.json'
            $diagnosticFile = [IO.File]::Open($diagnosticPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
            try {
                $diagnosticBytes = $utf8.GetBytes(($safeDiagnostic | ConvertTo-Json -Depth 4))
                $diagnosticFile.Write($diagnosticBytes,0,$diagnosticBytes.Length)
            } finally { $diagnosticFile.Dispose() }
            $diagnosticCapture = 'CAPTURED'
        } catch { $diagnosticCapture = 'UNAVAILABLE' }
        try {
            $failedResultPath = Join-Path $outputDirectory 'result.json'
            if (Test-Path -LiteralPath $failedResultPath -PathType Leaf) {
                Assert-PlainPath -Path $failedResultPath
                if ((Get-Item -LiteralPath $failedResultPath).Length -le 32768) {
                    $driverFailure = Get-Content -LiteralPath $failedResultPath -Raw | ConvertFrom-Json
                    if ($driverFailure.schema -ceq 'estakada.full-editor-build-v1' -and
                        $driverFailure.runToken -ceq $runToken -and $driverFailure.status -ceq 'FAILED' -and
                        $driverFailure.code -cmatch '^BUILD_[A-Z0-9_]+$') {
                        $failure = $driverFailure.code
                        if ($driverFailure.diagnostic.phase -cmatch '^[a-z-]{1,80}$') {
                            $driverFailurePhase = $driverFailure.diagnostic.phase
                        }
                    }
                }
            }
        } catch { } # Preserve the original failure if its diagnostic is unavailable.
    }
} finally {
    try {
        if ($containerId) {
            [void](Assert-OwnedContainer -Id $containerId)
            [void](Invoke-DockerResult -Arguments @('rm', '--force', $containerId))
        } else {
            # A create timeout may have succeeded server-side. Recover only the
            # exact random name plus full ownership proof, never a broad label rm.
            $candidate = Invoke-DockerResult -Arguments @('ps', '--all', '--quiet', '--no-trunc', '--filter', "name=^/$containerName$", '--filter', "label=nestakada.run=$runToken", '--filter', "label=nestakada.scope=$scope")
            if ($candidate) {
                [void](Assert-OwnedContainer -Id $candidate)
                [void](Invoke-DockerResult -Arguments @('rm', '--force', $candidate))
            }
        }
        foreach ($kind in @('container', 'network', 'volume')) {
            $list = if ($kind -eq 'container') { @('ps', '--all', '--quiet') } else { @($kind, 'ls', '--quiet') }
            $remaining = Invoke-DockerResult -Arguments ($list + @('--filter', "label=nestakada.run=$runToken", '--filter', "label=nestakada.scope=$scope"))
            if ($remaining) { throw 'BUILD_CLEANUP_REMAINDER' }
        }
        $cleanup = 'containers=0/networks=0/volumes=0/tmpfs=destroyed'
    } catch { $cleanup = 'FAILED'; if (-not $failure) { $failure = 'BUILD_CLEANUP_FAILED' } }
    try {
        $after = Get-SourceSnapshot
        if (($after | ConvertTo-Json -Compress) -cne $beforeJson) { throw 'BUILD_SOURCE_POST_AUDIT' }
        $sourcePostAudit = 'PASS'
    } catch { $sourcePostAudit = 'FAILED'; if (-not $failure) { $failure = 'BUILD_SOURCE_POST_AUDIT' } }
    $receipt = [ordered]@{
        schema = 'estakada.full-editor-build-wrapper-v1'; runToken = $runToken
        status = $(if ($failure) { 'FAILED' } else { 'PASS' }); code = $failure
        sourcePostAudit = $sourcePostAudit; cleanup = $cleanup; stagedOnly = $true
        diagnosticCapture = $diagnosticCapture
        driverFailurePhase = $driverFailurePhase
        outputDirectory = ('work/full-editor-build/' + $runToken); source = $before
    }
    [IO.File]::WriteAllText((Join-Path $outputDirectory 'wrapper-result.json'), ($receipt | ConvertTo-Json -Depth 6) + "`n", $utf8)
}
if ($failure) { throw ($failure + '; receipt: work/full-editor-build/' + $runToken + '/wrapper-result.json') }
Write-Output ('FULL_EDITOR_BUILD_PASS run=' + $runToken + ' sha256=' + $result.bundle.sha256 + ' ' + $cleanup)
