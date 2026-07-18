

# Project Pilot

**本地 GitHub 项目探索 + 整理 + 内容工厂 一体化工具**

FastAPI + SQLite · Web UI（React + Refine + shadcn/ui）· AI Agent Loop

[✨ Features](#features) · [📸 Screenshots](#screenshots) · [🚀 Quick Start](#quick-start) · [🏛️ Architecture](#architecture)

> 本地 GitHub 项目探索管理工具：**发现 → 资料库整理 → 项目详情 → 内容工厂（可选推广创作）**。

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

- 内置 Google 免费通道（无需 Token）
- 自定义目标语言
- 项目简介 + README 分段翻译
- 翻译设置与配置 UI
- 支持不落库的纯文本临时翻译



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

环境要求：

- **Python** 3.11+
- **Node.js** 20+ LTS

```powershell
# 1. 后端
git clone https://github.com/<your-org>/project-pilot.git
cd project-pilot
cd backend
python -m pip install -e ".[dev]"
copy .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2. 前端（新开终端）
cd frontend
npm install
npm run dev
```

打开浏览器访问 [http://localhost:5273](http://localhost:5273)（开发服务器默认端口；若被占用会自动顺延），后端 API 文档在 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

## 🏛️ Architecture

```
┌─────────────────────────────────────────────────────┐
│                       Web UI                        │
│  React + Vite + TypeScript + Refine + shadcn/ui     │
│           /libraries  /discovery  /content-factory │
└──────────────────────┬──────────────────────────────┘
                       │ /api/* （统一出口）
┌──────────────────────┴──────────────────────────────┐
│                    FastAPI                          │
│   api/  routes  schemas/  Pydantic  OpenAPI          │
│   services/  业务逻辑（library / discovery /         │
│                  content_factory / agent / 翻译）    │
│   models/  ORM (SQLAlchemy)                          │
│   core/   config + database (SQLite)                 │
└──────────────────────┬──────────────────────────────┘
                       │
              ┌────────┴────────┐
              │     SQLite      │
              │   kanban.db     │
              │   state.db      │
              └─────────────────┘
```

产品架构见上方示意图；更细的设计稿与实现计划仅在本地 `docs/` 维护（不上 GitHub）。

## 🤝 Contributing

代码协作约定见 `[AGENTS.md](AGENTS.md)`。**任何修改 API 时**必须先在仓库根目录跑 `python scripts/export_openapi.py` 并提交 [contracts/openapi.json](contracts/openapi.json)。

提交 Bug / 功能建议：在 Issues 里使用以下模板（自动加载）：

- **Bug**: 选 `🐛 Bug 报告`
- **功能建议**: 选 `✨ 功能建议`
- **提交 PR**: 见 [PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md)



## 📜 License

[MIT](LICENSE)

---

最后更新：2026-07-12 · 里程碑：**CoverStyle Agent v1.1** 已完成 · 下一阶段：内容工厂深化 + Agent 推广