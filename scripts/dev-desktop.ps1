# One-command desktop development: FastAPI (uvicorn --reload, :8000) + `tauri dev` (Vite :5273 in a WebView).
# Minimize goes to the taskbar. Closing asks whether to hide to the tray or quit; quit stops the backend.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# tauri-build 要求 externalBin 文件存在；debug 模式实际走 uvicorn :8000，不会启动 sidecar。
$Sidecar = Join-Path $Root "src-tauri\binaries\project-pilot-api-x86_64-pc-windows-msvc.exe"
if (-not (Test-Path $Sidecar)) {
    Write-Host "==> Sidecar missing; writing a debug placeholder (desktop dev uses uvicorn, not this exe) ..."
    $BinDir = Split-Path -Parent $Sidecar
    New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
    $StubSrc = Join-Path $env:TEMP "project-pilot-sidecar-stub.rs"
    Set-Content -Path $StubSrc -Value "fn main() {}" -Encoding ascii
    & rustc $StubSrc -O -o $Sidecar
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Sidecar)) {
        throw "Failed to create debug sidecar placeholder at $Sidecar. Install Rust, or run scripts/build-sidecar.ps1."
    }
}

# debug 窗口加载 Vite，但 tauri-build 仍要求 frontendDist 与 bundle.resources 路径存在。
foreach ($DistDir in @(
    (Join-Path $Root "frontend\dist"),
    (Join-Path $Root "src-tauri\resources\dist")
)) {
    $IndexHtml = Join-Path $DistDir "index.html"
    if (-not (Test-Path $IndexHtml)) {
        Write-Host "==> Creating debug placeholder: $IndexHtml"
        New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
        Set-Content -Path $IndexHtml -Value "<!doctype html><title>Project Pilot dev</title>" -Encoding utf8
    }
}

Write-Host "==> Starting backend on http://127.0.0.1:8000 ..."
$Backend = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory (Join-Path $Root "backend") `
    -NoNewWindow -PassThru

try {
    Write-Host "==> Starting Tauri dev shell (Vite + WebView) ..."
    # 必须在仓库根目录启动：Tauri CLI 只在当前目录及其子目录查找 tauri.conf.json。
    # `npm --prefix frontend run` 会把工作目录切到 frontend/，从而找不到 ../src-tauri。
    npx.cmd --prefix frontend tauri dev --config src-tauri/tauri.conf.json
    if ($LASTEXITCODE -ne 0) {
        throw "Tauri dev failed (exit code $LASTEXITCODE)."
    }
} finally {
    if ($Backend -and -not $Backend.HasExited) {
        Write-Host "==> Stopping backend (pid $($Backend.Id)) ..."
        # --reload spawns a worker child; kill the whole tree.
        taskkill /PID $Backend.Id /T /F | Out-Null
    }
}
