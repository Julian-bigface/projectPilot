---
description: Project Pilot 仓库内 AI 与开发者协作约定
alwaysApply: true
---

# Project Pilot 协作约定

Project Pilot 是 Tauri 2 桌面应用：Tauri 壳用 WebView 加载 `frontend/`（React + Vite + TypeScript）的界面，业务在 FastAPI + SQLite 后端，桌面版以 PyInstaller sidecar 内置。目录结构与启动方式见 [`README.md`](README.md)。

## 约束

- Tauri 壳只管窗口、系统托盘、开机自启、每日趋势提醒窗口、sidecar 生命周期、外链和在线更新，业务逻辑不写进 Rust。
- 前端不依赖 Tauri IPC（生产态页面来自 sidecar 的 HTTP 地址）；需要壳能力时用「同源导航 + Rust `on_navigation` 拦截」。
- 前端功能在桌面与浏览器开发态都要能用；仅桌面可用的入口用 `isDesktopShell()` 判断。
- 改了后端 API，在仓库根目录运行 `python scripts/export_openapi.py`，提交 [`contracts/openapi.json`](contracts/openapi.json)，并同步前端调用方。
- 后端按业务领域组织（已落地 `backend/app/domains/library/` 与 `backend/app/domains/discovery/`），其他模块只从领域门面导入；分层约束以 `backend/tests/test_library_layering.py` 与 `backend/tests/test_discovery_layering.py` 为准。
- 版本号只用 `scripts/bump-version.ps1` 修改：桌面壳会校验 sidecar 版本，不一致拒绝启动。
- 更新签名私钥不提交；`docs/` 是本地私有目录，不提交。
