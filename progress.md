# Project Progress Log

- **Last Updated**: 2026-12-15
- **Current State**: 已完成 **`F-15`（面试现场演示闭环与前端自动化测试补齐）** 并通过 6 阶段 `.\init.ps1` 门控与远端推送；即将启动 **`F-16`（GitHub 作品集门面、Actions CI、`.gitattributes` 与 `LICENSE`）**。

---

## What Has Been Completed

- **阶段一痛点建模与前置蓝图 (`F-01`, `F-02`)**、**阶段 2A (`F-03`~`F-08`)**、**阶段 2B (`F-10`~`F-13`)**、**工程韧性与可观测性 (`F-14`)** 全部完成。
- **面试现场演示闭环与前端单测 (`F-15`)**：
  - 后端 [`app.py`](backend/src/quality_8d_agent/api/app.py) 新增 `POST /api/demo/reset-db`（一键重置 94 行模拟工厂库并清空运行记录）与 `POST /api/eval-reports/run-offline`（界面一键重跑离线消融），并在 [`test_api.py`](backend/tests/test_api.py) 新增 `test_api_demo_reset_db_and_run_offline_eval`。
  - 桌面端：左侧边栏新增「重置演示库」按钮，[`EvalDashboard.tsx`](desktop/src/components/eval/EvalDashboard.tsx) 新增「运行离线消融」按钮，[`EventTimeline.tsx`](desktop/src/components/workbench/EventTimeline.tsx) 接入新事件自动滚动到底部，[`ReportEditorPanel.tsx`](desktop/src/components/workbench/ReportEditorPanel.tsx) 与 [`index.css`](desktop/src/index.css) 支持标准化 A4 `@media print` 8D 报告打印/导出 PDF。
  - 前端自动化测试：抽取 [`events.ts`](desktop/src/lib/events.ts) 并新增 [`workbench.test.ts`](desktop/src/__tests__/workbench.test.ts)（`bun test` 5 项测试 25 断言），同步将 `bun test` 纳入 [`package.json`](desktop/package.json)、[`init.ps1`](init.ps1) 与 [`init.sh`](init.sh)。

## Verification Evidence（实测可核查记录）

1. **全仓 6 阶段基线门控 (`.\init.ps1`)**：`uv run pytest -v` **39 passed** (1.48s)、`q8d init-db --reset` **94 rows**、离线消融 `100%/100%/0%/100%`、桌面 `bun test` **5 pass (25 expect())**、`bun run typecheck` 0 错误、`vite build` 3.79s 零警告分包输出、`electron.exe` 存在。

## Next

1. 启动 **`F-16`**（`.github/workflows/ci.yml`、`.gitattributes`、`LICENSE`、`README.md` Mermaid 架构图与统计更新）并收官验收。
