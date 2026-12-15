# Session Handoff

- **Last Updated**: 2026-12-15
- **Current Objective**: **`F-14`（工程韧性与全链路可观测性升级）已验收收官**。本地已完成全部修改并通过 6 阶段 `.\init.ps1` 与 Harness 自检（暂未自动 `git commit/push` 至 `origin/main`）。

---

## Files & Key Locations

- Harness 控制面：`AGENTS.md`、`feature_list.json`、`progress.md`、`DECISIONS.md`、`init.ps1`、`init.sh`
- `F-14` 核心改动文件：
  - 后端韧性与可观测性：`backend/src/quality_8d_agent/{config.py, models.py}`、`backend/src/quality_8d_agent/db/{schema.py, repository.py}`、`backend/src/quality_8d_agent/llm/client.py`、`backend/src/quality_8d_agent/engine/{__init__.py, planner.py, state_machine.py}`、`backend/src/quality_8d_agent/eval/runner.py`、`backend/src/quality_8d_agent/api/app.py`
  - 后端新增单测：`backend/tests/test_resilience_observability.py`
  - 桌面端遥测与回滚展示：`desktop/src/types/api.ts`、`desktop/src/App.tsx`、`desktop/src/components/eval/EvalDashboard.tsx`
- 只读禁止改动：`docs/01`~`docs/04`、`backend/.env`（切勿读取或打印）

## Blockers

- 无本地工程阻塞；`F-09` 强模型实弹复测依赖外部 API 额度。

## Next Session Startup & Recommended Next Step

1. 运行 `powershell -ExecutionPolicy Bypass -File .\init.ps1` 验证 6/6 全仓基线。
2. 如需同步 GitHub，检查 `git status` 无误后提交并 `git push`。
3. 如继续迭代作品集，从方向 2（`F-15` 现场演示体验与前端 `bun test`）、方向 3（`F-16` GitHub CI/Mermaid/截图）或方向 4（`F-09` 强模型实弹）中择一启动。
