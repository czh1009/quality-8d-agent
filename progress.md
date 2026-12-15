# Project Progress Log

- **Last Updated**: 2026-12-15
- **Current State**: 阶段一文档（`F-01`~`F-02`）、阶段 2A 后端内核（`F-03`~`F-08`）、阶段 2B 桌面端工作台（`F-10`~`F-12`）、工程收口（`F-13`）以及 **`F-14`（工程韧性与全链路可观测性升级）** 已全部完成并通过 6 阶段全仓门控！后续可选推进方向 2（`F-15` 现场演示体验与前端 `bun test`）、方向 3（`F-16` CI/GitHub 门面），以及待强模型额度恢复后补跑 `F-09`。

---

## What Has Been Completed

- **阶段一痛点建模与前置蓝图 (`F-01`, `F-02`)**：产出 [`docs/01`~`04`](README.md)。
- **阶段 2A & 2B 主体工程 (`F-03`~`F-08`, `F-10`~`F-13`)**：完成 SQLite 5 表模拟工厂、`CAP-04` 确定性护栏、显式 8D 状态机、FastAPI REST/SSE、Bun + Electron + React 19 + Tiptap v3 + KaTeX 桌面工作台、零额度 `offline_demo` 模式及 GitHub 仓库初始化（`czh1009/quality-8d-agent`）。
- **工程韧性与全链路可观测性升级 (`F-14`)**：
  - **SQLite WAL 并发保护**：[`schema.py`](backend/src/quality_8d_agent/db/schema.py) 新增 `configure_sqlite_connection`（`PRAGMA foreign_keys = ON`、`busy_timeout = 5000`、`journal_mode = WAL`、`synchronous = NORMAL`），在 `init_schema`、[`repository.py`](backend/src/quality_8d_agent/db/repository.py) 与 [`app.py`](backend/src/quality_8d_agent/api/app.py) 统一生效。
  - **LLM 指数退避重试与单步计时**：[`config.py`](backend/src/quality_8d_agent/config.py) 新增 `llm_max_retries=2` 与 `llm_retry_base_delay=0.75`；[`client.py`](backend/src/quality_8d_agent/llm/client.py) 仅针对限流/超时/断连/`5xx` 执行带抖动的指数退避，遇到认证或计费欠费立即快速失败并脱敏密钥，同时测量 `latency_ms`。
  - **Crash-Safe 异常安全回滚 + `ERROR` 审计**：[`state_machine.py`](backend/src/quality_8d_agent/engine/state_machine.py) 的 `_execute_d4` 支持 `rollback_state`（Gate 1 → `GATE1_D3`、`NEED_INFO` → `NEED_INFO`、Gate 2 驳回 → `GATE2_D4`），上游故障时写入脱敏 `last_error` 与 `ERROR` 事件并安全回退状态机，FastAPI 统一返回 `HTTP 502`（绝不永久僵死在 `D4_INVESTIGATE`）。
  - **全链路 Token / 耗时遥测透传**：[`planner.py`](backend/src/quality_8d_agent/engine/planner.py)、[`models.py`](backend/src/quality_8d_agent/models.py)、[`runner.py`](backend/src/quality_8d_agent/eval/runner.py) 累计 `prompt_tokens`/`completion_tokens`/`total_tokens`/`total_latency_ms`/`llm_calls`（以及 Eval 的 `avg_tokens`/`avg_latency_ms`），并在桌面端 [`App.tsx`](desktop/src/App.tsx) 状态栏、异常回滚横幅、SSE 同步及 [`EvalDashboard.tsx`](desktop/src/components/eval/EvalDashboard.tsx) 完整展示。

## Verification Evidence（实测可核查记录）

1. **全仓 6 阶段基线门控 (`.\init.ps1`)**：6/6 全部通过：
   - `uv run pytest -v`：**38 passed** (1.32s，新增 `backend/tests/test_resilience_observability.py` 5 项实测)；
   - `uv run q8d init-db --reset`：**94 rows**；
   - `uv run q8d eval --mode ablation --offline --output eval_reports/eval_ablation_offline_latest.json`：`full` 组 `EVAL-01=1.0000` / `EVAL-02=1.0000` / `EVAL-03=0.0000` / `EVAL-04=1.0000`（含 `avg_tokens`、`avg_latency_ms`）；
   - `desktop`：`bun run typecheck` 0 错误、`bun run build` 4.12s 零警告分包输出、`electron.exe` 校验通过。
2. **Harness 自检 (`validate-harness.mjs --target .`)**：**100/100** 全项通过。

## Current Blockers & Insights

- `F-14` 已无阻塞并验收完毕；`F-09` 待强模型账户补充额度后可运行；后续可按需继续推进方向 2（`F-15` 现场演示交互打磨 + `bun test`）或方向 3（`F-16` CI/GitHub 门面）。

## Next

1. 核对本地改动后可推送至 GitHub `origin/main` 同步最新 `F-14` 升级。
2. 根据优先级选择下一步：
   - **方向 2 (`F-15`)**：桌面端一键重置工厂库/界面运行离线消融 + 时间轴自动滚动 + 打印 PDF 样式 + `desktop/` `bun test` 单测；
   - **方向 3 (`F-16`)**：`.github/workflows/ci.yml` + `.gitattributes` + `LICENSE` + `README.md` Mermaid 架构图与工作台截图；
   - **方向 4 (`F-09`)**：强模型二次实弹消融验证。
