#requires -Version 7.0

[CmdletBinding()]
param(
    [switch]$RecoverStoppedSource,
    [switch]$RecoverGenerationDiagnostic,
    [switch]$DisposableCloneRemediation,
    [switch]$OwnerEvidenceRecapture,
    [switch]$OwnerProjectionEvidenceRecapture,
    [switch]$OwnerInteractivePreview
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$private = Join-Path $repo 'work\foundation\test\private'
$workRoot = Join-Path $repo 'work\core20-owner-acceptance'
$stagingRoot = Join-Path $workRoot 'staging'
$lockPath = Join-Path $workRoot 'coordinator.lock'
$failureArchiveRoot = Join-Path $workRoot 'failures'
$dbContainer = 'nestakada-foundation-test-db'
$dbNetwork = 'nestakada-foundation-test-db'
$sourceDatabase = 'estakada_rb5_home_preview'
$previewApp = 'nestakada-rb5-home-app'
$previewIngress = 'nestakada-rb5-home-ingress'
$expectedDbId = '07558e4e011eb12b51e5586728dbf8cd2fc6752b973086e42295224fa843fd8a'
$expectedAppId = '97e4acd16621174049f2b2d62c0ec4d4f90cd8b9e2d6af5208430f75c49e04cd'
$expectedIngressId = '426c369b671ea4461dd67686f7caa57f560e673853a7fe45c72bdf8981d78f4c'
$expectedDbImage = 'sha256:de3d5ee43e308309e10730caead7dd880539d53f0275d977cd2f8c3f62b6eef7'
$expectedAppImage = 'sha256:782f53c4a5e9473c5b93441adaac8da1ccbdcb93bc961a8d958c3b55c6e39986'
$expectedIngressImage = 'sha256:a3b293bbab17bfd78d82d2392240d3d351501fba538ab82de1595b1d28d0d646'
$expectedDiagnosticFailureRun = 'c1daa7f3-3183-4148-8ae4-fbdf9ed81a9b'
$expectedDiagnosticParentRun = 'ff2bbccc-5cf8-4240-8f22-f5bbc872893b'
$expectedDiagnosticGrandparentRun = '52f82993-3046-4844-a449-92d477d771b0'
$expectedCloneParityFailureRun = '900b20e3-f443-428e-8c69-073937f26307'
$expectedCloneIdentityFailureRun = 'daeb6054-14ed-432b-9399-4245c002d382'
$expectedCloneReadinessFailureRun = '7b4b9c8f-22ef-4f85-ba31-95089fdb568b'
$expectedCloneIngressFailureRun = '64740252-d287-457d-85e6-0ae3fbd4a364'
$expectedCloneHostTransportFailureRun = 'd40d43cd-cd66-4b70-bc62-ba4812731443'
$expectedCloneBrowserFailureRun = '32aefdbf-50db-45fe-8086-75d588b99496'
$expectedClonePolicyFailureRun = '8a775d4f-693a-41cf-9627-763e36f52261'
$expectedCloneStoppedDbFailureRun = '3edf38fc-bd3c-4619-9b10-c59f46cd06c9'
$expectedClonePolicyRepeatFailureRun = 'fa7afac4-7bcc-4451-815e-f289867fda33'
$expectedClonePolicyStateFailureRun = 'ff7eb977-67d9-496e-933d-8a3864d6f0e2'
$expectedCloneBrowserResultFailureRun = '4ef11768-ada5-4c4f-bac3-6c04e7cd67ab'
$expectedCloneNavigationFailureRun = 'ca53b402-0252-41bf-9bdd-95a82cb4f3f3'
$expectedCloneVisualFailureRun = 'edd9bf83-4705-45b7-828f-c57b0a8b6498'
$expectedCloneBrokenImagesFailureRun = 'e2b08cb7-312d-4371-bacb-6f1feffce810'
$expectedCloneHeaderSocialsFailureRun = 'a66555c9-8bdd-477e-92dc-d4e551a43344'
$expectedCloneAssertionFailureRun = 'a15fdb61-3293-4d16-ba8d-a0448c287b66'
$expectedCloneExternalFailureRun = 'd46796d2-9e2f-40c0-a408-791a2e6dc97f'
$expectedCloneExternalHostFailureRun = 'e6c8013d-6009-4bb3-a311-e5833acc87d4'
$expectedCloneExternalActiveFailureRun = 'ed20182f-1997-421f-ad0b-548fc8c0d5ce'
$expectedCloneExternalScriptFailureRun = '66fb6430-dfe3-4be5-9f1d-4348adffc146'
$expectedCloneExternalOtherHostFailureRun = 'b8582ab9-9dab-4577-b8bc-84c45969862b'
$expectedCloneExternalDomScriptFailureRun = '07bf998a-57c9-466a-b46c-be0c034e6a83'
$expectedCloneExternalKasperskyFailureRun = '74965e97-7c43-4c1a-8bf9-f0e3282ce326'
$expectedCloneLatestBrokenImagesFailureRun = 'a7e7e15d-0c3c-48ba-9cb4-e11a7324fd0b'
$expectedCloneBrowserTimeoutRun = 'b38d54e1-2697-4ddc-8c19-35a16551427d'
$expectedOwnerEvidenceRun = '150f756a-8d63-40f8-a1fa-da2024a2090f'
$expectedOwnerEvidenceStoppedDbFailureRun = '5865a448-a8c8-4293-bd55-f1ce0d2b599c'
$expectedOwnerEvidenceManifestSha = '488d7836ba6c9a696dc8ff4e7715135b3ca25dbe0d994b36232ebb4b35f8d215'
$expectedProjectionEvidenceRun = '7ba441f8-6490-468b-a68b-7f51175b2f6a'
$expectedProjectionEvidenceManifestSha = '5feb023110bad4701bc390bbd84776d20386bc09ce81eb812b97c44b1f90e14d'
$expectedOwnerEvidenceNames = @(
    'manifest.json',
    'MAP-001-desktop.png', 'MAP-001-mobile.png',
    'MAP-002-desktop.png', 'MAP-002-mobile.png',
    'MAP-003-desktop.png',
    'MAP-007-desktop.png', 'MAP-007-mobile.png',
    'MAP-008-desktop.png', 'MAP-008-mobile.png',
    'MAP-015-desktop.png', 'MAP-036-desktop.png'
) | Sort-Object
$runId = [guid]::NewGuid().ToString('D').ToLowerInvariant()
$runToken = $runId.Replace('-', '')
$staging = Join-Path $stagingRoot $runToken
$preCapture = Join-Path $staging 'pre'
$postCapture = Join-Path $staging 'post'
$sourceGuardPrePath = Join-Path $staging 'source-pre'
$sourceGuardPostPath = Join-Path $staging 'source-post'
$baseCapture = Join-Path $staging 'base-capture'
$cloneMedia = Join-Path $staging 'clone-media'
$ownerProjectionAuthority = Join-Path $staging 'owner-projection-authority'
$ownerProjectionProbeAuthority = Join-Path $staging 'owner-projection-probe-authority'
$processRoot = Join-Path $staging 'process'
$baseCaptureContainer = "nestakada-core20-base-$runToken"
$preCaptureContainer = "nestakada-core20-pre-$runToken"
$postCaptureContainer = "nestakada-core20-post-$runToken"
$sourceGuardPreContainer = "nestakada-core20-source-pre-$runToken"
$sourceGuardPostContainer = "nestakada-core20-source-post-$runToken"
$mediaPackContainer = "nestakada-core20-media-pack-$runToken"
$mediaRestoreContainer = "nestakada-core20-media-restore-$runToken"
$ownerProjectionProbeContainer = "nestakada-core20-owner-projection-probe-$runToken"
$ownerProjectionApplyContainer = "nestakada-core20-owner-projection-apply-$runToken"
$ownerProjectionVerifyContainer = "nestakada-core20-owner-projection-verify-$runToken"
$ownerProjectionPostVerifyContainer = "nestakada-core20-owner-projection-postverify-$runToken"
$cloneMigrationContainer = "nestakada-core20-migrate-$runToken"
$cloneDatabase = "estakada_core20_$runToken"
$cloneApp = "nestakada-core20-app-$runToken"
$cloneIngress = "nestakada-core20-ingress-$runToken"
$cloneAppAlias = "core20-app-$runToken"
$previewNetwork = "nestakada-core20-preview-$runToken"
$cloneNginxConfig = Join-Path $staging 'nginx.conf'
$sourceMedia = Join-Path $repo 'work\rb5-home-preview\media'
$clonePreviewMedia = if ($OwnerProjectionEvidenceRecapture) { $cloneMedia } else { $sourceMedia }
$serviceMediaSource = Join-Path $repo 'media\design-concepts\services-v4'
$mediaTool = Join-Path $repo 'tools\rebuild7_media.py'
$ownerProjectionTool = Join-Path $repo 'tools\rebuild7_owner_preview_projection.py'
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$evidenceParent = [IO.Path]::GetFullPath((Join-Path $tempRoot 'estakada-core20-owner-acceptance'))
$evidence = [IO.Path]::GetFullPath((Join-Path $evidenceParent $runId))
$ownerAuthorityRequested = $OwnerEvidenceRecapture -or $OwnerProjectionEvidenceRecapture -or $OwnerInteractivePreview
$disposableCloneRequested = $DisposableCloneRemediation -or $ownerAuthorityRequested
$ownerAuthorityRun = if ($OwnerProjectionEvidenceRecapture) { $expectedProjectionEvidenceRun } else { $expectedOwnerEvidenceRun }
$ownerAuthorityManifestSha = if ($OwnerProjectionEvidenceRecapture) { $expectedProjectionEvidenceManifestSha } else { $expectedOwnerEvidenceManifestSha }
$session = "core20-$runToken"
$lock = $null
$lockOwned = $false
$lockMarkerCommitted = $false
$boundaryAdmitted = $false
$recoveredFailureRun = ''
$recoveryNeedsDbStart = $false
$dbStartedByRecovery = $false
$restoreStoppedDbAfterRun = $false
$browserOpened = $false
$appStarted = $false
$ingressStarted = $false
$walkthroughComplete = $false
$evidencePrepared = $false
$evidenceComplete = $false
$evidenceCreated = $false
$authorityHandles = [Collections.Generic.List[IO.FileStream]]::new()
$failure = $null
$cleanupErrors = [Collections.Generic.List[string]]::new()
$screenshots = [Collections.Generic.List[object]]::new()
$preProjection = $null
$postProjection = $null
$sourceGuardPre = $null
$sourceGuardPost = $null
$ownerProjectionFiles = 0
$ownerProjectionBytes = 0L
$ownerProjectionSha256 = ''
$cloneDatabaseCreated = $false
$cloneDatabaseOid = ''
$cloneAppStarted = $false
$cloneIngressStarted = $false
$cloneMigrationId = ''
$cloneAppId = ''
$cloneIngressId = ''
$previewNetworkId = ''
$previewNetworkCreated = $false
$previewNetworkStaticSha = ''
$previewNetworkReceiptSha = ''
$dbNetworkId = ''
$appConfigSha = ''
$ingressConfigSha = ''
$postAppConfigSha = ''
$postIngressConfigSha = ''
$cloneAppConfigSha = ''
$cloneIngressConfigSha = ''
$cloneNginxConfigSha = ''
$preNetworkProjectionSha = ''
$postNetworkProjectionSha = ''
$readinessPassed = $false
$preClients = $false
$postClients = $false
$preResourceAudit = $null
$postResourceAudit = $null
$browserDeadline = [long]0
$browserSessionPid = 0
$node = 'C:\Program Files\nodejs\node.exe'
$playwrightCli = 'C:\Users\nname\AppData\Local\npm-cache\_npx\31e32ef8478fbf80\node_modules\@playwright\cli\playwright-cli.js'
$playwrightPackage = 'C:\Users\nname\AppData\Local\npm-cache\_npx\31e32ef8478fbf80\node_modules\@playwright\cli\package.json'
$playwrightLock = 'C:\Users\nname\AppData\Local\npm-cache\_npx\31e32ef8478fbf80\package-lock.json'
$playwrightModulesLock = 'C:\Users\nname\AppData\Local\npm-cache\_npx\31e32ef8478fbf80\node_modules\.package-lock.json'
$processWrapper = Join-Path $repo 'tools\core20_bounded_process.js'
$docker = 'C:\Users\nname\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe'
$taskkill = 'C:\Windows\System32\taskkill.exe'

function Fail-Core20([string]$Code = 'CORE20_OWNER_ACCEPTANCE_UNAVAILABLE') { throw $Code }

function New-MonotonicDeadline([int]$Milliseconds) {
    return [Diagnostics.Stopwatch]::GetTimestamp() + [long]([double]$Milliseconds * [Diagnostics.Stopwatch]::Frequency / 1000.0)
}

function Get-MonotonicRemainingMilliseconds([long]$Deadline) {
    $ticks = $Deadline - [Diagnostics.Stopwatch]::GetTimestamp()
    if ($ticks -le 0) { return 0 }
    return [int][Math]::Min([int]::MaxValue, [Math]::Floor([double]$ticks * 1000.0 / [Diagnostics.Stopwatch]::Frequency))
}

function Assert-PinnedFile([string]$Path, [string]$Sha256) {
    $full = [IO.Path]::GetFullPath($Path)
    $root = [IO.Path]::GetPathRoot($full)
    $current = $root.TrimEnd('\') + '\'
    foreach ($part in @([IO.Path]::GetDirectoryName($full).Substring($root.Length) -split '\\' | Where-Object { $_ })) {
        $current = Join-Path $current $part
        $directory = Get-Item -Force -LiteralPath $current
        if (!$directory.PSIsContainer -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Fail-Core20 'CORE20_TOOL_PROVENANCE_INVALID'
        }
    }
    $item = Get-Item -Force -LiteralPath $Path
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Sha256) {
        Fail-Core20 'CORE20_TOOL_PROVENANCE_INVALID'
    }
}

function Assert-RegularFile([string]$Path) {
    $item = Get-Item -Force -LiteralPath $Path
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { Fail-Core20 'CORE20_PATH_INVALID' }
}

function Assert-ExactAsciiFile([string]$Path, [string]$Expected, [string]$Code) {
    if (!(Test-Path -LiteralPath $Path)) { Fail-Core20 $Code }
    Assert-RegularFile $Path
    $expectedBytes = [Text.Encoding]::ASCII.GetBytes($Expected)
    $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try {
        if ($stream.Length -ne $expectedBytes.Length) { Fail-Core20 $Code }
        $actualBytes = [byte[]]::new($expectedBytes.Length)
        $read = $stream.Read($actualBytes, 0, $actualBytes.Length)
        if ($read -ne $actualBytes.Length) { Fail-Core20 $Code }
        for ($index = 0; $index -lt $expectedBytes.Length; $index++) {
            if ($actualBytes[$index] -ne $expectedBytes[$index]) { Fail-Core20 $Code }
        }
    } finally { $stream.Dispose() }
}

function Assert-PinnedTree([string]$Root, [int]$ExpectedFiles, [string]$ExpectedSha256) {
    Assert-PlainDirectory $Root
    $lines = [Collections.Generic.List[string]]::new()
    $descendants = @(Get-ChildItem -Force -Recurse -LiteralPath $Root)
    if (@($descendants | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0) {
        Fail-Core20 'CORE20_TOOL_PROVENANCE_INVALID'
    }
    foreach ($item in @($descendants | Where-Object { !$_.PSIsContainer } | Sort-Object FullName)) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { Fail-Core20 'CORE20_TOOL_PROVENANCE_INVALID' }
        $relative = $item.FullName.Substring($Root.Length + 1).Replace('\', '/')
        $sha = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $lines.Add("$relative|$($item.Length)|$sha")
    }
    if ($lines.Count -ne $ExpectedFiles -or (Get-Sha256Text ($lines -join "`n")) -cne $ExpectedSha256) {
        Fail-Core20 'CORE20_TOOL_PROVENANCE_INVALID'
    }
}

function Invoke-BoundedProcess([string]$File, [string[]]$Arguments, [int]$TimeoutMs, [int]$MaxOutputBytes = 1048576) {
    if (!(Test-Path -LiteralPath $processRoot)) { Fail-Core20 'CORE20_PROCESS_ROOT_UNAVAILABLE' }
    $requestId = [guid]::NewGuid().ToString('N')
    $requestPath = Join-Path $processRoot "$requestId.json"
    $request = [ordered]@{
        schema = 'estakada.core20-process-request-v1'; file = $File; args = @($Arguments)
        timeoutMs = $TimeoutMs; maxOutputBytes = $MaxOutputBytes; taskkill = $taskkill
    }
    [IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 5 -Compress), (New-Object Text.UTF8Encoding($false)))
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $node
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.ArgumentList.Add($processWrapper)
    $startInfo.ArgumentList.Add($requestPath)
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    try {
        if (!$process.Start()) { Fail-Core20 'CORE20_PROCESS_START_FAILED' }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (!$process.WaitForExit($TimeoutMs + 15000)) {
            try { $process.Kill($true) } catch {}
            $process.WaitForExit()
            Fail-Core20 'CORE20_PROCESS_WRAPPER_TIMEOUT'
        }
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0 -or $stderr.Length -ne 0 -or [Text.Encoding]::UTF8.GetByteCount($stdout) -gt 3145728) {
            Fail-Core20 'CORE20_PROCESS_WRAPPER_FAILED'
        }
        $result = $stdout | ConvertFrom-Json
        if ($result.schema -cne 'estakada.core20-process-v1' -or $result.timedOut -or $result.overflow -or
            $null -ne $result.spawnError -or $null -eq $result.exitCode) { Fail-Core20 'CORE20_PROCESS_FAILED' }
        return $result
    }
    finally {
        $process.Dispose()
        if (Test-Path -LiteralPath $requestPath) { Remove-Item -LiteralPath $requestPath -Force }
    }
}

function Invoke-Docker([string[]]$Arguments, [int]$TimeoutMs = 60000) {
    $result = Invoke-BoundedProcess $docker $Arguments $TimeoutMs
    if ([int]$result.exitCode -ne 0 -or [string]$result.stderr -ne '') {
        $safeCodes = @([regex]::Matches("$($result.stdout)`n$($result.stderr)", '(?:CORE20|R7)_[A-Z0-9_]+'))
        if ($safeCodes.Count -gt 0) {
            $code = $safeCodes[-1].Value
            if ($code.StartsWith('R7_')) { $code = "CORE20_CAPTURE_$code" }
            Fail-Core20 $code
        }
        Fail-Core20
    }
    return @(([string]$result.stdout -split "`r?`n") | Where-Object { $_ -ne '' })
}

function Read-Container([string]$Name) {
    $items = @(Invoke-Docker @('inspect', $Name) | ConvertFrom-Json)
    if ($items.Count -ne 1) { Fail-Core20 }
    return $items[0]
}

function Get-Sha256Text([string]$Value) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([Convert]::ToHexString($sha.ComputeHash($bytes))).ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Assert-PlainDirectory([string]$Path) {
    $item = Get-Item -Force -LiteralPath $Path
    if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { Fail-Core20 'CORE20_PATH_INVALID' }
}

function Assert-Contained([string]$Root, [string]$Target, [bool]$Children = $false) {
    $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    $targetFull = [IO.Path]::GetFullPath($Target).TrimEnd('\')
    if (!$targetFull.StartsWith($rootFull + '\', [StringComparison]::OrdinalIgnoreCase)) { Fail-Core20 'CORE20_PATH_INVALID' }
    Assert-PlainDirectory $rootFull
    $current = $rootFull
    foreach ($part in @($targetFull.Substring($rootFull.Length).TrimStart('\') -split '\\' | Where-Object { $_ })) {
        $current = Join-Path $current $part
        Assert-PlainDirectory $current
    }
    if ($Children) {
        foreach ($item in @(Get-ChildItem -Force -Recurse -LiteralPath $targetFull)) {
            if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
                ![IO.Path]::GetFullPath($item.FullName).StartsWith($targetFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
                Fail-Core20 'CORE20_PATH_INVALID'
            }
        }
    }
}

function Remove-ExactRunDirectory([string]$Root, [string]$Path, [string]$NamePattern) {
    $rootFull = [IO.Path]::GetFullPath($Root)
    $pathFull = [IO.Path]::GetFullPath($Path)
    if ([IO.Path]::GetDirectoryName($pathFull) -cne $rootFull -or [IO.Path]::GetFileName($pathFull) -notmatch $NamePattern) {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    if (Test-Path -LiteralPath $pathFull) {
        Assert-Contained $rootFull $pathFull $true
        Remove-Item -LiteralPath $pathFull -Recurse -Force
    }
}

function Assert-ZeroClients([string]$Database = $sourceDatabase) {
    if ($Database -cne $sourceDatabase -and $Database -cne $cloneDatabase) { Fail-Core20 'CORE20_DATABASE_SCOPE_INVALID' }
    $rows = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-tAc',
        "SELECT count(*) FROM pg_stat_activity WHERE datname='$Database' AND backend_type='client backend'"
    ))
    if ($rows.Count -ne 1 -or ([string]$rows[0]).Trim() -cne '0') { Fail-Core20 'CORE20_DATABASE_CLIENTS_OPEN' }
}

function Wait-ZeroClients([string]$Database = $sourceDatabase, [int]$TimeoutSeconds = 30) {
    $deadline = New-MonotonicDeadline ($TimeoutSeconds * 1000)
    do {
        try { Assert-ZeroClients $Database; return }
        catch {
            if ((Get-MonotonicRemainingMilliseconds $deadline) -le 0) { throw }
            Start-Sleep -Milliseconds 250
        }
    } while ($true)
}

function Get-ResourceAudit {
    $containers = @(
        @(Invoke-Docker @('ps', '-a', '--filter', 'name=nestakada-core20-', '--format', '{{.ID}}')) +
        @(Invoke-Docker @('ps', '-a', '--filter', 'label=estakada.scope=core20-disposable-clone', '--format', '{{.ID}}')) |
        Sort-Object -Unique
    )
    $networks = @(
        @(Invoke-Docker @('network', 'ls', '--filter', 'name=nestakada-core20-', '--format', '{{.ID}}')) +
        @(Invoke-Docker @('network', 'ls', '--filter', 'label=estakada.scope=core20-disposable-clone', '--format', '{{.ID}}')) |
        Sort-Object -Unique
    )
    $volumes = @(Invoke-Docker @('volume', 'ls', '--filter', 'name=nestakada-core20-', '--format', '{{.Name}}'))
    $databases = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c',
        "SELECT datname FROM pg_database WHERE datname ~ '^estakada_core20_[0-9a-f]{32}$' ORDER BY datname"
    ))
    $databaseOperations = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c',
        "SELECT count(*) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND query LIKE '%$cloneDatabase%'"
    ))
    if ($databaseOperations.Count -ne 1 -or ([string]$databaseOperations[0]).Trim() -notmatch '^[0-9]+$') { Fail-Core20 'CORE20_RESOURCE_AUDIT_UNAVAILABLE' }
    return [ordered]@{ containers = $containers.Count; networks = $networks.Count; volumes = $volumes.Count; databases = $databases.Count; databaseOperations = [int]([string]$databaseOperations[0]).Trim() }
}

function Assert-ZeroResourceAudit([object]$Audit) {
    if ([int]$Audit.containers -ne 0 -or [int]$Audit.networks -ne 0 -or [int]$Audit.volumes -ne 0 -or [int]$Audit.databases -ne 0 -or [int]$Audit.databaseOperations -ne 0) {
        Fail-Core20 'CORE20_RESOURCE_COLLISION'
    }
}

function Wait-ZeroResourceAuditStable([int]$StableMilliseconds = 10000) {
    $deadline = New-MonotonicDeadline ($StableMilliseconds + 5000)
    $stableSince = [Diagnostics.Stopwatch]::GetTimestamp()
    while ((Get-MonotonicRemainingMilliseconds $deadline) -gt 0) {
        $audit = Get-ResourceAudit
        Assert-ZeroResourceAudit $audit
        $stableElapsed = [long](([Diagnostics.Stopwatch]::GetTimestamp() - $stableSince) * 1000.0 / [Diagnostics.Stopwatch]::Frequency)
        if ($stableElapsed -ge $StableMilliseconds) { return $audit }
        Start-Sleep -Milliseconds 250
    }
    Fail-Core20 'CORE20_RESOURCE_QUIESCENCE_UNCERTAIN'
}

function Get-NetworkProjectionSha {
    $rows = @(Invoke-Docker @('network', 'inspect', $dbNetwork) | ConvertFrom-Json)
    if ($rows.Count -ne 1 -or ![bool]$rows[0].Internal) { Fail-Core20 'CORE20_NETWORK_INVALID' }
    $members = @($rows[0].Containers.PSObject.Properties | ForEach-Object {
        [ordered]@{ id = [string]$_.Name; name = [string]$_.Value.Name }
    } | Sort-Object id)
    return Get-Sha256Text (([ordered]@{ id = [string]$rows[0].Id; internal = [bool]$rows[0].Internal; members = $members } | ConvertTo-Json -Depth 5 -Compress))
}

function Read-PreviewNetwork {
    $rows = @(Invoke-Docker @('network', 'inspect', $previewNetwork) | ConvertFrom-Json)
    if ($rows.Count -ne 1) { Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID' }
    return $rows[0]
}

function Get-PreviewNetworkStaticSha([object]$Network) {
    $options = [ordered]@{}
    foreach ($property in @($Network.Options.PSObject.Properties | Sort-Object Name)) {
        if ($property.Name -notin @('com.docker.network.bridge.host_binding_ipv4','com.docker.network.enable_ipv4','com.docker.network.enable_ipv6')) {
            Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID'
        }
        $options[$property.Name] = [string]$property.Value
    }
    $labels = [ordered]@{}
    foreach ($property in @($Network.Labels.PSObject.Properties | Sort-Object Name)) { $labels[$property.Name] = [string]$property.Value }
    return Get-Sha256Text (([ordered]@{
        id = [string]$Network.Id; name = [string]$Network.Name; driver = [string]$Network.Driver; scope = [string]$Network.Scope
        internal = [bool]$Network.Internal; attachable = [bool]$Network.Attachable; ingress = [bool]$Network.Ingress
        configOnly = [bool]$Network.ConfigOnly; configFromNetwork = [string]$Network.ConfigFrom.Network
        enableIPv4 = [bool]$Network.EnableIPv4; enableIPv6 = [bool]$Network.EnableIPv6
        ipamDriver = [string]$Network.IPAM.Driver; ipamConfig = @($Network.IPAM.Config)
        options = $options; labels = $labels
    } | ConvertTo-Json -Depth 8 -Compress))
}

function Assert-PreviewNetwork([int]$ExpectedMembers) {
    if ($previewNetworkId -notmatch '^[0-9a-f]{64}$' -or $previewNetwork -notmatch '^nestakada-core20-preview-[0-9a-f]{32}$') {
        Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID'
    }
    $network = Read-PreviewNetwork
    if ([string]$network.Id -cne $previewNetworkId -or [string]$network.Name -cne $previewNetwork -or
        [string]$network.Driver -cne 'bridge' -or [string]$network.Scope -cne 'local' -or
        [bool]$network.Internal -or [bool]$network.Attachable -or [bool]$network.Ingress -or [bool]$network.ConfigOnly -or
        @($network.ConfigFrom.PSObject.Properties | Where-Object { $_.Name -cne 'Network' }).Count -ne 0 -or
        [string]$network.ConfigFrom.Network -cne '' -or
        ![bool]$network.EnableIPv4 -or [bool]$network.EnableIPv6 -or [string]$network.IPAM.Driver -cne 'default' -or
        [string]$network.Options.'com.docker.network.bridge.host_binding_ipv4' -cne '127.0.0.1' -or
        @($network.Labels.PSObject.Properties).Count -ne 3 -or
        [string]$network.Labels.'estakada.scope' -cne 'core20-disposable-clone' -or
        [string]$network.Labels.'estakada.run' -cne $runToken -or [string]$network.Labels.'estakada.role' -cne 'preview-network' -or
        @($network.Containers.PSObject.Properties).Count -ne $ExpectedMembers) {
        Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID'
    }
    $staticSha = Get-PreviewNetworkStaticSha $network
    if ($previewNetworkStaticSha -ne '' -and $staticSha -cne $previewNetworkStaticSha) { Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID' }
    return $network
}

function New-PreviewNetwork {
    if ($previewNetwork -notmatch '^nestakada-core20-preview-[0-9a-f]{32}$') { Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID' }
    $ids = @(Invoke-Docker @(
        'network','create','--driver','bridge','--opt','com.docker.network.bridge.host_binding_ipv4=127.0.0.1',
        '--label','estakada.scope=core20-disposable-clone','--label',"estakada.run=$runToken",'--label','estakada.role=preview-network',
        $previewNetwork
    ) 60000)
    if ($ids.Count -ne 1 -or [string]$ids[0] -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_PREVIEW_NETWORK_CREATE_FAILED' }
    $script:previewNetworkId = [string]$ids[0]
    $script:previewNetworkCreated = $true
    $network = Assert-PreviewNetwork 0
    $script:previewNetworkStaticSha = Get-PreviewNetworkStaticSha $network
    $script:previewNetworkReceiptSha = $previewNetworkStaticSha
    Assert-PreviewNetwork 0 | Out-Null
}

function Remove-PreviewNetwork {
    $matches = @(Invoke-Docker @('network','ls','--filter',"name=^$previewNetwork$",'--format','{{.Name}}'))
    if ($matches.Count -eq 0) {
        $script:previewNetworkCreated = $false
        $script:previewNetworkId = ''
        $script:previewNetworkStaticSha = ''
        return
    }
    if ($matches.Count -ne 1 -or [string]$matches[0] -cne $previewNetwork) { Fail-Core20 'CORE20_PREVIEW_NETWORK_CLEANUP_UNCERTAIN' }
    if (!$previewNetworkCreated -or $previewNetworkId -eq '') {
        $network = Read-PreviewNetwork
        $candidateId = [string]$network.Id
        if ($candidateId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID' }
        $script:previewNetworkId = $candidateId
        $script:previewNetworkCreated = $true
        Assert-PreviewNetwork 0 | Out-Null
        $script:previewNetworkStaticSha = Get-PreviewNetworkStaticSha $network
    }
    Assert-PreviewNetwork 0 | Out-Null
    Invoke-Docker @('network','rm',$previewNetworkId) 30000 | Out-Null
    $remaining = @(Invoke-Docker @('network','ls','--filter',"name=^$previewNetwork$",'--format','{{.Name}}'))
    if ($remaining.Count -ne 0) { Fail-Core20 'CORE20_PREVIEW_NETWORK_CLEANUP_UNCERTAIN' }
    $script:previewNetworkCreated = $false
    $script:previewNetworkId = ''
    $script:previewNetworkStaticSha = ''
}

function Get-ContainerStaticProjection([object]$Item) {
    $mounts = @($Item.Mounts | Sort-Object Destination | ForEach-Object {
        [ordered]@{ destination = [string]$_.Destination; mode = [string]$_.Mode; rw = [bool]$_.RW; type = [string]$_.Type }
    })
    $networkNames = @($Item.NetworkSettings.Networks.PSObject.Properties.Name | Sort-Object)
    $portBindings = @()
    foreach ($property in @($Item.HostConfig.PortBindings.PSObject.Properties | Sort-Object Name)) {
        foreach ($binding in @($property.Value)) {
            $portBindings += [ordered]@{ container = [string]$property.Name; hostIp = [string]$binding.HostIp; hostPort = [string]$binding.HostPort }
        }
    }
    $projection = [ordered]@{
        id = [string]$Item.Id
        image = [string]$Item.Image
        readonlyRootfs = [bool]$Item.HostConfig.ReadonlyRootfs
        restart = [string]$Item.HostConfig.RestartPolicy.Name
        capDrop = @($Item.HostConfig.CapDrop | Sort-Object)
        securityOpt = @($Item.HostConfig.SecurityOpt | Sort-Object)
        networks = $networkNames
        ports = $portBindings
        mounts = $mounts
        configHash = Get-Sha256Text (([ordered]@{
            image = [string]$Item.Config.Image
            cmd = @($Item.Config.Cmd)
            entrypoint = @($Item.Config.Entrypoint)
            env = @($Item.Config.Env | Sort-Object)
            labels = @($Item.Config.Labels.PSObject.Properties | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" })
        } | ConvertTo-Json -Depth 8 -Compress))
    }
    return $projection
}

function Assert-PreviewBoundary([bool]$RequireStopped) {
    $db = Read-Container $dbContainer
    $app = Read-Container $previewApp
    $ingress = Read-Container $previewIngress
    if ([string]$db.Id -cne $expectedDbId -or [string]$db.Image -cne $expectedDbImage) { Fail-Core20 'CORE20_SOURCE_DB_IDENTITY_INVALID' }
    if (![bool]$db.State.Running) { Fail-Core20 'CORE20_SOURCE_DB_NOT_RUNNING' }
    if ([string]$app.Id -cne $expectedAppId -or [string]$app.Image -cne $expectedAppImage) { Fail-Core20 }
    if ([string]$ingress.Id -cne $expectedIngressId -or [string]$ingress.Image -cne $expectedIngressImage) { Fail-Core20 }
    if ($RequireStopped -and ([bool]$app.State.Running -or [bool]$ingress.State.Running)) { Fail-Core20 'CORE20_PREVIEW_BITMAP_INVALID' }
    foreach ($item in @($app, $ingress)) {
        if (![bool]$item.HostConfig.ReadonlyRootfs -or [string]$item.HostConfig.RestartPolicy.Name -cne 'no') { Fail-Core20 }
    }
    $appBindings = @($app.HostConfig.PortBindings.PSObject.Properties | ForEach-Object { @($_.Value) } | Where-Object { $null -ne $_ })
    if ($appBindings.Count -ne 0) { Fail-Core20 }
    $ingressBindings = @($ingress.HostConfig.PortBindings.PSObject.Properties | ForEach-Object { @($_.Value) } | Where-Object { $null -ne $_ })
    if ($ingressBindings.Count -ne 1 -or [string]$ingressBindings[0].HostIp -cne '127.0.0.1' -or [string]$ingressBindings[0].HostPort -cne '18085') { Fail-Core20 }
    $previewMount = @($app.Mounts | Where-Object { [string]$_.Destination -ceq '/preview' })
    $publicMount = @($ingress.Mounts | Where-Object { [string]$_.Destination -ceq '/srv/public-media' })
    if ($previewMount.Count -ne 1 -or [bool]$previewMount[0].RW -or $publicMount.Count -ne 1 -or [bool]$publicMount[0].RW) { Fail-Core20 }
    return [ordered]@{
        app = Get-ContainerStaticProjection $app
        ingress = Get-ContainerStaticProjection $ingress
    }
}

function Stop-ExactPreviewContainer([string]$Name, [string]$ExpectedId) {
    $item = Read-Container $Name
    if ([string]$item.Id -cne $ExpectedId) { Fail-Core20 'CORE20_PREVIEW_IDENTITY_DRIFT' }
    if ([bool]$item.State.Running) { Invoke-Docker @('stop', '--time', '10', $Name) 30000 | Out-Null }
    $after = Read-Container $Name
    if ([string]$after.Id -cne $ExpectedId -or [bool]$after.State.Running) { Fail-Core20 'CORE20_PREVIEW_BITMAP_UNCERTAIN' }
}

function Stop-ExactSourceDatabase {
    $item = Read-Container $dbContainer
    if ([string]$item.Id -cne $expectedDbId -or [string]$item.Image -cne $expectedDbImage) {
        Fail-Core20 'CORE20_SOURCE_DB_IDENTITY_INVALID'
    }
    if ([bool]$item.State.Running) { Invoke-Docker @('stop', '--time', '10', $expectedDbId) 30000 | Out-Null }
    $after = Read-Container $dbContainer
    if ([string]$after.Id -cne $expectedDbId -or [string]$after.Image -cne $expectedDbImage -or [bool]$after.State.Running) {
        Fail-Core20 'CORE20_SOURCE_DB_STOP_FAILED'
    }
}

function Remove-OwnedCaptureContainer([string]$Name) {
    if ($Name -notmatch "^nestakada-core20-(pre|post)-$runToken$") { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $rows = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
    if ($rows.Count -eq 0) { return }
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne $Name) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $item = Read-Container $Name
    $command = @($item.Config.Cmd)
    if ([string]$item.Name -cne "/$Name" -or [string]$item.Image -cne $expectedAppImage -or
        ![bool]$item.HostConfig.AutoRemove -or $command -notcontains '/tools/rebuild7_generation.py' -or $command[-1] -cne 'capture') {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    $exactId = [string]$item.Id
    if ($exactId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    Invoke-Docker @('rm', '-f', $exactId) 30000 | Out-Null
    $remainingByName = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
    $remainingById = @(Invoke-Docker @('ps', '-a', '--no-trunc', '--filter', "id=$exactId", '--format', '{{.ID}}'))
    if ($remainingByName.Count -ne 0 -or $remainingById.Count -ne 0) { Fail-Core20 'CORE20_CLEANUP_UNCERTAIN' }
}

function Assert-ExactStringArray([object[]]$Actual, [string[]]$Expected, [string]$Code = 'CORE20_CLEANUP_SCOPE_INVALID') {
    if ($Actual.Count -ne $Expected.Count) { Fail-Core20 $Code }
    for ($index = 0; $index -lt $Expected.Count; $index++) {
        if ([string]$Actual[$index] -cne $Expected[$index]) { Fail-Core20 $Code }
    }
}

function Assert-ExactBindMounts([object]$Item, [hashtable]$Expected) {
    $mounts = @($Item.Mounts)
    if ($mounts.Count -ne $Expected.Count) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    foreach ($mount in $mounts) {
        $destination = [string]$mount.Destination
        if ([string]$mount.Type -cne 'bind' -or !$Expected.ContainsKey($destination)) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
        $rule = $Expected[$destination]
        if ([IO.Path]::GetFullPath([string]$mount.Source) -cne [IO.Path]::GetFullPath([string]$rule.source) -or
            [bool]$mount.RW -ne [bool]$rule.rw) {
            Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
        }
    }
}

function Assert-ExactApplicationEnvironment([object]$Item, [hashtable]$Expected) {
    $actual = @{}
    foreach ($entry in @($Item.Config.Env)) {
        $parts = ([string]$entry).Split('=', 2)
        if ($parts.Count -ne 2 -or $parts[0] -eq '' -or $actual.ContainsKey($parts[0])) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
        $actual[$parts[0]] = $parts[1]
    }
    $controlledNames = @('PYTHONDONTWRITEBYTECODE','PYTHONPATH','DJANGO_SETTINGS_MODULE','DATABASE_URL')
    foreach ($name in @($actual.Keys)) {
        if (($name.StartsWith('ESTAKADA_', [StringComparison]::Ordinal) -or $name -in $controlledNames) -and !$Expected.ContainsKey($name)) {
            Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
        }
    }
    foreach ($name in @($Expected.Keys)) {
        if (!$actual.ContainsKey($name) -or [string]$actual[$name] -cne [string]$Expected[$name]) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    }
}

function Assert-ExactHelperHost(
    [object]$Item, [string]$NetworkMode, [long]$Memory, [long]$NanoCpus, [long]$PidsLimit, [hashtable]$Environment
) {
    if (![bool]$Item.HostConfig.AutoRemove -or ![bool]$Item.HostConfig.ReadonlyRootfs -or
        [string]$Item.Config.User -cne '10001:10001' -or [string]$Item.HostConfig.NetworkMode -cne $NetworkMode -or
        [long]$Item.HostConfig.Memory -ne $Memory -or [long]$Item.HostConfig.NanoCpus -ne $NanoCpus -or
        [long]$Item.HostConfig.PidsLimit -ne $PidsLimit -or
        [bool]$Item.HostConfig.Privileged -or [bool]$Item.HostConfig.PublishAllPorts -or
        [string]$Item.HostConfig.RestartPolicy.Name -cne 'no' -or [int]$Item.HostConfig.RestartPolicy.MaximumRetryCount -ne 0 -or
        @($Item.HostConfig.PortBindings.PSObject.Properties).Count -ne 0 -or @($Item.Config.ExposedPorts.PSObject.Properties).Count -ne 0 -or
        @($Item.Config.Entrypoint).Count -ne 0 -or
        @($Item.HostConfig.Tmpfs.PSObject.Properties).Count -ne 1 -or
        [string]$Item.HostConfig.Tmpfs.'/tmp' -cne 'rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777') {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    Assert-ExactStringArray @($Item.HostConfig.CapDrop) @('ALL')
    Assert-ExactStringArray @($Item.HostConfig.SecurityOpt) @('no-new-privileges:true')
    Assert-ExactApplicationEnvironment $Item $Environment
}

function Remove-OwnedBaseCaptureContainer {
    $rows = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$baseCaptureContainer$", '--format', '{{.Names}}'))
    if ($rows.Count -eq 0) { return }
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne $baseCaptureContainer) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $item = Read-Container $baseCaptureContainer
    if ([string]$item.Name -cne "/$baseCaptureContainer" -or [string]$item.Image -cne $expectedAppImage -or
        [string]$item.Config.Labels.'estakada.scope' -cne 'core20-disposable-clone' -or
        [string]$item.Config.Labels.'estakada.run' -cne $runToken -or [string]$item.Config.Labels.'estakada.role' -cne 'base-capture') {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    Assert-ExactHelperHost $item $dbNetwork 805306368 1000000000 128 @{
        PYTHONDONTWRITEBYTECODE = '1'; PYTHONPATH = '/app'; DJANGO_SETTINGS_MODULE = 'config.settings.local_restore'
        ESTAKADA_LOCAL_RESTORE = '1'; ESTAKADA_APP_IMAGE_DIGEST = $expectedAppImage
        ESTAKADA_DJANGO_SECRET = 'core20-ephemeral-only'; ESTAKADA_ALLOWED_HOSTS = 'localhost,127.0.0.1,testserver'
        ESTAKADA_PUBLIC_ORIGIN = 'http://localhost:8000'; ESTAKADA_SEO_ROBOTS_PROFILE = 'deny-all'
        ESTAKADA_DB_NAME = $cloneDatabase; ESTAKADA_DB_USER = 'app_migrator'
        ESTAKADA_DB_PASSWORD_FILE = '/run/secrets/db-password'; ESTAKADA_DB_HOST = 'db'; ESTAKADA_DB_PORT = '5432'
        ESTAKADA_DB_SSLROOTCERT = '/run/secrets/database-ca'
    }
    Assert-ExactStringArray @($item.Config.Cmd) @('python','-B','/tools/rebuild7_generation.py','capture')
    Assert-ExactBindMounts $item @{
        '/app' = @{ source = (Join-Path $repo 'src'); rw = $false }
        '/project' = @{ source = $repo; rw = $false }
        '/tools/rebuild7_generation.py' = @{ source = (Join-Path $repo 'tools\rebuild7_generation.py'); rw = $false }
        '/output' = @{ source = $baseCapture; rw = $true }
        '/run/secrets/db-password' = @{ source = (Join-Path $private 'migrator-password'); rw = $false }
        '/run/secrets/database-ca' = @{ source = (Join-Path $private 'database-ca'); rw = $false }
    }
    $exactId = [string]$item.Id
    if ($exactId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    Invoke-Docker @('rm', '-f', $exactId) 30000 | Out-Null
    if (@(Invoke-Docker @('ps', '-a', '--filter', "name=^/$baseCaptureContainer$", '--format', '{{.Names}}')).Count -ne 0) {
        Fail-Core20 'CORE20_CLEANUP_UNCERTAIN'
    }
}

function Remove-OwnedSourceGuardContainer([string]$Name) {
    if ($Name -cne $sourceGuardPreContainer -and $Name -cne $sourceGuardPostContainer) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    if ($Name -notmatch '^nestakada-core20-source-(pre|post)-[0-9a-f]{32}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $rows = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
    if ($rows.Count -eq 0) { return }
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne $Name) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $item = Read-Container $Name
    $command = @($item.Config.Cmd)
    if ([string]$item.Name -cne "/$Name" -or [string]$item.Image -cne $expectedAppImage -or
        ![bool]$item.HostConfig.AutoRemove -or $command -notcontains '/tools/rebuild7_generation.py' -or $command[-1] -cne 'source-guard') {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    $exactId = [string]$item.Id
    if ($exactId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    Invoke-Docker @('rm', '-f', $exactId) 30000 | Out-Null
}

function Assert-OwnedCloneContainer([string]$Name, [string]$Role, [string]$Image, [string]$ExpectedId, [bool]$RequireExactName = $true) {
    $expectedNames = @{
        migrate = $cloneMigrationContainer; app = $cloneApp; ingress = $cloneIngress
    }
    if (!$expectedNames.ContainsKey($Role) -or $Name -cne $expectedNames[$Role] -or $ExpectedId -notmatch '^[0-9a-f]{64}$' -or
        $Name -notmatch '^nestakada-core20-(migrate|app|ingress)-[0-9a-f]{32}$') {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    $item = Read-Container $(if ($RequireExactName) { $Name } else { $ExpectedId })
    $expectedUser = if ($Role -eq 'ingress') { '101:101' } else { '10001:10001' }
    $expectedMemory = if ($Role -eq 'ingress') { 268435456L } else { 805306368L }
    $expectedNanoCpus = if ($Role -eq 'ingress') { 500000000L } else { 1000000000L }
    $expectedPids = if ($Role -eq 'ingress') { 64L } else { 128L }
    $expectedNetworkMode = if ($Role -eq 'ingress') { $previewNetwork } else { $dbNetwork }
    $expectedEntrypoint = if ($Role -eq 'ingress') { @('nginx') } else { @('python') }
    $expectedCommand = switch ($Role) {
        migrate { @('-B','/app/manage.py','migrate','service_requests','0001_initial','--noinput') }
        app { @('-B','/app/manage.py','runserver','0.0.0.0:8000','--noreload') }
        ingress { @('-g','daemon off;') }
    }
    $expectedMounts = switch ($Role) {
        migrate { @{ '/app' = (Join-Path $repo 'src'); '/run/secrets/db-password' = (Join-Path $private 'migrator-password'); '/run/secrets/database-ca' = (Join-Path $private 'database-ca') } }
        app { @{ '/app' = (Join-Path $repo 'src'); '/run/secrets/db-password' = (Join-Path $private 'migrator-password'); '/run/secrets/database-ca' = (Join-Path $private 'database-ca') } }
        ingress { @{
            '/etc/nginx/nginx.conf' = $cloneNginxConfig
            '/srv/public-media' = $clonePreviewMedia
            '/srv/static' = (Join-Path $repo 'src\modules\pages\static')
        } }
    }
    if ([string]$item.Id -cne $ExpectedId -or ($RequireExactName -and [string]$item.Name -cne "/$Name") -or [string]$item.Image -cne $Image -or
        [string]$item.Config.Labels.'estakada.scope' -cne 'core20-disposable-clone' -or
        [string]$item.Config.Labels.'estakada.run' -cne $runToken -or
        [string]$item.Config.Labels.'estakada.role' -cne $Role -or [string]$item.Config.User -cne $expectedUser -or
        (@($item.Config.Entrypoint) | ConvertTo-Json -Compress) -cne ($expectedEntrypoint | ConvertTo-Json -Compress) -or
        (@($item.Config.Cmd) | ConvertTo-Json -Compress) -cne ($expectedCommand | ConvertTo-Json -Compress) -or
        [string]$item.HostConfig.NetworkMode -cne $expectedNetworkMode -or ![bool]$item.HostConfig.ReadonlyRootfs -or
        [string]$item.HostConfig.RestartPolicy.Name -cne 'no' -or @($item.HostConfig.CapDrop).Count -ne 1 -or
        [string]$item.HostConfig.CapDrop[0] -cne 'ALL' -or @($item.HostConfig.SecurityOpt).Count -ne 1 -or
        [string]$item.HostConfig.SecurityOpt[0] -cne 'no-new-privileges:true' -or [long]$item.HostConfig.Memory -ne $expectedMemory -or
        [long]$item.HostConfig.NanoCpus -ne $expectedNanoCpus -or [long]$item.HostConfig.PidsLimit -ne $expectedPids -or
        @($item.Mounts).Count -ne $expectedMounts.Count) {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    foreach ($mount in @($item.Mounts)) {
        if (!$expectedMounts.ContainsKey([string]$mount.Destination) -or [bool]$mount.RW -or [string]$mount.Type -cne 'bind' -or
            ![string]::Equals([IO.Path]::GetFullPath([string]$mount.Source), [IO.Path]::GetFullPath([string]$expectedMounts[[string]$mount.Destination]), [StringComparison]::OrdinalIgnoreCase)) {
            Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
        }
    }
    $ports = @($item.HostConfig.PortBindings.PSObject.Properties)
    if (($Role -eq 'ingress' -and ($ports.Count -ne 1 -or $ports[0].Name -cne '8080/tcp' -or @($ports[0].Value).Count -ne 1 -or
        [string]$ports[0].Value[0].HostIp -cne '127.0.0.1' -or [string]$ports[0].Value[0].HostPort -cne '18085')) -or
        ($Role -ne 'ingress' -and $ports.Count -ne 0)) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    return $item
}

function Remove-OwnedCloneContainer([string]$Name, [string]$Role, [string]$Image, [string]$ExpectedId) {
    if ($ExpectedId -ne '') {
        $idRows = @(Invoke-Docker @('ps', '-a', '--no-trunc', '--filter', "id=$ExpectedId", '--format', '{{.ID}}'))
        if ($idRows.Count -eq 0) {
            if (@(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}')).Count -ne 0) {
                Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
            }
            return
        }
        if ($idRows.Count -ne 1 -or [string]$idRows[0] -cne $ExpectedId) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
        Assert-OwnedCloneContainer $Name $Role $Image $ExpectedId $false | Out-Null
    } else {
        $rows = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
        if ($rows.Count -eq 0) { return }
        if ($rows.Count -ne 1 -or [string]$rows[0] -cne $Name) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
        $candidate = Read-Container $Name
        $ExpectedId = [string]$candidate.Id
        if ($ExpectedId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
        Assert-OwnedCloneContainer $Name $Role $Image $ExpectedId | Out-Null
    }
    Invoke-Docker @('rm', '-f', $ExpectedId) 30000 | Out-Null
    $remainingByName = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
    $remainingById = @(Invoke-Docker @('ps', '-a', '--no-trunc', '--filter', "id=$ExpectedId", '--format', '{{.ID}}'))
    if ($remainingByName.Count -ne 0 -or $remainingById.Count -ne 0) {
        Fail-Core20 'CORE20_CLEANUP_UNCERTAIN'
    }
}

function Invoke-Capture([string]$Name, [string]$OutputPath, [string]$Database = $sourceDatabase) {
    if ($Database -cne $sourceDatabase -and $Database -cne $cloneDatabase) { Fail-Core20 'CORE20_DATABASE_SCOPE_INVALID' }
    $args = @('run', '--rm', '--name', $Name)
    if ($Name -ceq $baseCaptureContainer) {
        if (!$OwnerProjectionEvidenceRecapture -or $OutputPath -cne $baseCapture -or $Database -cne $cloneDatabase) {
            Fail-Core20 'CORE20_CAPTURE_SCOPE_INVALID'
        }
        $args += @('--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=base-capture')
    }
    $args += @(
        '--network', $dbNetwork,
        '--read-only', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
        '--memory', '768m', '--cpus', '1.0', '--pids-limit', '128',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/app',
        '--env', 'DJANGO_SETTINGS_MODULE=config.settings.local_restore', '--env', 'ESTAKADA_LOCAL_RESTORE=1',
        '--env', "ESTAKADA_APP_IMAGE_DIGEST=$expectedAppImage", '--env', 'ESTAKADA_DJANGO_SECRET=core20-ephemeral-only',
        '--env', 'ESTAKADA_ALLOWED_HOSTS=localhost,127.0.0.1,testserver',
        '--env', 'ESTAKADA_PUBLIC_ORIGIN=http://localhost:8000', '--env', 'ESTAKADA_SEO_ROBOTS_PROFILE=deny-all',
        '--env', "ESTAKADA_DB_NAME=$Database", '--env', 'ESTAKADA_DB_USER=app_migrator',
        '--env', 'ESTAKADA_DB_PASSWORD_FILE=/run/secrets/db-password', '--env', 'ESTAKADA_DB_HOST=db',
        '--env', 'ESTAKADA_DB_PORT=5432', '--env', 'ESTAKADA_DB_SSLROOTCERT=/run/secrets/database-ca',
        '--mount', "type=bind,source=$repo\src,target=/app,readonly",
        '--mount', "type=bind,source=$repo,target=/project,readonly",
        '--mount', "type=bind,source=$repo\tools\rebuild7_generation.py,target=/tools/rebuild7_generation.py,readonly",
        '--mount', "type=bind,source=$OutputPath,target=/output",
        '--mount', "type=bind,source=$private\migrator-password,target=/run/secrets/db-password,readonly",
        '--mount', "type=bind,source=$private\database-ca,target=/run/secrets/database-ca,readonly",
        $expectedAppImage, 'python', '-B', '/tools/rebuild7_generation.py', 'capture'
    )
    $lines = @(Invoke-Docker $args 300000)
    if ($lines.Count -ne 1 -or [string]$lines[0] -notmatch '^R7_GENERATION_CAPTURE_OK ') { Fail-Core20 'CORE20_PROJECTION_FAILED' }
    $projection = [ordered]@{}
    foreach ($filename in @('release-manifest.json', 'capture-facts.json', 'media-inventory.json')) {
        $path = Join-Path $OutputPath $filename
        $item = Get-Item -Force -LiteralPath $path
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { Fail-Core20 }
        $projection[$filename] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $projection
}

function Invoke-SourceGuard([string]$Name, [string]$OutputPath) {
    $args = @(
        'run', '--rm', '--name', $Name, '--network', $dbNetwork,
        '--read-only', '--user', '10001:10001', '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--memory', '768m', '--cpus', '1.0', '--pids-limit', '128',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/app', '--env', 'DJANGO_SETTINGS_MODULE=config.settings.local_restore',
        '--env', 'ESTAKADA_LOCAL_RESTORE=1', '--env', "ESTAKADA_APP_IMAGE_DIGEST=$expectedAppImage",
        '--env', 'ESTAKADA_DJANGO_SECRET=core20-ephemeral-only', '--env', 'ESTAKADA_ALLOWED_HOSTS=localhost,127.0.0.1,testserver',
        '--env', 'ESTAKADA_PUBLIC_ORIGIN=http://localhost:8000', '--env', 'ESTAKADA_SEO_ROBOTS_PROFILE=deny-all',
        '--env', "ESTAKADA_DB_NAME=$sourceDatabase", '--env', 'ESTAKADA_DB_USER=app_migrator', '--env', 'ESTAKADA_DB_PASSWORD_FILE=/run/secrets/db-password',
        '--env', 'ESTAKADA_DB_HOST=db', '--env', 'ESTAKADA_DB_PORT=5432', '--env', 'ESTAKADA_DB_SSLROOTCERT=/run/secrets/database-ca',
        '--mount', "type=bind,source=$repo\src,target=/app,readonly", '--mount', "type=bind,source=$repo,target=/project,readonly",
        '--mount', "type=bind,source=$repo\tools\rebuild7_generation.py,target=/tools/rebuild7_generation.py,readonly",
        '--mount', "type=bind,source=$OutputPath,target=/output", '--mount', "type=bind,source=$private\migrator-password,target=/run/secrets/db-password,readonly",
        '--mount', "type=bind,source=$private\database-ca,target=/run/secrets/database-ca,readonly",
        $expectedAppImage, 'python', '-B', '/tools/rebuild7_generation.py', 'source-guard'
    )
    $lines = @(Invoke-Docker $args 300000)
    if ($lines.Count -ne 1 -or [string]$lines[0] -cne 'R7_GENERATION_SOURCE_GUARD_OK') { Fail-Core20 'CORE20_SOURCE_GUARD_FAILED' }
    $path = Join-Path $OutputPath 'source-guard.json'
    Assert-RegularFile $path
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Invoke-CloneMediaProjection {
    $common = @(
        '--network', 'none', '--read-only', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
        '--memory', '768m', '--cpus', '1.0', '--pids-limit', '64',
        '--env', 'PYTHONDONTWRITEBYTECODE=1',
        '--mount', "type=bind,source=$mediaTool,target=/tools/rebuild7_media.py,readonly"
    )
    $packArgs = @(
        'run', '--rm', '--name', $mediaPackContainer,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=media-pack'
    ) + $common + @(
        '--mount', "type=bind,source=$sourceMedia,target=/media-source,readonly",
        '--mount', "type=bind,source=$baseCapture,target=/authority,readonly",
        '--mount', "type=bind,source=$baseCapture,target=/output",
        $expectedAppImage, 'python', '-B', '/tools/rebuild7_media.py', 'pack'
    )
    $pack = @(Invoke-Docker $packArgs 300000)
    if ($pack.Count -ne 1 -or [string]$pack[0] -cne 'R7_MEDIA_PACK_OK files=265 bytes=48667032') {
        Fail-Core20 'CORE20_MEDIA_PROJECTION_FAILED'
    }
    $restoreArgs = @(
        'run', '--rm', '--name', $mediaRestoreContainer,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=media-restore'
    ) + $common + @(
        '--mount', "type=bind,source=$baseCapture,target=/authority,readonly",
        '--mount', "type=bind,source=$cloneMedia,target=/restore-media",
        $expectedAppImage, 'python', '-B', '/tools/rebuild7_media.py', 'verify'
    )
    $restore = @(Invoke-Docker $restoreArgs 300000)
    if ($restore.Count -ne 1 -or [string]$restore[0] -cne 'R7_MEDIA_RESTORE_OK files=265 bytes=48667032') {
        Fail-Core20 'CORE20_MEDIA_PROJECTION_FAILED'
    }
}

function Invoke-OwnerProjection([ValidateSet('probe','apply','verify','postverify')][string]$Mode) {
    $toolMode = if ($Mode -ceq 'postverify') { 'verify' } else { $Mode }
    $name = switch ($Mode) {
        probe { $ownerProjectionProbeContainer }
        apply { $ownerProjectionApplyContainer }
        verify { $ownerProjectionVerifyContainer }
        postverify { $ownerProjectionPostVerifyContainer }
    }
    $authority = if ($Mode -ceq 'probe') { $ownerProjectionProbeAuthority } else { $ownerProjectionAuthority }
    $authorityMount = "type=bind,source=$authority,target=/projection-authority"
    $mediaMount = "type=bind,source=$cloneMedia,target=/restore-media"
    if ($Mode -in @('verify','postverify')) { $authorityMount += ',readonly' }
    if ($Mode -in @('probe','verify','postverify')) { $mediaMount += ',readonly' }
    $args = @(
        'run', '--rm', '--name', $name,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', "estakada.role=owner-projection-$Mode",
        '--network', $dbNetwork, '--read-only', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
        '--memory', '768m', '--cpus', '1.0', '--pids-limit', '128',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/app',
        '--env', 'DJANGO_SETTINGS_MODULE=config.settings.local_restore', '--env', 'ESTAKADA_LOCAL_RESTORE=1',
        '--env', 'ESTAKADA_DJANGO_SECRET=core20-owner-projection-ephemeral-only',
        '--env', 'ESTAKADA_ALLOWED_HOSTS=localhost,127.0.0.1,testserver',
        '--env', 'ESTAKADA_PUBLIC_ORIGIN=http://127.0.0.1:18085', '--env', 'ESTAKADA_SEO_ROBOTS_PROFILE=deny-all',
        '--env', "ESTAKADA_DB_NAME=$cloneDatabase", '--env', 'ESTAKADA_DB_USER=app_migrator',
        '--env', 'ESTAKADA_DB_PASSWORD_FILE=/run/secrets/db-password', '--env', 'ESTAKADA_DB_HOST=db',
        '--env', 'ESTAKADA_DB_PORT=5432', '--env', 'ESTAKADA_DB_SSLROOTCERT=/run/secrets/database-ca',
        '--mount', "type=bind,source=$repo\src,target=/app,readonly",
        '--mount', "type=bind,source=$serviceMediaSource,target=/source-authority/media/design-concepts/services-v4,readonly",
        '--mount', "type=bind,source=$ownerProjectionTool,target=/tools/rebuild7_owner_preview_projection.py,readonly",
        '--mount', "type=bind,source=$baseCapture,target=/base-authority,readonly",
        '--mount', $authorityMount, '--mount', $mediaMount,
        '--mount', "type=bind,source=$private\migrator-password,target=/run/secrets/db-password,readonly",
        '--mount', "type=bind,source=$private\database-ca,target=/run/secrets/database-ca,readonly"
    )
    if ($Mode -in @('probe','apply')) { $args += @('--env', 'ESTAKADA_RESTORE_VERIFY_WRITE=1') }
    $args += @($expectedAppImage, 'python', '-B', '/tools/rebuild7_owner_preview_projection.py', $toolMode)
    $result = @(Invoke-Docker $args 300000)
    if ($Mode -ceq 'probe') {
        if ($result.Count -ne 1 -or [string]$result[0] -cne 'R7_OWNER_PROJECTION_PROBE_OK cases=transaction-map019-history-rollback') {
            Fail-Core20 'CORE20_OWNER_PROJECTION_FAILED'
        }
        return [ordered]@{ probe = 'PASS' }
    }
    $pattern = "^R7_OWNER_PROJECTION_$($toolMode.ToUpperInvariant())_OK assets=61 files=61 usages=60 site_logos=1 media_files=(?<files>[1-9][0-9]*) media_bytes=(?<bytes>[1-9][0-9]*) media_sha256=(?<sha>[0-9a-f]{64})$"
    $match = if ($result.Count -eq 1) { [regex]::Match([string]$result[0], $pattern) } else { $null }
    if ($null -eq $match -or !$match.Success -or [int]$match.Groups['files'].Value -ne 326 -or [long]$match.Groups['bytes'].Value -ne 59529195) {
        Fail-Core20 'CORE20_OWNER_PROJECTION_FAILED'
    }
    return [ordered]@{
        files = [int]$match.Groups['files'].Value
        bytes = [long]$match.Groups['bytes'].Value
        sha256 = [string]$match.Groups['sha'].Value
    }
}

function Remove-OwnedEphemeralHelper([string]$Name, [string]$Role, [string]$ToolPath, [string]$Mode) {
    $roleAuthority = @{
        'media-pack' = @($mediaPackContainer, '/tools/rebuild7_media.py', 'pack')
        'media-restore' = @($mediaRestoreContainer, '/tools/rebuild7_media.py', 'verify')
        'owner-projection-probe' = @($ownerProjectionProbeContainer, '/tools/rebuild7_owner_preview_projection.py', 'probe')
        'owner-projection-apply' = @($ownerProjectionApplyContainer, '/tools/rebuild7_owner_preview_projection.py', 'apply')
        'owner-projection-verify' = @($ownerProjectionVerifyContainer, '/tools/rebuild7_owner_preview_projection.py', 'verify')
        'owner-projection-postverify' = @($ownerProjectionPostVerifyContainer, '/tools/rebuild7_owner_preview_projection.py', 'verify')
    }
    if (!$roleAuthority.ContainsKey($Role) -or $Name -cne $roleAuthority[$Role][0] -or
        $ToolPath -cne $roleAuthority[$Role][1] -or $Mode -cne $roleAuthority[$Role][2]) {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    $rows = @(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}'))
    if ($rows.Count -eq 0) { return }
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne $Name) { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    $item = Read-Container $Name
    if ([string]$item.Name -cne "/$Name" -or [string]$item.Image -cne $expectedAppImage -or
        [string]$item.Config.Labels.'estakada.scope' -cne 'core20-disposable-clone' -or
        [string]$item.Config.Labels.'estakada.run' -cne $runToken -or [string]$item.Config.Labels.'estakada.role' -cne $Role -or
        ($Role.StartsWith('media-') -and $ToolPath -cne '/tools/rebuild7_media.py') -or
        ($Role.StartsWith('owner-projection-') -and $ToolPath -cne '/tools/rebuild7_owner_preview_projection.py')) {
        Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID'
    }
    $networkMode = if ($Role.StartsWith('media-')) { 'none' } else { $dbNetwork }
    $pidsLimit = if ($Role.StartsWith('media-')) { 64L } else { 128L }
    $expectedEnvironment = if ($Role.StartsWith('media-')) {
        @{ PYTHONDONTWRITEBYTECODE = '1' }
    } else {
        $value = @{
            PYTHONDONTWRITEBYTECODE = '1'; PYTHONPATH = '/app'; DJANGO_SETTINGS_MODULE = 'config.settings.local_restore'
            ESTAKADA_LOCAL_RESTORE = '1'; ESTAKADA_DJANGO_SECRET = 'core20-owner-projection-ephemeral-only'
            ESTAKADA_ALLOWED_HOSTS = 'localhost,127.0.0.1,testserver'; ESTAKADA_PUBLIC_ORIGIN = 'http://127.0.0.1:18085'
            ESTAKADA_SEO_ROBOTS_PROFILE = 'deny-all'; ESTAKADA_DB_NAME = $cloneDatabase; ESTAKADA_DB_USER = 'app_migrator'
            ESTAKADA_DB_PASSWORD_FILE = '/run/secrets/db-password'; ESTAKADA_DB_HOST = 'db'; ESTAKADA_DB_PORT = '5432'
            ESTAKADA_DB_SSLROOTCERT = '/run/secrets/database-ca'
        }
        if ($Role -in @('owner-projection-probe','owner-projection-apply')) { $value.ESTAKADA_RESTORE_VERIFY_WRITE = '1' }
        $value
    }
    Assert-ExactHelperHost $item $networkMode 805306368 1000000000 $pidsLimit $expectedEnvironment
    Assert-ExactStringArray @($item.Config.Cmd) @('python','-B',$ToolPath,$Mode)
    $expectedMounts = switch ($Role) {
        'media-pack' { @{
            '/tools/rebuild7_media.py' = @{ source = $mediaTool; rw = $false }
            '/media-source' = @{ source = $sourceMedia; rw = $false }
            '/authority' = @{ source = $baseCapture; rw = $false }
            '/output' = @{ source = $baseCapture; rw = $true }
        } }
        'media-restore' { @{
            '/tools/rebuild7_media.py' = @{ source = $mediaTool; rw = $false }
            '/authority' = @{ source = $baseCapture; rw = $false }
            '/restore-media' = @{ source = $cloneMedia; rw = $true }
        } }
        default {
            $projectionAuthoritySource = if ($Role -ceq 'owner-projection-probe') { $ownerProjectionProbeAuthority } else { $ownerProjectionAuthority }
            $projectionAuthorityRw = $Role -in @('owner-projection-probe','owner-projection-apply')
            $mediaRw = $Role -ceq 'owner-projection-apply'
            @{
                '/app' = @{ source = (Join-Path $repo 'src'); rw = $false }
                '/source-authority/media/design-concepts/services-v4' = @{ source = $serviceMediaSource; rw = $false }
                '/tools/rebuild7_owner_preview_projection.py' = @{ source = $ownerProjectionTool; rw = $false }
                '/base-authority' = @{ source = $baseCapture; rw = $false }
                '/projection-authority' = @{ source = $projectionAuthoritySource; rw = $projectionAuthorityRw }
                '/restore-media' = @{ source = $cloneMedia; rw = $mediaRw }
                '/run/secrets/db-password' = @{ source = (Join-Path $private 'migrator-password'); rw = $false }
                '/run/secrets/database-ca' = @{ source = (Join-Path $private 'database-ca'); rw = $false }
            }
        }
    }
    Assert-ExactBindMounts $item $expectedMounts
    $exactId = [string]$item.Id
    if ($exactId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    Invoke-Docker @('rm', '-f', $exactId) 30000 | Out-Null
    if (@(Invoke-Docker @('ps', '-a', '--filter', "name=^/$Name$", '--format', '{{.Names}}')).Count -ne 0) {
        Fail-Core20 'CORE20_CLEANUP_UNCERTAIN'
    }
}

function Get-CloneDatabaseCount {
    $rows = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c',
        "SELECT count(*) FROM pg_database WHERE datname='$cloneDatabase'"
    ))
    if ($rows.Count -ne 1 -or ([string]$rows[0]).Trim() -notmatch '^[01]$') { Fail-Core20 'CORE20_CLONE_DATABASE_UNCERTAIN' }
    return [int]([string]$rows[0]).Trim()
}

function Assert-CloneDatabaseAbsent {
    if ((Get-CloneDatabaseCount) -ne 0) { Fail-Core20 'CORE20_CLONE_DATABASE_COLLISION' }
}

function Assert-CloneDatabaseOwned {
    $identityRows = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c',
        "SELECT oid::text || '|' || pg_get_userbyid(datdba) || '|' || COALESCE(shobj_description(oid,'pg_database'),'') FROM pg_database WHERE datname='$cloneDatabase'"
    ))
    if ($identityRows.Count -ne 1 -or [string]$identityRows[0] -notmatch '^(?<oid>[1-9][0-9]*)\|app_migrator\|estakada-core20-disposable-clone:[0-9a-f]{32}$' -or
        [string]$identityRows[0] -cne "$cloneDatabaseOid|app_migrator|estakada-core20-disposable-clone:$runToken") {
        Fail-Core20 'CORE20_CLONE_DATABASE_IDENTITY_INVALID'
    }
}

function Assert-CloneDatabaseAcl {
    $sql = "WITH acl AS (SELECT x.* FROM pg_database d CROSS JOIN LATERAL aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) x WHERE d.datname='$cloneDatabase') SELECT count(*)::text || '|' || count(*) FILTER (WHERE grantee=(SELECT oid FROM pg_roles WHERE rolname='app_migrator'))::text || '|' || count(*) FILTER (WHERE grantee<>(SELECT oid FROM pg_roles WHERE rolname='app_migrator'))::text || '|' || string_agg(privilege_type,',' ORDER BY privilege_type) || '|' || count(*) FILTER (WHERE NOT is_grantable)::text FROM acl;"
    $rows = @(Invoke-Docker @('exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c', $sql))
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne '3|3|0|CONNECT,CREATE,TEMPORARY|3') { Fail-Core20 'CORE20_CLONE_DATABASE_ACL_INVALID' }
}

function Remove-DisposableCloneDatabase {
    if (!$cloneDatabaseCreated) { return }
    if ($cloneDatabase -notmatch '^estakada_core20_[0-9a-f]{32}$') { Fail-Core20 'CORE20_CLEANUP_SCOPE_INVALID' }
    Wait-ZeroClients $cloneDatabase
    Assert-CloneDatabaseOwned
    Assert-CloneDatabaseAcl
    Invoke-Docker @('exec', '--user', 'postgres', $dbContainer, 'dropdb', '--if-exists', $cloneDatabase) 60000 | Out-Null
    Assert-CloneDatabaseAbsent
    $script:cloneDatabaseCreated = $false
    $script:cloneDatabaseOid = ''
}

function New-DisposableCloneDatabase {
    if (!$disposableCloneRequested -or $cloneDatabase -notmatch '^estakada_core20_[0-9a-f]{32}$') { Fail-Core20 'CORE20_DATABASE_SCOPE_INVALID' }
    Assert-ZeroClients $sourceDatabase
    Assert-CloneDatabaseAbsent
    Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'createdb', '--owner=app_migrator',
        "--template=$sourceDatabase", $cloneDatabase
    ) 300000 | Out-Null
    $script:cloneDatabaseCreated = $true
    Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-AtX', '-c',
        "COMMENT ON DATABASE $cloneDatabase IS 'estakada-core20-disposable-clone:$runToken'; REVOKE CONNECT,TEMPORARY ON DATABASE $cloneDatabase FROM PUBLIC; GRANT CONNECT,TEMPORARY ON DATABASE $cloneDatabase TO app_migrator"
    ) 30000 | Out-Null
    $identityRows = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', 'postgres', '-AtX', '-c',
        "SELECT oid::text || '|' || pg_get_userbyid(datdba) || '|' || COALESCE(shobj_description(oid,'pg_database'),'') FROM pg_database WHERE datname='$cloneDatabase'"
    ))
    if ($identityRows.Count -ne 1 -or [string]$identityRows[0] -notmatch '^(?<oid>[1-9][0-9]*)\|app_migrator\|estakada-core20-disposable-clone:[0-9a-f]{32}$') {
        Fail-Core20 'CORE20_CLONE_DATABASE_IDENTITY_INVALID'
    }
    $script:cloneDatabaseOid = $Matches.oid
    Assert-CloneDatabaseOwned
    Assert-CloneDatabaseAcl
}

function Invoke-CloneMigration {
    $args = @(
        'create', '--name', $cloneMigrationContainer,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=migrate',
        '--network', $dbNetwork, '--read-only', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges:true', '--memory', '768m', '--cpus', '1.0', '--pids-limit', '128',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/app', '--env', 'DJANGO_SETTINGS_MODULE=config.settings.local_restore',
        '--env', 'ESTAKADA_LOCAL_RESTORE=1', '--env', 'ESTAKADA_RESTORE_VERIFY_WRITE=1',
        '--env', 'ESTAKADA_DJANGO_SECRET=core20-ephemeral-only', '--env', 'ESTAKADA_ALLOWED_HOSTS=localhost,127.0.0.1,testserver',
        '--env', 'ESTAKADA_PUBLIC_ORIGIN=http://localhost:8000', '--env', 'ESTAKADA_SEO_ROBOTS_PROFILE=deny-all',
        '--env', "ESTAKADA_DB_NAME=$cloneDatabase", '--env', 'ESTAKADA_DB_USER=app_migrator', '--env', 'ESTAKADA_DB_PASSWORD_FILE=/run/secrets/db-password',
        '--env', 'ESTAKADA_DB_HOST=db', '--env', 'ESTAKADA_DB_PORT=5432', '--env', 'ESTAKADA_DB_SSLROOTCERT=/run/secrets/database-ca',
        '--mount', "type=bind,source=$repo\src,target=/app,readonly", '--mount', "type=bind,source=$private\migrator-password,target=/run/secrets/db-password,readonly",
        '--mount', "type=bind,source=$private\database-ca,target=/run/secrets/database-ca,readonly", '--entrypoint', 'python',
        $expectedAppImage, '-B', '/app/manage.py', 'migrate', 'service_requests', '0001_initial', '--noinput'
    )
    $ids = @(Invoke-Docker $args 60000)
    if ($ids.Count -ne 1 -or [string]$ids[0] -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLONE_CONTAINER_CREATE_FAILED' }
    $script:cloneMigrationId = [string]$ids[0]
    Assert-OwnedCloneContainer $cloneMigrationContainer 'migrate' $expectedAppImage $cloneMigrationId | Out-Null
    Invoke-Docker @('start', '--attach', $cloneMigrationId) 300000 | Out-Null
    $after = Assert-OwnedCloneContainer $cloneMigrationContainer 'migrate' $expectedAppImage $cloneMigrationId
    if ([int]$after.State.ExitCode -ne 0 -or [bool]$after.State.Running) { Fail-Core20 'CORE20_CLONE_MIGRATION_FAILED' }
    Remove-OwnedCloneContainer $cloneMigrationContainer 'migrate' $expectedAppImage $cloneMigrationId
    $script:cloneMigrationId = ''
}

function Assert-CloneMigrationState {
    $sql = "SELECT (SELECT count(*) FROM app.django_migrations WHERE app='service_requests' AND name='0001_initial')::text || '|' || (to_regclass('app.service_requests_servicerequest') IS NOT NULL)::int::text || '|' || (to_regclass('app.service_requests_servicerequestdeletionprojection') IS NOT NULL)::int::text || '|' || (SELECT count(*) FROM app.service_requests_servicerequest)::text || '|' || (SELECT count(*) FROM app.service_requests_servicerequestdeletionprojection)::text;"
    $rows = @(Invoke-Docker @(
        'exec', '--user', 'postgres', $dbContainer, 'psql', '-d', $cloneDatabase, '-AtX', '-c', $sql
    ))
    if ($rows.Count -ne 1 -or [string]$rows[0] -cne '1|1|1|0|0') {
        Fail-Core20 'CORE20_CLONE_MIGRATION_INVALID'
    }
}

function Wait-CloneAppReadiness([int]$TimeoutSeconds = 90) {
    $probeCode = @'
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None
status = 0
try:
    response = build_opener(NoRedirect).open(Request("http://127.0.0.1:8000/", headers={"X-Estakada-Request-Target": "/"}), timeout=2)
    status = int(response.status)
except HTTPError as error:
    status = int(error.code)
except Exception:
    status = 0
print(f"CORE20_APP_STATUS_{status:03d}")
'@
    $deadline = New-MonotonicDeadline ($TimeoutSeconds * 1000)
    $lastStatus = '000'
    while ((Get-MonotonicRemainingMilliseconds $deadline) -gt 0) {
        try {
            $lines = @(Invoke-Docker @('exec', $cloneAppId, 'python', '-B', '-c', $probeCode) 5000)
            if ($lines.Count -eq 1 -and [string]$lines[0] -match '^CORE20_APP_STATUS_(?<status>(?:000|[1-5][0-9]{2}))$') {
                $lastStatus = $Matches.status
                if ($lastStatus -ceq '200') { return }
            }
        } catch { $lastStatus = '000' }
        $remainingMs = Get-MonotonicRemainingMilliseconds $deadline
        if ($remainingMs -gt 0) { Start-Sleep -Milliseconds ([Math]::Min(250, $remainingMs)) }
    }
    Fail-Core20 "CORE20_APP_READINESS_STATUS_$lastStatus"
}

function Start-ClonePreview {
    $canonicalNginx = Join-Path $repo 'environment\rebuild5-preview\nginx.conf'
    Assert-PinnedFile $canonicalNginx 'eb12141e24120c19d869850fef4c656a5abee3a48390fa924bcced19686b29ad'
    $nginxText = [IO.File]::ReadAllText($canonicalNginx, [Text.Encoding]::UTF8)
    $needle = 'proxy_pass http://app:8000;'
    if ([regex]::Matches($nginxText, [regex]::Escape($needle)).Count -ne 1) { Fail-Core20 'CORE20_INGRESS_CONFIG_INVALID' }
    $nginxText = $nginxText.Replace($needle, "proxy_pass http://$cloneAppAlias`:8000;")
    if (Test-Path -LiteralPath $cloneNginxConfig) { Fail-Core20 'CORE20_INGRESS_CONFIG_INVALID' }
    [IO.File]::WriteAllText($cloneNginxConfig, $nginxText, [Text.UTF8Encoding]::new($false))
    Assert-RegularFile $cloneNginxConfig
    $script:cloneNginxConfigSha = (Get-FileHash -LiteralPath $cloneNginxConfig -Algorithm SHA256).Hash.ToLowerInvariant()

    $appArgs = @(
        'create', '--name', $cloneApp,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=app',
        '--network', $dbNetwork, '--network-alias', $cloneAppAlias, '--read-only', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=1777', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges:true', '--memory', '768m', '--cpus', '1.0', '--pids-limit', '128',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/app', '--env', 'DJANGO_SETTINGS_MODULE=config.settings.local_restore',
        '--env', 'ESTAKADA_LOCAL_RESTORE=1', '--env', 'ESTAKADA_DJANGO_SECRET=core20-ephemeral-only',
        '--env', 'ESTAKADA_ALLOWED_HOSTS=localhost,127.0.0.1,testserver', '--env', 'ESTAKADA_PUBLIC_ORIGIN=http://127.0.0.1:18085',
        '--env', 'ESTAKADA_SEO_ROBOTS_PROFILE=deny-all', '--env', "ESTAKADA_DB_NAME=$cloneDatabase", '--env', 'ESTAKADA_DB_USER=app_migrator',
        '--env', 'ESTAKADA_DB_PASSWORD_FILE=/run/secrets/db-password', '--env', 'ESTAKADA_DB_HOST=db', '--env', 'ESTAKADA_DB_PORT=5432',
        '--env', 'ESTAKADA_DB_SSLROOTCERT=/run/secrets/database-ca', '--mount', "type=bind,source=$repo\src,target=/app,readonly",
        '--mount', "type=bind,source=$private\migrator-password,target=/run/secrets/db-password,readonly",
        '--mount', "type=bind,source=$private\database-ca,target=/run/secrets/database-ca,readonly", '--entrypoint', 'python',
        $expectedAppImage, '-B', '/app/manage.py', 'runserver', '0.0.0.0:8000', '--noreload'
    )
    $appIds = @(Invoke-Docker $appArgs 60000)
    if ($appIds.Count -ne 1 -or [string]$appIds[0] -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLONE_CONTAINER_CREATE_FAILED' }
    $script:cloneAppId = [string]$appIds[0]
    Assert-OwnedCloneContainer $cloneApp 'app' $expectedAppImage $cloneAppId | Out-Null
    Invoke-Docker @('start', $cloneAppId) 30000 | Out-Null
    $script:cloneAppStarted = $true
    Wait-CloneAppReadiness
    New-PreviewNetwork

    if ($OwnerProjectionEvidenceRecapture) { Assert-Contained $staging $clonePreviewMedia $true }
    else { Assert-Contained $repo $clonePreviewMedia $true }
    $staticSource = Join-Path $repo 'src\modules\pages\static'
    Assert-Contained $repo $staticSource $true
    Assert-PlainDirectory $staticSource
    $ingressArgs = @(
        'create', '--name', $cloneIngress,
        '--label', 'estakada.scope=core20-disposable-clone', '--label', "estakada.run=$runToken", '--label', 'estakada.role=ingress',
        '--network', $previewNetwork, '--read-only', '--user', '101:101', '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=32m,uid=101,gid=101,mode=1777',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--memory', '256m', '--cpus', '0.5', '--pids-limit', '64',
        '--publish', '127.0.0.1:18085:8080', '--mount', "type=bind,source=$cloneNginxConfig,target=/etc/nginx/nginx.conf,readonly",
        '--mount', "type=bind,source=$clonePreviewMedia,target=/srv/public-media,readonly",
        '--mount', "type=bind,source=$staticSource,target=/srv/static,readonly", '--entrypoint', 'nginx',
        $expectedIngressImage, '-g', 'daemon off;'
    )
    $ingressIds = @(Invoke-Docker $ingressArgs 60000)
    if ($ingressIds.Count -ne 1 -or [string]$ingressIds[0] -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_CLONE_CONTAINER_CREATE_FAILED' }
    $script:cloneIngressId = [string]$ingressIds[0]
    Assert-OwnedCloneContainer $cloneIngress 'ingress' $expectedIngressImage $cloneIngressId | Out-Null
    if ($dbNetworkId -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_NETWORK_INVALID' }
    Invoke-Docker @('network','connect',$dbNetworkId,$cloneIngressId) 30000 | Out-Null
    Invoke-Docker @('start', $cloneIngressId) 30000 | Out-Null
    $script:cloneIngressStarted = $true
}

function Assert-ClonePreviewBoundary {
    $app = Assert-OwnedCloneContainer $cloneApp 'app' $expectedAppImage $cloneAppId
    $ingress = Assert-OwnedCloneContainer $cloneIngress 'ingress' $expectedIngressImage $cloneIngressId
    if ((Get-FileHash -LiteralPath $cloneNginxConfig -Algorithm SHA256).Hash.ToLowerInvariant() -cne $cloneNginxConfigSha) {
        Fail-Core20 'CORE20_INGRESS_CONFIG_INVALID'
    }
    foreach ($tuple in @(@($app, $cloneApp, $expectedAppImage, 'app'), @($ingress, $cloneIngress, $expectedIngressImage, 'ingress'))) {
        $item = $tuple[0]
        if ([string]$item.Name -cne "/$($tuple[1])" -or [string]$item.Image -cne $tuple[2] -or ![bool]$item.State.Running -or
            ![bool]$item.HostConfig.ReadonlyRootfs -or [string]$item.HostConfig.RestartPolicy.Name -cne 'no' -or
            @($item.HostConfig.CapDrop).Count -ne 1 -or [string]$item.HostConfig.CapDrop[0] -cne 'ALL' -or
            @($item.HostConfig.SecurityOpt).Count -ne 1 -or [string]$item.HostConfig.SecurityOpt[0] -cne 'no-new-privileges:true' -or
            [string]$item.Config.Labels.'estakada.scope' -cne 'core20-disposable-clone' -or
            [string]$item.Config.Labels.'estakada.run' -cne $runToken -or [string]$item.Config.Labels.'estakada.role' -cne $tuple[3] -or
            $item.NetworkSettings.Networks.PSObject.Properties.Name -notcontains $dbNetwork) {
            Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID'
        }
    }
    if (@($app.NetworkSettings.Networks.PSObject.Properties).Count -ne 1 -or
        @($ingress.NetworkSettings.Networks.PSObject.Properties).Count -ne 2 -or
        $ingress.NetworkSettings.Networks.PSObject.Properties.Name -notcontains $previewNetwork) {
        Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID'
    }
    $appNetwork = $app.NetworkSettings.Networks.PSObject.Properties[$dbNetwork].Value
    if (@($appNetwork.Aliases | Where-Object { [string]$_ -ceq $cloneAppAlias }).Count -ne 1) { Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID' }
    $network = Assert-PreviewNetwork 1
    $member = @($network.Containers.PSObject.Properties)[0]
    if ([string]$member.Name -cne $cloneIngressId -or [string]$member.Value.Name -cne $cloneIngress) { Fail-Core20 'CORE20_PREVIEW_NETWORK_INVALID' }
    if (@($app.HostConfig.PortBindings.PSObject.Properties).Count -ne 0 -or
        @($app.Config.Env | Where-Object { $_ -ceq "ESTAKADA_DB_NAME=$cloneDatabase" }).Count -ne 1) {
        Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID'
    }
    $bindings = @($ingress.HostConfig.PortBindings.PSObject.Properties | ForEach-Object { @($_.Value) } | Where-Object { $null -ne $_ })
    if ($bindings.Count -ne 1 -or [string]$bindings[0].HostIp -cne '127.0.0.1' -or [string]$bindings[0].HostPort -cne '18085') {
        Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID'
    }
    $appSource = @($app.Mounts | Where-Object { [string]$_.Destination -ceq '/app' })
    $media = @($ingress.Mounts | Where-Object { [string]$_.Destination -ceq '/srv/public-media' })
    $static = @($ingress.Mounts | Where-Object { [string]$_.Destination -ceq '/srv/static' })
    $config = @($ingress.Mounts | Where-Object { [string]$_.Destination -ceq '/etc/nginx/nginx.conf' })
    if ($appSource.Count -ne 1 -or [bool]$appSource[0].RW -or $media.Count -ne 1 -or [bool]$media[0].RW -or
        [IO.Path]::GetFullPath([string]$media[0].Source) -cne [IO.Path]::GetFullPath($clonePreviewMedia) -or
        $static.Count -ne 1 -or [bool]$static[0].RW -or
        [IO.Path]::GetFullPath([string]$static[0].Source) -cne [IO.Path]::GetFullPath((Join-Path $repo 'src\modules\pages\static')) -or
        $config.Count -ne 1 -or [bool]$config[0].RW) { Fail-Core20 'CORE20_CLONE_PREVIEW_INVALID' }
    return [ordered]@{ app = Get-ContainerStaticProjection $app; ingress = Get-ContainerStaticProjection $ingress }
}

function Invoke-Playwright(
    [string[]]$Arguments,
    [bool]$Raw = $false,
    [bool]$Cleanup = $false,
    [string]$FailureCode = 'CORE20_BROWSER_FAILED'
) {
    if ($FailureCode -notmatch '^CORE20_BROWSER_(?:OPEN|POLICY|POLICY_FUNCTION|POLICY_STATE|POLICY_ROUTE|PID|RESIZE|NAVIGATION|HTTP|VISUAL|BROKEN_IMAGES|BROKEN_HEADER_LOGO|BROKEN_HEADER_SOCIALS|BROKEN_HOME_HERO|BROKEN_HOME_STEPS|BROKEN_HOME_SERVICES|BROKEN_HOME_STRIP|BROKEN_HOME_WORKS|BROKEN_HOME_CONTACTS|BROKEN_FOOTER_LOGO|OVERFLOW|SCREENSHOT|EXTERNAL|EXTERNAL_SCHEME|EXTERNAL_HOST|EXTERNAL_PORT|EXTERNAL_LOCALHOST|EXTERNAL_IPV6_LOOPBACK|EXTERNAL_OTHER_HOST|EXTERNAL_KASPERSKY_HOST|EXTERNAL_NON_KASPERSKY_HOST|EXTERNAL_DOM_SCRIPT|EXTERNAL_SCRIPT_NO_CURRENT_DOM|EXTERNAL_DOCUMENT|EXTERNAL_ACTIVE|EXTERNAL_SCRIPT|EXTERNAL_XHR|EXTERNAL_FETCH|EXTERNAL_WEBSOCKET|EXTERNAL_EVENTSOURCE|EXTERNAL_VISUAL|EXTERNAL_METADATA|CONSOLE_ERROR|PAGE_ERROR|FINALIZE)_FAILED$' -and
        $FailureCode -cne 'CORE20_BROWSER_FAILED' -and $FailureCode -cne 'CORE20_EXTERNAL_REQUEST_DETECTED' -and
        $FailureCode -cne 'CORE20_BROWSER_ASSERTION_FAILED') {
        Fail-Core20 'CORE20_BROWSER_DIAGNOSTIC_INVALID'
    }
    $args = @("-s=$session")
    if ($Raw) { $args += '--raw' }
    $args += $Arguments
    $timeout = 30000
    if (!$Cleanup) {
        $remaining = Get-MonotonicRemainingMilliseconds $browserDeadline
        if ($remaining -lt 1000) { Fail-Core20 'CORE20_BROWSER_TIMEOUT' }
        $timeout = [Math]::Min(60000, $remaining)
    }
    try { $result = Invoke-BoundedProcess $node (@($playwrightCli) + $args) $timeout }
    catch { Fail-Core20 $FailureCode }
    if ([int]$result.exitCode -ne 0 -or [string]$result.stderr -ne '') { Fail-Core20 $FailureCode }
    return @(([string]$result.stdout -split "`r?`n") | Where-Object { $_ -ne '' })
}

function Test-PlaywrightSessionPresent {
    $result = Invoke-BoundedProcess $node @($playwrightCli, 'list', '--all') 30000
    if ([int]$result.exitCode -ne 0 -or [string]$result.stderr -ne '') { Fail-Core20 'CORE20_BROWSER_AUDIT_FAILED' }
    return [bool]([string]$result.stdout -match "(?m)(^|\s)$([regex]::Escape($session))(\s|$)")
}

function Assert-ExactPlaywrightSessionPid([int]$Value) {
    if ($Value -le 0) { Fail-Core20 'CORE20_BROWSER_PID_UNAVAILABLE' }
    $process = [Diagnostics.Process]::GetProcessById($value)
    try {
        if ($process.ProcessName -cne 'node' -or [IO.Path]::GetFullPath($process.MainModule.FileName) -cne [IO.Path]::GetFullPath($node)) {
            Fail-Core20 'CORE20_BROWSER_PID_INVALID'
        }
    } finally { $process.Dispose() }
    return $Value
}

function Close-ExactPlaywrightSession {
    if (!(Test-PlaywrightSessionPresent)) { return }
    if ($browserSessionPid -le 0) { Fail-Core20 'CORE20_BROWSER_PID_UNAVAILABLE' }
    Assert-ExactPlaywrightSessionPid $browserSessionPid | Out-Null
    try { Invoke-Playwright @('close') $false $true | Out-Null } catch {}
    if (Test-PlaywrightSessionPresent) {
        $process = [Diagnostics.Process]::GetProcessById($browserSessionPid)
        try {
            if ($process.ProcessName -cne 'node' -or [IO.Path]::GetFullPath($process.MainModule.FileName) -cne [IO.Path]::GetFullPath($node)) {
                Fail-Core20 'CORE20_BROWSER_PID_INVALID'
            }
            $process.Kill($true)
            if (!$process.WaitForExit(10000)) { Fail-Core20 'CORE20_BROWSER_CLEANUP_FAILED' }
        } finally { $process.Dispose() }
    }
    if (Test-PlaywrightSessionPresent) { Fail-Core20 'CORE20_BROWSER_CLEANUP_FAILED' }
}

function Invoke-BrowserState([string]$Url) {
    $escaped = $Url.Replace("'", "\'")
    $code = @"
async page => {
const response = await page.goto('$escaped', { waitUntil: 'networkidle', timeout: 20000 });
if (!response || response.status() !== 200) throw new Error('http');
await page.evaluate(async () => {
  const images = Array.from(document.images);
  for (const image of images) image.loading = 'eager';
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const pending = images.filter(image => !image.complete).map(image => new Promise(resolve => {
    const done = () => resolve(); image.addEventListener('load', done, { once: true }); image.addEventListener('error', done, { once: true });
  }));
  await Promise.race([Promise.all(pending), new Promise(resolve => setTimeout(resolve, 10000))]);
});
}
"@
    Invoke-Playwright @('run-code', $code) $true $false 'CORE20_BROWSER_HTTP_FAILED' | Out-Null
    Assert-BrowserVisual
    Assert-BrowserLatches
    return [pscustomobject]@{ status = 200; brokenImages = 0; overflow = $false; consoleErrors = 0; pageErrors = 0; productExternalRequests = 0 }
}

function Assert-BrowserVisual {
    $visualCode = @"
async page => {
const selectors = [
  '.es-header > .es-brand img', '.es-header-socials img', '.es-hero-art img',
  '.es-step-grid img', '.es-service-grid img', '.es-photo-strip-image',
  '.es-work-grid img', '.es-contact-actions img', '.es-footer .es-brand img'
];
const failed = await page.evaluate(selectors => {
  const broken = image => !image.complete || image.naturalWidth === 0;
  return selectors.some(selector => Array.from(document.querySelectorAll(selector)).some(broken)) ||
    Array.from(document.images).some(broken) ||
    Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0) > window.innerWidth;
}, selectors);
if (failed) throw new Error('visual');
}
"@
    Invoke-Playwright @('run-code', $visualCode) $true $false 'CORE20_BROWSER_VISUAL_FAILED' | Out-Null
}

function Assert-BrowserLatches {
    $checkpointCode = @"
async page => {
const productFailed = () => page.__core20ExternalDetected || page.__core20ConsoleErrorDetected || page.__core20PageErrorDetected;
if (productFailed()) throw new Error('product-latch');
const found = await page.evaluate(() => Array.from(document.scripts).some(script => {
  if (!script.src) return false;
  const url = new URL(script.src, document.baseURI);
  const local = url.protocol === 'http:' && url.hostname === '127.0.0.1' && url.port === '18085';
  const kaspersky = url.protocol === 'http:' && url.port === '' &&
    (url.hostname === 'kaspersky-labs.com' || url.hostname.endsWith('.kaspersky-labs.com'));
  return !local && !kaspersky;
}));
if (found || productFailed()) throw new Error('checkpoint');
}
"@
    Invoke-Playwright @('run-code', $checkpointCode) $true $false 'CORE20_BROWSER_ASSERTION_FAILED' | Out-Null
}

function Complete-BrowserPolicy {
    $code = "async page => { const failed = () => page.__core20ExternalDetected || page.__core20ConsoleErrorDetected || page.__core20PageErrorDetected; if (failed()) throw new Error('blocked'); await page.close(); if (failed()) throw new Error('blocked'); }"
    Invoke-Playwright @('run-code', $code) $true $false 'CORE20_BROWSER_FINALIZE_FAILED' | Out-Null
}

function Get-PngDimensions([string]$Path) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    $signature = [byte[]](137, 80, 78, 71, 13, 10, 26, 10)
    if ($bytes.Length -lt 24) { Fail-Core20 'CORE20_EVIDENCE_INVALID' }
    for ($index = 0; $index -lt $signature.Length; $index++) {
        if ($bytes[$index] -ne $signature[$index]) { Fail-Core20 'CORE20_EVIDENCE_INVALID' }
    }
    $width = [int](
        ([uint32]$bytes[16] -shl 24) -bor ([uint32]$bytes[17] -shl 16) -bor
        ([uint32]$bytes[18] -shl 8) -bor [uint32]$bytes[19]
    )
    $height = [int](
        ([uint32]$bytes[20] -shl 24) -bor ([uint32]$bytes[21] -shl 16) -bor
        ([uint32]$bytes[22] -shl 8) -bor [uint32]$bytes[23]
    )
    return [pscustomobject]@{ width = $width; height = $height }
}

function Read-ExactStreamBytes([IO.FileStream]$Stream, [string]$Code) {
    if ($Stream.Length -le 0 -or $Stream.Length -gt 20MB) { Fail-Core20 $Code }
    $bytes = [byte[]]::new([int]$Stream.Length)
    $Stream.Position = 0
    $offset = 0
    while ($offset -lt $bytes.Length) {
        $read = $Stream.Read($bytes, $offset, $bytes.Length - $offset)
        if ($read -le 0) { Fail-Core20 $Code }
        $offset += $read
    }
    return ,$bytes
}

function Assert-OwnerEvidenceRecaptureAuthority {
    $authority = [IO.Path]::GetFullPath((Join-Path $evidenceParent $ownerAuthorityRun))
    if (!(Test-Path -LiteralPath $evidenceParent) -or !(Test-Path -LiteralPath $authority)) {
        Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_MISSING'
    }
    Assert-PlainDirectory $evidenceParent
    Assert-Contained $evidenceParent $authority $true
    Assert-PlainDirectory $authority
    $files = @(Get-ChildItem -Force -File -LiteralPath $authority)
    $directories = @(Get-ChildItem -Force -Directory -LiteralPath $authority)
    if ($files.Count -ne 12 -or $directories.Count -ne 0 -or @($files | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0 -or
        @(Compare-Object $expectedOwnerEvidenceNames @($files.Name | Sort-Object) -CaseSensitive).Count -ne 0) {
        Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_INVALID'
    }
    $streams = @{}
    foreach ($name in $expectedOwnerEvidenceNames) {
        $stream = [IO.File]::Open((Join-Path $authority $name), [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $authorityHandles.Add($stream)
        $streams[$name] = $stream
    }
    $manifestBytes = Read-ExactStreamBytes $streams['manifest.json'] 'CORE20_RECAPTURE_AUTHORITY_INVALID'
    $manifestSha = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($manifestBytes)).ToLowerInvariant()
    if ($manifestSha -cne $ownerAuthorityManifestSha) {
        Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_INVALID'
    }
    $manifest = [Text.Encoding]::UTF8.GetString($manifestBytes) | ConvertFrom-Json
    if ([string]$manifest.schema -cne 'estakada.core20-owner-evidence-v2' -or
        [string]$manifest.runId -cne $ownerAuthorityRun -or
        [int]$manifest.readiness.status -ne 200 -or [int]$manifest.browser.productExternalRequests -ne 0 -or
        ![bool]$manifest.acceptanceProjection.equal -or ![bool]$manifest.sourceGuard.equal -or
        @($manifest.screenshots).Count -ne 11) {
        Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_INVALID'
    }
    foreach ($name in @($expectedOwnerEvidenceNames | Where-Object { $_ -ne 'manifest.json' })) {
        $rows = @($manifest.screenshots | Where-Object { [string]$_.filename -ceq $name })
        $bytes = Read-ExactStreamBytes $streams[$name] 'CORE20_RECAPTURE_AUTHORITY_INVALID'
        $sha = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
        if ($rows.Count -ne 1 -or [long]$rows[0].bytes -ne $bytes.Length -or [string]$rows[0].sha256 -cne $sha) {
            Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_INVALID'
        }
    }
}

function Add-Screenshot([string]$Map, [string]$Path, [string]$Viewport, [int]$Width, [int]$Height) {
    Invoke-Playwright @('resize', [string]$Width, [string]$Height) $false $false 'CORE20_BROWSER_RESIZE_FAILED' | Out-Null
    $url = "http://127.0.0.1:18085$Path"
    $state = Invoke-BrowserState $url
    $fixedBackgroundProjection = $Map -ceq 'MAP-001' -and $Viewport -ceq 'desktop'
    if ($fixedBackgroundProjection) {
        $projectionCode = @"
async page => {
const valid = await page.evaluate(async () => {
  const strip = document.querySelector('#estakada-public-v4 .es-photo-strip');
  if (!strip || window.innerWidth <= 800 || getComputedStyle(strip).backgroundImage === 'none') return false;
  strip.style.setProperty('background-attachment', 'scroll', 'important');
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  return getComputedStyle(strip).backgroundImage !== 'none' && getComputedStyle(strip).backgroundAttachment === 'scroll';
});
if (!valid) throw new Error('fixed-background-projection');
}
"@
        Invoke-Playwright @('run-code', $projectionCode) $true $false 'CORE20_BROWSER_ASSERTION_FAILED' | Out-Null
    }
    $filename = "$Map-$Viewport.png"
    $destination = Join-Path $evidence $filename
    Invoke-Playwright @('screenshot', '--filename', $destination, '--full-page') $false $false 'CORE20_BROWSER_SCREENSHOT_FAILED' | Out-Null
    Assert-BrowserVisual
    Assert-BrowserLatches
    $item = Get-Item -Force -LiteralPath $destination
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -le 0 -or $item.Length -gt 20MB) {
        Fail-Core20 'CORE20_EVIDENCE_INVALID'
    }
    $dimensions = Get-PngDimensions $destination
    if ($dimensions.width -ne $Width -or $dimensions.height -lt $Height -or $dimensions.height -gt 65535) { Fail-Core20 'CORE20_EVIDENCE_INVALID' }
    $screenshots.Add([ordered]@{
        map = $Map; path = $Path; viewport = $Viewport; viewportWidth = $Width; viewportHeight = $Height
        capture = 'full-page'; fixedBackgroundProjection = [bool]$fixedBackgroundProjection
        width = $dimensions.width; height = $dimensions.height
        filename = $filename; bytes = [long]$item.Length
        sha256 = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
        status = [int]$state.status; consoleErrors = 0; pageErrors = 0; brokenImages = 0; overflow = $false; productExternalRequests = 0
    })
}

try {
    $requestedModes = @($RecoverStoppedSource, $RecoverGenerationDiagnostic, $DisposableCloneRemediation, $OwnerEvidenceRecapture, $OwnerProjectionEvidenceRecapture, $OwnerInteractivePreview)
    if (@($requestedModes | Where-Object { $_ }).Count -gt 1) { Fail-Core20 'CORE20_RECOVERY_MODE_INVALID' }
    $recoveryRequested = $RecoverStoppedSource -or $RecoverGenerationDiagnostic -or $DisposableCloneRemediation -or $OwnerEvidenceRecapture
    $workParent = Join-Path $repo 'work'
    foreach ($path in @($repo, $workParent, $private, (Join-Path $repo 'src'))) {
        if (!(Test-Path -LiteralPath $path)) { Fail-Core20 'CORE20_PATH_INVALID' }
        Assert-PlainDirectory $path
    }
    foreach ($path in @(
        (Join-Path $repo 'tools\rebuild7_generation.py'), $processWrapper,
        (Join-Path $private 'migrator-password'), (Join-Path $private 'database-ca')
    )) {
        if (!(Test-Path -LiteralPath $path)) { Fail-Core20 'CORE20_PATH_INVALID' }
        Assert-RegularFile $path
    }
    Assert-PinnedFile $docker '17cbf2f5f5f7693bbeda46e35dc930050b40aff06f41f9f5a69e4e2dd7fc12aa'
    Assert-PinnedFile $node 'f5109dc868ec38703ad8f305e0aceece717cb60d4889873f434017af4e96cccb'
    Assert-PinnedFile $taskkill '56f8cc2c1790c389394733b84c3fb55e10977e9f0fe0c08110ac11f0fe47f05e'
    Assert-PinnedFile $playwrightCli 'a174d071b97fd0480e9ff25625d7bc2880f8a795152236360a6808e74ccaf614'
    Assert-PinnedFile $playwrightPackage '885d03334c4da8dcc0c725d247691da717c1c32a80bc694b060a5a2cf81cf31d'
    Assert-PinnedFile $playwrightLock '860307fabc62b83b8b4d8f1a3a189a59e900675e345f3a9f8aac817469f5fc7c'
    Assert-PinnedFile $playwrightModulesLock '175cec80f2291b07c7a20bd32b701b446dd205799c649a2456b4e66cca806aad'
    Assert-PinnedFile $processWrapper '9e080d2663c71e808db96fe566f0a083de9bcaf4aa025ad89187246e12ae328b'
    if ($OwnerProjectionEvidenceRecapture) {
        foreach ($path in @($sourceMedia, $serviceMediaSource)) {
            if (!(Test-Path -LiteralPath $path)) { Fail-Core20 'CORE20_PATH_INVALID' }
            Assert-PlainDirectory $path
        }
        foreach ($path in @($mediaTool, $ownerProjectionTool)) {
            if (!(Test-Path -LiteralPath $path)) { Fail-Core20 'CORE20_PATH_INVALID' }
            Assert-RegularFile $path
        }
        Assert-PinnedFile $mediaTool '7b48806d28ad9c7f0b35ec11d37c20f825db86ab6d24c739b2b55b16b40ce339'
        Assert-PinnedFile $ownerProjectionTool '8d0833292ee34607c645a2c9c5d35a12ccb7d1dfdb0a9133060cb5fd1c085699'
    }
    Assert-PinnedTree 'C:\Users\nname\AppData\Local\npm-cache\_npx\31e32ef8478fbf80\node_modules' 202 'ccb9e1e10f0cc43996878b10cea243be39c9dd77d6fe7e9f93ec05e8d7f8c246'

    if (!(Test-Path -LiteralPath $workRoot)) { New-Item -ItemType Directory -Path $workRoot | Out-Null }
    Assert-Contained $repo $workRoot
    if (!(Test-Path -LiteralPath $stagingRoot)) { New-Item -ItemType Directory -Path $stagingRoot | Out-Null }
    Assert-Contained $repo $stagingRoot
    if ($recoveryRequested) {
        if (!(Test-Path -LiteralPath $lockPath)) { Fail-Core20 'CORE20_RECOVERY_LOCK_MISSING' }
        Assert-RegularFile $lockPath
        $lock = [IO.File]::Open($lockPath, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        $lockOwned = $true
        if ($lock.Length -le 0 -or $lock.Length -gt 512) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
        if ($RecoverGenerationDiagnostic -and $lock.Length -ne 153) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
        $lock.Position = 0
        $reader = New-Object IO.StreamReader($lock, [Text.Encoding]::ASCII, $false, 1024, $true)
        try { $previousFailure = $reader.ReadToEnd() } finally { $reader.Dispose() }
        if ($DisposableCloneRemediation -or $OwnerEvidenceRecapture) {
            if (!(Test-Path -LiteralPath $failureArchiveRoot)) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_MISSING' }
            Assert-Contained $workRoot $failureArchiveRoot
        }
        $stoppedMatch = [regex]::Match($previousFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\r?\nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=clients,clients-post,bitmap\r?\n?$')
        $captureMatch = [regex]::Match($previousFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\r?\nrecovered-from=(?<parent>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\r?\nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=\r?\n?$')
        $diagnosticMatch = [regex]::Match($previousFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\r?\nrecovered-from=(?<parent>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\r?\nfailure=CORE20_CAPTURE_R7_LOCAL_GENERATION_UNAVAILABLE cleanup=\r?\n?$')
        $cloneMatch = [regex]::Match($previousFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\nrecovered-from=(?<parent>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\nfailure=CORE20_BROWSER_TIMEOUT cleanup=\n$')
        $ownerEvidenceStoppedDbMatch = [regex]::Match($previousFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\nfailure=CORE20_SOURCE_DB_NOT_RUNNING cleanup=\n$')
        if ($OwnerEvidenceRecapture) {
            if (!$ownerEvidenceStoppedDbMatch.Success -or
                $ownerEvidenceStoppedDbMatch.Groups['run'].Value -cne $expectedOwnerEvidenceStoppedDbFailureRun) {
                Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID'
            }
            $recoveredFailureRun = $ownerEvidenceStoppedDbMatch.Groups['run'].Value
            $recoveryNeedsDbStart = $true
            $expectedOwnerEvidenceStoppedDbBytes = [Text.Encoding]::ASCII.GetBytes("$expectedOwnerEvidenceStoppedDbFailureRun`nfailure=CORE20_SOURCE_DB_NOT_RUNNING cleanup=`n")
            $actualOwnerEvidenceStoppedDbBytes = [Text.Encoding]::ASCII.GetBytes($previousFailure)
            if ($actualOwnerEvidenceStoppedDbBytes.Length -ne $expectedOwnerEvidenceStoppedDbBytes.Length) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            for ($index = 0; $index -lt $expectedOwnerEvidenceStoppedDbBytes.Length; $index++) {
                if ($actualOwnerEvidenceStoppedDbBytes[$index] -ne $expectedOwnerEvidenceStoppedDbBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            }
        } elseif ($DisposableCloneRemediation) {
            if (!$cloneMatch.Success -or $cloneMatch.Groups['run'].Value -cne $expectedCloneBrowserTimeoutRun -or
                $cloneMatch.Groups['parent'].Value -cne $expectedCloneLatestBrokenImagesFailureRun) {
                Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID'
            }
            $recoveredFailureRun = $cloneMatch.Groups['run'].Value
            $recoveryNeedsDbStart = $false
            $expectedCloneBytes = [Text.Encoding]::ASCII.GetBytes("$expectedCloneBrowserTimeoutRun`nrecovered-from=$expectedCloneLatestBrokenImagesFailureRun`nfailure=CORE20_BROWSER_TIMEOUT cleanup=`n")
            $actualCloneBytes = [Text.Encoding]::ASCII.GetBytes($previousFailure)
            if ($actualCloneBytes.Length -ne $expectedCloneBytes.Length) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            for ($index = 0; $index -lt $expectedCloneBytes.Length; $index++) {
                if ($actualCloneBytes[$index] -ne $expectedCloneBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            }
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneLatestBrokenImagesFailureRun.lock") "$expectedCloneLatestBrokenImagesFailureRun`nrecovered-from=$expectedCloneExternalKasperskyFailureRun`nfailure=CORE20_BROWSER_BROKEN_IMAGES_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalKasperskyFailureRun.lock") "$expectedCloneExternalKasperskyFailureRun`nrecovered-from=$expectedCloneExternalDomScriptFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_KASPERSKY_HOST_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalDomScriptFailureRun.lock") "$expectedCloneExternalDomScriptFailureRun`nrecovered-from=$expectedCloneExternalOtherHostFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_DOM_SCRIPT_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalOtherHostFailureRun.lock") "$expectedCloneExternalOtherHostFailureRun`nrecovered-from=$expectedCloneExternalScriptFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_OTHER_HOST_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalScriptFailureRun.lock") "$expectedCloneExternalScriptFailureRun`nrecovered-from=$expectedCloneExternalActiveFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_SCRIPT_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalActiveFailureRun.lock") "$expectedCloneExternalActiveFailureRun`nrecovered-from=$expectedCloneExternalHostFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_ACTIVE_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalHostFailureRun.lock") "$expectedCloneExternalHostFailureRun`nrecovered-from=$expectedCloneExternalFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_HOST_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneExternalFailureRun.lock") "$expectedCloneExternalFailureRun`nrecovered-from=$expectedCloneAssertionFailureRun`nfailure=CORE20_BROWSER_EXTERNAL_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneAssertionFailureRun.lock") "$expectedCloneAssertionFailureRun`nrecovered-from=$expectedCloneHeaderSocialsFailureRun`nfailure=CORE20_BROWSER_ASSERTION_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneHeaderSocialsFailureRun.lock") "$expectedCloneHeaderSocialsFailureRun`nrecovered-from=$expectedCloneBrokenImagesFailureRun`nfailure=CORE20_BROWSER_BROKEN_HEADER_SOCIALS_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneBrokenImagesFailureRun.lock") "$expectedCloneBrokenImagesFailureRun`nrecovered-from=$expectedCloneVisualFailureRun`nfailure=CORE20_BROWSER_BROKEN_IMAGES_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneVisualFailureRun.lock") "$expectedCloneVisualFailureRun`nrecovered-from=$expectedCloneNavigationFailureRun`nfailure=CORE20_BROWSER_VISUAL_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneNavigationFailureRun.lock") "$expectedCloneNavigationFailureRun`nrecovered-from=$expectedCloneBrowserResultFailureRun`nfailure=CORE20_BROWSER_NAVIGATION_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneBrowserResultFailureRun.lock") "$expectedCloneBrowserResultFailureRun`nrecovered-from=$expectedClonePolicyStateFailureRun`nfailure=CORE20_BROWSER_RESULT_INVALID cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedClonePolicyStateFailureRun.lock") "$expectedClonePolicyStateFailureRun`nrecovered-from=$expectedClonePolicyRepeatFailureRun`nfailure=CORE20_BROWSER_POLICY_STATE_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedClonePolicyRepeatFailureRun.lock") "$expectedClonePolicyRepeatFailureRun`nrecovered-from=$expectedCloneStoppedDbFailureRun`nfailure=CORE20_BROWSER_POLICY_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneStoppedDbFailureRun.lock") "$expectedCloneStoppedDbFailureRun`nrecovered-from=$expectedClonePolicyFailureRun`nfailure=CORE20_RECOVERY_BITMAP_INVALID cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedClonePolicyFailureRun.lock") "$expectedClonePolicyFailureRun`nrecovered-from=$expectedCloneBrowserFailureRun`nfailure=CORE20_BROWSER_POLICY_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneBrowserFailureRun.lock") "$expectedCloneBrowserFailureRun`nrecovered-from=$expectedCloneHostTransportFailureRun`nfailure=CORE20_BROWSER_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneHostTransportFailureRun.lock") "$expectedCloneHostTransportFailureRun`nrecovered-from=$expectedCloneIngressFailureRun`nfailure=CORE20_INGRESS_READINESS_STATUS_000 cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneIngressFailureRun.lock") "$expectedCloneIngressFailureRun`nrecovered-from=$expectedCloneReadinessFailureRun`nfailure=CORE20_INGRESS_READINESS_STATUS_000 cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneReadinessFailureRun.lock") "$expectedCloneReadinessFailureRun`nrecovered-from=$expectedCloneIdentityFailureRun`nfailure=CORE20_READINESS_FAILED cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneIdentityFailureRun.lock") "$expectedCloneIdentityFailureRun`nrecovered-from=$expectedCloneParityFailureRun`nfailure=CORE20_CLONE_DATABASE_IDENTITY_INVALID cleanup=clone-nginx-config,clone-database,resources`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedCloneParityFailureRun.lock") "$expectedCloneParityFailureRun`nrecovered-from=$expectedDiagnosticFailureRun`nfailure=CORE20_CAPTURE_R7_GENERATION_MIGRATION_PARITY_UNAVAILABLE cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedDiagnosticFailureRun.lock") "$expectedDiagnosticFailureRun`nrecovered-from=$expectedDiagnosticParentRun`nfailure=CORE20_CAPTURE_R7_LOCAL_GENERATION_UNAVAILABLE cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedDiagnosticParentRun.lock") "$expectedDiagnosticParentRun`nrecovered-from=$expectedDiagnosticGrandparentRun`nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
            Assert-ExactAsciiFile (Join-Path $failureArchiveRoot "$expectedDiagnosticGrandparentRun.lock") "$expectedDiagnosticGrandparentRun`nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=clients,clients-post,bitmap`n" 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID'
        } elseif ($RecoverGenerationDiagnostic) {
            if (!$diagnosticMatch.Success) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            $recoveredFailureRun = $diagnosticMatch.Groups['run'].Value
            if ($recoveredFailureRun -cne $expectedDiagnosticFailureRun -or
                $diagnosticMatch.Groups['parent'].Value -cne $expectedDiagnosticParentRun) {
                Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID'
            }
            $recoveryNeedsDbStart = $false
            $expectedDiagnosticBytes = [Text.Encoding]::ASCII.GetBytes("$recoveredFailureRun`nrecovered-from=$($diagnosticMatch.Groups['parent'].Value)`nfailure=CORE20_CAPTURE_R7_LOCAL_GENERATION_UNAVAILABLE cleanup=`n")
            $actualDiagnosticBytes = [Text.Encoding]::ASCII.GetBytes($previousFailure)
            if ($actualDiagnosticBytes.Length -ne $expectedDiagnosticBytes.Length) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            for ($index = 0; $index -lt $expectedDiagnosticBytes.Length; $index++) {
                if ($actualDiagnosticBytes[$index] -ne $expectedDiagnosticBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
            }
        } elseif ($stoppedMatch.Success) {
            $recoveredFailureRun = $stoppedMatch.Groups['run'].Value
            $recoveryNeedsDbStart = $true
        } elseif ($captureMatch.Success) {
            $recoveredFailureRun = $captureMatch.Groups['run'].Value
            $recoveryNeedsDbStart = $false
        } else { Fail-Core20 'CORE20_RECOVERY_LOCK_INVALID' }
        if (!(Test-Path -LiteralPath $failureArchiveRoot)) { New-Item -ItemType Directory -Path $failureArchiveRoot | Out-Null }
        Assert-Contained $workRoot $failureArchiveRoot
        if ($captureMatch.Success) {
            $parentRun = $captureMatch.Groups['parent'].Value
            $parentArchive = Join-Path $failureArchiveRoot "$parentRun.lock"
            if (!(Test-Path -LiteralPath $parentArchive)) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_MISSING' }
            Assert-RegularFile $parentArchive
            $expectedParentBytes = [Text.Encoding]::ASCII.GetBytes("$parentRun`nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=clients,clients-post,bitmap`n")
            $parentStream = [IO.File]::Open($parentArchive, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
            try {
                if ($parentStream.Length -ne $expectedParentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                $actualParentBytes = [byte[]]::new($expectedParentBytes.Length)
                $read = $parentStream.Read($actualParentBytes, 0, $actualParentBytes.Length)
                if ($read -ne $actualParentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                for ($index = 0; $index -lt $expectedParentBytes.Length; $index++) {
                    if ($actualParentBytes[$index] -ne $expectedParentBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                }
            } finally { $parentStream.Dispose() }
        }
        if ($diagnosticMatch.Success) {
            $parentRun = $diagnosticMatch.Groups['parent'].Value
            $parentArchive = Join-Path $failureArchiveRoot "$parentRun.lock"
            if (!(Test-Path -LiteralPath $parentArchive)) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_MISSING' }
            Assert-RegularFile $parentArchive
            $parentStream = [IO.File]::Open($parentArchive, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
            try {
                if ($parentStream.Length -le 0 -or $parentStream.Length -gt 512) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                $parentBytes = [byte[]]::new([int]$parentStream.Length)
                $read = $parentStream.Read($parentBytes, 0, $parentBytes.Length)
                if ($read -ne $parentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            } finally { $parentStream.Dispose() }
            $parentFailure = [Text.Encoding]::ASCII.GetString($parentBytes)
            $parentMatch = [regex]::Match($parentFailure, '^(?<run>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\nrecovered-from=(?<grandparent>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=\n$')
            if (!$parentMatch.Success -or $parentMatch.Groups['run'].Value -cne $parentRun) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            $grandparentRun = $parentMatch.Groups['grandparent'].Value
            if ($parentRun -cne $expectedDiagnosticParentRun -or $grandparentRun -cne $expectedDiagnosticGrandparentRun) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            if ($recoveredFailureRun -ceq $parentRun -or $parentRun -ceq $grandparentRun -or $recoveredFailureRun -ceq $grandparentRun) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            $expectedParentBytes = [Text.Encoding]::ASCII.GetBytes("$parentRun`nrecovered-from=$grandparentRun`nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=`n")
            if ($parentBytes.Length -ne $expectedParentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            for ($index = 0; $index -lt $expectedParentBytes.Length; $index++) {
                if ($parentBytes[$index] -ne $expectedParentBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
            }
            $grandparentArchive = Join-Path $failureArchiveRoot "$grandparentRun.lock"
            if (!(Test-Path -LiteralPath $grandparentArchive)) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_MISSING' }
            Assert-RegularFile $grandparentArchive
            $expectedGrandparentBytes = [Text.Encoding]::ASCII.GetBytes("$grandparentRun`nfailure=CORE20_OWNER_ACCEPTANCE_UNAVAILABLE cleanup=clients,clients-post,bitmap`n")
            $grandparentStream = [IO.File]::Open($grandparentArchive, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
            try {
                if ($grandparentStream.Length -ne $expectedGrandparentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                $actualGrandparentBytes = [byte[]]::new($expectedGrandparentBytes.Length)
                $read = $grandparentStream.Read($actualGrandparentBytes, 0, $actualGrandparentBytes.Length)
                if ($read -ne $actualGrandparentBytes.Length) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                for ($index = 0; $index -lt $expectedGrandparentBytes.Length; $index++) {
                    if ($actualGrandparentBytes[$index] -ne $expectedGrandparentBytes[$index]) { Fail-Core20 'CORE20_RECOVERY_PARENT_ARCHIVE_INVALID' }
                }
            } finally { $grandparentStream.Dispose() }
        }
        $archivePath = Join-Path $failureArchiveRoot "$recoveredFailureRun.lock"
        if (Test-Path -LiteralPath $archivePath) { Fail-Core20 'CORE20_RECOVERY_ARCHIVE_EXISTS' }
        $archive = [IO.File]::Open($archivePath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try {
            $archiveBytes = [Text.Encoding]::ASCII.GetBytes($previousFailure)
            $archive.Write($archiveBytes, 0, $archiveBytes.Length)
            $archive.Flush($true)
        } finally { $archive.Dispose() }
        Assert-RegularFile $archivePath
        try {
            $lock.SetLength(0)
            $lock.Position = 0
            $lockBytes = [Text.Encoding]::ASCII.GetBytes("$runId`nrecovered-from=$recoveredFailureRun`n")
            $lock.Write($lockBytes, 0, $lockBytes.Length)
            $lock.Flush($true)
            $lockMarkerCommitted = $true
        } catch {
            try {
                $lock.SetLength(0)
                $lock.Position = 0
                $originalBytes = [Text.Encoding]::ASCII.GetBytes($previousFailure)
                $lock.Write($originalBytes, 0, $originalBytes.Length)
                $lock.Flush($true)
            } catch {}
            throw
        }
    } else {
        if (Test-Path -LiteralPath $lockPath) { Fail-Core20 'CORE20_COORDINATOR_LOCKED' }
        $lock = [IO.File]::Open($lockPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        $lockOwned = $true
        $lockBytes = [Text.Encoding]::ASCII.GetBytes("$runId`n")
        $lock.Write($lockBytes, 0, $lockBytes.Length)
        $lock.Flush($true)
        $lockMarkerCommitted = $true
    }

    if ($ownerAuthorityRequested) { Assert-OwnerEvidenceRecaptureAuthority }

    New-Item -ItemType Directory -Path $staging | Out-Null
    Assert-Contained $stagingRoot $staging
    foreach ($path in @($preCapture, $postCapture, $sourceGuardPrePath, $sourceGuardPostPath, $processRoot)) {
        New-Item -ItemType Directory -Path $path | Out-Null; Assert-Contained $staging $path
    }
    if ($OwnerProjectionEvidenceRecapture) {
        foreach ($path in @($baseCapture, $cloneMedia, $ownerProjectionAuthority, $ownerProjectionProbeAuthority)) {
            New-Item -ItemType Directory -Path $path | Out-Null; Assert-Contained $staging $path
        }
    }

    if ($recoveryRequested) {
        $dbBefore = Read-Container $dbContainer
        $appBefore = Read-Container $previewApp
        $ingressBefore = Read-Container $previewIngress
        if ([string]$dbBefore.Id -cne $expectedDbId -or [string]$dbBefore.Image -cne $expectedDbImage -or
            [string]$appBefore.Id -cne $expectedAppId -or [bool]$appBefore.State.Running -or
            [string]$ingressBefore.Id -cne $expectedIngressId -or [bool]$ingressBefore.State.Running) {
            Fail-Core20 'CORE20_RECOVERY_BITMAP_INVALID'
        }
        if ($recoveryNeedsDbStart -and [bool]$dbBefore.State.Running) { Fail-Core20 'CORE20_RECOVERY_BITMAP_INVALID' }
        if (!$recoveryNeedsDbStart -and ![bool]$dbBefore.State.Running) { Fail-Core20 'CORE20_RECOVERY_BITMAP_INVALID' }
        if ($recoveryNeedsDbStart) {
            # Mark cleanup responsibility before the bounded start call: a timed-out
            # client may still have started the already identity-checked container.
            $dbStartedByRecovery = $true
            $restoreStoppedDbAfterRun = [bool]$OwnerEvidenceRecapture
            try { Invoke-Docker @('start', $expectedDbId) 30000 | Out-Null } catch {}
        }
        $dbAfter = Read-Container $dbContainer
        if ([string]$dbAfter.Id -cne $expectedDbId -or [string]$dbAfter.Image -cne $expectedDbImage -or ![bool]$dbAfter.State.Running) {
            Fail-Core20 'CORE20_SOURCE_DB_START_FAILED'
        }
        $pgDeadline = New-MonotonicDeadline 60000
        $pgReady = $false
        while ((Get-MonotonicRemainingMilliseconds $pgDeadline) -gt 0) {
            try {
                Invoke-Docker @('exec', $expectedDbId, 'pg_isready', '-h', '127.0.0.1', '-p', '5432', '-U', 'postgres', '-d', 'postgres') 5000 | Out-Null
                $pgReady = $true
                break
            } catch {}
            Start-Sleep -Milliseconds 250
        }
        if (!$pgReady) { Fail-Core20 'CORE20_SOURCE_DB_READINESS_FAILED' }
    }

    if ($OwnerProjectionEvidenceRecapture) {
        $dbBefore = Read-Container $dbContainer
        $appBefore = Read-Container $previewApp
        $ingressBefore = Read-Container $previewIngress
        if ([string]$dbBefore.Id -cne $expectedDbId -or [string]$dbBefore.Image -cne $expectedDbImage -or [bool]$dbBefore.State.Running -or
            [string]$appBefore.Id -cne $expectedAppId -or [bool]$appBefore.State.Running -or
            [string]$ingressBefore.Id -cne $expectedIngressId -or [bool]$ingressBefore.State.Running) {
            Fail-Core20 'CORE20_RECOVERY_BITMAP_INVALID'
        }
        $dbStartedByRecovery = $true
        $restoreStoppedDbAfterRun = $true
        try { Invoke-Docker @('start', $expectedDbId) 30000 | Out-Null } catch {}
        $dbAfter = Read-Container $dbContainer
        if ([string]$dbAfter.Id -cne $expectedDbId -or [string]$dbAfter.Image -cne $expectedDbImage -or ![bool]$dbAfter.State.Running) {
            Fail-Core20 'CORE20_SOURCE_DB_START_FAILED'
        }
        $pgDeadline = New-MonotonicDeadline 60000
        $pgReady = $false
        while ((Get-MonotonicRemainingMilliseconds $pgDeadline) -gt 0) {
            try {
                Invoke-Docker @('exec', $expectedDbId, 'pg_isready', '-h', '127.0.0.1', '-p', '5432', '-U', 'postgres', '-d', 'postgres') 5000 | Out-Null
                $pgReady = $true
                break
            } catch {}
            Start-Sleep -Milliseconds 250
        }
        if (!$pgReady) { Fail-Core20 'CORE20_SOURCE_DB_READINESS_FAILED' }
    }

    if (!$OwnerInteractivePreview) {
        Assert-PlainDirectory $tempRoot
        if (!(Test-Path -LiteralPath $evidenceParent)) { New-Item -ItemType Directory -Path $evidenceParent | Out-Null }
        Assert-Contained $tempRoot $evidenceParent
        $currentOwner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $parentAcl = Get-Acl -LiteralPath $evidenceParent
        if ($parentAcl.Owner -cne $currentOwner -or !$parentAcl.AreAccessRulesCanonical) { Fail-Core20 'CORE20_EVIDENCE_OWNER_INVALID' }
        if ($runId -ceq $ownerAuthorityRun -or (Test-Path -LiteralPath $evidence)) { Fail-Core20 'CORE20_EVIDENCE_EXISTS' }
        New-Item -ItemType Directory -Path $evidence | Out-Null
        $evidenceCreated = $true
        Assert-Contained $evidenceParent $evidence
        $evidenceAcl = Get-Acl -LiteralPath $evidence
        if ($evidenceAcl.Owner -cne $currentOwner -or !$evidenceAcl.AreAccessRulesCanonical) { Fail-Core20 'CORE20_EVIDENCE_OWNER_INVALID' }
    }

    $boundary = Assert-PreviewBoundary $true
    $appConfigSha = Get-Sha256Text ($boundary.app | ConvertTo-Json -Depth 12 -Compress)
    $ingressConfigSha = Get-Sha256Text ($boundary.ingress | ConvertTo-Json -Depth 12 -Compress)
    $network = @(Invoke-Docker @('network', 'inspect', $dbNetwork) | ConvertFrom-Json)
    if ($network.Count -ne 1 -or ![bool]$network[0].Internal) { Fail-Core20 'CORE20_NETWORK_INVALID' }
    $dbNetworkRows = @(Invoke-Docker @('network', 'inspect', $dbNetwork) | ConvertFrom-Json)
    if ($dbNetworkRows.Count -ne 1 -or [string]$dbNetworkRows[0].Id -notmatch '^[0-9a-f]{64}$') { Fail-Core20 'CORE20_NETWORK_INVALID' }
    $dbNetworkId = [string]$dbNetworkRows[0].Id
    $preNetworkProjectionSha = Get-NetworkProjectionSha
    $preResourceAudit = Wait-ZeroResourceAuditStable 3000
    $listener = $null
    try { $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 18085); $listener.Start() }
    catch { Fail-Core20 'CORE20_PORT_BUSY' }
    finally { if ($null -ne $listener) { $listener.Stop() } }
    Assert-ZeroClients
    $preClients = $true
    $boundaryAdmitted = $true

    if ($disposableCloneRequested) {
        $sourceGuardPre = Invoke-SourceGuard $sourceGuardPreContainer $sourceGuardPrePath
        Assert-ZeroClients $sourceDatabase
        New-DisposableCloneDatabase
        Invoke-CloneMigration
        Assert-CloneMigrationState
        Wait-ZeroClients $cloneDatabase
        if ($OwnerProjectionEvidenceRecapture) {
            Invoke-Capture $baseCaptureContainer $baseCapture $cloneDatabase | Out-Null
            Wait-ZeroClients $cloneDatabase
            Invoke-CloneMediaProjection
            Invoke-OwnerProjection 'probe' | Out-Null
            $projectionApply = Invoke-OwnerProjection 'apply'
            $ownerProjectionFiles = [int]$projectionApply.files
            $ownerProjectionBytes = [long]$projectionApply.bytes
            $ownerProjectionSha256 = [string]$projectionApply.sha256
            $projectionVerify = Invoke-OwnerProjection 'verify'
            if ([int]$projectionVerify.files -ne $ownerProjectionFiles -or
                [long]$projectionVerify.bytes -ne $ownerProjectionBytes -or
                [string]$projectionVerify.sha256 -cne $ownerProjectionSha256) {
                Fail-Core20 'CORE20_OWNER_PROJECTION_FAILED'
            }
            Remove-OwnedBaseCaptureContainer
        }
        $preProjection = Invoke-Capture $preCaptureContainer $preCapture $cloneDatabase
        Wait-ZeroClients $cloneDatabase
        Start-ClonePreview
        $cloneBoundary = Assert-ClonePreviewBoundary
        $cloneAppConfigSha = Get-Sha256Text ($cloneBoundary.app | ConvertTo-Json -Depth 12 -Compress)
        $cloneIngressConfigSha = Get-Sha256Text ($cloneBoundary.ingress | ConvertTo-Json -Depth 12 -Compress)
    } else {
        $preProjection = Invoke-Capture $preCaptureContainer $preCapture
        Assert-ZeroClients
        Invoke-Docker @('start', $previewApp) | Out-Null
        $appStarted = $true
        Invoke-Docker @('start', $previewIngress) | Out-Null
        $ingressStarted = $true
    }
    $ready = $false
    $lastIngressStatus = '000'
    $readinessDeadline = New-MonotonicDeadline 90000
    while ((Get-MonotonicRemainingMilliseconds $readinessDeadline) -gt 0) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -NoProxy -SkipHttpErrorCheck -MaximumRedirection 0 -ConnectionTimeoutSeconds 2 -OperationTimeoutSeconds 2 -Uri 'http://127.0.0.1:18085/'
            $statusCode = [int]$response.StatusCode
            $lastIngressStatus = if ($statusCode -ge 100 -and $statusCode -le 599) { $statusCode.ToString('D3') } else { '000' }
            if ($lastIngressStatus -ceq '200') { $ready = $true; break }
        } catch { $lastIngressStatus = '000' }
        $remainingMs = Get-MonotonicRemainingMilliseconds $readinessDeadline
        if ($remainingMs -gt 0) { Start-Sleep -Milliseconds ([Math]::Min(250, $remainingMs)) }
    }
    if (!$ready) { Fail-Core20 "CORE20_INGRESS_READINESS_STATUS_$lastIngressStatus" }
    $readinessPassed = $true

    if ($OwnerInteractivePreview) {
        Write-Output 'CORE20_OWNER_PREVIEW_READY url=http://127.0.0.1:18085 timeoutMinutes=30 stopToken=STOP'
        [Console]::Out.Flush()
        $stopTask = [Console]::In.ReadLineAsync()
        if (!$stopTask.Wait([TimeSpan]::FromMinutes(30))) { Fail-Core20 'CORE20_OWNER_PREVIEW_TIMEOUT' }
        if ([string]$stopTask.Result -cne 'STOP') { Fail-Core20 'CORE20_OWNER_PREVIEW_STOP_INVALID' }
        $walkthroughComplete = $true
    } else {
    $browserDeadline = New-MonotonicDeadline 600000
    if (Test-PlaywrightSessionPresent) { Fail-Core20 'CORE20_BROWSER_SESSION_COLLISION' }
    $openOutput = @(Invoke-Playwright @('open', 'about:blank', '--browser', 'chrome', '--idle-timeout', '650000') $false $false 'CORE20_BROWSER_OPEN_FAILED')
    $openPattern = "^### Browser ``$([regex]::Escape($session))`` opened with pid (?<pid>[1-9][0-9]*)\.$"
    $openPidLines = @($openOutput | Where-Object { [string]$_ -match $openPattern })
    if ($openPidLines.Count -ne 1) { Fail-Core20 'CORE20_BROWSER_PID_UNAVAILABLE' }
    $openPidMatch = [regex]::Match([string]$openPidLines[0], $openPattern)
    $browserSessionPid = [int]$openPidMatch.Groups['pid'].Value
    Assert-ExactPlaywrightSessionPid $browserSessionPid | Out-Null
    $browserOpened = $true
    $policyFunctionCode = 'async page => undefined'
    Invoke-Playwright @('run-code', $policyFunctionCode) $true $false 'CORE20_BROWSER_POLICY_FUNCTION_FAILED' | Out-Null
    $policyRouteCode = @"
async page => {
page.__core20ExternalDetected = false;
page.__core20ExternalSchemeDetected = false;
page.__core20ExternalHostDetected = false;
page.__core20ExternalPortDetected = false;
page.__core20ExternalLocalhostDetected = false;
page.__core20ExternalIpv6LoopbackDetected = false;
page.__core20ExternalOtherHostDetected = false;
page.__core20ExternalKasperskyHostDetected = false;
page.__core20ExternalNonKasperskyHostDetected = false;
page.__core20EnvironmentalKasperskyScriptBlocked = false;
page.__core20EnvironmentalKasperskyConsoleError = false;
page.__core20ExternalDocumentDetected = false;
page.__core20ExternalActiveDetected = false;
page.__core20ExternalScriptDetected = false;
page.__core20ExternalXhrDetected = false;
page.__core20ExternalFetchDetected = false;
page.__core20ExternalWebsocketDetected = false;
page.__core20ExternalEventsourceDetected = false;
page.__core20ExternalVisualDetected = false;
page.__core20ExternalMetadataDetected = false;
page.__core20ConsoleErrorDetected = false;
page.__core20PageErrorDetected = false;
page.on('request', request => {
  const url = new URL(request.url());
  const type = request.resourceType();
  const kasperskyScript = type === 'script' && url.protocol === 'http:' && url.port === '' &&
    (url.hostname === 'kaspersky-labs.com' || url.hostname.endsWith('.kaspersky-labs.com'));
  if (kasperskyScript) {
    page.__core20ExternalKasperskyHostDetected = true;
    page.__core20EnvironmentalKasperskyScriptBlocked = true;
  } else if (!(url.protocol === 'http:' && url.hostname === '127.0.0.1' && url.port === '18085')) {
    page.__core20ExternalDetected = true;
    if (type === 'document') page.__core20ExternalDocumentDetected = true;
    else if (['script', 'xhr', 'fetch', 'websocket', 'eventsource'].includes(type)) {
      page.__core20ExternalActiveDetected = true;
      if (type === 'script') page.__core20ExternalScriptDetected = true;
      else if (type === 'xhr') page.__core20ExternalXhrDetected = true;
      else if (type === 'fetch') page.__core20ExternalFetchDetected = true;
      else if (type === 'websocket') page.__core20ExternalWebsocketDetected = true;
      else page.__core20ExternalEventsourceDetected = true;
    }
    else if (['stylesheet', 'image', 'media', 'font'].includes(type)) page.__core20ExternalVisualDetected = true;
    else page.__core20ExternalMetadataDetected = true;
    if (url.protocol !== 'http:') page.__core20ExternalSchemeDetected = true;
    else if (url.hostname !== '127.0.0.1') {
      page.__core20ExternalHostDetected = true;
      if (url.hostname === 'localhost') page.__core20ExternalLocalhostDetected = true;
      else if (url.hostname === '[::1]') page.__core20ExternalIpv6LoopbackDetected = true;
      else {
        page.__core20ExternalOtherHostDetected = true;
        if (url.hostname === 'kaspersky-labs.com' || url.hostname.endsWith('.kaspersky-labs.com')) {
          page.__core20ExternalKasperskyHostDetected = true;
        } else page.__core20ExternalNonKasperskyHostDetected = true;
      }
    }
    else if (url.port !== '18085') page.__core20ExternalPortDetected = true;
  }
});
page.on('console', message => {
  if (message.type() !== 'error') return;
  let kaspersky = false;
  try {
    const url = new URL(message.location().url);
    kaspersky = url.protocol === 'http:' && url.port === '' &&
      (url.hostname === 'kaspersky-labs.com' || url.hostname.endsWith('.kaspersky-labs.com'));
  } catch {}
  if (page.__core20EnvironmentalKasperskyScriptBlocked && kaspersky) page.__core20EnvironmentalKasperskyConsoleError = true;
  else page.__core20ConsoleErrorDetected = true;
});
page.on('pageerror', () => { page.__core20PageErrorDetected = true; });
await page.route('**/*', async route => {
  const url = new URL(route.request().url());
  if (url.protocol === 'http:' && url.hostname === '127.0.0.1' && url.port === '18085') await route.continue();
  else await route.abort('blockedbyclient');
});
}
"@
    Invoke-Playwright @('run-code', $policyRouteCode) $true $false 'CORE20_BROWSER_POLICY_ROUTE_FAILED' | Out-Null
    Assert-ExactPlaywrightSessionPid $browserSessionPid | Out-Null

    $desktop = @(
        @('MAP-001', '/'), @('MAP-002', '/services/'), @('MAP-015', '/services/drugie-uslugi/shinomontazh/'),
        @('MAP-008', '/gallery-of-works/'), @('MAP-036', '/gallery-of-works/ford-mondeo'),
        @('MAP-007', '/contacts'), @('MAP-003', '/partners')
    )
    foreach ($target in $desktop) { Add-Screenshot $target[0] $target[1] 'desktop' 1440 900 }
    $mobile = @(
        @('MAP-001', '/'), @('MAP-002', '/services/'), @('MAP-008', '/gallery-of-works/'), @('MAP-007', '/contacts')
    )
    foreach ($target in $mobile) { Add-Screenshot $target[0] $target[1] 'mobile' 390 844 }
    if ($screenshots.Count -ne 11) { Fail-Core20 'CORE20_EVIDENCE_INVALID' }
    Complete-BrowserPolicy
    Close-ExactPlaywrightSession
    $browserOpened = $false
    $walkthroughComplete = $true
    }
}
catch {
    $failure = [string]$_.Exception.Message
    if ($failure -notmatch '^CORE20_[A-Z0-9_]+$') { $failure = 'CORE20_OWNER_ACCEPTANCE_UNAVAILABLE' }
}
finally {
    if ($lockOwned) {
        if ($boundaryAdmitted) {
            if (!$OwnerInteractivePreview) {
                try { Close-ExactPlaywrightSession; $browserOpened = $false }
                catch { $cleanupErrors.Add('browser') }
            }
            if ($disposableCloneRequested) {
                try {
                    if ($cloneNginxConfigSha -ne '') {
                        if (!(Test-Path -LiteralPath $cloneNginxConfig) -or
                            (Get-FileHash -LiteralPath $cloneNginxConfig -Algorithm SHA256).Hash.ToLowerInvariant() -cne $cloneNginxConfigSha) {
                            Fail-Core20 'CORE20_INGRESS_CONFIG_INVALID'
                        }
                    } elseif (Test-Path -LiteralPath $cloneNginxConfig) { Fail-Core20 'CORE20_INGRESS_CONFIG_INVALID' }
                } catch { $cleanupErrors.Add('clone-nginx-config') }
                try { Remove-OwnedCloneContainer $cloneIngress 'ingress' $expectedIngressImage $cloneIngressId; $cloneIngressStarted = $false; $cloneIngressId = '' }
                catch { $cleanupErrors.Add('clone-ingress') }
                try { Remove-PreviewNetwork }
                catch { $cleanupErrors.Add('preview-network') }
                try { Remove-OwnedCloneContainer $cloneApp 'app' $expectedAppImage $cloneAppId; $cloneAppStarted = $false; $cloneAppId = '' }
                catch { $cleanupErrors.Add('clone-app') }
                try { Remove-OwnedCloneContainer $cloneMigrationContainer 'migrate' $expectedAppImage $cloneMigrationId; $cloneMigrationId = '' }
                catch { $cleanupErrors.Add('clone-migrate') }
            } else {
                try { Stop-ExactPreviewContainer $previewIngress $expectedIngressId; $ingressStarted = $false }
                catch { $cleanupErrors.Add('ingress') }
                try { Stop-ExactPreviewContainer $previewApp $expectedAppId; $appStarted = $false }
                catch { $cleanupErrors.Add('app') }
            }
            if ($OwnerProjectionEvidenceRecapture) {
                try { Remove-OwnedBaseCaptureContainer }
                catch { $cleanupErrors.Add('base-container') }
            }
            try { Remove-OwnedCaptureContainer $preCaptureContainer }
            catch { $cleanupErrors.Add('pre-container') }
            try {
                if ($disposableCloneRequested -and $cloneDatabaseCreated) { Wait-ZeroClients $cloneDatabase }
                Wait-ZeroClients $sourceDatabase
                $postClients = $true
            } catch { $cleanupErrors.Add('clients') }
            try {
                if ($null -ne $preProjection) {
                    $projectionDatabase = if ($disposableCloneRequested) { $cloneDatabase } else { $sourceDatabase }
                    $postProjection = Invoke-Capture $postCaptureContainer $postCapture $projectionDatabase
                    Wait-ZeroClients $projectionDatabase
                    foreach ($name in @('release-manifest.json', 'capture-facts.json', 'media-inventory.json')) {
                        if ([string]$preProjection[$name] -cne [string]$postProjection[$name]) { Fail-Core20 'CORE20_SOURCE_DRIFT' }
                    }
                }
            } catch { $cleanupErrors.Add('projection') }
            try { Remove-OwnedCaptureContainer $postCaptureContainer }
            catch { $cleanupErrors.Add('post-container') }
            if ($disposableCloneRequested) {
                try {
                    if ($ownerProjectionSha256 -ne '') {
                        $projectionPostVerify = Invoke-OwnerProjection 'postverify'
                        if ([int]$projectionPostVerify.files -ne $ownerProjectionFiles -or
                            [long]$projectionPostVerify.bytes -ne $ownerProjectionBytes -or
                            [string]$projectionPostVerify.sha256 -cne $ownerProjectionSha256) {
                            Fail-Core20 'CORE20_OWNER_PROJECTION_FAILED'
                        }
                    }
                } catch { $cleanupErrors.Add('owner-projection') }
                if ($OwnerProjectionEvidenceRecapture) {
                    foreach ($helper in @(
                        @($mediaPackContainer, 'media-pack', '/tools/rebuild7_media.py', 'pack'),
                        @($mediaRestoreContainer, 'media-restore', '/tools/rebuild7_media.py', 'verify'),
                        @($ownerProjectionProbeContainer, 'owner-projection-probe', '/tools/rebuild7_owner_preview_projection.py', 'probe'),
                        @($ownerProjectionApplyContainer, 'owner-projection-apply', '/tools/rebuild7_owner_preview_projection.py', 'apply'),
                        @($ownerProjectionVerifyContainer, 'owner-projection-verify', '/tools/rebuild7_owner_preview_projection.py', 'verify'),
                        @($ownerProjectionPostVerifyContainer, 'owner-projection-postverify', '/tools/rebuild7_owner_preview_projection.py', 'verify')
                    )) {
                        try { Remove-OwnedEphemeralHelper $helper[0] $helper[1] $helper[2] $helper[3] }
                        catch { $cleanupErrors.Add([string]$helper[1]) }
                    }
                }
                try { Remove-DisposableCloneDatabase }
                catch { $cleanupErrors.Add('clone-database') }
                try { Remove-OwnedSourceGuardContainer $sourceGuardPreContainer }
                catch { $cleanupErrors.Add('source-pre-container') }
                try {
                    if ($null -ne $sourceGuardPre) {
                        $sourceGuardPost = Invoke-SourceGuard $sourceGuardPostContainer $sourceGuardPostPath
                        if ([string]$sourceGuardPre -cne [string]$sourceGuardPost) { Fail-Core20 'CORE20_SOURCE_DRIFT' }
                    }
                } catch { $cleanupErrors.Add('source-guard') }
                try { Remove-OwnedSourceGuardContainer $sourceGuardPostContainer }
                catch { $cleanupErrors.Add('source-post-container') }
            }
            try { Wait-ZeroClients $sourceDatabase; $postClients = $true }
            catch { $cleanupErrors.Add('clients-post') }
            try {
                $postBoundary = Assert-PreviewBoundary $true
                $postAppConfigSha = Get-Sha256Text ($postBoundary.app | ConvertTo-Json -Depth 12 -Compress)
                $postIngressConfigSha = Get-Sha256Text ($postBoundary.ingress | ConvertTo-Json -Depth 12 -Compress)
                if ($postAppConfigSha -cne $appConfigSha -or $postIngressConfigSha -cne $ingressConfigSha) {
                    Fail-Core20 'CORE20_PREVIEW_IDENTITY_DRIFT'
                }
            } catch { $cleanupErrors.Add('bitmap') }
            try {
                $postResourceAudit = Wait-ZeroResourceAuditStable 10000
                $postNetworkProjectionSha = Get-NetworkProjectionSha
                if ($postNetworkProjectionSha -cne $preNetworkProjectionSha) { Fail-Core20 'CORE20_NETWORK_DRIFT' }
            } catch { $cleanupErrors.Add('resources') }
        }

        if ($restoreStoppedDbAfterRun) {
            try { Stop-ExactSourceDatabase }
            catch { $cleanupErrors.Add('source-db') }
        }

        try { Remove-ExactRunDirectory $stagingRoot $staging '^[0-9a-f]{32}$' }
        catch { $cleanupErrors.Add('staging') }
        if (Test-Path -LiteralPath $staging) { $cleanupErrors.Add('staging-present') }

        if (!$OwnerInteractivePreview -and $walkthroughComplete -and $cleanupErrors.Count -eq 0 -and $null -eq $failure) {
            try {
                $manifest = [ordered]@{
                    schema = 'estakada.core20-owner-evidence-v2'; runId = $runId
                    recovery = [ordered]@{ sourceDbStarted = $dbStartedByRecovery; archivedFailureRun = $recoveredFailureRun; disposableClone = [bool]$disposableCloneRequested; ownerEvidenceRecapture = [bool]$ownerAuthorityRequested; ownerProjectionEvidenceRecapture = [bool]$OwnerProjectionEvidenceRecapture; authorityRun = if ($ownerAuthorityRequested) { $ownerAuthorityRun } else { '' } }
                    readiness = [ordered]@{ path = '/'; status = 200; timeoutSeconds = 90; passed = $readinessPassed }
                    browser = [ordered]@{
                        productExternalRequests = 0; session = 'fresh'; loopbackOnly = $true
                        environmentalKasperskyScriptPolicy = 'exact-http-default-port-script-host-family-abort'
                    }
                    acceptanceProjection = [ordered]@{ before = $preProjection; after = $postProjection; equal = $true }
                    sourceGuard = [ordered]@{ before = $sourceGuardPre; after = $sourceGuardPost; equal = if ($disposableCloneRequested) { $sourceGuardPre -ceq $sourceGuardPost } else { $true } }
                    sourceClients = [ordered]@{ before = if ($preClients) { 0 } else { -1 }; after = if ($postClients) { 0 } else { -1 } }
                    preview = [ordered]@{
                        before = [ordered]@{ db = 'running'; app = 'stopped'; ingress = 'stopped'; appProjectionSha256 = $appConfigSha; ingressProjectionSha256 = $ingressConfigSha }
                        after = [ordered]@{ db = 'running'; app = 'stopped'; ingress = 'stopped'; appProjectionSha256 = $postAppConfigSha; ingressProjectionSha256 = $postIngressConfigSha }
                        disposable = [ordered]@{ appProjectionSha256 = $cloneAppConfigSha; ingressProjectionSha256 = $cloneIngressConfigSha; nginxConfigSha256 = $cloneNginxConfigSha; databaseRemoved = [bool]$disposableCloneRequested }
                    }
                    resources = [ordered]@{ before = $preResourceAudit; after = $postResourceAudit; networkBeforeSha256 = $preNetworkProjectionSha; networkAfterSha256 = $postNetworkProjectionSha; previewNetworkSha256 = $previewNetworkReceiptSha; staging = 0; lock = 'held-until-evidence-commit' }
                    screenshots = @($screenshots)
                }
                $manifestPath = Join-Path $evidence 'manifest.json'
                [IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false)))
                $files = @(Get-ChildItem -Force -File -LiteralPath $evidence)
                $directories = @(Get-ChildItem -Force -Directory -LiteralPath $evidence)
                $bytes = [long](($files | Measure-Object -Property Length -Sum).Sum)
                $expectedFiles = @(
                    'MAP-001-desktop.png','MAP-002-desktop.png','MAP-015-desktop.png','MAP-008-desktop.png',
                    'MAP-036-desktop.png','MAP-007-desktop.png','MAP-003-desktop.png','MAP-001-mobile.png',
                    'MAP-002-mobile.png','MAP-008-mobile.png','MAP-007-mobile.png','manifest.json'
                ) | Sort-Object
                $actualFiles = @($files.Name | Sort-Object)
                if ($files.Count -ne 12 -or (Compare-Object -CaseSensitive $expectedFiles $actualFiles) -or
                    $directories.Count -ne 0 -or $bytes -gt 128MB -or
                    @($files | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0) {
                    Fail-Core20 'CORE20_EVIDENCE_INVALID'
                }
                $evidencePrepared = $true
            } catch { $cleanupErrors.Add('evidence') }
        }

        if ($ownerAuthorityRequested) {
            try {
                $authority = [IO.Path]::GetFullPath((Join-Path $evidenceParent $ownerAuthorityRun))
                $authorityFiles = @(Get-ChildItem -Force -File -LiteralPath $authority)
                $authorityDirectories = @(Get-ChildItem -Force -Directory -LiteralPath $authority)
                if ($authorityFiles.Count -ne 12 -or $authorityDirectories.Count -ne 0 -or
                    @($authorityFiles | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0 -or
                    @(Compare-Object $expectedOwnerEvidenceNames @($authorityFiles.Name | Sort-Object) -CaseSensitive).Count -ne 0) {
                    Fail-Core20 'CORE20_RECAPTURE_AUTHORITY_DRIFT'
                }
            } catch { $cleanupErrors.Add('authority-drift') }
        }
        foreach ($handle in @($authorityHandles)) {
            try { $handle.Dispose() } catch { $cleanupErrors.Add('authority-handle') }
        }
        $authorityHandles.Clear()

        $resultPrepared = if ($OwnerInteractivePreview) { $walkthroughComplete } else { $evidencePrepared }
        if (!$resultPrepared -or $cleanupErrors.Count -ne 0 -or $null -ne $failure) {
            if ($evidenceCreated) {
                try { Remove-ExactRunDirectory $evidenceParent $evidence '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'; $evidenceCreated = $false }
                catch { $cleanupErrors.Add('owner-evidence') }
            }
        }
        if ($resultPrepared -and $cleanupErrors.Count -eq 0 -and $null -eq $failure) {
            try {
                $commitMarker = [Text.Encoding]::ASCII.GetBytes("commit-pending=$runId`n")
                $lock.Write($commitMarker, 0, $commitMarker.Length)
                $lock.Flush($true)
                $lock.Dispose()
                $lock = $null
                Remove-Item -LiteralPath $lockPath -Force
                if (Test-Path -LiteralPath $lockPath) { Fail-Core20 'CORE20_LOCK_CLEANUP_FAILED' }
                $lockOwned = $false
                $evidenceComplete = $true
            } catch {
                $cleanupErrors.Add('lock')
                if ($evidenceCreated) {
                    try { Remove-ExactRunDirectory $evidenceParent $evidence '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'; $evidenceCreated = $false }
                    catch { $cleanupErrors.Add('owner-evidence') }
                }
            }
        } else {
            if ($lockMarkerCommitted) {
                try {
                    $marker = [Text.Encoding]::ASCII.GetBytes("failure=$($failure ?? 'CORE20_CLEANUP_UNCERTAIN') cleanup=$($cleanupErrors -join ',')`n")
                    $lock.Write($marker, 0, $marker.Length)
                    $lock.Flush($true)
                } catch { $cleanupErrors.Add('failure-marker') }
            }
            try { $lock.Dispose(); $lock = $null } catch { $cleanupErrors.Add('lock-dispose') }
        }
    }
}

if ($null -ne $failure -or $cleanupErrors.Count -ne 0 -or !$evidenceComplete) {
    $reason = if ($null -ne $failure) { $failure } else { 'CORE20_CLEANUP_UNCERTAIN' }
    Write-Error "CORE20_OWNER_ACCEPTANCE_FAILED reason=$reason cleanup=$($cleanupErrors -join ',')" -ErrorAction Continue
    exit 1
}

if ($OwnerInteractivePreview) {
    Write-Output "CORE20_OWNER_PREVIEW_CLOSED run=$runId"
    Write-Output 'CORE20_OWNER_CLEANUP_OK containers=0 networks=0 volumes=0 staging=0 lock=0 bitmap=exact'
} else {
    $evidenceBytes = [long]((Get-ChildItem -Force -File -LiteralPath $evidence | Measure-Object -Property Length -Sum).Sum)
    Write-Output "CORE20_OWNER_CAPTURE_OK run=$runId owner_evidence=screenshots11,manifest1,files12,bytes=$evidenceBytes"
    Write-Output 'CORE20_OWNER_CLEANUP_OK containers=0 networks=0 volumes=0 staging=0 lock=0 bitmap=exact'
    Write-Output "CORE20_OWNER_EVIDENCE_PATH=$evidence"
}
