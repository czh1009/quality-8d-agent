$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"

Write-Host "=== Harness Initialization & Verification (Windows) ==="

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $rootDir

try {
    Write-Host "[1/6] Checking runtimes (python, uv, bun)..."
    python --version
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv --version
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    bun --version
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "[2/6] Checking .gitignore secret protection..."
    if (-not (Test-Path ".gitignore")) {
        Write-Error "Missing .gitignore at repository root."
        exit 1
    }
    $gitignore = Get-Content ".gitignore" -Raw -Encoding UTF8
    if ($gitignore -notmatch "backend/\.env") {
        Write-Error ".gitignore must ignore backend/.env"
        exit 1
    }

    Push-Location "backend"
    try {
        Write-Host "[3/6] Syncing backend dependencies and static compile check..."
        uv sync
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run python -m compileall -q src tests
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        Write-Host "[4/6] Running offline pytest suite..."
        uv run pytest -v
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        Write-Host "[5/6] Resetting factory DB and running offline ablation gate..."
        uv run q8d init-db --reset
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run q8d eval --mode ablation --offline --output eval_reports/eval_ablation_offline_latest.json
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    finally {
        Pop-Location
    }

    Push-Location "desktop"
    try {
        Write-Host "[6/6] Running desktop unit tests, typecheck, Vite/Electron build, and binary check..."
        bun test
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        bun run typecheck
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        bun run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        if (-not (Test-Path "node_modules\electron\dist\electron.exe")) {
            Write-Error "Missing desktop/node_modules/electron/dist/electron.exe"
            exit 1
        }
    }
    finally {
        Pop-Location
    }

    Write-Host "=== Verification Complete ==="
    Write-Host "Next steps:"
    Write-Host "1. Read progress.md and session-handoff.md"
    Write-Host "2. Check feature_list.json for the single active (in_progress) feature"
    Write-Host "3. Implement only that feature and re-run .\init.ps1 before claiming done"
}
finally {
    Pop-Location
}
