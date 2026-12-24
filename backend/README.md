# Project Pilot — Backend

FastAPI service. Run from this directory:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Copy `.env.example` to `.env` and adjust if needed.

In the desktop app this service runs as a PyInstaller sidecar (`desktop_entry.py` + `project-pilot-api.spec`, built by `scripts/build-sidecar.ps1`). The Tauri shell starts it on `127.0.0.1:38472` with `DATABASE_URL`, `STATIC_DIR` and `LOG_DIR` pointing to `%LOCALAPPDATA%\ProjectPilot\`.
