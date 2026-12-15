"""CAP-05 & CAP-06: Explicit 8D human-in-the-loop state machine with SQLite checkpointing."""

from __future__ import annotations

import uuid
from typing import Any

from ..config import Settings
from ..db.repository import FactoryRepository
from ..llm.client import LLMClientProtocol, ScriptedLLMClient, create_llm_client
from ..models import (
    CaseRunRecord,
    D4Submission,
    EventType,
    ExecutionMode,
    RunEvent,
    RunState,
)
from ..tools.registry import ToolRegistry
from .containment import build_d3_containment
from .planner import InvestigationPlanner, generate_d5_to_7_plan
from .report_builder import (
    build_d5_to_7_markdown_section,
    build_d8_markdown_section,
    build_report_markdown,
)
from .verifier import DeterministicVerifier


class InvalidStateTransitionError(ValueError):
    """Raised when a gate or resume operation is invalid for the run's current state."""


class ComplaintNotFoundError(KeyError):
    """Raised when a complaint_id does not exist in DS-01."""


class RunNotFoundError(KeyError):
    """Raised when a run_id does not exist in agent_runs."""


class InvestigationExecutionError(RuntimeError):
    """Raised when D4 investigation fails cleanly after crash-safe state rollback."""

    def __init__(self, message: str, run: CaseRunRecord) -> None:
        super().__init__(message)
        self.run = run


class Quality8DStateMachine:
    """Explicit state machine managing 8D workflow, HITL gates, and gated DS-05 write-back."""

    def __init__(
        self,
        repo: FactoryRepository,
        llm: LLMClientProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.repo = repo
        self.llm = llm
        self.settings = settings or Settings()
        self.registry = ToolRegistry(repo)
        self.verifier = DeterministicVerifier(repo)

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------
    def _emit(
        self,
        run: CaseRunRecord,
        event_type: EventType,
        payload: dict[str, Any],
        step_no: int = 0,
    ) -> None:
        self.repo.append_event(
            RunEvent(
                run_id=run.run_id,
                step_no=step_no,
                event_type=event_type,
                payload=payload,
            )
        )

    def _transition(
        self,
        run: CaseRunRecord,
        new_state: RunState,
        reason: str = "",
        step_no: int = 0,
    ) -> None:
        old_state = run.state
        run.state = new_state
        self.repo.save_run(run)
        self._emit(
            run,
            "STATE_CHANGE",
            {"from": old_state.value, "to": new_state.value, "reason": reason},
            step_no=step_no,
        )

    def _get_run_or_raise(self, run_id: str) -> CaseRunRecord:
        run = self.repo.get_run(run_id)
        if run is None:
            raise RunNotFoundError(f"Run not found: {run_id}")
        return run

    def _get_complaint_or_raise(self, complaint_id: str) -> dict[str, Any]:
        record = self.repo.get_record_by_id("DS-01", complaint_id)
        if record is None or str(record.get("record_type", "")).upper() != "COMPLAINT":
            raise ComplaintNotFoundError(f"Complaint not found in DS-01: {complaint_id}")
        return record

    def _resolve_batch_wo(self, batch_id: str) -> dict[str, Any] | None:
        if not batch_id:
            return None
        rows = self.repo.query_production_and_ecn(
            batch_id=batch_id,
            doc_type="WORK_ORDER",
            limit=5,
        )
        for row in rows:
            if (
                str(row.get("batch_id", "")).strip() == batch_id
                or str(row.get("doc_id", "")).strip() == batch_id
            ):
                return row
        return None

    def _resolve_llm(self, run: CaseRunRecord) -> LLMClientProtocol:
        if run.execution_mode == "offline_demo":
            from ..eval.benchmark import build_offline_demo_script

            has_case02_memory = (
                self.repo.get_record_by_id("DS-05", "8D-CMP-2026-002") is not None
            )
            script = build_offline_demo_script(
                run.complaint_id,
                guardrails_enabled=run.guardrails_enabled,
                offline_notes=run.offline_evidence_notes,
                has_case02_memory=has_case02_memory,
            )
            return ScriptedLLMClient(script=script)
        if self.llm is not None:
            return self.llm
        return create_llm_client(self.settings)

    def _sanitize_error_message(self, exc: Exception) -> str:
        msg = str(exc).strip() or exc.__class__.__name__
        api_key = self.settings.resolve_api_key()
        if api_key and api_key in msg:
            msg = msg.replace(api_key, "[REDACTED]")
        return msg

    def _execute_d4(
        self,
        run: CaseRunRecord,
        complaint: dict[str, Any],
        extra_instruction: str = "",
        rollback_state: RunState | None = None,
    ) -> CaseRunRecord:
        batch_wo = self._resolve_batch_wo(str(complaint.get("batch_id", "")).strip())
        try:
            llm = self._resolve_llm(run)
            planner = InvestigationPlanner(
                llm=llm,
                repo=self.repo,
                registry=self.registry,
                verifier=self.verifier,
                max_steps=self.settings.max_steps,
                max_repairs=self.settings.max_repairs,
            )
            outcome = planner.run_d4(
                run=run,
                complaint=complaint,
                batch_wo=batch_wo,
                on_event=lambda ev: self.repo.append_event(ev),
                extra_instruction=extra_instruction,
            )
        except Exception as exc:
            safe_msg = self._sanitize_error_message(exc)
            run.last_error = safe_msg
            target_state = rollback_state if rollback_state is not None else run.state
            self._emit(
                run,
                "ERROR",
                {
                    "error": safe_msg,
                    "phase": "D4_INVESTIGATE",
                    "rollback_to": target_state.value,
                },
                step_no=run.steps_used,
            )
            if rollback_state is not None:
                self._transition(
                    run,
                    rollback_state,
                    reason=f"D4 execution failed; safely rolled back to {rollback_state.value}",
                    step_no=run.steps_used,
                )
            else:
                self.repo.save_run(run)
            raise InvestigationExecutionError(safe_msg, run=run) from exc

        run.last_error = None
        run.d4_submission = outcome.submission
        run.last_verification = outcome.verification
        run.steps_used += outcome.steps_used
        run.repairs_used += outcome.repairs_used
        run.tools_covered = outcome.tools_covered
        run.prompt_tokens += outcome.prompt_tokens
        run.completion_tokens += outcome.completion_tokens
        run.total_tokens += outcome.total_tokens
        run.total_latency_ms += outcome.total_latency_ms
        run.llm_calls += outcome.llm_calls

        if run.guardrails_enabled and (
            outcome.forced_need_info or outcome.submission.decision == "INSUFFICIENT_EVIDENCE"
        ):
            run.human_edited_markdown = None
            run.report_markdown = build_report_markdown(run, complaint)
            self._transition(
                run,
                RunState.NEED_INFO,
                reason="Insufficient evidence or guardrail exhaustion; awaiting offline evidence",
                step_no=run.steps_used,
            )
            self._emit(
                run,
                "HUMAN_GATE",
                {
                    "gate": "NEED_INFO",
                    "follow_up_checklist": [
                        a.model_dump() for a in outcome.submission.follow_up_checklist
                    ],
                },
                step_no=run.steps_used,
            )
        else:
            run.human_edited_markdown = None
            run.report_markdown = build_report_markdown(run, complaint)
            self._transition(
                run,
                RunState.GATE2_D4,
                reason="D4 investigation ready for Gate 2 human review",
                step_no=run.steps_used,
            )
            self._emit(
                run,
                "HUMAN_GATE",
                {
                    "gate": "GATE2_D4",
                    "decision": outcome.submission.decision,
                },
                step_no=run.steps_used,
            )
        return run

    # ------------------------------------------------------------------
    # Public State Machine Transitions
    # ------------------------------------------------------------------
    def start_run(
        self,
        complaint_id: str,
        guardrails_enabled: bool = True,
        auto_advance_to_gate1: bool = True,
        run_id: str | None = None,
        execution_mode: ExecutionMode = "live",
    ) -> CaseRunRecord:
        """Start an 8D run for a DS-01 COMPLAINT and optionally draft D3 up to GATE1_D3."""
        complaint = self._get_complaint_or_raise(complaint_id)
        resolved_run_id = run_id or f"RUN-{uuid.uuid4().hex[:10].upper()}"
        run = CaseRunRecord(
            run_id=resolved_run_id,
            complaint_id=complaint_id,
            state=RunState.INTAKE,
            guardrails_enabled=guardrails_enabled,
            execution_mode=execution_mode,
        )
        self.repo.save_run(run)
        self._emit(
            run,
            "STATE_CHANGE",
            {"from": None, "to": RunState.INTAKE.value, "complaint_id": complaint_id},
        )

        if auto_advance_to_gate1:
            self._transition(run, RunState.DRAFT_D3, reason="Drafting D3 interim containment (CAP-01)")
            run.d3_draft = build_d3_containment(self.repo, complaint_id)
            run.report_markdown = build_report_markdown(run, complaint)
            self._transition(
                run,
                RunState.GATE1_D3,
                reason="D3 containment drafted; awaiting Gate 1 approval",
            )
            self._emit(
                run,
                "HUMAN_GATE",
                {
                    "gate": "GATE1_D3",
                    "complaint_id": complaint_id,
                    "suspect_batches": run.d3_draft.suspect_batches,
                },
            )
        return run

    def approve_gate1(
        self,
        run_id: str,
        approved: bool = True,
        note: str = "",
        edited_suspect_batches: list[str] | None = None,
    ) -> CaseRunRecord:
        """Approve or revise Gate 1 D3 containment, then execute D4 investigation."""
        run = self._get_run_or_raise(run_id)
        if run.state != RunState.GATE1_D3:
            raise InvalidStateTransitionError(
                f"Cannot process Gate 1 when run {run_id} is in state {run.state.value}."
            )

        complaint = self._get_complaint_or_raise(run.complaint_id)
        if edited_suspect_batches is not None and run.d3_draft is not None:
            run.d3_draft.suspect_batches = [
                b.strip() for b in edited_suspect_batches if b and b.strip()
            ]
            run.report_markdown = build_report_markdown(run, complaint)

        self._emit(
            run,
            "HUMAN_GATE",
            {
                "gate": "GATE1_D3",
                "approved": approved,
                "note": note,
                "suspect_batches": run.d3_draft.suspect_batches if run.d3_draft else [],
            },
        )
        if not approved:
            self.repo.save_run(run)
            return run

        self._transition(
            run,
            RunState.D4_INVESTIGATE,
            reason=note or "Gate 1 approved; starting D4 multi-step investigation",
        )
        return self._execute_d4(run, complaint, rollback_state=RunState.GATE1_D3)

    def submit_offline_evidence(
        self,
        run_id: str,
        department: str,
        source_note: str,
        record_ref: str | None = None,
    ) -> CaseRunRecord:
        """Resume a NEED_INFO run with human-supplied offline shop-floor/lab evidence."""
        run = self._get_run_or_raise(run_id)
        if run.state != RunState.NEED_INFO:
            raise InvalidStateTransitionError(
                f"Cannot submit offline evidence when run {run_id} is in state {run.state.value}."
            )
        if not department.strip() or not source_note.strip():
            raise ValueError("department and source_note must be non-empty.")

        note_id = f"OFFLINE-{len(run.offline_evidence_notes) + 1:03d}"
        entry = {
            "note_id": note_id,
            "department": department.strip(),
            "source_note": source_note.strip(),
            "record_ref": (record_ref or "").strip() or "N/A",
        }
        run.offline_evidence_notes.append(entry)
        self._emit(
            run,
            "HUMAN_GATE",
            {
                "gate": "NEED_INFO",
                "action": "offline_evidence_submitted",
                "note": entry,
            },
        )

        complaint = self._get_complaint_or_raise(run.complaint_id)
        self._transition(
            run,
            RunState.D4_INVESTIGATE,
            reason=f"Offline evidence {note_id} submitted; resuming D4 investigation",
        )
        return self._execute_d4(run, complaint, rollback_state=RunState.NEED_INFO)

    def approve_gate2(
        self,
        run_id: str,
        approved: bool = True,
        rejection_reason: str = "",
        edited_report_markdown: str | None = None,
    ) -> CaseRunRecord:
        """Approve or reject Gate 2 D4 root causes; draft D5-D7 up to GATE3_CLOSE."""
        run = self._get_run_or_raise(run_id)
        if run.state != RunState.GATE2_D4:
            raise InvalidStateTransitionError(
                f"Cannot process Gate 2 when run {run_id} is in state {run.state.value}."
            )

        complaint = self._get_complaint_or_raise(run.complaint_id)
        if not approved:
            run.human_edited_markdown = None
        elif edited_report_markdown is not None:
            run.human_edited_markdown = edited_report_markdown
            run.report_markdown = edited_report_markdown
        else:
            run.human_edited_markdown = None

        self._emit(
            run,
            "HUMAN_GATE",
            {
                "gate": "GATE2_D4",
                "approved": approved,
                "rejection_reason": rejection_reason,
            },
        )

        if not approved:
            self._transition(
                run,
                RunState.D4_INVESTIGATE,
                reason=rejection_reason or "Gate 2 rejected; reinvestigating D4",
            )
            return self._execute_d4(
                run,
                complaint,
                extra_instruction=rejection_reason,
                rollback_state=RunState.GATE2_D4,
            )

        self._transition(
            run,
            RunState.DRAFT_D5_7,
            reason="Gate 2 approved; drafting D5-D7 permanent actions and read-across",
        )
        d4_sub = run.d4_submission or D4Submission(decision="PROPOSE_ROOT_CAUSE")
        read_across = list(d4_sub.read_across_parts)
        run.d5_7_draft = generate_d5_to_7_plan(
            None if run.execution_mode == "offline_demo" else self.llm,
            complaint,
            d4_sub,
            read_across,
            self.repo,
        )

        if edited_report_markdown is not None:
            d5_7_md = build_d5_to_7_markdown_section(run.d5_7_draft, read_across_parts=read_across)
            run.report_markdown = f"{edited_report_markdown.rstrip()}\n\n{d5_7_md}"
        else:
            run.report_markdown = build_report_markdown(run, complaint)

        self._transition(
            run,
            RunState.GATE3_CLOSE,
            reason="D5-D7 drafted; awaiting Gate 3 final sign-off",
        )
        self._emit(
            run,
            "HUMAN_GATE",
            {
                "gate": "GATE3_CLOSE",
                "complaint_id": run.complaint_id,
                "read_across_parts": [
                    t.get("part_no", "") for t in (run.d5_7_draft.read_across_tasks if run.d5_7_draft else [])
                ],
            },
        )
        return run

    def approve_gate3(
        self,
        run_id: str,
        verified_by_human: bool = True,
        edited_report_markdown: str | None = None,
        note: str = "",
    ) -> CaseRunRecord:
        """Final Gate 3 sign-off and gated CAP-06 write-back to DS-05."""
        run = self._get_run_or_raise(run_id)
        if run.state != RunState.GATE3_CLOSE:
            raise InvalidStateTransitionError(
                f"Cannot process Gate 3 when run {run_id} is in state {run.state.value}."
            )

        complaint = self._get_complaint_or_raise(run.complaint_id)
        if edited_report_markdown is not None:
            run.human_edited_markdown = edited_report_markdown
            run.report_markdown = edited_report_markdown

        self._emit(
            run,
            "HUMAN_GATE",
            {
                "gate": "GATE3_CLOSE",
                "verified_by_human": verified_by_human,
                "note": note,
            },
        )

        if not verified_by_human:
            self.repo.save_run(run)
            return run

        self._transition(
            run,
            RunState.WRITE_BACK,
            reason=note or "Gate 3 approved; writing verified 8D memory to DS-05",
        )

        case_id = f"8D-{run.complaint_id}"
        part_no = str(complaint.get("part_no", "")).strip()
        d4_parts = list(run.d4_submission.read_across_parts) if run.d4_submission else []
        d5_parts = [
            str(t.get("part_no", "")).strip()
            for t in (run.d5_7_draft.read_across_tasks if run.d5_7_draft else [])
            if t.get("part_no")
        ]
        known_sisters = self.repo.search_historical_8d_and_sisters(part_no=part_no).get(
            "sister_parts", []
        )
        shared_process_parts = sorted(
            {
                p.strip()
                for p in [*d4_parts, *d5_parts, *known_sisters]
                if p and p.strip() and p.strip() != part_no
            }
        )

        if run.d4_submission and run.d4_submission.occurrence_causes:
            occurrence_summary = "；".join(
                c.summary for c in run.d4_submission.occurrence_causes if c.summary
            )
        elif run.d4_submission and run.d4_submission.reasoning_summary:
            occurrence_summary = run.d4_submission.reasoning_summary
        else:
            occurrence_summary = "人工确认结案发生原因"

        if run.d4_submission and run.d4_submission.escape_causes:
            escape_summary = "；".join(
                c.summary for c in run.d4_submission.escape_causes if c.summary
            )
        else:
            escape_summary = "人工确认结案流出原因"

        symptom_summary = f"{complaint.get('defect_symptom_note', '')} | {occurrence_summary}"

        self.repo.write_verified_8d_memory(
            case_id=case_id,
            part_no=part_no,
            shared_process_parts=shared_process_parts,
            symptom_summary=symptom_summary,
            occurrence_root_cause=occurrence_summary,
            escape_root_cause=escape_summary,
            verified_by_human=True,
        )
        run.memory_written_case_id = case_id

        self._emit(
            run,
            "MEMORY_WRITEBACK",
            {
                "case_id": case_id,
                "part_no": part_no,
                "shared_process_parts": shared_process_parts,
                "verified_by_human": True,
            },
        )

        if edited_report_markdown is None:
            if run.human_edited_markdown is not None:
                d8_md = build_d8_markdown_section(run)
                if "## D8 " not in run.report_markdown:
                    run.report_markdown = f"{run.report_markdown.rstrip()}\n\n{d8_md}"
            else:
                # Render report after setting state to CLOSED so report reflects final state
                run.state = RunState.CLOSED
                run.report_markdown = build_report_markdown(run, complaint)
                run.state = RunState.WRITE_BACK

        self._transition(run, RunState.CLOSED, reason=f"8D closed and archived to DS-05 ({case_id})")
        return run
