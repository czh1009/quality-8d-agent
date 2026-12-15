"""Core Pydantic domain models for the 8D quality investigation state machine."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class RunState(str, Enum):
    """Explicit 8D human-in-the-loop state machine states."""

    INTAKE = "INTAKE"
    DRAFT_D3 = "DRAFT_D3"
    GATE1_D3 = "GATE1_D3"
    D4_INVESTIGATE = "D4_INVESTIGATE"
    NEED_INFO = "NEED_INFO"
    GATE2_D4 = "GATE2_D4"
    DRAFT_D5_7 = "DRAFT_D5_7"
    GATE3_CLOSE = "GATE3_CLOSE"
    WRITE_BACK = "WRITE_BACK"
    CLOSED = "CLOSED"


SourceId = Literal["DS-01", "DS-02", "DS-03", "DS-04", "DS-05", "OFFLINE"]
ExecutionMode = Literal["live", "offline_demo"]


class EvidenceCitation(BaseModel):
    """Traceable reference pointing to a concrete factory record."""

    source_id: SourceId
    record_id: str
    excerpt: str = Field(min_length=1)
    relevance_note: str = Field(default="")


class RootCauseItem(BaseModel):
    """A single occurrence or escape root cause supported by citations."""

    category: Literal["occurrence", "escape"]
    summary: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[EvidenceCitation] = Field(default_factory=list)


class FollowUpAction(BaseModel):
    """Concrete on-site follow-up check required when evidence is missing."""

    department: str = Field(min_length=1)
    target_record_or_test: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class D3ContainmentDraft(BaseModel):
    """24-hour interim containment (D1-D3) draft."""

    complaint_id: str
    part_no: str
    primary_batch_id: str
    problem_5w2h: str
    suspect_batches: list[str] = Field(default_factory=list)
    containment_actions: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class D4Submission(BaseModel):
    """Structured submission from Planner for CAP-04 verification."""

    decision: Literal["PROPOSE_ROOT_CAUSE", "INSUFFICIENT_EVIDENCE"]
    occurrence_causes: list[RootCauseItem] = Field(default_factory=list)
    escape_causes: list[RootCauseItem] = Field(default_factory=list)
    excluded_hypotheses: list[str] = Field(default_factory=list)
    read_across_parts: list[str] = Field(default_factory=list)
    follow_up_checklist: list[FollowUpAction] = Field(default_factory=list)
    reasoning_summary: str = Field(default="")


ViolationCode = Literal[
    "INVALID_RECORD_ID",
    "TIMELINE_CONFLICT",
    "ENTITY_MISMATCH",
    "MISSING_ESCAPE_CAUSE",
    "MISSING_OCCURRENCE_CAUSE",
    "INCOMPLETE_COVERAGE",
    "MISSING_READ_ACROSS",
    "INVALID_ABSTENTION",
    "UNVERIFIED_MEMORY_ONLY",
]


class VerificationViolation(BaseModel):
    """A deterministic violation caught by CAP-04 verifier."""

    code: ViolationCode
    message: str
    offending_record_id: str | None = None


class VerificationResult(BaseModel):
    """Deterministic verification outcome."""

    passed: bool
    violations: list[VerificationViolation] = Field(default_factory=list)
    checked_citations: int = 0
    timeline_checked: int = 0


class D5To7PlanDraft(BaseModel):
    """Permanent corrective actions, detection upgrades, read-across and PFMEA updates."""

    permanent_actions: list[str] = Field(default_factory=list)
    detection_upgrades: list[str] = Field(default_factory=list)
    read_across_tasks: list[dict[str, str]] = Field(default_factory=list)
    pfmea_updates: list[str] = Field(default_factory=list)


EventType = Literal[
    "STATE_CHANGE",
    "TOOL_CALL",
    "TOOL_RESULT",
    "VERIFIER_PASS",
    "VERIFIER_REJECT",
    "HUMAN_GATE",
    "MEMORY_WRITEBACK",
    "ERROR",
]


class RunEvent(BaseModel):
    """Audit log and SSE stream event."""

    event_id: int | None = None
    run_id: str
    step_no: int = 0
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class CaseRunRecord(BaseModel):
    """Full persisted checkpoint for one 8D investigation run."""

    run_id: str
    complaint_id: str
    state: RunState
    guardrails_enabled: bool = True
    execution_mode: ExecutionMode = "live"
    d3_draft: D3ContainmentDraft | None = None
    d4_submission: D4Submission | None = None
    last_verification: VerificationResult | None = None
    d5_7_draft: D5To7PlanDraft | None = None
    report_markdown: str = ""
    human_edited_markdown: str | None = None
    offline_evidence_notes: list[dict[str, str]] = Field(default_factory=list)
    steps_used: int = 0
    repairs_used: int = 0
    tools_covered: list[str] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_latency_ms: int = 0
    llm_calls: int = 0
    last_error: str | None = None
    memory_written_case_id: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
