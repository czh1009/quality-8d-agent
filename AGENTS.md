# `quality-8d-agent` Agent Harness

> 本文件只放**会话启动路由、工程不变量、作用域边界与反熵规则**（保持精简，避免“Lost in the Middle”上下文腐化）。业务细节按需查阅下方路由表。

## Startup Workflow（新会话必做）

1. 读取 [`progress.md`](progress.md) 与 [`session-handoff.md`](session-handoff.md)，确认 `Last Updated` 与当前阻塞项。
2. 读取 [`feature_list.json`](feature_list.json)，定位唯一 `status: "in_progress"` 特性（**One feature at a time**）。
3. 查阅 [`DECISIONS.md`](DECISIONS.md)，不得无故推翻已确认的 ADR 架构决策。
4. 运行基线验证（Windows 执行 `.\init.ps1`；POSIX 执行 `./init.sh`），确认工作区处于 `clean` & `restartable` 状态。

## Progressive Disclosure（按需查阅路由，勿全量预读）

| 需要了解什么 | 按需读取目标 | 说明 |
| :--- | :--- | :--- |
| 项目全貌与常用命令 | [`README.md`](README.md) | 阶段状态、CLI/API 接口、已验证测试与评测数据 |
| 行业痛点与 8D 业务直觉 | `docs/01-domain-pain-points.md` | **只读归档**（`PP-01`~`PP-05`），勿擅自修改 |
| 信任防线与人机审批门控 | `docs/02-trust-and-boundaries.md` | **只读归档**（`FM-01`~`FM-04` 与状态机） |
| 模拟数据 Schema 与 Eval 口径 | `docs/03-data-and-eval-spec.md` | **只读归档**（`DS-01`~`05`、`CASE-01`~`04`、`EVAL-01`~`04`） |
| 黑箱架构与追溯总表 | `docs/04-agent-blueprint-and-portfolio-map.md` | **只读归档**（`CAP-01`~`06` 与面试挂靠点） |
| 后端状态机与护栏代码 | `backend/src/quality_8d_agent/` | 先定位模块再局部读取（`verifier.py` / `planner.py` / `state_machine.py`） |

## Architectural Invariants & Scope Guardrails

- **One feature at a time & Stay in scope**：每次只推进 `feature_list.json` 中的 1 个活跃特性；Stage 2A（`backend/`）与 Stage 2B（`desktop/`）边界清晰，禁止越界混改未开启阶段的文件。
- **零重型编排黑箱**：禁止引入 LangGraph、CrewAI 等重型框架替代手写显式状态机（见 `ADR-002`）。
- **确定性护栏不可绕过**：禁止削弱 `CAP-04`（主键、时间线截止、实体交集、双根因、`verified_by_human` 回写门控）或用 Prompt 替代纯代码校验（见 `ADR-004`）。
- **密钥与数据零造假铁律**：禁止读取、打印、日志输出或提交 `.env` / `backend/.env` / 任何 API Key；禁止编造未实测的 Live Eval 数值。
- **Windows PowerShell 5.1 规范**：执行 Python / CLI 须设 `$env:PYTHONUTF8='1'`，禁止使用 `&&` 或 `||`。
- **只读归档保护**：未经用户明确要求，禁止修改 `docs/01`~`docs/04`。

## Verification Commands

- **Windows 原生门控**：`powershell -ExecutionPolicy Bypass -File .\init.ps1`
- **跨平台入口 (`./init.sh`)**：
  - `uv sync`（依赖同步）
  - `uv run python -m compileall -q src tests`（静态编译检查）
  - `uv run pytest -v`（离线全量测试）
  - `uv run q8d init-db --reset`（重置 94 行模拟工厂库）
  - `uv run q8d eval --mode ablation --offline`（离线消融门控）
- **Harness 自检**：`node C:\Users\czh18\.agents\skills\harness-creator\scripts\validate-harness.mjs --target .`

## Definition of Done

一个特性仅在同时满足以下条件时才可标记为 `done`：

- 所有相关改动已通过 `.\init.ps1`（或 `./init.sh`）中的编译、全量 `pytest` 与离线消融门控（Live 特性需附实际落盘报告路径）。
- 仅记录真实观察到的命令与输出作为 Verification Evidence，无占位符或推测数据。
- [`feature_list.json`](feature_list.json)、[`progress.md`](progress.md) 与 [`session-handoff.md`](session-handoff.md) 已同步更新。

## End of Session & Combating Harness Entropy

- **End of Session**：结束会话前必须更新 `progress.md` 与 `session-handoff.md`，确保下一会话可无痛断点重启（Next steps 明确）。
- **反熵清理（Anti-Entropy）**：每完成 1 个阶段里程碑，定期清理本文件中已被 `pytest` 自动化门控覆盖的冗余文字约束，保持 `AGENTS.md` 在 120 行以内。
