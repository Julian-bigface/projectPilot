# Create (or re-sync) the Tauri updater signing key pair and write the public key into tauri.conf.json.
# The private key stays outside the repo; back it up — losing it means installed apps can no longer be updated.
param(
    [string]$KeyPath = (Join-Path $HOME ".tauri\project-pilot.key"),
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PubKeyPath = "$KeyPath.pub"
if ((Test-Path $KeyPath) -and -not $Force) {
    Write-Host "==> Key exists: $KeyPath (use -Force to regenerate; old installs would stop accepting updates)"
} else {
    New-Item -ItemType Directory -Force -Path (Split-Path $KeyPath) | Out-Null
    Write-Host "==> Generating updater key pair (you will be asked for a password) ..."
    $GenerateArgs = @("--prefix", "frontend", "tauri", "signer", "generate", "-w", $KeyPath)
    if ($Force) {
        $GenerateArgs += "-f"
    }
    npx.cmd @GenerateArgs
    if ($LASTEXITCODE -ne 0) {
        throw "tauri signer generate failed (exit code $LASTEXITCODE)"
    }
}

if (-not (Test-Path $PubKeyPath)) {
    throw "Missing public key: $PubKeyPath"
}
$PubKey = (Get-Content $PubKeyPath -Raw -Encoding UTF8).Trim()

$ConfPath = Join-Path $Root "src-tauri\tauri.conf.json"
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$ConfText = [System.IO.File]::ReadAllText($ConfPath, $Utf8NoBom)
$Pattern = [regex]'("pubkey"\s*:\s*")[^"]*(")'
if (-not $Pattern.IsMatch($ConfText)) {
    throw "plugins.updater.pubkey not found in $ConfPath"
}
$ConfText = $Pattern.Replace($ConfText, "`${1}$PubKey`${2}", 1)
[System.IO.File]::WriteAllText($ConfPath, $ConfText, $Utf8NoBom)

Write-Host "==> Public key written to src-tauri/tauri.conf.json (commit it)."
Write-Host "    Private key: $KeyPath  <- keep it secret and backed up, never commit."
