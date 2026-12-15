# Session Handoff

- **Last Updated**: 2026-12-15
- **Current Objective**: `F-15` 已完成验收并推向 `origin/main`；即将推进 **`F-16`（GitHub 作品集门面与 CI）**。

---

## Files & Key Locations

- Harness 控制面：`AGENTS.md`、`feature_list.json`、`progress.md`、`DECISIONS.md`、`init.ps1`、`init.sh`
- `F-15` 核心文件：`backend/src/quality_8d_agent/api/app.py`、`backend/tests/test_api.py`、`desktop/src/lib/{api.ts, events.ts}`、`desktop/src/components/workbench/{EventTimeline.tsx, ReportEditorPanel.tsx}`、`desktop/src/components/eval/EvalDashboard.tsx`、`desktop/src/App.tsx`、`desktop/src/index.css`、`desktop/src/__tests__/workbench.test.ts`
- 只读禁止改动：`docs/01`~`docs/04`、`backend/.env`

## Blockers

- 无阻塞；`F-09` 待强模型账户补充额度后按需补跑。
