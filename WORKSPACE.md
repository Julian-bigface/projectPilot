# Workspace Overview（Project Pilot）

本仓库为 **Project Pilot**：以 **Tauri 2 桌面应用** 分发。Tauri 只做轻量外壳，用 **WebView** 显示 **`frontend/` Web UI**（React + Vite + TypeScript，**Refine + shadcn/ui**）；业务由 **FastAPI + SQLite** 后端提供，桌面版中以 PyInstaller sidecar 内置并自动拉起。

**说明**：**不做 Tkinter / Qt 等原生控件 GUI**；桌面壳不承载业务逻辑，前端不依赖 Tauri IPC，**主交互即 Web 界面**。

## 子系统

| 目录 | 说明 |
|------|------|
| `src-tauri/` | **Tauri 2 桌面壳**（Rust）：`src/lib.rs` 拉起 sidecar、等待 `/health`、创建 WebView 窗口、外链交给系统浏览器；`src/updater.rs` 在线更新；`tauri.conf.json` 打包与更新配置。 |
| `backend/` | FastAPI：`app/main.py` 入口；`app/api/` 路由；`app/models/`、`app/schemas/`；`app/core/` 配置与异步数据库会话；`desktop_entry.py` + `project-pilot-api.spec` 为 sidecar 打包入口。 |
| `frontend/` | **Web 界面**（Vite + React + TS + Refine + shadcn/ui），桌面 WebView 与浏览器共用；开发默认 `http://localhost:5273`。 |
| `scripts/` | `dev-desktop.ps1` 桌面开发一键启动；`build-desktop.ps1` 构建签名安装包与更新包；`bump-version.ps1` 同步版本号；`new-updater-key.ps1` 更新签名密钥；`make-update-manifest.ps1` 生成 `latest.json`；`export_openapi.py` 重新生成契约。 |
| `docs/` | **本地私有**（gitignore）：产品设计、实现计划、运营、内部笔记和 `docs/changelogs/` 每日记录；不进 GitHub。 |
| `assets/` | 公开素材：品牌图、[`assets/screenshots/`](assets/screenshots/) 等 README 用图。 |
| [`CHANGELOG.md`](CHANGELOG.md) | 公开版本摘要，只记录面向用户的重要变化；对应版本段落也会作为在线更新说明。 |
| `contracts/` | **OpenAPI 契约**：[`contracts/openapi.json`](contracts/openapi.json) 为与当前后端一致的可提交快照，见 [`contracts/README.md`](contracts/README.md)。 |

## 运行形态与端口

| 形态 | 页面 | 后端 | 启动 |
|------|------|------|------|
| **桌面安装包** | sidecar `http://127.0.0.1:38472/` | 内置 `project-pilot-api.exe`，数据在 `%LOCALAPPDATA%\ProjectPilot\` | 双击应用 |
| **桌面开发** | Vite `http://localhost:5273`（Tauri 窗口内） | uvicorn `http://127.0.0.1:8000` | `scripts/dev-desktop.ps1` |
| **浏览器开发** | Vite `http://localhost:5273` | uvicorn `http://127.0.0.1:8000` | 后端 `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`；前端 `npm run dev` |

- **OpenAPI**：`http://127.0.0.1:8000/docs`、`http://127.0.0.1:8000/openapi.json`。
- Vite 将 `/api` 代理到 `:8000`（保留 `/api` 前缀）；端口被占用时会自动顺延。

## CORS

[`backend/app/core/config.py`](backend/app/core/config.py) 的 `cors_origins` 默认包含 Vite（`5173` / `5273`）与桌面 sidecar（`127.0.0.1:38472`）。桌面版页面与 API 同源，CORS 主要影响浏览器开发态。

## 契约（Source of Truth）

- **仓内快照**：[`contracts/openapi.json`](contracts/openapi.json) 为 AI 与前端协作时的稳定引用；**每次后端 API 变更后**在根目录执行 `python scripts/export_openapi.py` 更新并提交。
- **运行中服务**：`http://127.0.0.1:8000/openapi.json` 应与上述快照由同一 `app` 生成，内容一致。

## Cursor 工作区

请在仓库 **根目录** 打开 Cursor，使 `src-tauri`、`backend`、`frontend`、`contracts`、`docs` 处于同一上下文。

## 规则摘要

- API 或模型变更：同步 **`frontend/`** 调用层与类型；**并运行** `python scripts/export_openapi.py` **更新** `contracts/openapi.json`。
- 版本号：只用 `scripts/bump-version.ps1` 修改（5 处必须一致，否则桌面壳拒绝启动 sidecar）。
- **每次迭代**：追加本地 `docs/changelogs/CHANGELOG_YYYY-MM-DD.md`；发版时将用户可感知变化提炼到根 [`CHANGELOG.md`](CHANGELOG.md)。
- **GUI 口径**：**Web UI = 主界面**，以 **Tauri WebView 桌面壳** 分发；**非 Tkinter / 非原生控件 GUI**。
