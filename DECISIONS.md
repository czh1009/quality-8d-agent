# Architecture Decision Records (`DECISIONS.md`)

> 本文件固化已经拍板的架构边界。新会话严禁在未与用户对齐的情况下推翻以下决策。

## ADR-001：标杆制造厂区画像（阶段一）
- **决策**：锚定**汽车零部件 Tier-2 精密注塑与嵌件装配厂**（`PA66+30%GF` 壳体与铜针嵌件）。
- **原因**：受 IATF 16949 条款 10.2.3 刚性约束，因果链天然横跨 5 张独立业务台账且本地可高保真模拟，无需涉密产线实时传感器波形。

## ADR-002：手写显式状态机 + 原生 Tool Calling（阶段二）
- **决策**：不使用 LangGraph、CrewAI 等重型编排框架，使用 Python 3.11 手写显式 8D 状态机、SQLite 检查点持久化与原生 OpenAI 协议 Tool Calling。
- **原因**：零框架黑箱，对 `NEED_INFO` 挂起恢复、`max_steps=10` 熔断及有界自修复拥有 100% 底层掌控力，最抗 AI Agent 岗位面试深挖。

## ADR-003：单一 SQLite + 进程内混合检索
- **决策**：以单一 SQLite 存 5 张工厂表（`DS-01`~`05`）与 2 张运行状态表（`agent_runs`、`run_events`）；外键与时间窗走标准 SQL，非结构化中文备注与历史案例走进程内中文 bigram/BM25 + 同义词混合检索（可选开启 Embedding）。
- **原因**：兼顾“精准批次查询”与“口语维修备注语义召回”，且零外部向量库部署依赖。

## ADR-004：确定性硬校验（`CAP-04`）与有界自我纠错
- **决策**：用纯 Python 代码强制校验证据主键真实性、工单完工时间线截止、实体/批次交集、发生/流出双根因、4 维强制覆盖与 `verified_by_human=1` 写入门控；触发驳回后最多允许 `max_repairs=2` 轮自我纠错，超限强制切入 `NEED_INFO`。
- **原因**：防幻觉、防时间线冤假错案不能只靠 Prompt 祈祷，必须靠代码硬拦截。

## ADR-005：双轨消融评测（离线压测 + 实弹 LLM-as-a-Judge）
- **决策**：离线轨使用 `ScriptedLLMClient` 零成本回归护栏逻辑；实弹轨使用真实大模型跑 `baseline`（关护栏）vs `full`（开护栏）消融对比，其中 `EVAL-02`/`03`/`04` 由纯代码确定性算分，`EVAL-01` 实弹使用结构化 LLM-as-a-Judge。

## ADR-006：多供应商 OpenAI 兼容接入与按端点密钥隔离
- **决策**：默认接入智谱 GLM（`https://open.bigmodel.cn/api/paas/v4/`、`glm-4-plus`），`Settings.resolve_api_key()` 严格按 `llm_base_url` 匹配对应供应商密钥（防止本机残留的 `DASHSCOPE_API_KEY` 误发往智谱端点），且所有配置类 `repr` 与异常均做脱敏。

## ADR-007：前后端分步解耦交付（阶段 2A vs 阶段 2B）
- **决策**：阶段 2A 专注 `backend/` 引擎、Eval 与 FastAPI REST/SSE 契约（含 `report_markdown` 与 `edited_report_markdown`）；阶段 2B 才在 `desktop/` 落地 Bun + Electron(TS/esbuild) + React(Vite) + Tailwind v4 + shadcn/ui + Framer Motion + react-markdown/KaTeX + Tiptap。
