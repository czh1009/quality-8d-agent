# Session Handoff

- **Last Updated**: 2026-12-24
- **Current Objective**: **全部 16 项特性（`F-01`~`F-16`）已 100% 完成、验收并通过 `glm-5.3-flash` 第二轮实弹消融**，仓库 `https://github.com/czh1009/quality-8d-agent`。

---

## Files & Key Locations

- Harness 控制面：`AGENTS.md`、`feature_list.json`、`progress.md`、`DECISIONS.md`、`init.ps1`、`init.sh`
- GitHub 门面与 CI：`.github/workflows/ci.yml`、`.gitattributes`、`LICENSE`、`README.md`、`docs/assets/*.png`（3 张桌面端实机截图）
- 后端：`backend/src/quality_8d_agent/`（含 `F-13` `offline_demo`、`F-14` WAL/指数退避/异常安全回滚/遥测、`F-15` 演示重置与离线评测触发接口、`F-09` SDK `max_retries=0` 修复 + `LLM_REASONING_EFFORT` 透传 + live 逐案日志）与 40 项 `pytest`
- 实弹报告：`backend/eval_reports/eval_ablation_20261221_160315.json`（`glm-5.3-flash`, `reasoning_effort=low`, `full` 全指标 `1.0/1.0/0.0/1.0`）
- 桌面端：`desktop/`（Electron 33 + React 19 + Tiptap v3 + KaTeX + `bun test` 5 项单测）
- 只读禁止改动：`docs/01`~`docs/04`、`backend/.env`（严格 `.gitignore` 隔离）

## Blockers

- 无阻塞。

## Next Session Startup & Recommended Next Step

1. 运行 `powershell -ExecutionPolicy Bypass -File .\init.ps1` 一键确认 6 阶段全仓门控。
2. 建议下一步进入面试变现（提炼零造假简历亮点 + 架构攻防话术 + 1v1 模拟面试）。
