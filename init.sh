#!/bin/bash
set -euo pipefail

export PYTHONUTF8=1

echo "=== Harness Initialization & Verification ==="
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/backend"

echo "=== uv sync ==="
uv sync

echo "=== python compileall static check ==="
uv run python -m compileall -q src tests

echo "=== uv run pytest -v ==="
uv run pytest -v

echo "=== uv run q8d init-db --reset ==="
uv run q8d init-db --reset

echo "=== uv run q8d eval --mode ablation --offline ==="
uv run q8d eval --mode ablation --offline --output eval_reports/eval_ablation_offline_latest.json

if command -v bun >/dev/null 2>&1 && [ -d "$SCRIPT_DIR/desktop/node_modules" ]; then
  echo "=== desktop test, typecheck & build ==="
  (cd "$SCRIPT_DIR/desktop" && bun test && bun run typecheck && bun run build)
fi

echo "=== Verification Complete ==="
echo ""
echo "Next steps:"
echo "1. Read feature_list.json to see current feature state"
echo "2. Pick ONE unfinished feature to work on"
echo "3. Implement only that feature"
echo "4. Re-run verification before claiming done"
