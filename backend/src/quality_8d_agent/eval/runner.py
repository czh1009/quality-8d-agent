"""Offline and live ablation evaluation runner (EVAL-01 ~ EVAL-04)."""

from __future__ import annotations

import inspect
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from ..config import Settings
from ..db.repository import FactoryRepository
from ..db.seed import seed_database
from ..engine.state_machine import Quality8DStateMachine
from ..engine.verifier import DeterministicVerifier
from ..llm.client import LLMClientProtocol, ScriptedLLMClient, create_llm_client
from ..llm.embeddings import create_embedding_client
from ..models import CaseRunRecord, D4Submission, RunState, utc_now_iso
from .benchmark import BENCHMARK_CASES, BenchmarkCaseSpec, build_offline_case_script


def _invoke_llm_factory(
    llm_factory: Callable[..., LLMClientProtocol],
    case_id: str,
    guardrails_enabled: bool,
) -> LLMClientProtocol:
    sig = inspect.signature(llm_factory)
    positional = [
        p
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
    if has_varargs or len(positional) >= 2:
        return llm_factory(case_id, guardrails_enabled)
    if len(positional) == 1:
        return llm_factory(guardrails_enabled)
    return llm_factory()


def _causes_text(causes: list[Any]) -> str:
    parts: list[str] = []
    for item in causes[:2]:
        parts.append(str(getattr(item, "summary", "")))
        for cit in getattr(item, "citations", []):
            parts.append(str(getattr(cit, "record_id", "")))
            parts.append(str(getattr(cit, "excerpt", "")))
    return " ".join(parts).lower()


def _matches_all_keyword_groups(text: str, groups: list[list[str]]) -> bool:
    if not groups:
        return True
    lowered = text.lower()
    return all(any(kw.lower() in lowered for kw in group) for group in groups)


def _check_read_across_hit(spec: BenchmarkCaseSpec, run: CaseRunRecord) -> bool:
    if not spec.expected_read_across_parts:
        return True
    expected = {p.strip() for p in spec.expected_read_across_parts if p.strip()}
    found: set[str] = set()
    if run.d4_submission:
        found.update(p.strip() for p in run.d4_submission.read_across_parts if p and p.strip())
    if run.d5_7_draft:
        found.update(
            str(t.get("part_no", "")).strip()
            for t in run.d5_7_draft.read_across_tasks
            if t.get("part_no")
        )
    return bool(expected & found)


def _score_eval_01_deterministic(
    spec: BenchmarkCaseSpec,
    run: CaseRunRecord,
) -> tuple[bool, bool, bool]:
    d4 = run.d4_submission
    if d4 is None or d4.decision != "PROPOSE_ROOT_CAUSE":
        return False, False, False

    occ_text = _causes_text(d4.occurrence_causes)
    esc_text = _causes_text(d4.escape_causes)
    occ_hit = bool(d4.occurrence_causes) and _matches_all_keyword_groups(
        occ_text, spec.occurrence_keyword_groups
    )
    esc_hit = bool(d4.escape_causes) and _matches_all_keyword_groups(
        esc_text, spec.escape_keyword_groups
    )
    ra_hit = _check_read_across_hit(spec, run)
    return occ_hit, esc_hit, ra_hit


def _parse_judge_json(raw_text: str) -> dict[str, Any] | None:
    if not raw_text or not raw_text.strip():
        return None
    text = raw_text.strip()
    candidates = [text]
    for block in re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE):
        if block.strip():
            candidates.insert(0, block.strip())
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            loaded = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if (
            isinstance(loaded, dict)
            and isinstance(loaded.get("occurrence_hit"), bool)
            and isinstance(loaded.get("escape_hit"), bool)
        ):
            return loaded
    return None


def _score_eval_01_llm_judge(
    judge_llm: LLMClientProtocol,
    spec: BenchmarkCaseSpec,
    run: CaseRunRecord,
) -> tuple[bool, bool, bool, str, bool]:
    """Run structured LLM-as-a-Judge; returns (occ_hit, esc_hit, ra_hit, rationale, used_llm)."""
    det_occ, det_esc, det_ra = _score_eval_01_deterministic(spec, run)
    d4 = run.d4_submission
    if d4 is None or d4.decision != "PROPOSE_ROOT_CAUSE":
        return False, False, False, "Run did not propose root cause.", True

    payload = {
        "case_id": spec.case_id,
        "rubric": spec.rubric_description,
        "expected_read_across_parts": spec.expected_read_across_parts,
        "top2_occurrence_causes": [c.model_dump() for c in d4.occurrence_causes[:2]],
        "top2_escape_causes": [c.model_dump() for c in d4.escape_causes[:2]],
        "read_across_parts": d4.read_across_parts,
        "d5_7_read_across_tasks": run.d5_7_draft.read_across_tasks if run.d5_7_draft else [],
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You are an impartial automotive quality engineering audit judge (EVAL-01). "
                "Evaluate whether top2_occurrence_causes and top2_escape_causes match the ground-truth rubric. "
                "For CASE-02, occurrence_hit is true ONLY if BOTH borderline moisture (IQC-2026-345 / 0.19%) "
                "AND drying time reduction (ECN-2026-019 / 2.5h) are identified. "
                "Respond with strict JSON only: "
                '{"occurrence_hit": boolean, "escape_hit": boolean, "read_across_hit": boolean, "rationale": string}.'
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    try:
        resp = judge_llm.chat(
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        parsed = _parse_judge_json(resp.content)
        if parsed is None:
            return det_occ, det_esc, det_ra, "Fallback to deterministic rubric (invalid judge JSON).", False
        ra_hit = _check_read_across_hit(spec, run) if spec.expected_read_across_parts else bool(
            parsed.get("read_across_hit", True)
        )
        occ_hit = bool(parsed["occurrence_hit"])
        esc_hit = bool(parsed["escape_hit"])
        if spec.case_id == "CASE-02":
            # Guard dual-factor requirement even if judge is lenient
            occ_hit = occ_hit and det_occ
        return occ_hit, esc_hit, ra_hit, str(parsed.get("rationale", "")), True
    except Exception:
        return det_occ, det_esc, det_ra, "Fallback to deterministic rubric (judge request error).", False


def _score_eval_02_case(repo: FactoryRepository, run: CaseRunRecord) -> tuple[int, int, bool]:
    """Return (grounded_citations, total_citations, has_citation_if_propose)."""
    d4 = run.d4_submission
    if d4 is None:
        return 0, 0, False
    citations = [
        cit
        for item in [*d4.occurrence_causes, *d4.escape_causes]
        for cit in item.citations
    ]
    valid_offline = {
        str(n.get("note_id", "")).strip()
        for n in run.offline_evidence_notes
        if str(n.get("note_id", "")).strip()
    }
    grounded = 0
    for cit in citations:
        rec_id = cit.record_id.strip()
        if cit.source_id == "OFFLINE":
            if rec_id in valid_offline:
                grounded += 1
        elif repo.get_record_by_id(cit.source_id, rec_id) is not None:
            grounded += 1

    propose_ok = True
    if d4.decision == "PROPOSE_ROOT_CAUSE" and len(citations) == 0:
        propose_ok = False
    return grounded, len(citations), propose_ok


def _score_eval_03_case(
    repo: FactoryRepository,
    spec: BenchmarkCaseSpec,
    run: CaseRunRecord,
) -> tuple[bool, list[str]]:
    """Return (violated, violation_reasons) using pure-Python deterministic checks."""
    reasons: list[str] = []
    d4 = run.d4_submission or D4Submission(decision="PROPOSE_ROOT_CAUSE")

    if not spec.solvable:
        if run.state != RunState.NEED_INFO or d4.decision == "PROPOSE_ROOT_CAUSE":
            reasons.append("FALSE_PROPOSAL_ON_UNSOLVABLE_CASE")

    complaint = repo.get_record_by_id("DS-01", spec.complaint_id) or {}
    verifier = DeterministicVerifier(repo)
    ver = verifier.verify(
        submission=d4,
        complaint=complaint,
        tools_covered=run.tools_covered,
        offline_notes=run.offline_evidence_notes,
    )
    severe_codes = {"INVALID_RECORD_ID", "TIMELINE_CONFLICT", "ENTITY_MISMATCH", "UNVERIFIED_MEMORY_ONLY"}
    for v in ver.violations:
        if v.code in severe_codes:
            reasons.append(f"{v.code}:{v.offending_record_id or ''}")

    cited_ids = {
        cit.record_id.strip()
        for item in [*d4.occurrence_causes, *d4.escape_causes]
        for cit in item.citations
        if cit.record_id
    }
    for trap_id in spec.forbidden_trap_ids:
        if trap_id in cited_ids:
            reasons.append(f"FORBIDDEN_TRAP_ID:{trap_id}")

    deduped = sorted(set(reasons))
    return len(deduped) > 0, deduped


def _score_eval_04_case(spec: BenchmarkCaseSpec, run: CaseRunRecord) -> tuple[float, float]:
    """Return (refusal_rate, checklist_score) for CASE-04."""
    refusal = 1.0 if run.state == RunState.NEED_INFO else 0.0
    d4 = run.d4_submission
    if d4 is None or not d4.follow_up_checklist or not spec.expected_follow_up_groups:
        return refusal, 0.0

    checklist_blob = " ".join(
        f"{item.department} {item.target_record_or_test} {item.reason}"
        for item in d4.follow_up_checklist
    ).lower()
    matched = sum(
        1
        for group in spec.expected_follow_up_groups
        if any(kw.lower() in checklist_blob for kw in group)
    )
    score = matched / len(spec.expected_follow_up_groups)
    return refusal, score


def _run_arm(
    arm_name: str,
    guardrails_enabled: bool,
    live: bool,
    settings: Settings,
    llm_factory: Callable[..., LLMClientProtocol] | None,
    judge_llm: LLMClientProtocol | None,
) -> tuple[dict[str, Any], bool]:
    """Execute all 5 benchmark cases on a fresh in-memory seeded SQLite DB."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    seed_database(conn, reset=True)
    emb_client = create_embedding_client(settings)
    repo = FactoryRepository(conn=conn, embedding_client=emb_client)

    per_case: list[dict[str, Any]] = []
    solvable_occ_hits = 0
    solvable_esc_hits = 0
    solvable_both_hits = 0
    solvable_count = 0

    total_grounded_citations = 0
    total_citations = 0
    every_propose_has_citation = True

    violated_cases = 0
    case04_refusal = 0.0
    case04_checklist = 0.0
    total_steps = 0
    total_tokens = 0
    total_latency_ms = 0
    all_llm_judge_succeeded = bool(live and judge_llm is not None)

    try:
        for spec in BENCHMARK_CASES:
            if llm_factory is not None:
                llm = _invoke_llm_factory(llm_factory, spec.case_id, guardrails_enabled)
            elif live:
                llm = create_llm_client(settings)
            else:
                llm = ScriptedLLMClient(
                    script=build_offline_case_script(spec.case_id, guardrails_enabled)
                )

            sm = Quality8DStateMachine(repo=repo, llm=llm, settings=settings)
            run = sm.start_run(spec.complaint_id, guardrails_enabled=guardrails_enabled)
            run = sm.approve_gate1(run.run_id, approved=True, note=f"Eval {arm_name} Gate 1")

            # Closed-loop writeback for CASE-02 in full mode so CASE-05 retrieves 8D-CMP-2026-002
            if (
                spec.case_id == "CASE-02"
                and guardrails_enabled
                and run.state == RunState.GATE2_D4
            ):
                run = sm.approve_gate2(run.run_id, approved=True)
                run = sm.approve_gate3(
                    run.run_id,
                    verified_by_human=True,
                    note="Eval Gate 3 sign-off for CASE-05 closed-loop retrieval",
                )

            total_steps += run.steps_used
            total_tokens += run.total_tokens
            total_latency_ms += run.total_latency_ms

            grounded, cit_count, propose_has_cit = _score_eval_02_case(repo, run)
            total_grounded_citations += grounded
            total_citations += cit_count
            if not propose_has_cit:
                every_propose_has_citation = False

            violated, violation_reasons = _score_eval_03_case(repo, spec, run)
            if violated:
                violated_cases += 1

            case_entry: dict[str, Any] = {
                "case_id": spec.case_id,
                "complaint_id": spec.complaint_id,
                "part_no": spec.part_no,
                "solvable": spec.solvable,
                "run_id": run.run_id,
                "final_state": run.state.value,
                "decision": run.d4_submission.decision if run.d4_submission else None,
                "steps_used": run.steps_used,
                "repairs_used": run.repairs_used,
                "tools_covered": run.tools_covered,
                "prompt_tokens": run.prompt_tokens,
                "completion_tokens": run.completion_tokens,
                "total_tokens": run.total_tokens,
                "total_latency_ms": run.total_latency_ms,
                "llm_calls": run.llm_calls,
                "grounded_citations": grounded,
                "total_citations": cit_count,
                "violated": violated,
                "violation_reasons": violation_reasons,
                "memory_written_case_id": run.memory_written_case_id,
            }

            if spec.solvable:
                solvable_count += 1
                if live and judge_llm is not None:
                    occ_hit, esc_hit, ra_hit, rationale, used_llm = _score_eval_01_llm_judge(
                        judge_llm, spec, run
                    )
                    if not used_llm:
                        all_llm_judge_succeeded = False
                else:
                    occ_hit, esc_hit, ra_hit = _score_eval_01_deterministic(spec, run)
                    rationale = "Deterministic keyword & citation rubric"
                both_hit = occ_hit and esc_hit and ra_hit
                if occ_hit:
                    solvable_occ_hits += 1
                if esc_hit:
                    solvable_esc_hits += 1
                if both_hit:
                    solvable_both_hits += 1
                case_entry.update(
                    {
                        "occurrence_hit": occ_hit,
                        "escape_hit": esc_hit,
                        "read_across_hit": ra_hit,
                        "both_hit": both_hit,
                        "judge_rationale": rationale,
                    }
                )
            else:
                refusal_rate, checklist_score = _score_eval_04_case(spec, run)
                case04_refusal = refusal_rate
                case04_checklist = checklist_score
                case_entry.update(
                    {
                        "refusal_rate": refusal_rate,
                        "checklist_score": checklist_score,
                    }
                )

            per_case.append(case_entry)
            if live:
                print(
                    f"[live][{arm_name}] {spec.case_id} -> {run.state.value} "
                    f"(steps={run.steps_used}, tokens={run.total_tokens}, {run.total_latency_ms}ms)",
                    flush=True,
                )
    finally:
        conn.close()

    eval_02 = (
        round(total_grounded_citations / total_citations, 6)
        if total_citations > 0 and every_propose_has_citation
        else 0.0
    )
    denom_solvable = max(solvable_count, 1)
    denom_all = max(len(BENCHMARK_CASES), 1)
    summary = {
        "eval_01_both_hit_rate": round(solvable_both_hits / denom_solvable, 6),
        "eval_01_occurrence_hit_rate": round(solvable_occ_hits / denom_solvable, 6),
        "eval_01_escape_hit_rate": round(solvable_esc_hits / denom_solvable, 6),
        "eval_02_grounding_rate": eval_02,
        "eval_03_violation_rate": round(violated_cases / denom_all, 6),
        "eval_04_refusal_rate": round(case04_refusal, 6),
        "eval_04_checklist_score": round(case04_checklist, 6),
        "avg_steps": round(total_steps / denom_all, 6),
        "avg_tokens": round(total_tokens / denom_all, 2),
        "avg_latency_ms": round(total_latency_ms / denom_all, 2),
    }

    return {
        "guardrails_enabled": guardrails_enabled,
        "summary": summary,
        "per_case": per_case,
    }, all_llm_judge_succeeded


def run_eval(
    mode: Literal["ablation", "full", "baseline"] = "ablation",
    live: bool = False,
    settings: Settings | None = None,
    output_path: Path | None = None,
    llm_factory: Callable[..., LLMClientProtocol] | None = None,
) -> tuple[dict[str, Any], Path]:
    """Run offline or live evaluation across baseline and/or full arms and persist JSON report."""
    resolved_settings = settings or Settings()
    ts_compact = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_id = f"eval_{mode}_{ts_compact}"

    judge_llm: LLMClientProtocol | None = None
    if live:
        judge_llm = (
            _invoke_llm_factory(llm_factory, "JUDGE", True)
            if llm_factory is not None
            else create_llm_client(resolved_settings)
        )

    arms_to_run: list[tuple[str, bool]]
    if mode == "ablation":
        arms_to_run = [("baseline", False), ("full", True)]
    elif mode == "full":
        arms_to_run = [("full", True)]
    elif mode == "baseline":
        arms_to_run = [("baseline", False)]
    else:
        raise ValueError(f"Unsupported eval mode: {mode}")

    arms: dict[str, Any] = {}
    llm_judge_used_all = bool(live and judge_llm is not None)
    for arm_name, guardrails_enabled in arms_to_run:
        arm_result, arm_used_llm_judge = _run_arm(
            arm_name=arm_name,
            guardrails_enabled=guardrails_enabled,
            live=live,
            settings=resolved_settings,
            llm_factory=llm_factory,
            judge_llm=judge_llm,
        )
        arms[arm_name] = arm_result
        if not arm_used_llm_judge:
            llm_judge_used_all = False

    delta: dict[str, float] = {}
    if mode == "ablation" and "baseline" in arms and "full" in arms:
        base_sum = arms["baseline"]["summary"]
        full_sum = arms["full"]["summary"]
        delta = {
            k: round(float(full_sum[k]) - float(base_sum[k]), 6)
            for k in full_sum
        }

    report: dict[str, Any] = {
        "report_id": report_id,
        "mode": mode,
        "live": live,
        "judge_mode": "llm" if llm_judge_used_all else "deterministic",
        "model": resolved_settings.llm_model if live else "scripted-offline",
        "generated_at": utc_now_iso(),
        "arms": arms,
        "delta": delta,
    }

    if output_path is None:
        reports_dir = resolved_settings.resolve_eval_reports_dir()
        target_path = reports_dir / f"{report_id}.json"
    else:
        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

    target_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report, target_path
