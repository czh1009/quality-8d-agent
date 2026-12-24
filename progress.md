# Project Progress Log

- **Last Updated**: 2026-12-24
- **Current State**: **全部 16 项特性（`F-01`~`F-16`）100% 完成并通过实弹消融 + CI 验证**——涵盖阶段一痛点蓝图（`F-01`~`F-02`）、阶段 2A 后端内核与 GLM 实弹首/次轮消融（`F-03`~`F-09`）、阶段 2B Electron + React 19 桌面端工作台（`F-10`~`F-12`）、可选离线演示模式与收口（`F-13`）、工程韧性与全链路可观测性（`F-14`）、现场演示闭环与前端 `bun test`（`F-15`），以及 GitHub Actions CI + 门面文档升级（`F-16`）。

---

## What Has Been Completed

- **`F-01`~`F-08` + `F-10`~`F-14`**：已完成并同步推送至 `origin/main`（含 `48566ae`）。
- **`F-15`（面试现场演示闭环与前端自动化测试补齐）**：完成 `POST /api/demo/reset-db`、`POST /api/eval-reports/run-offline`、桌面端「重置演示库」/「运行离线消融」按钮、SSE 时间轴自动滚动、A4 `@media print` 8D 报告打印导出 PDF，以及 [`workbench.test.ts`](desktop/src/__tests__/workbench.test.ts)（`bun test` 5 项测试 25 断言），并整合进 `init.ps1`/`init.sh`。
- **`F-09`（GLM 实弹召回调优与第二轮消融验证）**：
  - 定位并修复 `llm/client.py` 初始化 `openai.OpenAI` 未传 `max_retries=0` 导致的 SDK 隐藏乘法重试 Bug；
  - 在 `config.py` / `llm/client.py` 新增可选 `LLM_REASONING_EFFORT` 透传，解决推理模型 `glm-5.3-flash` 默认思考链第 2 跳长达 66.3s 问题（`low` 降至 28.2s，提速 2.35x）；
  - 在 `eval/runner.py` 增加 `live=True` 逐案进度实时输出，在 `test_resilience_observability.py` 补齐对应离线单测（后端测试增至 **40 passed**）；
  - 运行 `glm-5.3-flash`（`LLM_REASONING_EFFORT=low`）实弹消融，落盘 [`eval_ablation_20261221_160315.json`](backend/eval_reports/eval_ablation_20261221_160315.json)：
    - `EVAL-01`：`0.7500` → **`1.0000`**（`+0.2500`）
    - `EVAL-02`：`1.0000` → **`1.0000`**
    - `EVAL-03`：`0.2000` → **`0.0000`**（`-0.2000`）
    - `EVAL-04`：`0.0000` → **`1.0000`**（`+1.0000`），`checklist_score=1.0000`
    - `avg_steps`：`3.6` → **`2.2`**；`avg_tokens`：`15,052.2` → **`12,335.8`**；`avg_latency_ms`：`31,092.2` → **`27,983.2`**。
  - 更新根 [`README.md`](README.md) 加入三代实测对比表与推理模型调优洞察。
- **门面视觉升级（桌面端实机截图）**：采集 3 张高清桌面端实机截图（[`workbench-gate2-evidence.png`](docs/assets/workbench-gate2-evidence.png)、[`workbench-tiptap-report.png`](docs/assets/workbench-tiptap-report.png)、[`eval-dashboard-live.png`](docs/assets/eval-dashboard-live.png)）并嵌入根 [`README.md`](README.md)。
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

- 无任何工程或外部阻塞，`F-01`~`F-16` 已全部闭环。

## Next

1. 将项目转化为面试简历要点、2–3 分钟项目陈述与深挖 Q&A 攻防（或启动 1v1 模拟面试）。
2. 面试演示前执行 `cd desktop; bun run start`，支持「离线演示剧本」零网络风险演示，或配置 `LLM_REASONING_EFFORT=low` 演示 `glm-5.3-flash` 实弹推理。
