# Changelog

本文件记录 Project Pilot 面向用户的版本变化。开发过程中的每日详细记录仅在本地维护，不发布到 GitHub。

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- 桌面版在线更新：启动时自动检查，头像菜单新增「检查更新」，确认后自动下载、校验签名、安装并重启。
- Cover Style Agent 多轮对话与按风格持久化。
- Tool Use、事件溯源和流式 NDJSON 进度反馈。
- 封面风格版本轨、字段级审阅与历史差异查看。

### Changed

- 改进工具参数容错、上下文摘要压缩和失败恢复。
- 加固 AI 生图结果下载及代理回退。
- 本地开发服务器默认端口改为 `5273`，并禁用 Agent 流式响应代理缓冲。
- 产品定位调整为以 Tauri 桌面版为主；新增一键桌面开发与版本号同步脚本。

## [0.2.0] - 2026-06-30

### Added

- Tauri 桌面应用与 Project Pilot 品牌图标。
- 多项目库、文件夹树、标签管理与项目库隔离。
- 内容工厂：README 首屏封面、AI 风格库、Vision 风格解析和多模态文案。
- 发现中心：趋势、热门发布、最受欢迎、主题探索及上一期 delta。
- GitHub PAT 欢迎页、账户菜单和主题切换。

### Changed

- 优化项目详情、README / Release 展示和发现列表体验。
- 增强 README 分段翻译及临时文本翻译。

## [0.1.2] - 2026-06-26

### Added

- FastAPI + SQLite 后端及 React Web UI。
- 项目、文件夹、标签和设置等基础资源 API。
- GitHub 项目详情、README 与 Release 浏览。
- OpenAPI 契约快照和基础桌面打包流程。
