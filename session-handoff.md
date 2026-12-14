# Session Handoff

- **Last Updated**: 2026-12-14
- **Current Objective**: **`F-13` 已收官验收**。阶段一、阶段 2A（`F-03`~`F-08`）、阶段 2B（`F-10`~`F-12`）及 `F-13` 已全部交付；仅 `F-09`（强模型二次实弹召回复测）保留为 `pending`，待外部 API 额度补充后随时执行。

---

## Files & Key Locations

- Harness 控制面：`AGENTS.md`、`feature_list.json`、`progress.md`、`DECISIONS.md`、`init.ps1`、`init.sh`、`.gitignore`
- `F-13` 新增/改动核心文件：
  - 后端可选离线演示模式：`backend/src/quality_8d_agent/models.py`、`backend/src/quality_8d_agent/eval/benchmark.py`、`backend/src/quality_8d_agent/engine/state_machine.py`、`backend/src/quality_8d_agent/api/app.py`、`backend/src/quality_8d_agent/cli.py`、`backend/tests/test_api.py`
  - 桌面端模式切换：`desktop/src/types/api.ts`、`desktop/src/lib/api.ts`、`desktop/src/App.tsx`
  - 文档与门控：`README.md`、`init.ps1`、`init.sh`
- 评测报告目录（`backend/eval_reports/`）：保留 2 份 Live GLM 实弹报告 + `eval_ablation_offline_latest.json`
- 只读禁止改动：`docs/01`~`docs/04`、`backend/.env`（切勿读取或打印）

## Blockers

- 无本地阻塞；Git 仓库已 `git init -b main`（未自动 commit/push，留待用户核对后提交）；`F-09` 待强模型额度。

## Next Session Startup & Recommended Next Step

1. 运行 `powershell -ExecutionPolicy Bypass -File .\init.ps1` 一键完成后端 + 桌面端 6 阶段校验。
2. 如需首次提交并推送 GitHub，先确认 `git status` 无误后再 `git commit` 与 `git push`。
3. 如补充强模型额度并决定推进 `F-09`，将 `feature_list.json` 中 `F-09` 改为 `in_progress`，执行 `uv run q8d eval --mode ablation --live`。
