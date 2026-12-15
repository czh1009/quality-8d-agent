"""FastAPI REST & SSE server exposing 8D state machine gates, evidence lookup, and eval reports."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..config import Settings
from ..db.repository import FactoryRepository
from ..db.schema import configure_sqlite_connection
from ..db.seed import seed_database
from ..engine.state_machine import (
    ComplaintNotFoundError,
    InvalidStateTransitionError,
    InvestigationExecutionError,
    Quality8DStateMachine,
    RunNotFoundError,
)
from ..eval.runner import run_eval
from ..llm.client import LLMClientProtocol
from ..llm.embeddings import create_embedding_client
from ..models import CaseRunRecord, ExecutionMode, RunState


class CreateRunRequest(BaseModel):
    complaint_id: str
    guardrails_enabled: bool = True
    execution_mode: ExecutionMode = "live"


class Gate1Request(BaseModel):
    approved: bool = True
    note: str = ""
    edited_suspect_batches: list[str] | None = None


class NeedInfoRequest(BaseModel):
    department: str = Field(min_length=1)
    source_note: str = Field(min_length=1)
    record_ref: str | None = None


class Gate2Request(BaseModel):
    approved: bool = True
    rejection_reason: str = ""
    edited_report_markdown: str | None = None


class Gate3Request(BaseModel):
    verified_by_human: bool = True
    edited_report_markdown: str | None = None
    note: str = ""


_STOP_STREAM_STATES = {
    RunState.GATE1_D3,
    RunState.NEED_INFO,
    RunState.GATE2_D4,
    RunState.GATE3_CLOSE,
    RunState.CLOSED,
}


def _load_eval_reports(reports_dir: Path) -> list[dict[str, Any]]:
    if not reports_dir.exists():
        return []
    files = sorted(
        reports_dir.glob("*.json"),
        key=lambda p: (p.stat().st_mtime, p.name),
        reverse=True,
    )
    reports: list[dict[str, Any]] = []
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(payload, dict):
            reports.append(payload)
    return reports


def create_app(
    settings: Settings | None = None,
    llm_client: LLMClientProtocol | None = None,
) -> FastAPI:
    """Create configured FastAPI app with thread-safe SQLite repository and 8D state machine."""
    resolved_settings = settings or Settings()
    db_path = resolved_settings.resolve_db_path()
    lock = threading.RLock()
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    configure_sqlite_connection(conn)
    with lock:
        seed_database(conn, reset=False)

    emb_client = create_embedding_client(resolved_settings)
    repo = FactoryRepository(conn=conn, embedding_client=emb_client, lock=lock)
    sm = Quality8DStateMachine(repo=repo, llm=llm_client, settings=resolved_settings)

    fastapi_app = FastAPI(
        title="Quality 8D Agent API",
        version="0.1.0",
        description="8D quality root-cause investigation AI Agent backend with CAP-04 guardrails.",
    )
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    fastapi_app.state.settings = resolved_settings
    fastapi_app.state.repo = repo
    fastapi_app.state.state_machine = sm
    fastapi_app.state.db_conn = conn

    @fastapi_app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "db_path": str(db_path),
            "model": resolved_settings.llm_model,
            "has_api_key": bool(resolved_settings.resolve_api_key()),
        }

    @fastapi_app.get("/api/complaints")
    def list_complaints() -> dict[str, Any]:
        return {"complaints": repo.list_complaints()}

    @fastapi_app.get("/api/runs")
    def list_runs(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        return {"runs": [r.model_dump() for r in repo.list_runs(limit=limit)]}

    @fastapi_app.post("/api/runs", response_model=CaseRunRecord, status_code=201)
    def create_run(req: CreateRunRequest) -> CaseRunRecord:
        try:
            return sm.start_run(
                complaint_id=req.complaint_id,
                guardrails_enabled=req.guardrails_enabled,
                execution_mode=req.execution_mode,
            )
        except ComplaintNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @fastapi_app.get("/api/runs/{run_id}", response_model=CaseRunRecord)
    def get_run(run_id: str) -> CaseRunRecord:
        run = repo.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        return run

    @fastapi_app.get("/api/runs/{run_id}/events")
    def get_run_events(
        run_id: str,
        after_event_id: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        if repo.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        events = repo.list_events(run_id, after_event_id=after_event_id)
        return {"events": [e.model_dump() for e in events]}

    @fastapi_app.get("/api/runs/{run_id}/stream")
    async def stream_run_events(
        run_id: str,
        after_event_id: int = Query(default=0, ge=0),
        follow: bool = Query(default=False),
    ) -> StreamingResponse:
        if repo.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

        async def event_generator() -> AsyncIterator[str]:
            last_id = after_event_id
            polls = 0
            max_polls = 120  # 30s bounded timeout at 0.25s interval
            while True:
                events = repo.list_events(run_id, after_event_id=last_id)
                for ev in events:
                    if ev.event_id is not None:
                        last_id = max(last_id, ev.event_id)
                    payload_json = json.dumps(ev.model_dump(), ensure_ascii=False)
                    yield f"id: {ev.event_id}\nevent: {ev.event_type}\ndata: {payload_json}\n\n"

                if not follow:
                    break
                run_now = repo.get_run(run_id)
                if run_now is None or (polls > 0 and run_now.state in _STOP_STREAM_STATES and not events):
                    break
                if polls >= max_polls:
                    break
                polls += 1
                await asyncio.sleep(0.25)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @fastapi_app.post("/api/runs/{run_id}/gate1", response_model=CaseRunRecord)
    def post_gate1(run_id: str, req: Gate1Request) -> CaseRunRecord:
        try:
            return sm.approve_gate1(
                run_id=run_id,
                approved=req.approved,
                note=req.note,
                edited_suspect_batches=req.edited_suspect_batches,
            )
        except RunNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InvestigationExecutionError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.post("/api/runs/{run_id}/need-info", response_model=CaseRunRecord)
    def post_need_info(run_id: str, req: NeedInfoRequest) -> CaseRunRecord:
        try:
            return sm.submit_offline_evidence(
                run_id=run_id,
                department=req.department,
                source_note=req.source_note,
                record_ref=req.record_ref,
            )
        except RunNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InvestigationExecutionError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @fastapi_app.post("/api/runs/{run_id}/gate2", response_model=CaseRunRecord)
    def post_gate2(run_id: str, req: Gate2Request) -> CaseRunRecord:
        try:
            return sm.approve_gate2(
                run_id=run_id,
                approved=req.approved,
                rejection_reason=req.rejection_reason,
                edited_report_markdown=req.edited_report_markdown,
            )
        except RunNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InvestigationExecutionError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.post("/api/runs/{run_id}/gate3", response_model=CaseRunRecord)
    def post_gate3(run_id: str, req: Gate3Request) -> CaseRunRecord:
        try:
            return sm.approve_gate3(
                run_id=run_id,
                verified_by_human=req.verified_by_human,
                edited_report_markdown=req.edited_report_markdown,
                note=req.note,
            )
        except RunNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InvestigationExecutionError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.get("/api/records/{source_id}/{record_id}")
    def get_factory_record(source_id: str, record_id: str) -> dict[str, Any]:
        record = repo.get_record_by_id(source_id, record_id)
        if record is None:
            raise HTTPException(
                status_code=404,
                detail=f"Record '{record_id}' not found (or unverified) in {source_id}.",
            )
        return record

    @fastapi_app.get("/api/eval-reports")
    def list_eval_reports() -> dict[str, Any]:
        reports = _load_eval_reports(resolved_settings.resolve_eval_reports_dir())
        return {"reports": reports}

    @fastapi_app.get("/api/eval-reports/latest")
    def get_latest_eval_report() -> dict[str, Any]:
        reports = _load_eval_reports(resolved_settings.resolve_eval_reports_dir())
        if not reports:
            raise HTTPException(status_code=404, detail="No evaluation reports found.")
        return reports[0]

    @fastapi_app.post("/api/demo/reset-db")
    def reset_demo_database() -> dict[str, Any]:
        with lock:
            counts = seed_database(conn, reset=True)
        return {"status": "ok", "counts": counts}

    @fastapi_app.post("/api/eval-reports/run-offline")
    def trigger_offline_eval() -> dict[str, Any]:
        out_path = resolved_settings.resolve_eval_reports_dir() / "eval_ablation_offline_latest.json"
        report, written_path = run_eval(
            mode="ablation",
            live=False,
            settings=resolved_settings,
            output_path=out_path,
        )
        return {
            "status": "ok",
            "report": report,
            "report_path": str(written_path),
        }

    return fastapi_app


app = create_app()
