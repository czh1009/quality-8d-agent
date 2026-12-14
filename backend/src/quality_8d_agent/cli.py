"""Typer CLI (`q8d`) for database initialization, 8D runs, evaluation, and FastAPI serving."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal, Optional

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from .config import Settings
from .db.repository import FactoryRepository
from .db.seed import seed_database
from .engine.state_machine import ComplaintNotFoundError, Quality8DStateMachine
from .eval.benchmark import build_offline_case_script
from .eval.runner import run_eval
from .llm.client import LLMClientProtocol, ScriptedLLMClient, create_llm_client
from .llm.embeddings import create_embedding_client
from .models import RunState

app = typer.Typer(
    name="q8d",
    help="Quality 8D Root-Cause Investigation AI Agent CLI (CAP-01~06, EVAL-01~04).",
    no_args_is_help=True,
)
console = Console()


def _open_repo(settings: Settings, ensure_seeded: bool = True) -> tuple[sqlite3.Connection, FactoryRepository]:
    db_path = settings.resolve_db_path()
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if ensure_seeded:
        seed_database(conn, reset=False)
    emb_client = create_embedding_client(settings)
    repo = FactoryRepository(conn=conn, embedding_client=emb_client)
    return conn, repo


@app.command("init-db")
def init_db(
    reset: bool = typer.Option(
        False,
        "--reset/--no-reset",
        help="Drop and re-seed all DS-01~DS-05 tables and run checkpoints.",
    ),
) -> None:
    """Initialize and seed the SQLite factory database."""
    settings = Settings()
    db_path = settings.resolve_db_path()
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        counts = seed_database(conn, reset=reset)
    finally:
        conn.close()

    table = Table(title=f"SQLite Seed Summary ({db_path})")
    table.add_column("Table", style="cyan")
    table.add_column("Rows", justify="right", style="green")
    for name, count in counts.items():
        table.add_row(name, str(count))
    console.print(table)


@app.command("list-complaints")
def list_complaints() -> None:
    """List all customer complaints in DS-01."""
    settings = Settings()
    conn, repo = _open_repo(settings, ensure_seeded=True)
    try:
        complaints = repo.list_complaints()
    finally:
        conn.close()

    table = Table(title="DS-01 Customer Complaints")
    table.add_column("Record ID", style="cyan")
    table.add_column("Part No", style="magenta")
    table.add_column("Batch ID")
    table.add_column("Cavity")
    table.add_column("Defect/Sample", justify="right")
    table.add_column("Timestamp")
    table.add_column("Symptom Note")

    for c in complaints:
        note = str(c.get("defect_symptom_note", ""))
        short_note = note if len(note) <= 45 else f"{note[:42]}..."
        table.add_row(
            str(c.get("record_id", "")),
            str(c.get("part_no", "")),
            str(c.get("batch_id", "")),
            str(c.get("inspected_cavities", "")),
            f"{c.get('defect_qty', 0)}/{c.get('sample_size', 0)}",
            str(c.get("event_timestamp", "")),
            short_note,
        )
    console.print(table)


@app.command("run")
def run_case(
    complaint_id: str = typer.Option(..., "--complaint-id", "-c", help="DS-01 complaint record_id e.g. CMP-2026-001"),
    live: bool = typer.Option(False, "--live/--offline", help="Use live OpenAI-compatible LLM (default Zhipu GLM) or deterministic offline script"),
    guardrails: bool = typer.Option(True, "--guardrails/--no-guardrails", help="Enable CAP-04 deterministic guardrails"),
    auto_approve: bool = typer.Option(False, "--auto-approve", help="Automatically approve Gate 1/2/3 when possible"),
) -> None:
    """Run an 8D investigation workflow for a single complaint."""
    settings = Settings()
    conn, repo = _open_repo(settings, ensure_seeded=True)
    try:
        llm: LLMClientProtocol
        if live:
            llm = create_llm_client(settings)
        else:
            try:
                script = build_offline_case_script(complaint_id, guardrails_enabled=guardrails)
            except KeyError as exc:
                console.print(f"[red]Offline script unavailable for {complaint_id}: {exc}[/red]")
                raise typer.Exit(code=2) from exc
            llm = ScriptedLLMClient(script=script)

        sm = Quality8DStateMachine(repo=repo, llm=llm, settings=settings)
        try:
            run = sm.start_run(complaint_id, guardrails_enabled=guardrails)
        except ComplaintNotFoundError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from exc

        if auto_approve:
            run = sm.approve_gate1(run.run_id, approved=True, note="CLI auto-approve Gate 1")
            if run.state == RunState.GATE2_D4:
                run = sm.approve_gate2(run.run_id, approved=True)
                run = sm.approve_gate3(run.run_id, verified_by_human=True, note="CLI auto-approve Gate 3")
    finally:
        conn.close()

    console.print(
        f"[bold green]Run {run.run_id}[/bold green] | complaint={run.complaint_id} | "
        f"state={run.state.value} | guardrails={run.guardrails_enabled} | "
        f"steps={run.steps_used} | repairs={run.repairs_used} | "
        f"memory_case={run.memory_written_case_id or '-'}"
    )
    if run.d4_submission:
        console.print(f"D4 Decision: [cyan]{run.d4_submission.decision}[/cyan]")
    if run.report_markdown:
        console.print("\n" + run.report_markdown)


@app.command("eval")
def eval_cmd(
    mode: str = typer.Option("ablation", "--mode", "-m", help="Evaluation mode: ablation | full | baseline"),
    live: bool = typer.Option(False, "--live/--offline", help="Run against live OpenAI-compatible LLM (default Zhipu GLM) or offline scripts"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Custom JSON output report path"),
) -> None:
    """Run offline or live ablation evaluation (EVAL-01 ~ EVAL-04)."""
    normalized = mode.strip().lower()
    if normalized not in {"ablation", "full", "baseline"}:
        raise typer.BadParameter("mode must be one of: ablation, full, baseline")
    typed_mode: Literal["ablation", "full", "baseline"] = normalized  # type: ignore[assignment]

    settings = Settings()
    report, report_path = run_eval(
        mode=typed_mode,
        live=live,
        settings=settings,
        output_path=output,
    )

    table = Table(
        title=f"Evaluation Report ({report['mode']} | live={report['live']} | judge={report['judge_mode']} | model={report['model']})"
    )
    table.add_column("Metric", style="cyan")
    if "baseline" in report["arms"]:
        table.add_column("Baseline", justify="right", style="yellow")
    if "full" in report["arms"]:
        table.add_column("Full (CAP-04)", justify="right", style="green")
    if report.get("delta"):
        table.add_column("Delta", justify="right", style="magenta")

    first_arm = next(iter(report["arms"].values()))
    for metric in first_arm["summary"]:
        row: list[str] = [metric]
        if "baseline" in report["arms"]:
            row.append(f"{report['arms']['baseline']['summary'][metric]:.4f}")
        if "full" in report["arms"]:
            row.append(f"{report['arms']['full']['summary'][metric]:.4f}")
        if report.get("delta"):
            dval = report["delta"].get(metric, 0.0)
            row.append(f"{dval:+.4f}")
        table.add_row(*row)

    console.print(table)
    console.print(f"Saved report: [bold]{report_path}[/bold]")


@app.command("serve")
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host"),
    port: int = typer.Option(8000, "--port", help="Bind port"),
) -> None:
    """Start the FastAPI REST & SSE server."""
    uvicorn.run("quality_8d_agent.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
