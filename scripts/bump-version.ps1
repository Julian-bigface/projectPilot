# Sync the app version across desktop shell, frontend and backend, then refresh the OpenAPI snapshot.
# The desktop shell refuses to start if the sidecar /health version differs from Cargo.toml,
# and the updater only offers versions greater than the installed one.
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$')]
    [string]$Version
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Set-Version {
    param([string]$RelativePath, [string]$Pattern, [int]$Count = 1)

    $path = Join-Path $Root $RelativePath
    $text = [System.IO.File]::ReadAllText($path, $Utf8NoBom)
    $regex = [regex]::new($Pattern, [System.Text.RegularExpressions.RegexOptions]::Multiline)
    if ($regex.Matches($text).Count -lt $Count) {
        throw "Version pattern not found in $RelativePath"
    }
    $updated = $regex.Replace($text, "`${1}$Version`${2}", $Count)
    [System.IO.File]::WriteAllText($path, $updated, $Utf8NoBom)
    Write-Host "    $RelativePath"
}

Write-Host "==> Setting version $Version"
Set-Version "src-tauri\tauri.conf.json" '("version"\s*:\s*")[^"]+(")'
Set-Version "src-tauri\Cargo.toml" '^(version\s*=\s*")[^"]+(")'
Set-Version "backend\pyproject.toml" '^(version\s*=\s*")[^"]+(")'
Set-Version "backend\app\main.py" '(FastAPI\([^)]*version=")[^"]+(")'
Set-Version "frontend\package.json" '^(  "version"\s*:\s*")[^"]+(")'
# Root entry and packages[""] entry; edited directly so local npm versions don't churn the lockfile.
Set-Version "frontend\package-lock.json" '("name"\s*:\s*"frontend",\s*\r?\n\s*"version"\s*:\s*")[^"]+(")' -Count 2

Write-Host "==> Refreshing contracts/openapi.json"
python scripts/export_openapi.py
if ($LASTEXITCODE -ne 0) {
    throw "export_openapi.py failed (install backend deps: cd backend; python -m pip install -e "".[dev]"")"
}

Write-Host "==> Done. Commit, then run scripts/build-desktop.ps1; tag the release as v$Version afterwards."
