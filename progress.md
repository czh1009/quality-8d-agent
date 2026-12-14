# Project Progress Log

- **Last Updated**: 2026-12-14
- **Current State**: 阶段一文档（`F-01`~`F-02`）、阶段 2A 后端内核（`F-03`~`F-08`）、阶段 2B 桌面端工作台（`F-10`~`F-12`）以及工程收口特性 **`F-13`（桌面端可选离线演示模式、全仓 6 阶段 `init.ps1`、`README.md`/`cli.py` 梳理与 Git 初始化）** 已全部完成并验收通过！仅剩 `F-09`（强模型二次实弹召回验证）待外部账户补充额度后按需补跑。

---

## What Has Been Completed

- **阶段一痛点建模与前置蓝图 (`F-01`, `F-02`)**：产出 [`docs/01`~`04`](README.md)。
- **阶段 2A `backend/` 全量引擎与智谱 GLM 实弹验证 (`F-03`~`F-08`)**：完成 SQLite 5 表模拟工厂（94 行数据）、`CAP-04` 确定性护栏、显式 8D 状态机、FastAPI REST/SSE 服务与 `q8d` CLI。
- **阶段 2B `desktop/` 现代桌面端工作台 (`F-10`~`F-12`)**：Bun + Electron (`33.4.11`) + React 19 (`Vite 6`) + Tailwind CSS v4 + shadcn/ui + Tiptap v3 + `react-markdown`/`KaTeX`，实现侧车托管、SSE 取证轨迹、单据溯源抽屉、三道人工门控、Tiptap 报告修订提交与消融评测看板。
- **工程收口与面试演示加固 (`F-13`)**：
  - **可选离线演示剧本模式（默认仍为 `live`）**：在 [`models.py`](backend/src/quality_8d_agent/models.py)、[`benchmark.py`](backend/src/quality_8d_agent/eval/benchmark.py)、[`state_machine.py`](backend/src/quality_8d_agent/engine/state_machine.py)、[`app.py`](backend/src/quality_8d_agent/api/app.py) 及 [`App.tsx`](desktop/src/App.tsx) 新增 `execution_mode="offline_demo"`，完整支持零 API Key 端到端演示（含 `CASE-04` 人工录入线下补查恢复引用 `OFFLINE-001` 与 `CASE-05` 跨序独立演示），同时继续严格经过 `CAP-04` 确定性护栏与三道门控。
  - **全仓验证脚本升级 & 归档/文档梳理**：升级 [`init.ps1`](init.ps1)（6 阶段含 `desktop/` 类型检查、Vite/Electron 构建及 `electron.exe` 校验）与 [`init.sh`](init.sh)，固定输出 `eval_ablation_offline_latest.json` 并清理 5 份重复时间戳离线报告（保留两份完整 GLM Live 报告）；同步更新根 [`README.md`](README.md) 与 [`cli.py`](backend/src/quality_8d_agent/cli.py) 帮助文案。
  - **Git 初始化与密钥防泄漏核查**：执行 `git init -b main` 并通过 `git check-ignore` 与 `git status` 确认 `backend/.env`、SQLite 数据库与前后端构建产物全部处于 `.gitignore` 严格隔离状态。

## Verification Evidence（实测可核查记录）

1. **全仓 6 阶段基线门控 (`.\init.ps1`)**：6/6 全部通过：
   - `uv run pytest -v`：**33 passed** (5.50s，含新增 `test_api_offline_demo_mode_full_lifecycle_and_case04_resume`)；
   - `uv run q8d init-db --reset`：**94 rows**；
   - 离线消融固定输出 `eval_ablation_offline_latest.json`：`full` 组 `EVAL-01=1.0000` / `EVAL-02=1.0000` / `EVAL-03=0.0000` / `EVAL-04=1.0000`；
   - `desktop`：`bun run typecheck` 0 错误、`bun run build` 4.00s 零警告分包输出、`electron.exe` 校验通过。
2. **零密钥隔离端口 (`18003`) 离线演示冒烟 (`verify_f13.ts`)**：`F13_HTTP_DEMO_OK {"c4_run_id":"RUN-EF781160C3","c4_resumed_state":"GATE2_D4","c5_out_of_order_state":"GATE2_D4"}`。
3. **Git 仓库与 Harness 自检**：`git init -b main` 初始化完成，`git check-ignore -v` 与 `git status` 确认无任何密钥/构建产物暴露；`validate-harness.mjs --target .` 得分 **100/100**。

## Current Blockers & Insights

- 除 `F-09`（强模型二次实弹召回，依赖外部账户补充额度）外，项目主体工程（阶段一 + 阶段 2A + 阶段 2B + `F-13`）已全部闭环完成，可直接用于面试现场演示及推送 GitHub。

## Next

1. 检查 `git status` 后可按需执行首次提交（`git add .`、`git commit`）并关联 GitHub 远程仓库推送。
2. 在 [desktop](desktop) 运行 `bun run start`（或点击页面右上「实弹 LLM / 离线演示剧本」开关）进行现场端到端演示。
3. 待强模型 API 额度充足后，可运行 `F-09`：`uv run q8d eval --mode ablation --live`。
