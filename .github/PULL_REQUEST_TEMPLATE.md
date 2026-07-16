## 这次改了什么

<!-- 一两句话讲清 PR 主体做什么 -->

## 改了哪些文件

- `backend/...`
- `frontend/...`
- `contracts/openapi.json`（如果改 API）
- `CHANGELOG.md`（有用户可感知变化时）

## 关联

- Issue：#xxx（如有）

## 验证

- [ ] `pytest backend/tests` 全绿
- [ ] `npm run typecheck` 通过（如改 frontend）
- [ ] 手动验证：步骤 1、2、3
- [ ] 新增/修改了测试

## 截图（UI 改动必填）

<!-- before / after -->

## 检查清单

- [ ] 我读过 [AGENTS.md](../AGENTS.md)
- [ ] 有用户可感知变化时，我已更新 [CHANGELOG.md](../CHANGELOG.md)
- [ ] 我的 commit message 描述清楚本次改动
- [ ] 我**没有**把数据库 migration 单独 commit（除非有特殊理由）
- [ ] 我**没有**把 secrets 或 PAT 提交到代码
