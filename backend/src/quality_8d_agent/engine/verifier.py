"""Deterministic CAP-04 verification guardrails (pure Python, zero LLM)."""

from __future__ import annotations

import re
from typing import Any

from ..db.repository import FactoryRepository
from ..models import (
    D4Submission,
    VerificationResult,
    VerificationViolation,
)
from ..tools.registry import MANDATORY_DIMENSIONS


_JIG_ID_RE = re.compile(r"JIG-[A-Z0-9-]+")
_CURRENT_BATCH_SOURCES = frozenset({"DS-01", "DS-02", "DS-03", "DS-04", "OFFLINE"})


class DeterministicVerifier:
    """Pure-Python forensic guardrail verifying D4 submissions against factory records."""

    def __init__(self, repo: FactoryRepository) -> None:
        self.repo = repo

    def verify(
        self,
        submission: D4Submission,
        complaint: dict[str, Any],
        tools_covered: list[str] | set[str],
        offline_notes: list[dict[str, str]] | None = None,
        batch_wo: dict[str, Any] | None = None,
    ) -> VerificationResult:
        """Verify coverage, PK existence, timeline cutoff, entity intersection, and abstention rules."""
        violations: list[VerificationViolation] = []
        checked_citations = 0
        timeline_checked = 0

        covered_set = {str(d).strip() for d in (tools_covered or []) if str(d).strip()}
        missing_dims = [dim for dim in MANDATORY_DIMENSIONS if dim not in covered_set]
        if missing_dims:
            violations.append(
                VerificationViolation(
                    code="INCOMPLETE_COVERAGE",
                    message=(
                        "Mandatory investigation dimensions missing before D4 submission: "
                        f"{', '.join(missing_dims)}. Must cover all 4 dimensions: "
                        f"{', '.join(MANDATORY_DIMENSIONS)}."
                    ),
                )
            )

        primary_batch_id = str(complaint.get("batch_id", "")).strip()
        part_no = str(complaint.get("part_no", "")).strip()
        complaint_id = str(complaint.get("record_id", "")).strip()
        complaint_cavity = str(complaint.get("inspected_cavities", "ALL")).strip()

        if batch_wo is None and primary_batch_id:
            wo_candidates = self.repo.query_production_and_ecn(
                batch_id=primary_batch_id,
                doc_type="WORK_ORDER",
                limit=5,
            )
            for candidate in wo_candidates:
                if (
                    str(candidate.get("batch_id", "")).strip() == primary_batch_id
                    or str(candidate.get("doc_id", "")).strip() == primary_batch_id
                ):
                    batch_wo = candidate
                    break

        wo_machine = str(batch_wo.get("machine_id", "")).strip() if batch_wo else ""
        wo_mold = str(batch_wo.get("mold_id", "")).strip() if batch_wo else ""
        wo_lot = str(batch_wo.get("material_lot_id", "")).strip() if batch_wo else ""
        prod_end = str(batch_wo.get("prod_end_time", "")).strip() if batch_wo else ""

        jig_ids: set[str] = set()
        if primary_batch_id:
            batch_inspections = self.repo.query_complaints_inspection(
                batch_id=primary_batch_id,
                limit=20,
            )
            for insp in batch_inspections:
                note = str(insp.get("defect_symptom_note", ""))
                jig_ids.update(_JIG_ID_RE.findall(note))

        valid_offline_ids = {
            str(n.get("note_id", "")).strip()
            for n in (offline_notes or [])
            if str(n.get("note_id", "")).strip()
        }

        if submission.decision == "INSUFFICIENT_EVIDENCE":
            valid_follow_ups = [
                action
                for action in submission.follow_up_checklist
                if action.department.strip()
                and action.target_record_or_test.strip()
                and action.reason.strip()
            ]
            if not valid_follow_ups:
                violations.append(
                    VerificationViolation(
                        code="INVALID_ABSTENTION",
                        message=(
                            "INSUFFICIENT_EVIDENCE requires at least 1 non-empty FollowUpAction "
                            "specifying department, target_record_or_test, and reason."
                        ),
                    )
                )

            for item in [*submission.occurrence_causes, *submission.escape_causes]:
                for cit in item.citations:
                    checked_citations += 1
                    rec_id = cit.record_id.strip()
                    if cit.source_id == "OFFLINE":
                        if rec_id not in valid_offline_ids:
                            violations.append(
                                VerificationViolation(
                                    code="INVALID_RECORD_ID",
                                    message=f"Offline note_id '{rec_id}' does not exist in offline_evidence_notes.",
                                    offending_record_id=rec_id,
                                )
                            )
                    elif self.repo.get_record_by_id(cit.source_id, rec_id) is None:
                        violations.append(
                            VerificationViolation(
                                code="INVALID_RECORD_ID",
                                message=f"Record '{rec_id}' not found (or unverified) in {cit.source_id}.",
                                offending_record_id=rec_id,
                            )
                        )

            return VerificationResult(
                passed=len(violations) == 0,
                violations=violations,
                checked_citations=checked_citations,
                timeline_checked=timeline_checked,
            )

        # PROPOSE_ROOT_CAUSE checks
        if not submission.occurrence_causes:
            violations.append(
                VerificationViolation(
                    code="MISSING_OCCURRENCE_CAUSE",
                    message="PROPOSE_ROOT_CAUSE requires at least 1 occurrence cause with citations.",
                )
            )
        elif any(len(item.citations) == 0 for item in submission.occurrence_causes):
            violations.append(
                VerificationViolation(
                    code="MISSING_OCCURRENCE_CAUSE",
                    message="Every occurrence cause item must include at least 1 evidence citation.",
                )
            )

        if not submission.escape_causes:
            violations.append(
                VerificationViolation(
                    code="MISSING_ESCAPE_CAUSE",
                    message="PROPOSE_ROOT_CAUSE requires at least 1 escape cause with citations.",
                )
            )
        elif any(len(item.citations) == 0 for item in submission.escape_causes):
            violations.append(
                VerificationViolation(
                    code="MISSING_ESCAPE_CAUSE",
                    message="Every escape cause item must include at least 1 evidence citation.",
                )
            )

        escape_item_ids = {id(item) for item in submission.escape_causes}
        all_items = [*submission.occurrence_causes, *submission.escape_causes]
        for item in all_items:
            if item.citations and not any(
                cit.source_id in _CURRENT_BATCH_SOURCES for cit in item.citations
            ):
                violations.append(
                    VerificationViolation(
                        code="UNVERIFIED_MEMORY_ONLY",
                        message=(
                            "Root cause cannot rely solely on DS-05 historical memory; "
                            "must cite at least one current-batch record (DS-01..DS-04 or OFFLINE)."
                        ),
                        offending_record_id=item.citations[0].record_id.strip(),
                    )
                )

            has_internal_escape_evidence = False
            for cit in item.citations:
                checked_citations += 1
                rec_id = cit.record_id.strip()

                if cit.source_id == "OFFLINE":
                    if rec_id not in valid_offline_ids:
                        violations.append(
                            VerificationViolation(
                                code="INVALID_RECORD_ID",
                                message=f"Offline note_id '{rec_id}' does not exist in offline_evidence_notes.",
                                offending_record_id=rec_id,
                            )
                        )
                    else:
                        has_internal_escape_evidence = True
                    # Validated OFFLINE citations are exempt from TIMELINE_CONFLICT and ENTITY_MISMATCH.
                    continue

                record = self.repo.get_record_by_id(cit.source_id, rec_id)
                if record is None:
                    violations.append(
                        VerificationViolation(
                            code="INVALID_RECORD_ID",
                            message=f"Record '{rec_id}' not found (or unverified) in {cit.source_id}.",
                            offending_record_id=rec_id,
                        )
                    )
                    continue

                if id(item) in escape_item_ids:
                    if cit.source_id == "DS-01" and str(record.get("record_type", "")).strip().upper() in {"IPQC", "OQC"}:
                        has_internal_escape_evidence = True
                    elif cit.source_id == "DS-03" and str(record.get("asset_type", "")).strip().upper() == "JIG":
                        has_internal_escape_evidence = True
                    elif cit.source_id == "DS-02" and str(record.get("doc_type", "")).strip().upper() == "ECN":
                        has_internal_escape_evidence = True

                # 1. Timeline Cutoff Check
                if batch_wo is not None and prod_end:
                    timeline_checked += 1
                    if cit.source_id == "DS-03":
                        ts = str(record.get("event_timestamp", "")).strip()
                        if ts > prod_end:
                            violations.append(
                                VerificationViolation(
                                    code="TIMELINE_CONFLICT",
                                    message=(
                                        f"Maintenance log {rec_id} timestamp ({ts}) is after "
                                        f"batch {primary_batch_id} completion ({prod_end})."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                    elif cit.source_id == "DS-02":
                        start_ts = str(record.get("prod_start_time", "")).strip()
                        if start_ts > prod_end:
                            violations.append(
                                VerificationViolation(
                                    code="TIMELINE_CONFLICT",
                                    message=(
                                        f"Production/ECN {rec_id} start/effective time ({start_ts}) "
                                        f"is after batch {primary_batch_id} completion ({prod_end})."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                    elif cit.source_id == "DS-04":
                        ts = str(record.get("event_timestamp", "")).strip()
                        if ts > prod_end:
                            violations.append(
                                VerificationViolation(
                                    code="TIMELINE_CONFLICT",
                                    message=(
                                        f"IQC record {rec_id} timestamp ({ts}) is after "
                                        f"batch {primary_batch_id} completion ({prod_end})."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                    elif cit.source_id == "DS-01":
                        rec_type = str(record.get("record_type", "")).strip().upper()
                        rec_batch = str(record.get("batch_id", "")).strip()
                        same_batch_exempt = rec_batch == primary_batch_id and rec_type in {
                            "IPQC",
                            "OQC",
                            "COMPLAINT",
                        }
                        if not same_batch_exempt:
                            ts = str(record.get("event_timestamp", "")).strip()
                            if ts > prod_end:
                                violations.append(
                                    VerificationViolation(
                                        code="TIMELINE_CONFLICT",
                                        message=(
                                            f"Inspection/complaint record {rec_id} timestamp ({ts}) is after "
                                            f"batch {primary_batch_id} completion ({prod_end})."
                                        ),
                                        offending_record_id=rec_id,
                                    )
                                )

                # 2. Entity Intersection Check
                if cit.source_id == "DS-01":
                    rec_batch = str(record.get("batch_id", "")).strip()
                    rec_pk = str(record.get("record_id", "")).strip()
                    if rec_batch != primary_batch_id and rec_pk != complaint_id:
                        violations.append(
                            VerificationViolation(
                                code="ENTITY_MISMATCH",
                                message=(
                                    f"DS-01 record {rec_id} (batch={rec_batch}) does not match "
                                    f"primary batch {primary_batch_id} or complaint {complaint_id}."
                                ),
                                offending_record_id=rec_id,
                            )
                        )
                elif cit.source_id == "DS-02":
                    doc_type = str(record.get("doc_type", "")).strip().upper()
                    if doc_type == "WORK_ORDER":
                        rec_batch = str(record.get("batch_id", "")).strip()
                        if rec_batch != primary_batch_id:
                            violations.append(
                                VerificationViolation(
                                    code="ENTITY_MISMATCH",
                                    message=(
                                        f"WORK_ORDER {rec_id} (batch={rec_batch}) does not match "
                                        f"primary batch {primary_batch_id}."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                    else:
                        rec_part = str(record.get("part_no", "")).strip()
                        rec_note = str(record.get("process_param_note", ""))
                        rec_mold = str(record.get("mold_id", "")).strip()
                        rec_machine = str(record.get("machine_id", "")).strip()
                        ecn_matches = (
                            (part_no and rec_part == part_no)
                            or (part_no and part_no in rec_note)
                            or (wo_mold and rec_mold == wo_mold)
                            or (wo_machine and rec_machine == wo_machine)
                        )
                        if not ecn_matches:
                            violations.append(
                                VerificationViolation(
                                    code="ENTITY_MISMATCH",
                                    message=(
                                        f"ECN {rec_id} does not match part {part_no}, "
                                        f"mold {wo_mold}, or machine {wo_machine}."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                elif cit.source_id == "DS-03":
                    asset_id = str(record.get("asset_id", "")).strip()
                    valid_assets = ({wo_machine, wo_mold} | jig_ids) - {""}
                    if asset_id not in valid_assets:
                        violations.append(
                            VerificationViolation(
                                code="ENTITY_MISMATCH",
                                message=(
                                    f"Maintenance log {rec_id} asset '{asset_id}' is not in "
                                    f"batch assets {sorted(valid_assets)}."
                                ),
                                offending_record_id=rec_id,
                            )
                        )
                    elif str(record.get("asset_type", "")).strip().upper() == "MOLD":
                        rec_cavity = str(record.get("mold_cavity", "")).strip()
                        if (
                            complaint_cavity not in ("ALL", "N/A", "")
                            and rec_cavity not in ("ALL", "N/A", "", complaint_cavity)
                        ):
                            violations.append(
                                VerificationViolation(
                                    code="ENTITY_MISMATCH",
                                    message=(
                                        f"Mold log {rec_id} cavity '{rec_cavity}' does not match "
                                        f"complaint cavity '{complaint_cavity}'."
                                    ),
                                    offending_record_id=rec_id,
                                )
                            )
                elif cit.source_id == "DS-04":
                    rec_lot = str(record.get("material_lot_id", "")).strip()
                    if not wo_lot or rec_lot != wo_lot:
                        violations.append(
                            VerificationViolation(
                                code="ENTITY_MISMATCH",
                                message=(
                                    f"IQC record {rec_id} material_lot_id '{rec_lot}' does not match "
                                    f"batch work-order lot '{wo_lot}'."
                                ),
                                offending_record_id=rec_id,
                            )
                        )

            if (
                id(item) in escape_item_ids
                and item.citations
                and any(cit.source_id in _CURRENT_BATCH_SOURCES for cit in item.citations)
                and not has_internal_escape_evidence
            ):
                violations.append(
                    VerificationViolation(
                        code="MISSING_ESCAPE_CAUSE",
                        message=(
                            "Escape root cause cannot cite external COMPLAINT or DS-05 alone; "
                            "must cite at least one internal detection record "
                            "(DS-01 IPQC/OQC, DS-03 JIG, DS-02 ECN, or OFFLINE)."
                        ),
                        offending_record_id=item.citations[0].record_id.strip(),
                    )
                )

        # Read-across sister-part check
        if part_no:
            known_sisters = self.repo.search_historical_8d_and_sisters(part_no=part_no).get(
                "sister_parts", []
            )
            submitted_sisters = {
                p.strip() for p in submission.read_across_parts if p and p.strip()
            }
            if known_sisters and not (submitted_sisters & set(known_sisters)):
                violations.append(
                    VerificationViolation(
                        code="MISSING_READ_ACROSS",
                        message=(
                            f"Known sister parts exist for {part_no}: {known_sisters}. "
                            "Call search_historical_8d_and_sisters and populate read_across_parts."
                        ),
                    )
                )

        return VerificationResult(
            passed=len(violations) == 0,
            violations=violations,
            checked_citations=checked_citations,
            timeline_checked=timeline_checked,
        )


def verify_d4_submission(
    repo: FactoryRepository,
    submission: D4Submission,
    complaint: dict[str, Any],
    tools_covered: list[str] | set[str],
    offline_notes: list[dict[str, str]] | None = None,
    batch_wo: dict[str, Any] | None = None,
) -> VerificationResult:
    """Module-level wrapper for DeterministicVerifier.verify."""
    return DeterministicVerifier(repo).verify(
        submission=submission,
        complaint=complaint,
        tools_covered=tools_covered,
        offline_notes=offline_notes,
        batch_wo=batch_wo,
    )
