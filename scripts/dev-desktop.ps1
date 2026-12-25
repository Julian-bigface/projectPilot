# One-command desktop development: FastAPI (uvicorn --reload, :8000) + `tauri dev` (Vite :5273 in a WebView).
# Closing the Tauri window hides it to the tray; quit from the tray menu to stop the backend.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "==> Starting backend on http://127.0.0.1:8000 ..."
$Backend = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory (Join-Path $Root "backend") `
    -NoNewWindow -PassThru

try {
    Write-Host "==> Starting Tauri dev shell (Vite + WebView) ..."
    npm.cmd --prefix frontend run tauri:dev
} finally {
    if ($Backend -and -not $Backend.HasExited) {
        Write-Host "==> Stopping backend (pid $($Backend.Id)) ..."
        # --reload spawns a worker child; kill the whole tree.
        taskkill /PID $Backend.Id /T /F | Out-Null
    }
}
