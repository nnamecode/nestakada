[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://127.0.0.1:18085',
    [string]$OutputDirectory = 'deliverables/estakada-approved-html-template-2.0-2026-11-29',
    [string]$OutputArchive = 'deliverables/estakada-approved-html-template-2.0-2026-11-29.zip'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$deliverables = [IO.Path]::GetFullPath((Join-Path $repo 'deliverables'))
$routeMapPath = Join-Path $repo 'docs\analytics-route-map.csv'
$outputRoot = [IO.Path]::GetFullPath((Join-Path $repo $OutputDirectory))
$archivePath = [IO.Path]::GetFullPath((Join-Path $repo $OutputArchive))
$utf8 = [Text.UTF8Encoding]::new($false)
$baseUri = [Uri]::new($BaseUrl.TrimEnd('/') + '/')

function Fail-Export([string]$Code) { throw $Code }

function Assert-DirectChild([string]$Parent, [string]$Path) {
    if (![string]::Equals([IO.Path]::GetDirectoryName($Path), $Parent, [StringComparison]::OrdinalIgnoreCase)) {
        Fail-Export 'TEMPLATE2_OUTPUT_PATH_INVALID'
    }
}

function Get-RouteKey([Uri]$Uri) {
    $path = $Uri.AbsolutePath
    if ($path.Length -gt 1) { $path = $path.TrimEnd('/') }
    return $path + $Uri.Query
}

function Get-RouteOutput([Uri]$Uri) {
    $path = $Uri.AbsolutePath.Trim('/')
    $relative = if ([string]::IsNullOrEmpty($path)) { 'index.html' } else { "$path/index.html" }
    if (![string]::IsNullOrEmpty($Uri.Query)) {
        if ($Uri.Query -notmatch '^\?page=(?<page>[1-9][0-9]*)$') { Fail-Export 'TEMPLATE2_ROUTE_QUERY_UNSUPPORTED' }
        $relative = if ([string]::IsNullOrEmpty($path)) {
            "page-$($Matches.page)/index.html"
        } else {
            "$path/page-$($Matches.page)/index.html"
        }
    }
    return $relative
}

function Get-ContainedOutputPath([string]$Relative) {
    if ([IO.Path]::IsPathRooted($Relative) -or $Relative -match '(^|[\\/])\.\.([\\/]|$)') {
        Fail-Export 'TEMPLATE2_RELATIVE_PATH_INVALID'
    }
    $full = [IO.Path]::GetFullPath((Join-Path $outputRoot $Relative))
    $prefix = $outputRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if (!$full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { Fail-Export 'TEMPLATE2_OUTPUT_ESCAPE' }
    return $full
}

function Get-AssetRelative([Uri]$Uri) {
    $path = [Uri]::UnescapeDataString($Uri.AbsolutePath).TrimStart('/')
    if ($path -notmatch '^(static|media)/[A-Za-z0-9_./%+-]+$' -or $path -match '(^|/)\.\.(/|$)') {
        Fail-Export 'TEMPLATE2_ASSET_PATH_INVALID'
    }
    return $path
}

function Get-RelativeLink([string]$FromFile, [string]$ToFile) {
    $relative = [IO.Path]::GetRelativePath([IO.Path]::GetDirectoryName($FromFile), $ToFile)
    return $relative.Replace([IO.Path]::DirectorySeparatorChar, '/')
}

function Resolve-DocumentUri([string]$Raw, [Uri]$DocumentUri) {
    if ([string]::IsNullOrWhiteSpace($Raw) -or $Raw.StartsWith('#')) { return $null }
    if ($Raw -match '^(?i)(mailto:|tel:|javascript:|data:)') { return $null }
    try { $resolved = [Uri]::new($DocumentUri, $Raw) } catch { Fail-Export 'TEMPLATE2_URL_INVALID' }
    if ($resolved.Scheme -notin @('http', 'https')) { return $null }
    if (![string]::Equals($resolved.Scheme, $baseUri.Scheme, [StringComparison]::OrdinalIgnoreCase) -or
        ![string]::Equals($resolved.Authority, $baseUri.Authority, [StringComparison]::OrdinalIgnoreCase)) {
        return $null
    }
    return $resolved
}

function Invoke-LocalGet([Net.Http.HttpClient]$Client, [Uri]$Uri, [bool]$AllowSingleRedirect = $false, [Threading.CancellationTokenSource]$Deadline = $null) {
    if (![string]::Equals($Uri.Scheme, $baseUri.Scheme, [StringComparison]::OrdinalIgnoreCase) -or
        ![string]::Equals($Uri.Authority, $baseUri.Authority, [StringComparison]::OrdinalIgnoreCase)) {
        Fail-Export 'TEMPLATE2_EXTERNAL_FETCH_REFUSED'
    }
    $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::Get, $Uri)
    $response = $null
    $ownsDeadline = $null -eq $Deadline
    if ($ownsDeadline) { $Deadline = [Threading.CancellationTokenSource]::new(20000) }
    try {
        $response = $Client.SendAsync(
            $request,
            [Net.Http.HttpCompletionOption]::ResponseHeadersRead,
            $Deadline.Token
        ).GetAwaiter().GetResult()
        if ([int]$response.StatusCode -in @(301, 302, 307, 308)) {
            if (!$AllowSingleRedirect -or $null -eq $response.Headers.Location) {
                Fail-Export 'TEMPLATE2_REDIRECT_REFUSED'
            }
            $redirect = [Uri]::new($Uri, $response.Headers.Location)
            if ($redirect.Scheme -cne $baseUri.Scheme -or $redirect.Authority -cne $baseUri.Authority -or
                ![string]::IsNullOrEmpty($redirect.Fragment)) {
                Fail-Export 'TEMPLATE2_REDIRECT_TARGET_INVALID'
            }
            $followed = Invoke-LocalGet $Client $redirect $false $Deadline
            $followed.Redirected = $true
            return $followed
        }
        if ([int]$response.StatusCode -ne 200) { Fail-Export 'TEMPLATE2_HTTP_STATUS_FAILED' }
        if ($response.Headers.Location) { Fail-Export 'TEMPLATE2_REDIRECT_REFUSED' }
        if ($response.Content.Headers.ContentEncoding.Count -ne 0) { Fail-Export 'TEMPLATE2_CONTENT_ENCODING_UNEXPECTED' }
        if ($null -ne $response.Content.Headers.ContentLength -and
            [long]$response.Content.Headers.ContentLength -gt 32MB) {
            Fail-Export 'TEMPLATE2_RESPONSE_SIZE_INVALID'
        }
        $stream = $response.Content.ReadAsStreamAsync($Deadline.Token).GetAwaiter().GetResult()
        $memory = [IO.MemoryStream]::new()
        try {
            $buffer = [byte[]]::new(65536)
            $total = [long]0
            while (($read = $stream.ReadAsync($buffer, 0, $buffer.Length, $Deadline.Token).GetAwaiter().GetResult()) -gt 0) {
                $total += $read
                if ($total -gt 32MB) { Fail-Export 'TEMPLATE2_RESPONSE_SIZE_INVALID' }
                $memory.Write($buffer, 0, $read)
            }
            if ($total -eq 0) { Fail-Export 'TEMPLATE2_RESPONSE_SIZE_INVALID' }
            $bytes = $memory.ToArray()
        } finally {
            $stream.Dispose()
            $memory.Dispose()
        }
        return [pscustomobject]@{
            Bytes = $bytes
            ContentType = [string]$response.Content.Headers.ContentType.MediaType
            FinalUri = $Uri
            Redirected = $false
        }
    } catch {
        if ([string]$_.Exception.Message -match '^TEMPLATE2_[A-Z0-9_]+$') { throw }
        if ($Deadline.IsCancellationRequested) { Fail-Export 'TEMPLATE2_HTTP_TIMEOUT' }
        Fail-Export 'TEMPLATE2_HTTP_TRANSPORT_FAILED'
    } finally {
        if ($null -ne $response) { $response.Dispose() }
        $request.Dispose()
        if ($ownsDeadline) { $Deadline.Dispose() }
    }
}

if ($baseUri.AbsoluteUri -cne 'http://127.0.0.1:18085/') {
    Fail-Export 'TEMPLATE2_BASE_URL_INVALID'
}
if (!(Test-Path -LiteralPath $routeMapPath -PathType Leaf)) { Fail-Export 'TEMPLATE2_ROUTE_MAP_MISSING' }
if (!(Test-Path -LiteralPath $deliverables -PathType Container)) { Fail-Export 'TEMPLATE2_DELIVERABLES_MISSING' }
$deliverablesItem = Get-Item -Force -LiteralPath $deliverables
if ($deliverablesItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { Fail-Export 'TEMPLATE2_DELIVERABLES_REPARSE' }
Assert-DirectChild $deliverables $outputRoot
Assert-DirectChild $deliverables $archivePath
if (Test-Path -LiteralPath $outputRoot) { Fail-Export 'TEMPLATE2_OUTPUT_EXISTS' }
if (Test-Path -LiteralPath $archivePath) { Fail-Export 'TEMPLATE2_ARCHIVE_EXISTS' }

$rows = @(Import-Csv -LiteralPath $routeMapPath)
if ($rows.Count -ne 115) { Fail-Export 'TEMPLATE2_ROUTE_COUNT_INVALID' }
$expectedMapIds = @(1..115 | ForEach-Object { 'MAP-{0:D3}' -f $_ })
$actualMapIds = @($rows | ForEach-Object { [string]$_.map_id } | Sort-Object -Unique)
if (($actualMapIds -join "`n") -cne ($expectedMapIds -join "`n")) { Fail-Export 'TEMPLATE2_MAP_SET_INVALID' }
$routeByKey = @{}
$routeRecords = [Collections.Generic.List[object]]::new()
$routeOutputs = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
foreach ($row in $rows) {
    if ([string]$row.map_id -notmatch '^MAP-[0-9]{3}$' -or [string]$row.requested_path -notmatch '^/') {
        Fail-Export 'TEMPLATE2_ROUTE_SHAPE_INVALID'
    }
    $uri = [Uri]::new($baseUri, [string]$row.requested_path)
    if ($uri.Scheme -cne $baseUri.Scheme -or $uri.Authority -cne $baseUri.Authority -or
        ![string]::IsNullOrEmpty($uri.Fragment)) {
        Fail-Export 'TEMPLATE2_ROUTE_ORIGIN_INVALID'
    }
    $key = Get-RouteKey $uri
    if ($routeByKey.ContainsKey($key)) { Fail-Export 'TEMPLATE2_ROUTE_DUPLICATE' }
    $relative = Get-RouteOutput $uri
    if (!$routeOutputs.Add($relative)) { Fail-Export 'TEMPLATE2_ROUTE_OUTPUT_DUPLICATE' }
    $record = [pscustomobject]@{ MapId=[string]$row.map_id; Uri=$uri; Key=$key; Relative=$relative }
    $routeByKey[$key] = $record
    $routeRecords.Add($record)
}

$handler = [Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $false
$handler.UseProxy = $false
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(20)
$client.DefaultRequestHeaders.TryAddWithoutValidation('Accept-Encoding', 'identity') | Out-Null
$assetQueue = [Collections.Generic.Queue[Uri]]::new()
$assetSeen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$assetRecords = [Collections.Generic.List[object]]::new()
$htmlRecords = [Collections.Generic.List[object]]::new()
$totalHtmlBytes = [long]0
$totalAssetBytes = [long]0
$photoStripSourceAsset = $null

try {
    New-Item -ItemType Directory -Path $outputRoot | Out-Null

    foreach ($route in $routeRecords) {
        $result = Invoke-LocalGet $client $route.Uri $true
        if ($result.ContentType -cne 'text/html') { Fail-Export 'TEMPLATE2_HTML_CONTENT_TYPE_INVALID' }
        $totalHtmlBytes += [long]$result.Bytes.Length
        if ($totalHtmlBytes -gt 64MB) { Fail-Export 'TEMPLATE2_HTML_TOTAL_SIZE_INVALID' }
        $html = $utf8.GetString($result.Bytes)
        if ($html -notmatch '(?i)<!doctype html>' -or $html -notmatch 'id="estakada-public-v4"') {
            Fail-Export 'TEMPLATE2_HTML_SHAPE_INVALID'
        }
        if ($route.MapId -ceq 'MAP-001') {
            $photoSources = [Collections.Generic.List[string]]::new()
            foreach ($imageMatch in [regex]::Matches($html, '<img\b[^>]*>', [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
                $classMatch = [regex]::Match(
                    $imageMatch.Value,
                    '\bclass\s*=\s*(?<quote>["''])(?<classes>[^"'']*)\k<quote>',
                    [Text.RegularExpressions.RegexOptions]::IgnoreCase
                )
                if (!$classMatch.Success) { continue }
                $classTokens = @($classMatch.Groups['classes'].Value -split '\s+' | Where-Object { $_ })
                if ($classTokens -cnotcontains 'es-photo-strip-image') { continue }
                $srcMatch = [regex]::Match(
                    $imageMatch.Value,
                    '\bsrc\s*=\s*(?<quote>["''])(?<src>[^"'']+)\k<quote>',
                    [Text.RegularExpressions.RegexOptions]::IgnoreCase
                )
                if (!$srcMatch.Success) { Fail-Export 'TEMPLATE2_PHOTO_STRIP_SOURCE_INVALID' }
                $photoSources.Add($srcMatch.Groups['src'].Value)
            }
            if ($photoSources.Count -ne 1) { Fail-Export 'TEMPLATE2_PHOTO_STRIP_SOURCE_MISSING' }
            $photoStripSourceAsset = Resolve-DocumentUri $photoSources[0] $result.FinalUri
            if ($null -eq $photoStripSourceAsset -or
                !$photoStripSourceAsset.AbsolutePath.StartsWith('/media/', [StringComparison]::OrdinalIgnoreCase) -or
                ![string]::IsNullOrEmpty($photoStripSourceAsset.Query) -or
                ![string]::IsNullOrEmpty($photoStripSourceAsset.Fragment)) {
                Fail-Export 'TEMPLATE2_PHOTO_STRIP_SOURCE_INVALID'
            }
        }
        $outputFile = Get-ContainedOutputPath $route.Relative
        New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($outputFile)) | Out-Null
        $pattern = '(?<prefix>\b(?:href|src|data-href|action)\s*=\s*)(?<quote>["''])(?<url>[^"'']+)(\k<quote>)'
        $rewritten = [regex]::Replace($html, $pattern, {
            param($match)
            $raw = $match.Groups['url'].Value
            $resolved = Resolve-DocumentUri $raw $result.FinalUri
            if ($null -eq $resolved) { return $match.Value }
            $fragment = $resolved.Fragment
            $assetPath = $resolved.AbsolutePath
            if ($assetPath.StartsWith('/static/', [StringComparison]::OrdinalIgnoreCase) -or
                $assetPath.StartsWith('/media/', [StringComparison]::OrdinalIgnoreCase)) {
                $assetUri = [UriBuilder]::new($resolved)
                $assetUri.Fragment = ''
                $assetUri.Query = ''
                $asset = $assetUri.Uri
                if ($assetSeen.Add($asset.AbsoluteUri)) { $assetQueue.Enqueue($asset) }
                $assetFile = Get-ContainedOutputPath (Get-AssetRelative $asset)
                $replacement = (Get-RelativeLink $outputFile $assetFile) + $fragment
                return $match.Groups['prefix'].Value + $match.Groups['quote'].Value + $replacement + $match.Groups['quote'].Value
            }
            $routeKey = Get-RouteKey $resolved
            if (!$routeByKey.ContainsKey($routeKey)) { Fail-Export 'TEMPLATE2_INTERNAL_ROUTE_UNMAPPED' }
            $targetFile = Get-ContainedOutputPath $routeByKey[$routeKey].Relative
            $replacement = (Get-RelativeLink $outputFile $targetFile) + $fragment
            return $match.Groups['prefix'].Value + $match.Groups['quote'].Value + $replacement + $match.Groups['quote'].Value
        })
        [IO.File]::WriteAllText($outputFile, $rewritten, $utf8)
        $htmlRecords.Add([pscustomobject]@{
            MapId=$route.MapId
            Route=$route.Key
            FinalRoute=(Get-RouteKey $result.FinalUri)
            Redirected=[bool]$result.Redirected
            File=$route.Relative
        })
    }

    while ($assetQueue.Count -gt 0) {
        if ($assetSeen.Count -gt 1024) { Fail-Export 'TEMPLATE2_ASSET_COUNT_INVALID' }
        $assetUri = $assetQueue.Dequeue()
        $relative = Get-AssetRelative $assetUri
        $outputFile = Get-ContainedOutputPath $relative
        $result = Invoke-LocalGet $client $assetUri
        $assetBytes = $result.Bytes
        if ($relative -ceq 'static/pages/public_home.css') {
            if ($null -eq $photoStripSourceAsset) { Fail-Export 'TEMPLATE2_PHOTO_STRIP_SOURCE_MISSING' }
            $photoSourceFile = Get-ContainedOutputPath (Get-AssetRelative $photoStripSourceAsset)
            $photoLink = Get-RelativeLink $outputFile $photoSourceFile
            $cssText = $utf8.GetString($assetBytes)
            $fallback = '../media/design-concepts/photo-strip-v4/exterior-bays-bright-v1.webp'
            if ([regex]::Matches($cssText, [regex]::Escape($fallback)).Count -ne 1) {
                Fail-Export 'TEMPLATE2_PHOTO_STRIP_FALLBACK_SHAPE_INVALID'
            }
            $cssText = $cssText.Replace($fallback, $photoLink)
            $assetBytes = $utf8.GetBytes($cssText)
        }
        $totalAssetBytes += [long]$assetBytes.Length
        if ($totalAssetBytes -gt 256MB) { Fail-Export 'TEMPLATE2_ASSET_TOTAL_SIZE_INVALID' }
        New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($outputFile)) | Out-Null
        [IO.File]::WriteAllBytes($outputFile, $assetBytes)
        $assetRecords.Add([pscustomobject]@{ Url=$assetUri.AbsolutePath; File=$relative; Bytes=$assetBytes.Length; ContentType=$result.ContentType })

        if ($result.ContentType -ceq 'text/css') {
            $css = $utf8.GetString($assetBytes)
            foreach ($match in [regex]::Matches($css, 'url\(\s*["'']?(?<url>[^)"'']+)["'']?\s*\)', [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
                $raw = $match.Groups['url'].Value.Trim()
                if ($raw.StartsWith('data:', [StringComparison]::OrdinalIgnoreCase)) { continue }
                $resolved = Resolve-DocumentUri $raw $assetUri
                if ($null -eq $resolved) { Fail-Export 'TEMPLATE2_CSS_EXTERNAL_ASSET_REFUSED' }
                $builder = [UriBuilder]::new($resolved); $builder.Fragment=''; $builder.Query=''; $dependency=$builder.Uri
                if ($assetSeen.Add($dependency.AbsoluteUri)) { $assetQueue.Enqueue($dependency) }
            }
        }
    }

    $htmlFiles = @(Get-ChildItem -LiteralPath $outputRoot -Recurse -File -Filter '*.html')
    if ($htmlFiles.Count -ne 115) { Fail-Export 'TEMPLATE2_HTML_OUTPUT_COUNT_INVALID' }
    foreach ($file in $htmlFiles) {
        $content = [IO.File]::ReadAllText($file.FullName, $utf8)
        foreach ($match in [regex]::Matches($content, '\b(?:href|src|data-href|action)\s*=\s*["''](?<url>[^"'']+)["'']', [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
            $raw = $match.Groups['url'].Value
            if ($raw -match '^(?i)(https?://|mailto:|tel:|javascript:|data:|#)') { continue }
            $clean = ($raw -split '[#?]', 2)[0]
            if ([string]::IsNullOrEmpty($clean)) { continue }
            $target = [IO.Path]::GetFullPath((Join-Path $file.DirectoryName $clean.Replace('/', [IO.Path]::DirectorySeparatorChar)))
            $prefix = $outputRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
            if (!$target.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or !(Test-Path -LiteralPath $target -PathType Leaf)) {
                Fail-Export 'TEMPLATE2_OFFLINE_REFERENCE_MISSING'
            }
        }
    }

    $readme = @"
Утверждённый HTML-шаблон 2.0 — локальная офлайн-копия фактически отрендерированного сайта «Эстакада».

Откройте index.html в браузере. Внутренние ссылки ведут на локальные HTML-файлы.
В архив включены exact115 страниц и только реально подключённые локальные CSS, JavaScript, шрифты и изображения.
Внешние ссылки сохранены как ссылки, но внешние ресурсы при сборке не скачивались.
Заявка остаётся default-off. Архив не является deploy-пакетом и не разрешает VPS/live/cutover.

Сборка: 29 ноября 2026 года.
"@
    [IO.File]::WriteAllText((Join-Path $outputRoot 'README.txt'), $readme, $utf8)

    $files = @(Get-ChildItem -LiteralPath $outputRoot -Recurse -File | Sort-Object FullName)
    $manifestFiles = @($files | ForEach-Object {
        [ordered]@{
            path = $_.FullName.Substring($outputRoot.Length).TrimStart('\').Replace('\','/')
            bytes = [long]$_.Length
            sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant()
        }
    })
    $manifest = [ordered]@{
        schema = 'estakada.approved-html-template-2.0-v1'
        generatedAt = '2026-11-29'
        routeCount = 115
        routes = @($htmlRecords | ForEach-Object {
            [ordered]@{
                mapId=$_.MapId
                route=$_.Route
                finalRoute=$_.FinalRoute
                redirected=$_.Redirected
                file=$_.File
            }
        })
        assets = $assetRecords.Count
        htmlBytes = $totalHtmlBytes
        assetBytes = $totalAssetBytes
        files = $manifestFiles
    }
    [IO.File]::WriteAllText((Join-Path $outputRoot 'manifest.json'), ($manifest | ConvertTo-Json -Depth 5) + "`n", $utf8)

    $archiveSourceFiles = @(Get-ChildItem -LiteralPath $outputRoot -Recurse -File | Sort-Object FullName)
    $archiveStream = [IO.File]::Open(
        $archivePath,
        [IO.FileMode]::CreateNew,
        [IO.FileAccess]::ReadWrite,
        [IO.FileShare]::None
    )
    $createdArchive = $null
    try {
        $createdArchive = [IO.Compression.ZipArchive]::new(
            $archiveStream,
            [IO.Compression.ZipArchiveMode]::Create,
            $true,
            $utf8
        )
        foreach ($file in $archiveSourceFiles) {
            $relative = $file.FullName.Substring($outputRoot.Length).TrimStart('\').Replace('\','/')
            $entry = $createdArchive.CreateEntry($relative, [IO.Compression.CompressionLevel]::Optimal)
            $sourceStream = [IO.File]::Open(
                $file.FullName,
                [IO.FileMode]::Open,
                [IO.FileAccess]::Read,
                [IO.FileShare]::Read
            )
            $entryStream = $entry.Open()
            try { $sourceStream.CopyTo($entryStream) }
            finally { $entryStream.Dispose(); $sourceStream.Dispose() }
        }
    } finally {
        if ($null -ne $createdArchive) { $createdArchive.Dispose() }
        $archiveStream.Dispose()
    }

    $zip = [IO.Compression.ZipFile]::OpenRead($archivePath)
    try {
        $diskFiles = @(Get-ChildItem -LiteralPath $outputRoot -Recurse -File)
        if ($zip.Entries.Count -ne $diskFiles.Count) { Fail-Export 'TEMPLATE2_ARCHIVE_ENTRY_COUNT_INVALID' }
        $diskByRelative = @{}
        foreach ($file in $diskFiles) {
            $relative = $file.FullName.Substring($outputRoot.Length).TrimStart('\').Replace('\','/')
            if ($diskByRelative.ContainsKey($relative)) { Fail-Export 'TEMPLATE2_DISK_FILE_DUPLICATE' }
            $diskByRelative[$relative] = $file
        }
        $entryNames = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        foreach ($entry in $zip.Entries) {
            if ([string]::IsNullOrEmpty($entry.Name) -or $entry.FullName.StartsWith('/') -or
                $entry.FullName.Contains('\') -or $entry.FullName.Contains(':') -or
                $entry.FullName -match '(^|/)\.\.(/|$)' -or !$entryNames.Add($entry.FullName) -or
                !$diskByRelative.ContainsKey($entry.FullName)) {
                Fail-Export 'TEMPLATE2_ARCHIVE_ENTRY_INVALID'
            }
            $diskFile = $diskByRelative[$entry.FullName]
            if ([long]$entry.Length -ne [long]$diskFile.Length) { Fail-Export 'TEMPLATE2_ARCHIVE_LENGTH_MISMATCH' }
            $entryStream = $entry.Open()
            $sha = [Security.Cryptography.SHA256]::Create()
            try {
                $entryHash = [Convert]::ToHexString($sha.ComputeHash($entryStream)).ToLowerInvariant()
            } finally {
                $sha.Dispose()
                $entryStream.Dispose()
            }
            $diskHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $diskFile.FullName).Hash.ToLowerInvariant()
            if ($entryHash -cne $diskHash) { Fail-Export 'TEMPLATE2_ARCHIVE_HASH_MISMATCH' }
        }
        if ($entryNames.Count -ne $diskByRelative.Count) { Fail-Export 'TEMPLATE2_ARCHIVE_SET_MISMATCH' }
    } finally { $zip.Dispose() }

    $archive = Get-Item -LiteralPath $archivePath
    [pscustomobject]@{
        Schema = 'estakada.approved-html-template-2.0-v1'
        OutputDirectory = $outputRoot
        OutputArchive = $archivePath
        Routes = $htmlRecords.Count
        Assets = $assetRecords.Count
        HtmlBytes = $totalHtmlBytes
        AssetBytes = $totalAssetBytes
        Files = @(Get-ChildItem -LiteralPath $outputRoot -Recurse -File).Count
        ArchiveBytes = [long]$archive.Length
        Sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivePath).Hash.ToLowerInvariant()
    } | Format-List
} finally {
    $client.Dispose()
    $handler.Dispose()
}
