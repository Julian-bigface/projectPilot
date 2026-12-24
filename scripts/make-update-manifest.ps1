# Generate Tauri updater manifest (latest.json) for the NSIS installer built by build-desktop.ps1.
# Upload everything in release-artifacts/update/ to the directory that serves latest.json.
param(
    # Defaults to the directory of plugins.updater.endpoints[0] in tauri.conf.json.
    [string]$BaseUrl = "",
    # Defaults to commit subjects since the previous v* git tag.
    [string]$Notes = ""
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$TauriConf = Get-Content (Join-Path $Root "src-tauri\tauri.conf.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$AppVersion = $TauriConf.version

if (-not $BaseUrl) {
    $Endpoint = @($TauriConf.plugins.updater.endpoints)[0]
    if (-not $Endpoint) {
        throw "No plugins.updater.endpoints in tauri.conf.json; pass -BaseUrl."
    }
    $BaseUrl = $Endpoint.Substring(0, $Endpoint.LastIndexOf("/"))
}
$BaseUrl = $BaseUrl.TrimEnd("/")

if (-not $Notes) {
    $PrevTag = @(git tag --list "v*" --sort=-v:refname) |
        Where-Object { $_ -and $_ -ne "v$AppVersion" } |
        Select-Object -First 1
    if ($PrevTag) {
        $Subjects = @(git log "$PrevTag..HEAD" --no-merges --pretty=format:"- %s")
    } else {
        Write-Warning "No previous v* tag; using the last 20 commits as release notes (pass -Notes to override)."
        $Subjects = @(git log -n 20 --no-merges --pretty=format:"- %s")
    }
    $Notes = ($Subjects -join "`n").Trim()
}

$BundleDir = Join-Path $Root "src-tauri\target\release\bundle\nsis"
$Installer = Get-ChildItem (Join-Path $BundleDir "*_${AppVersion}_x64-setup.exe") -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
if (-not $Installer) {
    throw "Installer for v$AppVersion not found under $BundleDir. Run scripts/build-desktop.ps1 first."
}
$SigPath = "$($Installer.FullName).sig"
if (-not (Test-Path $SigPath)) {
    throw "Missing updater signature: $SigPath (was TAURI_SIGNING_PRIVATE_KEY set during build?)"
}

# Server-friendly file name (no spaces); the signature covers file content, not its name.
$PublishedName = "ProjectPilot_${AppVersion}_x64-setup.exe"
$OutDir = Join-Path $Root "release-artifacts\update"
if (Test-Path $OutDir) {
    Remove-Item -Recurse -Force $OutDir
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Copy-Item -Force $Installer.FullName (Join-Path $OutDir $PublishedName)
Copy-Item -Force $SigPath (Join-Path $OutDir "$PublishedName.sig")

$Manifest = [ordered]@{
    version   = $AppVersion
    notes     = $Notes
    pub_date  = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    platforms = [ordered]@{
        "windows-x86_64" = [ordered]@{
            signature = (Get-Content $SigPath -Raw -Encoding UTF8).Trim()
            url       = "$BaseUrl/$PublishedName"
        }
    }
}
$ManifestPath = Join-Path $OutDir "latest.json"
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($ManifestPath, ($Manifest | ConvertTo-Json -Depth 5), $Utf8NoBom)

Write-Host "==> Update package ready: $OutDir"
Write-Host "    $PublishedName"
Write-Host "    $PublishedName.sig"
Write-Host "    latest.json  (url: $BaseUrl/$PublishedName)"
Write-Host "    Upload these files to: $BaseUrl/"
