

# Project Pilot

**本地 GitHub 项目探索 + 整理 + 内容工厂 一体化工具**

Tauri 桌面应用 · FastAPI + SQLite · React + Refine + shadcn/ui · AI Agent Loop

[✨ Features](#features) · [📸 Screenshots](#screenshots) · [🚀 Quick Start](#quick-start) · [🏛️ Architecture](#architecture)

> 本地 GitHub 项目探索管理工具：**发现 → 资料库整理 → 项目详情 → 内容工厂（可选推广创作）**。
>
> 以 **Windows 桌面应用** 形式分发：Tauri 只做轻量外壳，用 WebView 显示前端，业务全部由内置的本地 FastAPI 服务完成；支持**在线自动更新**。

## ✨ Features

🔍 **发现中心**

- 趋势 RSS 多榜（按 `range`、`page`、`per_page` 分页）
- **热门发布 / 最受欢迎 / 主题探索** 3 个入口
- GitHub API token 可选配（在 Settings → GitHub）
- RSS + 搜索结果 SQLite 缓存（趋势 1 小时 / 热门发布 10 分钟）
- **每条数据展示上一期 delta**，方便看增长



🗂️ **资料库（项目库）**

- 自上而下的两栏：项目库 → 文件夹树 → 项目
- **多项目库隔离**（每个库独立文件夹、标签、项目）
- 文件夹嵌套 + 拖拽排序（同级拖、跨级拖分别行为）
- 单文件子树导出/导入（`.ppb.json` 格式，便于跨机迁移）
- 软删除 + 回收站（可恢复）



🏷️ **标签 + AI 分类**

- **库内标签作用域**（每个库独立）
- AI 分类建议（多 Tag 批量建议分类）
- 项目可加多个标签（GitHub topics 自动同步）



📝 **内容工厂 · 封面 + 文案**

- **README 首屏截图** 作为封面（1242×1660，比例与像素可切）
- AI 生成封面图（基于 OpenAI 兼容 images/generations）
- **AI 风格库**：内置风格 + 库内自定义风格 + Vision 解析风格定义
- 单项目文案生成（小红书 / 公众号 / 推广 三套模板）
- README 分段翻译（按块粒度）
- **支持导出小红书格式**（含手机预览）



🤖 **AI Agent**

- **Tool Use + 事件溯源 Agent**（5 类原子工具 + 业务不变量层）
- 多轮对话，每个 Style 唯一 conversation
- 流式 NDJSON 进度反馈
- **失败兜底**：三层 try/except，失败也持久化对话
- 上下文压缩：滑动窗口 + 增量 LLM 摘要



🌐 **翻译**

- 可配置火山引擎官方翻译；接近每月 200 万免费额度时回退 Google 免费通道
- README 分段会合并可译文本后批量请求，并复用翻译通道连接
- 自定义目标语言
- 项目简介 + README 分段翻译
- 翻译设置、额度看板与配置 UI
- 支持不落库的纯文本临时翻译



🖥️ **桌面常驻**

- 最小化收到任务栏；关闭窗口时确认是缩小到系统托盘还是退出。缩到托盘后程序与本地服务继续运行
- 桌面窗口用 WebView 加载界面，可用 Ctrl + 滚轮或 Ctrl + / - 缩放页面
- 鼠标悬停托盘图标会在图标上方预览趋势弹窗，弹窗不会被任务栏挡住；移到弹窗上可继续查看，离开后收起。弹窗可拖动，钉住后离开也不会关闭。左键打开主窗口，右键菜单可打开主窗口、今日趋势或退出
- 开机自启可在账户菜单「桌面偏好」中开关，默认关闭；开启后登录 Windows 时静默进入托盘
- 每天默认 09:00 在托盘图标上方弹出今日趋势榜，时间可改，当天只自动弹出一次



## 📸 Screenshots

真实数据截图（建议 1600×900），文件在 [`assets/screenshots/`](assets/screenshots/README.md)。

**▼ 资料库主页** — 文件夹树 + 项目卡

![资料库主页](assets/screenshots/01-library.png)

**▼ 内容工厂 · 封面编辑** — README 首屏作封面

![内容工厂封面编辑](assets/screenshots/02-cover-editor.png)

**▼ AI 助手侧栏** — 多轮对话 + 工具调用 · 事件溯源

![AI 助手侧栏](assets/screenshots/03-agent-panel.png)

**▼ 发现中心** — 趋势榜 + delta 对比

![发现中心](assets/screenshots/04-discovery.png)

**▼ 风格库** — AI 风格管理 + Vision 解析

![风格库](assets/screenshots/05-style-library.png)

## 🚀 Quick Start

### 普通用户：安装桌面版

下载 `ProjectPilot_<版本>_x64-setup.exe` 安装即可，无需 Python / Node.js。数据保存在 `%LOCALAPPDATA%\ProjectPilot\`（数据库、日志、缓存），卸载重装不丢失。

应用启动后会自动检查新版本，也可以在左下角头像菜单点 **检查更新**；确认后自动下载、安装并重启。最小化会收到任务栏；关闭窗口时会询问缩小到系统托盘还是退出。桌面偏好（开机自启、每日趋势弹窗）在同一菜单中。界面可用 Ctrl + 滚轮缩放。

### 开发者：从源码运行

环境要求：**Python** 3.11+、**Node.js** 20+ LTS；桌面壳还需要 **Rust**（stable）与 WebView2（Windows 10/11 自带）。

```powershell
git clone https://github.com/<your-org>/project-pilot.git
cd project-pilot

# 一次性安装依赖
cd backend; python -m pip install -e ".[dev]"; copy .env.example .env; cd ..
cd frontend; npm install; cd ..

# 桌面开发（推荐）：同时启动 FastAPI(:8000) + Vite(:5273) + Tauri 窗口。关闭窗口时可缩小到托盘或退出；选择退出后脚本才会停掉后端
powershell -ExecutionPolicy Bypass -File scripts/dev-desktop.ps1
```

只调前端 / 后端时也可以不开 Tauri，直接在浏览器里开发：

```powershell
# 终端 1：后端
cd backend; uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
# 终端 2：前端，然后打开 http://localhost:5273
cd frontend; npm run dev
```

后端 API 文档在 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

## 🏛️ Architecture

```
┌─────────────────────── Tauri 桌面壳（Rust，src-tauri/）───────────────────────┐
│  · 单实例、窗口、托盘、开机自启、每日趋势小窗、外链、在线更新                  │
│  · 启动时拉起 sidecar，等待 /health 版本一致后再打开 WebView                   │
│                                                                              │
│   ┌──────────────── WebView ────────────────┐                                │
│   │  React + Vite + TS + Refine + shadcn/ui │  ← 页面与 /api 同源加载         │
│   └───────────────────┬─────────────────────┘                                │
└───────────────────────┼──────────────────────────────────────────────────────┘
                        │ http://127.0.0.1:38472  （页面静态文件 + /api/*）
┌───────────────────────┴──────────────────────────────────────────────────────┐
│  FastAPI sidecar（backend/，PyInstaller 打包为 project-pilot-api.exe）        │
│   api/ 路由 · schemas/ Pydantic · services/ 业务 · models/ SQLAlchemy        │
└───────────────────────┬──────────────────────────────────────────────────────┘
                        │
               SQLite  %LOCALAPPDATA%\ProjectPilot\database\project_pilot.db
```

- **Tauri 只做外壳**：不承载业务逻辑，前端也不依赖 Tauri IPC；所有能力都是 FastAPI 的 REST 接口（OpenAPI 契约见 [`contracts/`](contracts/README.md)）。
- **同一套前端两种跑法**：桌面版由 sidecar 托管 `frontend/dist`；开发时由 Vite 提供页面并把 `/api` 代理到 `:8000`。

| 运行形态 | 页面来源 | 后端 | 启动方式 |
|----------|----------|------|----------|
| 桌面安装包 | sidecar `:38472` | 内置 `project-pilot-api.exe`（自动拉起） | 双击应用 |
| 桌面开发 | Vite `:5273` | uvicorn `:8000` | `scripts/dev-desktop.ps1` |
| 浏览器开发 | Vite `:5273` | uvicorn `:8000` | 两个终端分别启动 |

## 📦 Release & Auto Update

桌面版通过 Tauri updater 在线更新：应用读取服务器上的 `latest.json`，发现更高版本后下载安装包、校验签名并静默安装。

**首次配置（只做一次）**

1. 生成签名密钥：`powershell -ExecutionPolicy Bypass -File scripts/new-updater-key.ps1`。公钥自动写入 [`src-tauri/tauri.conf.json`](src-tauri/tauri.conf.json)，私钥保存在 `~/.tauri/project-pilot.key`。**私钥务必备份且不要提交**，丢失后已安装的客户端将无法再接收更新。
2. 把 `tauri.conf.json` 中 `plugins.updater.endpoints` 改成你的服务器地址，如 `https://your-server/project-pilot/latest.json`。

**每次发版**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bump-version.ps1 -Version 0.3.0   # 同步 5 处版本号 + 刷新 OpenAPI
git commit -am "发布 0.3.0"
powershell -ExecutionPolicy Bypass -File scripts/build-desktop.ps1                  # 构建 + 签名 + 生成更新包
git tag v0.3.0
```

更新说明默认取上一个 `v*` tag 之后的提交标题；想手写可运行 `scripts/make-update-manifest.ps1 -Notes "..."`。

把 `release-artifacts/update/` 下的 3 个文件（安装包、`.sig`、`latest.json`）上传到 endpoint 所在目录即可，客户端下次启动或手动检查时就会提示更新。

> 第一个带更新功能的版本需要用户手动安装一次，之后即可在线升级。

更细的设计稿与实现计划仅在本地 `docs/` 维护（不上 GitHub）。

## 🤝 Contributing

代码协作约定见 `[AGENTS.md](AGENTS.md)`。**任何修改 API 时**必须先在仓库根目录跑 `python scripts/export_openapi.py` 并提交 [contracts/openapi.json](contracts/openapi.json)。

提交 Bug / 功能建议：在 Issues 里使用以下模板（自动加载）：

- **Bug**: 选 `🐛 Bug 报告`
- **功能建议**: 选 `✨ 功能建议`
- **提交 PR**: 见 [PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md)



## 📜 License

[MIT](LICENSE)

---

最后更新：2026-12-24 · 里程碑：**CoverStyle Agent v1.1**、**桌面版在线更新** 已完成 · 下一阶段：内容工厂深化 + Agent 推广