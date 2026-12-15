# Project Progress Log

- **Last Updated**: 2026-12-15
- **Current State**: **全仓工程已全面交付并同步推送 GitHub（`czh1009/quality-8d-agent`）**——涵盖阶段一痛点蓝图（`F-01`~`F-02`）、阶段 2A 后端内核与 GLM 实弹首轮消融（`F-03`~`F-08`）、阶段 2B Electron + React 19 桌面端工作台（`F-10`~`F-12`）、可选离线演示模式与收口（`F-13`）、工程韧性与全链路可观测性（`F-14`）、现场演示闭环与前端 `bun test`（`F-15`），以及 GitHub Actions CI + 门面文档升级（`F-16`）。仅 `F-09`（强模型二次实弹召回验证）保留 `pending`，待外部强模型账户补充额度后按需补跑。

---

## What Has Been Completed

- **`F-01`~`F-08` + `F-10`~`F-14`**：已完成并同步推送至 `origin/main`（含 `48566ae`）。
- **`F-15`（面试现场演示闭环与前端自动化测试补齐）**：完成 `POST /api/demo/reset-db`、`POST /api/eval-reports/run-offline`、桌面端「重置演示库」/「运行离线消融」按钮、SSE 时间轴自动滚动、A4 `@media print` 8D 报告打印导出 PDF，以及 [`workbench.test.ts`](desktop/src/__tests__/workbench.test.ts)（`bun test` 5 项测试 25 断言），并整合进 `init.ps1`/`init.sh`。
- **`F-16`（GitHub 作品集门面与持续集成 CI）**：
  - 新增双端 [`ci.yml`](.github/workflows/ci.yml)（`backend`：Python 3.12 + `uv` 静态编译、39 项 `pytest`、DB 重置与离线消融；`desktop`：Bun 单元测试、TypeScript 类型检查与 Electron/Vite 生产构建）。
  - 新增 [`.gitattributes`](.gitattributes)（规范跨平台 `LF`/`CRLF` 换行与二进制资产）与 MIT [`LICENSE`](LICENSE)。
  - 升级根 [`README.md`](README.md)：加入 CI / Python / Electron / License 徽章与 **Mermaid 顶层架构及三道人工门控状态机图**，同步更新接口清单与实测数据。

## Verification Evidence（实测可核查记录）

1. **全仓 6 阶段基线门控 (`.\init.ps1`)**：6/6 全部通过：
   - `uv run pytest -v`：**39 passed** (1.57s)；
   - `uv run q8d init-db --reset`：**94 rows**；
   - `uv run q8d eval --mode ablation --offline --output eval_reports/eval_ablation_offline_latest.json`：`full` 组 `EVAL-01=1.0000` / `EVAL-02=1.0000` / `EVAL-03=0.0000` / `EVAL-04=1.0000`；
   - 桌面端：`bun test` **5 pass (25 expect())**、`bun run typecheck` 0 错误、`bun run build` 3.90s 零警告分包输出、`electron.exe` 校验通过。
2. **Harness 自检 (`validate-harness.mjs --target .`)**：**100/100** 全项通过。

## Current Blockers & Insights

- 本地与远端代码仓库均无阻塞；唯一待办 `F-09` 依赖外部强模型 API 额度（不影响任何本地与离线全链路演示）。

## Next

1. 在 GitHub Actions（`https://github.com/czh1009/quality-8d-agent/actions`）查看云端双端 CI 绿色运行结果。
2. 面试演示前只需执行 `cd desktop; bun run start`，可切换「离线演示剧本」做零网络风险全流程展示，或用左侧「重置演示库」一键复原数据。
3. 待后续补充强模型额度后，可运行 `F-09`：`uv run q8d eval --mode ablation --live`。
