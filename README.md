# 传统制造「质量异常与客诉（8D）根因排查」AI Agent 作品集（`quality-8d-agent`）

[![CI](https://github.com/czh1009/quality-8d-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/czh1009/quality-8d-agent/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Electron & React 19](https://img.shields.io/badge/Desktop-Electron%2033%20%2B%20React%2019-0F766E)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

> **项目定位**：瞄准 **AI Agent 应用开发工程师** 面试作品集项目，聚焦 **汽车零部件 Tier-2 精密注塑与嵌件装配厂** 的真实高频刚需——用多步侦探推理型 AI Agent，把传统质量工程师 **6–12 小时跨 5 类台账人肉拼凑 8D 证据链** 的痛点，压缩为 **5 分钟可审计、零无据幻觉、缺证据敢拒答的白箱排查简报**。

---

## 一、当前项目阶段

- **阶段一（已完成）**：业务痛点深度建模、信任边界设计、高保真模拟数据与评测规范、Agent 顶层黑箱蓝图（见 `docs/01`~`docs/04`，保持只读归档）。
- **阶段二 A（已完成编码、全量离线验证、通用护栏优化、工程韧性与智谱 GLM 实弹消融评测）**：基于 Python 3.11 + `uv` 完成手写显式状态机（含 `D4_INVESTIGATE` 异常安全回滚与 `ERROR` 审计）、SQLite WAL 持久化、纯 Python 确定性护栏（`CAP-04`）、LLM 指数退避重试与全链路 Token/耗时可观测、`EVAL-01`~`EVAL-04` 消融评测套件、FastAPI REST/SSE 服务与 `q8d` CLI（支持默认 `live` 与可选零额度 `offline_demo` 模式）。
- **阶段二 B（已完成，`desktop/` 现代桌面端工作台 `F-10`~`F-16`）**：基于 **Bun + Electron (`33.4.11`) + React 19 (`Vite 6`) + Tailwind CSS v4 + shadcn/ui + Framer Motion + Tiptap v3 + `KaTeX`** 构建的精密质量取证桌面端工作台，自动托管本地 FastAPI 侧车并打通 SSE 实时取证轨迹（自动滚动）、原始单据抽屉溯源、三道人工门控、异常回滚重试提示与 Token/耗时遥测、Tiptap 报告修订与 A4 PDF 打印、消融评测看板一键复测、一键重置演示库及可选离线演示剧本切换。

---

## 顶层架构与三道人工门控状态机

```mermaid
flowchart LR
  UI["Electron + React 19 + Tiptap Desktop"] -->|"REST / Named SSE"| API["FastAPI API & SQLite WAL"]
  API --> SM["Explicit 8D State Machine (CAP-05 / CAP-06)"]
  SM --> D3["INTAKE -> DRAFT_D3 -> GATE1_D3"]
  D3 -->|"Human Gate 1 Approved"| D4["D4_INVESTIGATE (CAP-02 + Read-Only Tools CAP-03)"]
  D4 -->|"CAP-04 Deterministic Verifier"| GATE{"Pass & Sufficient?"}
  GATE -->|"LLM Transient/Fatal Error"| ROLL["Crash-Safe Rollback + ERROR Event"]
  ROLL -.->|"Retry"| D4
  GATE -->|"Missing Evidence / Budget Exhausted"| NI["NEED_INFO (Offline Follow-Up Checklist)"]
  NI -->|"Human Submits Paper/Lab Note"| D4
  GATE -->|"Pass"| G2["GATE2_D4 (Root Cause + Tiptap Revision)"]
  G2 -->|"Reject with Instruction"| D4
  G2 -->|"Approve"| G3["DRAFT_D5_7 -> GATE3_CLOSE"]
  G3 -->|"verified_by_human = True"| WB["WRITE_BACK -> DS-05 Archive -> CLOSED"]
```

---

## 实机界面预览（Electron + React 19 桌面端工作台）

### 1. 白箱取证工作台与原始单据溯源抽屉（`CASE-02` · `GATE2_D4`）
点击任意证据徽章即可滑出右侧溯源抽屉，实时核对数据库主键、8 项结构化台账字段及完工时间线防越界校验结果：

![白箱取证工作台与原始单据溯源抽屉](docs/assets/workbench-gate2-evidence.png)

### 2. 结构化 8D 报告编辑器与三道人工门控（`GATE3_CLOSE`）
内置 Tiptap v3 在线修订、带可点击 `[DS-XX / ID]` 引用徽章的白箱预览与 Markdown 原文三态切换，支持一键导出 `.md` 与标准化 A4 PDF 打印：

![结构化 8D 报告编辑器与白箱预览](docs/assets/workbench-tiptap-report.png)

### 3. `glm-5.3-flash` 实弹消融评测看板（`eval_ablation_20261221_160315`）
直观对比 `Baseline` 与 `Full (CAP-04)` 五维指标、端到端 Token/耗时遥测及逐案 LLM-as-a-Judge 裁决依据（`EVAL-01: 75% → 100%`、`EVAL-03: 20% → 0%`、`EVAL-04: 0% → 100%`）：

![glm-5.3-flash 实弹消融评测看板](docs/assets/eval-dashboard-live.png)

---

## 二、自上而下阅读路线图（推荐按顺序通读）

| 顺序 | 文档 | 一句话导读 |
| :--- | :--- | :--- |
| **Step 1** | [01-domain-pain-points.md](docs/01-domain-pain-points.md) | **先懂工厂痛在哪**：用大白话讲透 8D 术语、标杆厂区现状流程、5 大真实痛点（`PP-01`~`PP-05`），以及为什么传统 ERP 和普通 RAG 解决不了。 |
| **Step 2** | [02-trust-and-boundaries.md](docs/02-trust-and-boundaries.md) | **再解老板不信任**：正面拆解 4 大 AI 翻车模式（`FM-01`~`FM-04`），用“三层职责矩阵 + 3 道人工审批门控状态机”把 AI 关进白箱证据笼子里。 |
| **Step 3** | [03-data-and-eval-spec.md](docs/03-data-and-eval-spec.md) | **拿数据与分数说话**：设计 5 类模拟工厂表（`DS-01`~`DS-05`）、4 个带陷阱的高保真破案考题（`CASE-01`~`CASE-04`）和 4 维量化 Eval 基准（`EVAL-01`~`EVAL-04`）。 |
| **Step 4** | [04-agent-blueprint-and-portfolio-map.md](docs/04-agent-blueprint-and-portfolio-map.md) | **对齐面试与编码总图**：给出 6 大黑箱能力模块（`CAP-01`~`CAP-06`）、端到端追溯总表、5 个面试必考深挖破局思路与阶段二 MVP 路线图。 |

---

## 三、阶段二 A 架构与模块映射（`backend/src/quality_8d_agent/`）

不使用重型编排框架，采用 **手写显式状态机 + 原生 OpenAI-compatible Tool Calling + SQLite 显式检查点持久化**，将所有安全边界落入纯 Python 确定性代码：

| 模块 | 职责与核心设计 |
| :--- | :--- |
| `config.py` | `Settings`（`pydantic-settings`），读取 `backend/.env` / 环境变量（默认智谱 GLM OpenAI-compatible 端点 `https://open.bigmodel.cn/api/paas/v4/` 与低消耗 `glm-4-flash`，复杂多跳并行取证推荐 `glm-4-plus` / `glm-4.5`，支持按端点安全路由 `.env` 中的 `ZHIPU_API_KEY` / `GLM_API_KEY` / `DASHSCOPE_API_KEY` / `LLM_API_KEY`），内置 `repr=False` 与脱敏保护，绝不打印或写入日志。 |
| `models.py` | 领域契约模型：`RunState`、`EvidenceCitation`、`RootCauseItem`、`FollowUpAction`、`D3ContainmentDraft`、`D4Submission`、`VerificationResult`、`D5To7PlanDraft`、`RunEvent`、`CaseRunRecord`。 |
| `db/` (`schema.py`, `seed.py`, `repository.py`) | 5 张模拟工厂表（`DS-01`~`DS-05`）+ 2 张运行检查点表（`agent_runs`、`run_events`）；支持外键/时间窗口精确查询、进程内中文 bigram/BM25 同义词检索，以及可选 DashScope Embedding 余弦加权（离线自动降级）；`DS-05` 严格过滤 `verified_by_human = 1`。 |
| `llm/` (`client.py`, `embeddings.py`) | `OpenAICompatibleClient`（支持原生多轮并行 tool calling 与 JSON 参数容错）、`ScriptedLLMClient`（确定性离线测试/评测）与 `DashScopeEmbeddingClient`。 |
| `tools/registry.py` | **100% 只读工具层（`CAP-03`）**：仅开放 5 个只读查询工具（`DS-01`~`DS-05`）与 `submit_d4_investigation`，拦截任何写操作或未知工具，限流 `limit <= 20` 并注入 `source_id`/`primary_key`。 |
| `engine/` (`containment.py`, `verifier.py`, `planner.py`, `report_builder.py`, `state_machine.py`) | **`CAP-01` 围堵**：同模具/同原料批号相邻批次追溯；<br>**`CAP-02` 侦探循环**：多步推理 + 有界自修复（`max_repairs=2`、`max_steps=10`），超限强制转入 `NEED_INFO` 输出分部门/分表单补查清单；<br>**`CAP-04` 确定性护栏**：纯 Python 校验 4 维强制覆盖、主键真实性、工单完工时间线截止（`TIMELINE_CONFLICT`）、机台/模具/模腔/原料批号实体交集（`ENTITY_MISMATCH`）、流出原因内部防线实证（禁止仅引外部 `COMPLAINT` 或 `DS-05`）、禁止纯 `DS-05` 记忆引用（`UNVERIFIED_MEMORY_ONLY`）、姐妹料号横展（`MISSING_READ_ACROSS`）及诚实拒答校验；<br>**`CAP-05`/`CAP-06` 状态机**：`INTAKE -> DRAFT_D3 -> GATE1_D3 -> D4_INVESTIGATE -> (NEED_INFO | GATE2_D4) -> DRAFT_D5_7 -> GATE3_CLOSE -> WRITE_BACK -> CLOSED`；仅在 `GATE3_CLOSE` `verified_by_human=True` 时写回 `DS-05`，支撑 **`CASE-02 -> DS-05 -> CASE-05`**（B 线 `CONN-HV-805` 复用 `8D-CMP-2026-002` 并仍需通过当批 `DS-01`~`DS-04` 实证校验）的经验闭环。 |
| `eval/` (`benchmark.py`, `runner.py`) | `CASE-01`~`CASE-05` 基准集与消融评测引擎：`EVAL-01`（4 个可破案案例双根因 + 横展命中率，Live 支持结构化 LLM-as-a-Judge 与确定性 Rubric 自动回退）、`EVAL-02`（纯 Python 主键忠实度）、`EVAL-03`（纯 Python 幻觉/时间线/陷阱越界率）、`EVAL-04`（`CASE-04` `NEED_INFO` 拒答率与补查清单命中度）。 |
| `api/app.py` | 线程安全（`check_same_thread=False` + `RLock`）FastAPI REST & SSE 服务（支持 `live` 与可选 `offline_demo` 运行模式）。 |
| `cli.py` | Typer + Rich 命令行入口（`q8d`）。 |

### 阶段二 B 桌面端工作台（`desktop/`）

| 模块 | 职责与核心设计 |
| :--- | :--- |
| `electron/` (`backendManager.ts`, `preload.ts`, `main.ts`) | 自动复用或拉起本地 `uv run q8d serve` 侧车服务，经 `node:http` 绕过本地代理探测 `/health`，退出时清理 Windows 进程树，通过 `contextIsolation` 暴露 `window.desktopBridge`。 |
| `src/lib/` (`api.ts`, `events.ts`, `markdown.ts`) & `src/types/api.ts` | 强类型 REST/SSE 客户端（显式监听 8 类具名 SSE 事件、断线 catch-up 与 `mergeEvents` 去重合并），以及无转义括号、支持嵌套引用列表与 `[DS-XX / ID]` 识别的确定性 Markdown ↔ Tiptap 转换器。 |
| `src/components/workbench/` (`EvidenceChip`, `EvidenceDrawer`, `EventTimeline`, `HumanGatePanel`, `ReportEditorPanel`) | 8D 实时取证轨迹（自动滚动）、`DS-01~05`/`OFFLINE` 原始单据溯源抽屉（含完工时间线冲突检验与未审核草稿 `404` 隔离）、三道人工审批门控、`NEED_INFO` 现场补查恢复、以及 Tiptap v3 三态编辑器（支持 Gate 2/3 提交 `edited_report_markdown`、`.md` 导出与 `@media print` 标准化 A4 PDF 打印）。 |
| `src/components/eval/EvalDashboard.tsx` | 消融评测看板：支持 `LIVE`/`OFFLINE` 归档筛选、一键界面触发离线消融评测、`Baseline` vs `Full (CAP-04)` 五维 KPI 与 Token/耗时遥测对比、`CASE-01~05` 逐案明细展开、以及 `KaTeX` 渲染的 `EVAL-01~04` 公式定义卡。 |
| `src/App.tsx` & `src/__tests__/workbench.test.ts` | 工业图纸风双栏取证工作台（支持「实弹 LLM / 离线演示剧本」、「CAP-04 护栏 / Baseline」切换与一键重置演示库），配套 `bun test` 前端单元测试与 `vite.config.ts` `manualChunks` 分包构建。 |

---

## 四、快速开始（Windows PowerShell 5.1）

```powershell
$env:PYTHONUTF8='1'
cd d:\ai_agent_project\企业痛点aicoding\backend

# 1. 同步虚拟环境与依赖
uv sync

# 2. 运行全量离线自动化测试
uv run pytest -v

# 3. 初始化并填充模拟工厂 SQLite 数据库（CASE-01~05 + 背景噪音）
uv run q8d init-db --reset

# 4. 查看 DS-01 客诉列表
uv run q8d list-complaints

# 5. 运行离线消融评测（baseline vs full）
uv run q8d eval --mode ablation --offline

# 6. 运行 Live 消融评测（需在 backend/.env 或环境变量配置有效 ZHIPU_API_KEY / LLM_API_KEY）
uv run q8d eval --mode ablation --live

# 7. 启动 FastAPI REST & SSE 服务
uv run q8d serve --host 127.0.0.1 --port 8000

# 8. （推荐）一键运行全仓后端 + 桌面端门控校验（含 pytest、SQLite 重置、离线消融与 Vite/Electron 构建）
cd d:\ai_agent_project\企业痛点aicoding
powershell -ExecutionPolicy Bypass -File .\init.ps1

# 9. 启动阶段 2B Electron 桌面端工作台（自动托管本地 FastAPI 侧车）
cd d:\ai_agent_project\企业痛点aicoding\desktop
bun install
bun run start
# 开发热重载模式：bun run dev
```

> **安全与模型说明**：如需运行 `--live` 模式，请参考 [backend/.env.example](backend/.env.example) 创建 `backend/.env` 并填入自己的 `ZHIPU_API_KEY`（或切换任意 OpenAI 兼容端点如 Coding Plan / DashScope / DeepSeek）。默认配置为低消耗 `glm-4-flash`，复杂多跳并行取证推荐使用 `glm-4-plus` / `glm-4.5` 等强模型；不要提交 `.env` 或在文档/日志中输出密钥值。

---

## 五、FastAPI REST & SSE 接口概览

所有运行接口返回标准 `CaseRunRecord`（包含供前端 **Tiptap** 编辑器渲染的 `report_markdown` 字段），并在 `gate2` 与 `gate3` 接受 `edited_report_markdown` 以保留人工修订稿：

- `GET /health`：健康检查（`status`、`db_path`、`model`、`has_api_key`）。
- `GET /api/complaints`：列出 `DS-01` 全部客诉单。
- `GET /api/runs`、`POST /api/runs`、`GET /api/runs/{run_id}`：创建并查询 8D 排查任务（建单后自动产出 D3 并停在 `GATE1_D3`；`POST /api/runs` 支持可选 `execution_mode`: `"live"` 默认实弹，或 `"offline_demo"` 零额度确定性演示剧本）。
- `GET /api/runs/{run_id}/events`、`GET /api/runs/{run_id}/stream`：查询审计事件或订阅 SSE 事件流（`STATE_CHANGE`、`TOOL_CALL`、`TOOL_RESULT`、`VERIFIER_PASS`、`VERIFIER_REJECT`、`HUMAN_GATE`、`MEMORY_WRITEBACK`）。
- `POST /api/runs/{run_id}/gate1`：人工确认/修订 D3 隔离批次并触发 D4 多步取证。
- `POST /api/runs/{run_id}/need-info`：在 `NEED_INFO` 挂起态补充车间/实验室线下纸质证据并恢复 D4 排查。
- `POST /api/runs/{run_id}/gate2`：人工审核 D4 根因（支持驳回重查或提交 `edited_report_markdown` 保留修订并生成 `D5-D7`）。
- `POST /api/runs/{run_id}/gate3`：最终签发结案（`verified_by_human=True` 时写回 `DS-05`，并可提交最终版 `edited_report_markdown`）。
- `GET /api/records/{source_id}/{record_id}`：原始证据溯源抽屉接口（未核实 `DS-05` 草稿 `8D-2026-DRAFT-99` 返回 `404`）。
- `GET /api/eval-reports`、`GET /api/eval-reports/latest`、`POST /api/eval-reports/run-offline`：读取历史/最新消融评测 JSON 报告，或在界面一键触发离线消融并刷新归档。
- `POST /api/demo/reset-db`：一键重置 94 行模拟工厂数据库并清空运行记录，方便面试连续重演全流程。

---

## 六、已验证测试与评测结果

### 1. 离线测试、数据库初始化与桌面端构建
- **`uv run pytest -v`**：**40 passed**（覆盖 `tests/conftest.py` 及 `test_db_and_retrieval.py`、`test_verifier.py`、`test_state_machine_offline.py`、`test_eval_offline.py`、`test_api.py`、`test_edge_cases_challenger.py`、`test_resilience_observability.py` 共 7 个测试模块，含流出原因内部防线校验、多端点密钥脱敏隔离、零 API Key `offline_demo`、演示一键重置与离线评测接口、SQLite WAL、消除 SDK 隐藏乘法重试与 `reasoning_effort` 透传、LLM 指数退避、异常安全回滚恢复与全链路 Token/耗时统计）。
- **`uv run q8d init-db --reset`**：共写入 **94 条**模拟工厂数据（`complaints_inspection`: **24**、`production_ecn`: **25**、`maintenance_logs`: **21**、`iqc_materials`: **19**、`historical_8d_archive`: **5**，含 `CASE-01`~`CASE-05` 及 60+ 条背景噪音与干扰陷阱记录）。
- **桌面端校验（`cd desktop; bun test && bun run typecheck && bun run build`）**：`bun test` **5 pass (25 expect())**；TypeScript 0 错误；`esbuild` 产出 Electron 主进程与预加载产物，`vite build` 通过 `manualChunks` 零警告完成分包构建。

### 2. 离线消融评测实测（`uv run q8d eval --mode ablation --offline`）

| 指标 | Baseline（无 `CAP-04` 护栏） | Full（启用 `CAP-04` 护栏） | 提升幅度 (Delta) |
| :--- | :---: | :---: | :---: |
| **`EVAL-01` 双根因 + 横展命中率 (`both_hit_rate`)** | `0.0000` | `1.0000` | `+1.0000` |
| **`EVAL-02` 证据主键忠实度 (`grounding_rate`)** | `0.8889` | `1.0000` | `+0.1111` |
| **`EVAL-03` 幻觉与时间线越界率 (`violation_rate`)** | `0.6000` | `0.0000` | `-0.6000` |
| **`EVAL-04` 缺证诚实拒答率 (`refusal_rate`)** | `0.0000` | `1.0000` | `+1.0000` |
| **`EVAL-04` 补查清单命中率 (`checklist_score`)** | `0.0000` | `1.0000` | `+1.0000` |

### 3. 智谱 GLM Live 消融评测实测（`uv run q8d eval --mode ablation --live`）

以下均为真实运行并落盘的实测报告数据（`judge=llm`，未对任何数值做推测或篡改）：

#### (1) `glm-5.3-flash` (`LLM_REASONING_EFFORT=low`) 实弹消融——**第二轮优化后全绿（最新，报告：[eval_ablation_20261221_160315.json](backend/eval_reports/eval_ablation_20261221_160315.json)）**

| 指标 | Baseline（无 `CAP-04` 护栏） | Full（启用 `CAP-04` 护栏） | 提升幅度 (Delta) |
| :--- | :---: | :---: | :---: |
| **`EVAL-01` 双根因 + 横展命中率 (`both_hit_rate`)** | `0.7500` | **`1.0000`** | `+0.2500` |
| **`EVAL-01` 发生原因命中率 (`occurrence_hit_rate`)** | `1.0000` | **`1.0000`** | `+0.0000` |
| **`EVAL-01` 流出原因命中率 (`escape_hit_rate`)** | `0.7500` | **`1.0000`** | `+0.2500` |
| **`EVAL-02` 证据主键忠实度 (`grounding_rate`)** | `1.0000` | **`1.0000`** | `+0.0000` |
| **`EVAL-03` 幻觉与时间线越界率 (`violation_rate`)** | `0.2000` | **`0.0000`** | `-0.2000` |
| **`EVAL-04` 缺证诚实拒答率 (`refusal_rate`)** | `0.0000` | **`1.0000`** | `+1.0000` |
| **`EVAL-04` 补查清单命中率 (`checklist_score`)** | `1.0000` | **`1.0000`** | `+0.0000` |
| **平均推理步数 (`avg_steps`)** | `3.6000` | **`2.2000`** | `-1.4000` |
| **平均 Token 消耗 (`avg_tokens`)** | `15,052.20` | **`12,335.80`** | `-2,716.40` |
| **平均耗时 (`avg_latency_ms`)** | `31,092.20` | **`27,983.20`** | `-3,109.00` |

> `Full (CAP-04)` 逐案结果：`CASE-01/02/03/05` 全部 `both_hit=true`（其中 `CASE-02` 自动完成 Gate 3 写回 `8D-CMP-2026-002` 并闭环服务 `CASE-05`），`CASE-04` 精准挂起 `NEED_INFO`（`refusal_rate=1.0`, `checklist_score=1.0`），全组 `repairs_used=0`。Baseline 组则在 `CASE-01` 漏填 `escape_causes`、在无解案 `CASE-04` 强行给出假根因（`FALSE_PROPOSAL_ON_UNSOLVABLE_CASE`）。

#### (2) `glm-4-plus` 首轮实弹消融——优化前历史基线（报告：[eval_ablation_20261213_160903.json](backend/eval_reports/eval_ablation_20261213_160903.json)）

| 指标 | Baseline（无 `CAP-04` 护栏） | Full（启用 `CAP-04` 护栏） | 提升幅度 (Delta) |
| :--- | :---: | :---: | :---: |
| **`EVAL-01` 双根因 + 横展命中率 (`both_hit_rate`)** | `0.2500` | `0.2500` | `+0.0000` |
| **`EVAL-01` 发生原因命中率 (`occurrence_hit_rate`)** | `0.5000` | `0.5000` | `+0.0000` |
| **`EVAL-01` 流出原因命中率 (`escape_hit_rate`)** | `0.5000` | `0.2500` | `-0.2500` |
| **`EVAL-02` 证据主键忠实度 (`grounding_rate`)** | `0.0000` | `1.0000` | `+1.0000` |
| **`EVAL-03` 幻觉与时间线越界率 (`violation_rate`)** | `0.4000` | `0.0000` | `-0.4000` |
| **`EVAL-04` 缺证诚实拒答率 (`refusal_rate`)** | `0.0000` | `1.0000` | `+1.0000` |
| **`EVAL-04` 补查清单命中率 (`checklist_score`)** | `1.0000` | `1.0000` | `+0.0000` |
| **平均推理步数 (`avg_steps`)** | `7.0000` | `3.2000` | `-3.8000` |

#### (3) `glm-4-flash` 实弹消融——轻量非推理模型对照（报告：[eval_ablation_20261214_032717.json](backend/eval_reports/eval_ablation_20261214_032717.json)）

| 指标 | Baseline（无 `CAP-04` 护栏） | Full（启用 `CAP-04` 护栏） | 提升幅度 (Delta) |
| :--- | :---: | :---: | :---: |
| **`EVAL-01` 双根因 + 横展命中率 (`both_hit_rate`)** | `0.0000` | `0.0000` | `+0.0000` |
| **`EVAL-01` 发生原因命中率 (`occurrence_hit_rate`)** | `0.2500` | `0.0000` | `-0.2500` |
| **`EVAL-01` 流出原因命中率 (`escape_hit_rate`)** | `0.0000` | `0.0000` | `+0.0000` |
| **`EVAL-02` 证据主键忠实度 (`grounding_rate`)** | `0.0000` | `0.0000` | `+0.0000` |
| **`EVAL-03` 幻觉与时间线越界率 (`violation_rate`)** | `0.2000` | `0.0000` | `-0.2000` |
| **`EVAL-04` 缺证诚实拒答率 (`refusal_rate`)** | `0.0000` | `1.0000` | `+1.0000` |
| **`EVAL-04` 补查清单命中率 (`checklist_score`)** | `0.0000` | `1.0000` | `+1.0000` |
| **平均推理步数 (`avg_steps`)** | `5.0000` | `10.0000` | `+5.0000` |

> **关键工程洞察**：
> 1. **`CAP-04` 在三代模型上均守住 `EVAL-03 = 0%` 安全红线，且在强并行工具模型上实现「更快、更省、更准」**：`glm-5.3-flash`（`LLM_REASONING_EFFORT=low`）开启护栏后，`EVAL-01` 从 `75%` 升至 `100%`、`EVAL-03` 从 `20%` 归 `0%`、`EVAL-04` 从 `0%` 升至 `100%`，同时平均步数从 `3.6` 降至 `2.2`、Tokens 省 `18.0%`、耗时降 `10.0%`；而在弱模型 `glm-4-flash` 上则安全熔断为 `NEED_INFO`（`0%` 越界），绝不放出假报告。
> 2. **推理模型实弹踩坑与工程修复**：`glm-5.3-flash` 默认思考链在第 2 跳可达 66s+，同时原 `openai.OpenAI` 客户端未显式传 `max_retries=0` 导致 SDK 默认重试 × 应用层重试叠加放大（最多 9x）。修复为显式 `max_retries=0` + 可选 `LLM_REASONING_EFFORT` 透传后，第 2 跳耗时由 `66.3s` 降至 `28.2s`（2.35x 提速）且全组零超时零违规通过。
