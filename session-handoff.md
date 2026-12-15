# Session Handoff

- **Last Updated**: 2026-12-15
- **Current Objective**: **`F-01`~`F-08` 与 `F-10`~`F-16` 已全部完成、验收并推送至 GitHub (`https://github.com/czh1009/quality-8d-agent`)**；仅剩 **`F-09`（GLM/强模型二次实弹消融复测）** 保持 `pending`，待外部强模型账户补充可用额度后按需执行。

---

## Files & Key Locations

- Harness 控制面：`AGENTS.md`、`feature_list.json`、`progress.md`、`DECISIONS.md`、`init.ps1`、`init.sh`
- GitHub 门面与 CI：`.github/workflows/ci.yml`、`.gitattributes`、`LICENSE`、`README.md`
- 后端：`backend/src/quality_8d_agent/`（含 `F-13` `offline_demo`、`F-14` WAL/指数退避/异常安全回滚/遥测、`F-15` 演示重置与离线评测触发接口）与 39 项 `pytest`
- 桌面端：`desktop/`（Electron 33 + React 19 + Tiptap v3 + KaTeX + `bun test` 5 项单测）
- 只读禁止改动：`docs/01`~`docs/04`、`backend/.env`（严格 `.gitignore` 隔离）

## Blockers

- 无工程阻塞；`F-09` 仅受限于外部强模型账户 API 额度。

## Next Session Startup & Recommended Next Step

1. 运行 `powershell -ExecutionPolicy Bypass -File .\init.ps1` 一键确认 6 阶段全仓门控。
2. 当提供有效强模型 API Key（如 `glm-4-plus` / `glm-4.5`）后，将 `feature_list.json` 中 `F-09` 设为 `in_progress`，运行 `uv run q8d eval --mode ablation --live` 并将实弹结果写入 `README.md`。
