---
description: Project Pilot 仓库内 AI 与开发者协作约定
alwaysApply: true
---

# AI Collaboration Guide（Project Pilot）

面向在本仓库内协作的 AI 与开发者：本项目**主打 Tauri 桌面版**——Tauri 只是轻量外壳，用 **WebView** 显示 `frontend/` 的 Web 界面；业务全部在 **FastAPI + 本地 SQLite** 后端（桌面版以 PyInstaller sidecar 形式内置）。**不包含 Tkinter、Qt 等原生桌面 GUI**。

## 产品边界（必读）

- **分发形态**：**Tauri 2 桌面应用**（`src-tauri/`，Windows NSIS 安装包，支持在线更新）。启动时拉起 FastAPI sidecar（`127.0.0.1:38472`），WebView 从 sidecar 同源加载页面与 `/api`。
- **主界面（GUI）**：**Web UI** — `frontend/`（React + Vite + TypeScript，路线 **Refine + shadcn/ui**）。同一套前端既跑在桌面 WebView 里，也能在浏览器中开发调试（Vite `http://localhost:5273`，`/api` 代理到 `:8000`）。
- **Tauri 壳的职责边界**：只负责窗口、单实例、sidecar 生命周期、外链交给系统浏览器、在线更新。**不要把业务逻辑写进 Rust**，前端**不依赖 Tauri IPC**（生产态页面来自 `http://127.0.0.1:38472`，远程页面 IPC 不可靠）；需要壳能力时沿用「同源导航 + Rust `on_navigation` 拦截」模式（见 `open-external-url.ts`、`desktop-update.ts`）。
- **不做**：**Tkinter / WinForms / Qt** 等原生桌面 GUI；若文档或讨论中出现「不要 GUI」，在本仓库语境中指 **不要这类原生控件 GUI**，**不是**「不要 Web / 不要 Tauri 壳」。
- **后端契约**：能力以 **FastAPI 路由 + OpenAPI（`/docs`、`/openapi.json`）** 暴露；新增业务优先落实为 **REST 资源与 Pydantic 模型**，并在 Web 侧对接。

## 项目组成

- **`src-tauri/`**：Tauri 2 桌面壳（Rust）；[`src/lib.rs`](src-tauri/src/lib.rs) 管理 sidecar 与窗口，[`src/updater.rs`](src-tauri/src/updater.rs) 负责在线更新；配置见 [`tauri.conf.json`](src-tauri/tauri.conf.json)。
- **`backend/`**：FastAPI 应用；入口 [`backend/app/main.py`](backend/app/main.py)；路由置于 [`backend/app/api/`](backend/app/api/)；配置与数据库会话见 [`backend/app/core/`](backend/app/core/)；sidecar 入口 [`backend/desktop_entry.py`](backend/desktop_entry.py)。
- **`frontend/`**：**正式界面**（Vite + React + TS + Refine + shadcn/ui），桌面版与浏览器共用；本地启动见根目录 [`README.md`](README.md)。
- **`scripts/`**：`dev-desktop.ps1`（桌面开发一键启动）、`build-desktop.ps1`（构建签名安装包与更新包）、`bump-version.ps1`（同步版本号）、`new-updater-key.ps1`（更新签名密钥）、`make-update-manifest.ps1`（生成 `latest.json`）、`export_openapi.py`。
- **`docs/`**：**本地私有**（已 gitignore）：产品设计、实现计划、运营稿、内部评审及每日详细变更记录（`docs/changelogs/`）。**不要** `git add docs/`。公开说明以根 [`README.md`](README.md) 与 [`assets/`](assets/) 为准。
- **`assets/`**：可公开素材（品牌图标、README 截图等），如 [`assets/screenshots/`](assets/screenshots/)。
- **[`CHANGELOG.md`](CHANGELOG.md)**：公开版本摘要，只记录面向用户的重要变化；每日工程细节写入本地 `docs/changelogs/CHANGELOG_YYYY-MM-DD.md`。
- **`contracts/`**：**API 契约快照** — [`contracts/openapi.json`](contracts/openapi.json) 与当前 FastAPI 的 `app.openapi()` 一致；说明与更新方式见 [`contracts/README.md`](contracts/README.md)。

## 修改 API 时的检查清单

1. 修改 `backend/app/api/`、`backend/app/schemas/`、`backend/app/models/`（及相关 core 配置）。
2. **在仓库根目录执行** `python scripts/export_openapi.py`，**并提交** 更新后的 [`contracts/openapi.json`](contracts/openapi.json)（与本次 API 变更同一次提交或紧随其后的提交）。
3. 检索 **HTTP 调用方**：**`frontend/`**（统一 API client / Refine `dataProvider`）、脚本、测试。
4. 若涉及鉴权：同步 Web 侧 token 与请求头（未来如有）。

## 版本与发布

- 版本号同时存在于 `src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`frontend/package.json`、`backend/pyproject.toml`、`backend/app/main.py`。**只用** `scripts/bump-version.ps1 -Version x.y.z` 修改，不要手改其中一处：桌面壳会校验 sidecar `/health` 版本与自身一致，不一致将拒绝启动；在线更新也依赖版本号递增。
- 更新签名私钥（默认 `~/.tauri/project-pilot.key`）**绝不提交**；仓库里只放公钥（`plugins.updater.pubkey`）。

## 设计原则

- **契约优先**：改动字段前对齐 OpenAPI，避免 Web 与脚本假设不一致。
- **Web 与 API 同步**：新列表/表单/看板能力对应后端资源与筛选参数；避免只做其一。
- **桌面与浏览器一致**：前端功能在桌面 WebView 与浏览器开发态都要能用；仅桌面可用的入口用 `isDesktopShell()` 判断后再显示。
- **变更可追溯**：开发迭代追加本地 `docs/changelogs/CHANGELOG_YYYY-MM-DD.md`；只有面向用户的重要变化才同步到公开 [`CHANGELOG.md`](CHANGELOG.md)。

## Web 前端路线（Refine + shadcn）

与本地实现计划（`docs/`，不上 GitHub）及现有 `frontend/` 一致：Refine 负责资源与数据层常见模式；UI 使用 shadcn/ui（源码在仓内，便于定制）；请求经 **统一出口**（如 `src/lib/api` 或 Refine `dataProvider`），避免散落 `fetch`。

## 与 disclosureDataCollect 的差异（摘要）

| 项目 | disclosureDataCollect | Project Pilot |
|------|------------------------|---------------|
| 桌面 GUI | 过渡期 **Tkinter** `client/` | **无** Tkinter / 无该形态 `client/` |
| 主界面 | 目标 **Web** `frontend/` | **Web** `frontend/`，以 **Tauri WebView 桌面壳** 分发 |

## 更新日志（强制约定）

- **私有每日记录**：`docs/changelogs/CHANGELOG_YYYY-MM-DD.md`；每天一个文件，同日多次变更继续追加。
- **公开版本摘要**：根 [`CHANGELOG.md`](CHANGELOG.md)；按版本维护，只写用户可感知的重要新增、变更和修复。
- **不要发布内部细节**：调试过程、内部评审、运营计划和私有文档链接只写入 `docs/changelogs/`。
