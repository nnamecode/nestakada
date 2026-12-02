[CmdletBinding()]
param(
    [switch]$Core20HomeDiagnostic,
    [switch]$Core20AuditConfirmation,
    [switch]$Core20WorkflowConfirmation,
    [switch]$Core20ContactsGalleryDiagnostic,
    [switch]$AdminWorkshopConfirmation,
    [switch]$FullRichEditorConfirmation,
    [string]$FullRichBuildToken = ''
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if (@($Core20HomeDiagnostic, $Core20AuditConfirmation, $Core20WorkflowConfirmation, $Core20ContactsGalleryDiagnostic, $AdminWorkshopConfirmation, $FullRichEditorConfirmation | Where-Object { $_ }).Count -gt 1) { throw 'CORE18_MODE_INVALID' }
$scope = if ($FullRichEditorConfirmation) { 'full-rich-editor-confirmation-20261201' } elseif ($Core20HomeDiagnostic) { 'core20-home-diagnostic-20261129' } elseif ($Core20AuditConfirmation) { 'core20-audit-confirmation-20261129' } elseif ($Core20WorkflowConfirmation) { 'core20-workflow-confirmation-20261129' } elseif ($Core20ContactsGalleryDiagnostic) { 'core20-contacts-gallery-20261130' } elseif ($AdminWorkshopConfirmation) { 'admin-workshop-confirmation-20261201' } else { 'core18-runtime-20261125' }
$runToken = [guid]::NewGuid().ToString('N')
$resourcePrefix = "nestakada-$scope"
$network = "$resourcePrefix-net"
$database = "$resourcePrefix-db"
$volume = "$resourcePrefix-pgdata-$runToken"
$appImage = 'sha256:782f53c4a5e9473c5b93441adaac8da1ccbdcb93bc961a8d958c3b55c6e39986'
$postgresImage = 'sha256:de3d5ee43e308309e10730caead7dd880539d53f0275d977cd2f8c3f62b6eef7'
$source = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\src')).Path
$tools = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\tools')).Path
$generationTool = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\tools\rebuild7_generation.py')).Path
$foundationRequirements = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\environment\foundation\requirements.lock')).Path
$editorRequirements = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\environment\editor-package\requirements.lock')).Path
$publicNginx = if ($Core20AuditConfirmation -or $Core20WorkflowConfirmation -or $FullRichEditorConfirmation) {
    (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\environment\rebuild5-preview\nginx.conf')).Path
} else { $null }
$ownedApps = [Collections.Generic.List[object]]::new()
$fullRichBuildDirectory = $null
function Assert-FullEditorFile([string]$Path) {
    $boundary = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    $absolute = [IO.Path]::GetFullPath($Path)
    if (-not $absolute.StartsWith($boundary + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'FULL_EDITOR_ARTIFACT_PATH'
    }
    $current = $absolute
    while ($true) {
        $item = Get-Item -LiteralPath $current -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'FULL_EDITOR_ARTIFACT_LINK' }
        if ($current -eq $absolute -and ($item.PSIsContainer -or $item.Length -gt 8388608)) { throw 'FULL_EDITOR_ARTIFACT_SIZE' }
        if ($current -eq $boundary) { break }
        $current = [IO.Path]::GetDirectoryName($current)
    }
}
if ($FullRichEditorConfirmation) {
    if ($FullRichBuildToken -cnotmatch '^[0-9a-f]{32}$') { throw 'FULL_EDITOR_BUILD_TOKEN_REQUIRED' }
    $fullRichBuildDirectory = Join-Path $PSScriptRoot "..\work\full-editor-build\$FullRichBuildToken"
    $fullRichBuildDirectory = [IO.Path]::GetFullPath($fullRichBuildDirectory)
    Assert-FullEditorFile (Join-Path $fullRichBuildDirectory 'result.json')
    Assert-FullEditorFile (Join-Path $fullRichBuildDirectory 'wrapper-result.json')
    $buildResult = Get-Content -LiteralPath (Join-Path $fullRichBuildDirectory 'result.json') -Raw | ConvertFrom-Json
    $buildWrapper = Get-Content -LiteralPath (Join-Path $fullRichBuildDirectory 'wrapper-result.json') -Raw | ConvertFrom-Json
    if ($buildResult.status -cne 'PASS' -or $buildWrapper.status -cne 'PASS' -or
        $buildResult.runToken -cne $FullRichBuildToken -or $buildWrapper.runToken -cne $FullRichBuildToken -or
        $buildWrapper.sourcePostAudit -cne 'PASS' -or
        $buildWrapper.cleanup -cne 'containers=0/networks=0/volumes=0/tmpfs=destroyed') {
        throw 'FULL_EDITOR_BUILD_PROOF_REQUIRED'
    }
    foreach ($artifactName in @('full_editor.bundle.js', 'full_editor.licenses.json', 'full_editor.tests.bundle.js')) {
        $records = @($buildResult.outputs | Where-Object path -CEQ $artifactName)
        if ($records.Count -ne 1 -or $records[0].sha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'FULL_EDITOR_BUILD_OUTPUT_REQUIRED' }
        $artifactPath = Join-Path $fullRichBuildDirectory $artifactName
        Assert-FullEditorFile $artifactPath
        if ((Get-FileHash -LiteralPath $artifactPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $records[0].sha256) { throw 'FULL_EDITOR_BUILD_OUTPUT_DRIFT' }
        if ($artifactName -ne 'full_editor.tests.bundle.js') {
            $installedPath = Join-Path $source ('modules\pages\static\pages\' + $artifactName)
            Assert-FullEditorFile $installedPath
            if ((Get-FileHash -LiteralPath $installedPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $records[0].sha256) { throw 'FULL_EDITOR_SOURCE_BUNDLE_DRIFT' }
        }
    }
    $expectedSources = @('full_editor_entry.mjs', 'full_editor_core.mjs', 'rich_profile.mjs', 'rich_history.mjs', 'table_editor.mjs', 'rich_source_metadata.mjs', 'full_editor_history.test.mjs')
    if ($buildResult.source.Count -ne 7 -or @($buildResult.source.path | Select-Object -Unique).Count -ne 7 -or
        @(Compare-Object -ReferenceObject $expectedSources -DifferenceObject $buildResult.source.path -CaseSensitive).Count -ne 0) {
        throw 'FULL_EDITOR_BUILD_SOURCE_SET'
    }
    foreach ($input in $buildResult.source) {
        if ($input.path -cnotmatch '^(full_editor_entry|full_editor_core|rich_profile|rich_history|table_editor|rich_source_metadata|full_editor_history\.test)\.mjs$') { throw 'FULL_EDITOR_BUILD_INPUT' }
        $inputPath = Join-Path $source ('modules\pages\static\pages\' + $input.path)
        Assert-FullEditorFile $inputPath
        if ((Get-FileHash -LiteralPath $inputPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $input.sha256) { throw 'FULL_EDITOR_BUILD_INPUT_DRIFT' }
    }
} elseif ($FullRichBuildToken) { throw 'FULL_EDITOR_BUILD_TOKEN_MODE' }

function Invoke-DockerBounded {
    param([Parameter(Mandatory)][string[]]$Arguments)
    $start = [Diagnostics.ProcessStartInfo]::new('docker')
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    foreach ($argument in $Arguments) { $start.ArgumentList.Add($argument) }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $start
    try {
        if (-not $process.Start()) { throw 'CORE18_DOCKER_START_FAILED' }
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(30000)) {
            $process.Kill($true)
            throw 'CORE18_DOCKER_TIMEOUT'
        }
        if (-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($stdout, $stderr), 5000)) {
            throw 'CORE18_DOCKER_OUTPUT_TIMEOUT'
        }
        if ($process.ExitCode -ne 0) { throw 'CORE18_DOCKER_COMMAND_FAILED' }
        return $stdout.Result + $stderr.Result
    }
    finally { $process.Dispose() }
}

function Invoke-Docker {
    param([Parameter(Mandatory)][string[]]$Arguments)
    Invoke-DockerBounded -Arguments $Arguments
}

function Invoke-DockerOutput {
    param([Parameter(Mandatory)][string[]]$Arguments)
    $output = Invoke-DockerBounded -Arguments $Arguments
    return @($output -split '\r?\n' | Where-Object { $_ -ne '' })
}

function Assert-AppIdentity([object]$App) {
    $facts = @(Invoke-DockerOutput -Arguments @('inspect', '--format',
        '{{.Id}}|{{.Name}}|{{index .Config.Labels "nestakada.run"}}|{{index .Config.Labels "nestakada.scope"}}', $App.Id))
    if ($facts.Count -ne 1 -or $facts[0] -cne "$($App.Id)|/$($App.Name)|$runToken|$scope") {
        throw 'CORE18_APP_OWNERSHIP_AMBIGUOUS'
    }
}

function Remove-OwnedApp([object]$App) {
    if ($App.Removed) { return }
    if (-not $App.Id) {
        $ids = @(Invoke-DockerOutput -Arguments @('ps', '-aq', '--no-trunc', '--filter', "name=^/$($App.Name)`$"))
        if ($ids.Count -eq 0) { $App.Removed = $true; return }
        if ($ids.Count -ne 1 -or $ids[0] -notmatch '^[0-9a-f]{64}$') { throw 'CORE18_APP_OWNERSHIP_AMBIGUOUS' }
        $App.Id = $ids[0]
    }
    Assert-AppIdentity $App
    Invoke-Docker -Arguments @('rm', '--force', $App.Id) | Out-Null
    $App.Removed = $true
}

function Invoke-OwnedApp([string[]]$Arguments, [string]$Name, [ValidateRange(1,600)][int]$TimeoutSeconds = 300) {
    $app = [pscustomobject]@{ Id = ''; Name = $Name; Removed = $false }
    $ownedApps.Add($app)
    $ids = @(Invoke-DockerOutput -Arguments $Arguments)
    if ($ids.Count -ne 1 -or $ids[0] -notmatch '^[0-9a-f]{64}$') { throw 'CORE18_APP_CREATE_AMBIGUOUS' }
    $app.Id = $ids[0]
    Assert-AppIdentity $app
    Invoke-Docker -Arguments @('start', $app.Id) | Out-Null
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        while ($clock.Elapsed.TotalSeconds -lt $TimeoutSeconds) {
            $state = @(Invoke-DockerOutput -Arguments @('inspect', '--format', '{{.State.Running}}|{{.State.ExitCode}}', $app.Id))
            if ($state.Count -ne 1 -or $state[0] -notmatch '^(true|false)\|[0-9]+$') { throw 'CORE18_APP_STATE_INVALID' }
            if ($state[0].StartsWith('false|')) {
                Invoke-Docker -Arguments @('logs', $app.Id)
                if ($state[0] -cne 'false|0') { throw 'CORE18_APP_TEST_FAILED' }
                return
            }
            Start-Sleep -Milliseconds 250
        }
        # Preserve bounded progress before finally removes the timed-out app.
        # Diagnostics must not replace the original timeout or prevent cleanup.
        Write-Output 'CORE18_APP_TIMEOUT_LOG_BEGIN tail=80 max_chars=16384'
        try {
            Assert-AppIdentity $app
            $timeoutLog = [string](Invoke-Docker -Arguments @('logs', '--tail', '80', $app.Id))
            if ($timeoutLog.Length -gt 16384) {
                $timeoutLog = $timeoutLog.Substring($timeoutLog.Length - 16384)
            }
            Write-Output $timeoutLog
        }
        catch { Write-Output 'CORE18_APP_TIMEOUT_LOG_UNAVAILABLE' }
        Write-Output 'CORE18_APP_TIMEOUT_LOG_END'
        throw 'CORE18_APP_TIMEOUT'
    }
    finally {
        $clock.Stop()
        Remove-OwnedApp $app
    }
}

function Assert-CleanScope {
    $containers = @(Invoke-DockerOutput -Arguments @('ps', '-aq', '--filter', "label=nestakada.scope=$scope"))
    $networks = @(Invoke-DockerOutput -Arguments @('network', 'ls', '-q', '--filter', "name=^$network`$"))
    $volumes = @(Invoke-DockerOutput -Arguments @('volume', 'ls', '-q', '--filter', "name=^$volume`$"))
    $labeledVolumes = @(
        Invoke-DockerOutput -Arguments @('volume', 'ls', '-q', '--filter', "label=nestakada.scope=$scope")
    )
    if (
        $containers.Count -ne 0 -or
        $networks.Count -ne 0 -or
        $volumes.Count -ne 0 -or
        $labeledVolumes.Count -ne 0
    ) {
        throw "CORE18_SCOPE_NOT_CLEAN"
    }
}

function Invoke-App {
    param(
        [Parameter(Mandatory)][string[]]$Command,
        [ValidateRange(1,600)][int]$TimeoutSeconds = 300,
        [switch]$FullEditorFixture
    )
    $name = 'nestakada-core18-runtime-' + [guid]::NewGuid().ToString('N')
    $arguments = @(
        'create', '--pull', 'never', '--name', $name, '--label', "nestakada.run=$runToken",
        '--label', "nestakada.scope=$scope", '--network', $network,
        '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
        '--user', '10001:10001', '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=256m,uid=10001,gid=10001,mode=1777',
        '--mount', "type=bind,source=$source,target=/project/src,readonly",
        '--mount', "type=bind,source=$foundationRequirements,target=/project/environment/foundation/requirements.lock,readonly",
        '--mount', "type=bind,source=$editorRequirements,target=/project/environment/editor-package/requirements.lock,readonly",
        '--mount', "type=bind,source=$generationTool,target=/project/tools/rebuild7_generation.py,readonly",
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'DJANGO_SETTINGS_MODULE=config.settings.core18_runtime',
        '--env', 'ESTAKADA_CORE18_SYNTHETIC_RUNTIME=1', '--env', 'ESTAKADA_TEST_RUNTIME=1',
        '--env', 'ESTAKADA_TEST_DB_NAME=estakada_core18_test', '--env', 'ESTAKADA_TEST_DB_HOST=core18-db',
        '--env', 'ESTAKADA_TEST_DB_USER=postgres', '--env', 'ESTAKADA_DJANGO_SECRET=synthetic-core18-only',
        '--env', 'ESTAKADA_ALLOWED_HOSTS=testserver,localhost', '--env', 'ESTAKADA_DB_NAME=postgres',
        '--env', 'ESTAKADA_DB_USER=postgres', '--env', 'ESTAKADA_DB_PASSWORD=core18-synthetic-only',
        '--env', 'ESTAKADA_DB_HOST=core18-db', '--env', 'ESTAKADA_DB_PORT=5432',
        '--env', 'ESTAKADA_DB_SSLROOTCERT=/tmp/unused-ca', '--env', 'ESTAKADA_SERVICE_REQUESTS_ENABLED=false'
    )
    if ($Core20AuditConfirmation -or $Core20WorkflowConfirmation -or $FullRichEditorConfirmation) {
        $arguments += @('--mount', "type=bind,source=$publicNginx,target=/project/environment/rebuild5-preview/nginx.conf,readonly")
    }
    if ($FullEditorFixture) {
        if (-not $FullRichEditorConfirmation) { throw 'FULL_EDITOR_FIXTURE_MODE' }
        $arguments += @('--network-alias', 'full-rich-app', '--env', 'ESTAKADA_FULL_EDITOR_FIXTURE=1',
            '--mount', "type=bind,source=$tools,target=/tools,readonly",
            '--mount', "type=bind,source=$fullRichBuildDirectory,target=/full-rich-checks,readonly",
            '--memory', '512m', '--cpus', '1', '--pids-limit', '128')
    }
    $arguments += @('--workdir', '/project/src', $appImage) + $Command
    if ($FullEditorFixture) {
        $app = [pscustomobject]@{ Id = ''; Name = $name; Removed = $false }
        $ownedApps.Add($app)
        $ids = @(Invoke-DockerOutput -Arguments $arguments)
        if ($ids.Count -ne 1 -or $ids[0] -notmatch '^[0-9a-f]{64}$') { throw 'CORE18_APP_CREATE_AMBIGUOUS' }
        $app.Id = $ids[0]
        Assert-AppIdentity $app
        Invoke-Docker -Arguments @('start', $app.Id) | Out-Null
        return $app
    }
    Invoke-OwnedApp -Arguments $arguments -Name $name -TimeoutSeconds $TimeoutSeconds
}

function Invoke-FullEditorBrowser {
    $browserImage = 'mcr.microsoft.com/playwright@sha256:47b510dd9230bf0b9bfc9b20102241e577ea7a99334ab4c3ca19f19770e9b8ea'
    $browserDeps = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\work\acceptance-container\rich-editor-native\acceptance')).Path
    $bundle = Join-Path $source 'modules\pages\static\pages\full_editor.bundle.js'
    if (-not (Test-Path -LiteralPath $bundle -PathType Leaf)) { throw 'FULL_EDITOR_BUNDLE_REQUIRED' }
    $fixture = Invoke-App -Command @('python', '/tools/full_editor_fixture.py') -FullEditorFixture
    try {
        $ready = $false
        foreach ($attempt in 1..60) {
            Assert-AppIdentity $fixture
            $state = @(Invoke-DockerOutput -Arguments @('inspect', '--format', '{{.State.Running}}', $fixture.Id))
            if ($state.Count -ne 1 -or $state[0] -cne 'true') { throw 'FULL_EDITOR_FIXTURE_STOPPED' }
            $log = [string](Invoke-Docker -Arguments @('logs', '--tail', '5', $fixture.Id))
            if ($log -match '(?m)^FULL_EDITOR_FIXTURE_READY\r?$') { $ready = $true; break }
            Start-Sleep -Seconds 1
        }
        if (-not $ready) { throw 'FULL_EDITOR_FIXTURE_TIMEOUT' }
        $browserName = 'nestakada-full-editor-browser-' + [guid]::NewGuid().ToString('N')
        Invoke-OwnedApp -Name $browserName -TimeoutSeconds 600 -Arguments @(
            'create', '--pull', 'never', '--name', $browserName, '--label', "nestakada.run=$runToken",
            '--label', "nestakada.scope=$scope", '--network', $network, '--read-only',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--user', '10001:10001',
            '--memory', '1024m', '--cpus', '2', '--pids-limit', '256', '--shm-size', '128m',
            '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m,uid=10001,gid=10001,mode=1777',
            '--mount', "type=bind,source=$tools,target=/tools,readonly",
            '--mount', "type=bind,source=$browserDeps,target=/tests,readonly",
            '--entrypoint', 'node', $browserImage, '/tools/full_editor_browser.mjs'
        )
    }
    finally {
        Assert-AppIdentity $fixture
        Invoke-Docker -Arguments @('stop', '--time', '15', $fixture.Id) | Out-Null
        $log = [string](Invoke-Docker -Arguments @('logs', '--tail', '5', $fixture.Id))
        if ($log -notmatch '(?m)^FULL_EDITOR_FIXTURE_DATABASE_REMOVED\r?$') {
            throw 'FULL_EDITOR_FIXTURE_DATABASE_CLEANUP_UNPROVEN'
        }
        Remove-OwnedApp $fixture
    }
}

function Get-FullEditorSourceProof {
    $files = @((Get-ChildItem -LiteralPath $source -Recurse -File).FullName)
    $files += @(
        (Join-Path $tools 'full_editor_fixture.py'),
        (Join-Path $tools 'full_editor_browser.mjs'),
        (Join-Path $tools 'full_editor_build.mjs'),
        (Join-Path $PSScriptRoot 'build-full-editor.ps1'),
        (Join-Path $PSScriptRoot 'test-core18-runtime.ps1'),
        $foundationRequirements, $editorRequirements, $generationTool
    )
    $files += @((Get-ChildItem -LiteralPath $fullRichBuildDirectory -File).FullName)
    $files += $publicNginx
    $rows = foreach ($file in ($files | Sort-Object -Unique)) {
        $item = Get-Item -LiteralPath $file -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'FULL_EDITOR_SOURCE_SHAPE'
        }
        $fileHash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
        "$file|$($item.Length)|$fileHash"
    }
    $encoded = [Text.Encoding]::UTF8.GetBytes(($rows -join "`n"))
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($encoded))
}

Assert-CleanScope
$fullEditorSourceProof = if ($FullRichEditorConfirmation) { Get-FullEditorSourceProof } else { $null }
$diagnosticHashPaths = @(
    (Join-Path $source 'modules\pages\public.py'),
    (Join-Path $source 'modules\pages\tests\test_public_home.py'),
    (Join-Path $source 'modules\pages\templates\pages\public_home.html'),
    (Join-Path $source 'modules\pages\static\pages\public_home.css')
)
if ($Core20HomeDiagnostic) {
    foreach ($diagnosticHashPath in $diagnosticHashPaths) {
        $diagnosticHash = Get-FileHash -LiteralPath $diagnosticHashPath -Algorithm SHA256
        Write-Output ("CORE20_HOME_DIAGNOSTIC_SHA file={0} sha256={1}" -f (Split-Path -Leaf $diagnosticHashPath), $diagnosticHash.Hash.ToLowerInvariant())
    }
}
$createdNetwork = $false
$createdDatabase = $false
$createdVolume = $false
$failed = $null
try {
    $createdNetwork = $true
    Invoke-Docker -Arguments @('network', 'create', '--internal', '--label', "nestakada.scope=$scope", '--label', "nestakada.run=$runToken", $network)
    $createdVolume = $true
    $createdName = @(
        Invoke-DockerOutput -Arguments @(
            'volume', 'create', '--label', "nestakada.scope=$scope",
            '--label', "nestakada.run=$runToken", $volume
        )
    )
    if ($createdName.Count -ne 1 -or $createdName[0] -ne $volume) {
        throw 'CORE18_VOLUME_CREATE_AMBIGUOUS'
    }
    $createdOwner = @(
        Invoke-DockerOutput -Arguments @(
            'volume', 'inspect', '--format', '{{index .Labels "nestakada.run"}}', $volume
        )
    )
    if ($createdOwner.Count -ne 1 -or $createdOwner[0] -ne $runToken) {
        throw 'CORE18_VOLUME_OWNERSHIP_AMBIGUOUS'
    }
    $createdDatabase = $true
    Invoke-Docker -Arguments @(
        'run', '--detach', '--name', $database, '--network', $network, '--network-alias', 'core18-db',
        '--label', "nestakada.scope=$scope", '--label', "nestakada.run=$runToken", '--read-only', '--cap-drop', 'ALL',
        '--cap-add', 'CHOWN', '--cap-add', 'DAC_OVERRIDE', '--cap-add', 'FOWNER',
        '--cap-add', 'SETGID', '--cap-add', 'SETUID',
        '--security-opt', 'no-new-privileges:true', '--mount',
        "type=volume,source=$volume,target=/var/lib/postgresql",
        '--tmpfs', '/var/run/postgresql:rw,nosuid,nodev,noexec,size=16m,uid=999,gid=999,mode=3775',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777',
        '--env', 'POSTGRES_DB=postgres', '--env', 'POSTGRES_USER=postgres',
        '--env', 'POSTGRES_PASSWORD=core18-synthetic-only', $postgresImage,
        'postgres', '-c', 'listen_addresses=*', '-c', 'log_statement=none',
        '-c', 'log_min_error_statement=panic', '-c', 'max_connections=30'
    )
    $ready = $false
    foreach ($attempt in 1..30) {
        try {
            Invoke-Docker -Arguments @('exec', $database, 'pg_isready', '-U', 'postgres', '-d', 'postgres') | Out-Null
            $ready = $true
            break
        }
        catch { if ($_.Exception.Message -ne 'CORE18_DOCKER_COMMAND_FAILED') { throw } }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) {
        Invoke-Docker -Arguments @('logs', '--tail', '80', $database)
        throw 'CORE18_POSTGRES_NOT_READY'
    }

    if ($FullRichEditorConfirmation) {
        $fixturePreflight = @'
from pathlib import Path
inputs = (
    '/project/environment/foundation/requirements.lock',
    '/project/environment/editor-package/requirements.lock',
    '/project/tools/rebuild7_generation.py',
    '/project/environment/rebuild5-preview/nginx.conf',
)
if not all(Path(value).is_file() for value in inputs):
    raise RuntimeError('FULL_EDITOR_FIXTURE_INPUT_MISSING')
print('FULL_EDITOR_FIXTURE_INPUTS_PASS files=4')
'@
        Invoke-App -Command @('python', '-c', $fixturePreflight)
    }
    Invoke-App -Command @('python', 'manage.py', 'check')
    Invoke-App -Command @('python', 'manage.py', 'makemigrations', '--check', '--dry-run')
    if ($Core20HomeDiagnostic) {
        Invoke-App -Command @(
            'python', 'manage.py', 'test', 'modules.pages.tests.test_public_home',
            '--noinput', '--verbosity', '2', '--failfast'
        )
        Write-Output 'CORE20_HOME_DIAGNOSTIC_TESTS_OK'
    }
    elseif ($Core20ContactsGalleryDiagnostic) {
        Invoke-App -Command @(
            'python', 'manage.py', 'test',
            'modules.pages.tests.test_public_http.PublicHttpTests.test_contacts_render_exact_five_local_images_and_confirmed_facts',
            'modules.pages.tests.test_public_http.PublicHttpTests.test_gallery_catalog_variants_and_direct_album_render_exact_order',
            '--noinput', '--verbosity', '2', '--failfast'
        )
        Write-Output 'CORE20_CONTACTS_GALLERY_TESTS_OK cases=2'
    }
    elseif ($FullRichEditorConfirmation) {
        Invoke-App -Command @(
            'python', 'manage.py', 'test', 'modules.pages', 'modules.accounts',
            'modules.audit', 'modules.media', 'modules.service_requests', 'fitness',
            '--noinput', '--verbosity', '2', '--failfast'
        ) -TimeoutSeconds 600
        Write-Output 'FULL_RICH_EDITOR_HTTP_TESTS_OK'
        Invoke-FullEditorBrowser
    }
    elseif ($AdminWorkshopConfirmation) {
        Invoke-App -Command @(
            'python', 'manage.py', 'test',
            'modules.accounts.tests.test_http_auth',
            'modules.pages.tests.test_http_list',
            'modules.pages.tests.test_http_editor',
            'modules.pages.tests.test_http_site_settings',
            'modules.pages.tests.test_http_staff',
            'modules.pages.tests.test_http_grants',
            'modules.pages.tests.test_http_create',
            'modules.pages.tests.test_http_delete',
            'modules.pages.tests.test_http_move',
            'modules.pages.tests.test_http_publication',
            'modules.pages.tests.test_http_url_change',
            'modules.pages.tests.test_http_rename',
            'modules.pages.tests.test_http_reorder',
            'modules.audit.tests.test_http',
            'modules.service_requests.tests.test_http_private',
            'fitness', '--noinput', '--verbosity', '2', '--failfast'
        ) -TimeoutSeconds 600
        Write-Output 'ADMIN_WORKSHOP_HTTP_TESTS_OK'
    }
    else {
        $testCommand = @('python', 'manage.py', 'test', 'modules.service_requests', 'fitness', 'modules.pages.tests.test_public_home')
        if ($Core20AuditConfirmation -or $Core20WorkflowConfirmation) {
            $testCommand += @('modules.pages.tests.test_public_http', 'modules.pages.tests.test_public_seo')
        }
        if ($Core20WorkflowConfirmation) {
            $testCommand += @(
                'modules.media',
                'modules.pages.tests.test_commands',
                'modules.pages.tests.test_admin_public_workflows',
                'modules.pages.tests.test_admin_remaining_workflows',
                'modules.pages.tests.test_public_service_catalog',
                'modules.pages.tests.test_service_layout',
                'modules.pages.tests.test_service_restoration',
                'modules.pages.tests.test_service_navigation',
                'modules.pages.tests.test_public_header_navigation',
                'rebuild3_importer.tests.test_service_media',
                'modules.pages.tests.test_publication',
                'modules.pages.tests.test_http_publication',
                'modules.pages.tests.test_move',
                'modules.pages.tests.test_http_move',
                'modules.pages.tests.test_http_editor',
                'modules.pages.tests.test_delete',
                'modules.pages.tests.test_http_delete',
                'modules.pages.tests.test_reorder',
                'modules.pages.tests.test_http_reorder',
                'modules.pages.tests.test_create',
                'modules.pages.tests.test_http_create'
            )
        }
        $testVerbosity = if ($Core20WorkflowConfirmation) { '2' } else { '1' }
        $testTimeoutSeconds = if ($Core20WorkflowConfirmation) { 600 } else { 300 }
        $testCommand += @('rebuild3_importer.tests.test_runtime_target', '--noinput', '--verbosity', $testVerbosity)
        Invoke-App -Command $testCommand -TimeoutSeconds $testTimeoutSeconds
        $diagnosticName = 'nestakada-core18-diagnostic-' + [guid]::NewGuid().ToString('N')
        Invoke-OwnedApp -Name $diagnosticName -Arguments @(
            'create', '--name', $diagnosticName, '--label', "nestakada.run=$runToken",
            '--label', "nestakada.scope=$scope", '--network', 'none', '--read-only', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges:true', '--user', '10001:10001',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777',
            '--mount', "type=bind,source=$tools,target=/tools,readonly", '--entrypoint', 'python',
            $appImage, '/tools/test_rebuild7_generation_diagnostic.py'
        )
        Write-Output 'CORE18_RUNTIME_TESTS_OK'
    }
}
catch {
    $failed = $_
}
finally {
    foreach ($app in $ownedApps) {
        try { Remove-OwnedApp $app } catch { $failed = 'CORE18_APP_CLEANUP_FAILED' }
    }
    if ($createdDatabase) {
        try {
            $ids = @(Invoke-DockerOutput -Arguments @('ps', '-aq', '--no-trunc', '--filter', "name=^/$database`$"))
            if ($ids.Count -gt 1) { throw 'CORE18_DATABASE_OWNERSHIP_AMBIGUOUS' }
            if ($ids.Count -eq 1) {
                $facts = @(Invoke-DockerOutput -Arguments @('inspect', '--format', '{{.Id}}|{{.Name}}|{{.Image}}|{{index .Config.Labels "nestakada.run"}}|{{index .Config.Labels "nestakada.scope"}}', $ids[0]))
                if ($ids[0] -notmatch '^[0-9a-f]{64}$' -or $facts.Count -ne 1 -or $facts[0] -cne "$($ids[0])|/$database|$postgresImage|$runToken|$scope") { throw 'CORE18_DATABASE_OWNERSHIP_AMBIGUOUS' }
                Invoke-Docker -Arguments @('rm', '--force', $ids[0]) | Out-Null
            }
        }
        catch { $failed = 'CORE18_DATABASE_CLEANUP_FAILED' }
    }
    if ($createdVolume) {
        try {
            $names = @(Invoke-DockerOutput -Arguments @('volume', 'ls', '-q', '--filter', "name=^$volume`$"))
            if ($names.Count -gt 1) { throw 'CORE18_VOLUME_OWNERSHIP_AMBIGUOUS' }
            if ($names.Count -eq 1) {
                $facts = @(Invoke-DockerOutput -Arguments @('volume', 'inspect', '--format', '{{.Name}}|{{index .Labels "nestakada.run"}}|{{index .Labels "nestakada.scope"}}', $volume))
                if ($facts.Count -ne 1 -or $facts[0] -cne "$volume|$runToken|$scope") { throw 'CORE18_VOLUME_OWNERSHIP_AMBIGUOUS' }
                Invoke-Docker -Arguments @('volume', 'rm', '--force', $volume) | Out-Null
            }
        }
        catch { $failed = 'CORE18_VOLUME_CLEANUP_FAILED' }
    }
    if ($createdNetwork) {
        try {
            $ids = @(Invoke-DockerOutput -Arguments @('network', 'ls', '-q', '--no-trunc', '--filter', "name=^$network`$"))
            if ($ids.Count -gt 1) { throw 'CORE18_NETWORK_OWNERSHIP_AMBIGUOUS' }
            if ($ids.Count -eq 1) {
                $facts = @(Invoke-DockerOutput -Arguments @('network', 'inspect', '--format', '{{.Id}}|{{.Name}}|{{.Internal}}|{{index .Labels "nestakada.run"}}|{{index .Labels "nestakada.scope"}}', $ids[0]))
                if ($ids[0] -notmatch '^[0-9a-f]{64}$' -or $facts.Count -ne 1 -or $facts[0] -cne "$($ids[0])|$network|true|$runToken|$scope") { throw 'CORE18_NETWORK_OWNERSHIP_AMBIGUOUS' }
                Invoke-Docker -Arguments @('network', 'rm', $ids[0]) | Out-Null
            }
        }
        catch { $failed = 'CORE18_NETWORK_CLEANUP_FAILED' }
    }
}

Assert-CleanScope
if ($FullRichEditorConfirmation) {
    if ((Get-FullEditorSourceProof) -cne $fullEditorSourceProof) { throw 'FULL_EDITOR_SOURCE_POST_AUDIT_FAILED' }
    Write-Output "FULL_EDITOR_SOURCE_POST_AUDIT_PASS sha256=$fullEditorSourceProof"
}
Write-Output 'CORE18_RUNTIME_CLEANUP_OK containers=0 networks=0 volumes=0 staging=0'
if ($null -ne $failed) { throw $failed }
