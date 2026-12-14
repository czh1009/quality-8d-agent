"""CAP-01: Complaint intake & 24h D3 interim containment drafting."""

from __future__ import annotations

from typing import Any

from ..db.repository import FactoryRepository
from ..models import D3ContainmentDraft


def build_d3_containment(repo: FactoryRepository, complaint_id: str) -> D3ContainmentDraft:
    """Compute D1-D3 5W2H summary and suspect adjacent batches sharing mold or material lot."""
    complaint = repo.get_record_by_id("DS-01", complaint_id)
    if complaint is None:
        raise KeyError(f"Complaint not found in DS-01: {complaint_id}")

    part_no = str(complaint.get("part_no", "")).strip()
    primary_batch_id = str(complaint.get("batch_id", "")).strip()
    defect_qty = int(complaint.get("defect_qty", 0) or 0)
    sample_size = int(complaint.get("sample_size", 0) or 0)
    inspected_cavities = str(complaint.get("inspected_cavities", "ALL")).strip()
    defect_note = str(complaint.get("defect_symptom_note", "")).strip()
    event_ts = str(complaint.get("event_timestamp", "")).strip()

    wo_rows = repo.query_production_and_ecn(
        batch_id=primary_batch_id,
        doc_type="WORK_ORDER",
        limit=10,
    )
    primary_wo: dict[str, Any] | None = None
    for row in wo_rows:
        if (
            str(row.get("batch_id", "")).strip() == primary_batch_id
            or str(row.get("doc_id", "")).strip() == primary_batch_id
        ):
            primary_wo = row
            break

    wo_machine = str(primary_wo.get("machine_id", "UNKNOWN")).strip() if primary_wo else "UNKNOWN"
    wo_mold = str(primary_wo.get("mold_id", "")).strip() if primary_wo else ""
    wo_lot = str(primary_wo.get("material_lot_id", "")).strip() if primary_wo else ""
    prod_start = str(primary_wo.get("prod_start_time", "")).strip() if primary_wo else ""

    adjacent_wos: list[dict[str, Any]] = []
    if primary_wo is not None:
        if wo_mold:
            adjacent_wos.extend(
                repo.query_production_and_ecn(
                    doc_type="WORK_ORDER",
                    mold_id=wo_mold,
                    after_time=prod_start or None,
                    limit=20,
                )
            )
        if wo_lot:
            adjacent_wos.extend(
                repo.query_production_and_ecn(
                    doc_type="WORK_ORDER",
                    material_lot_id=wo_lot,
                    after_time=prod_start or None,
                    limit=20,
                )
            )

    filtered_wos: list[dict[str, Any]] = []
    seen_batch_ids: set[str] = set()
    if primary_wo is not None:
        filtered_wos.append(primary_wo)
        seen_batch_ids.add(primary_batch_id)

    for row in sorted(adjacent_wos, key=lambda r: str(r.get("prod_start_time", ""))):
        bid = str(row.get("batch_id", "")).strip()
        row_start = str(row.get("prod_start_time", "")).strip()
        if not bid or bid in seen_batch_ids:
            continue
        if prod_start and row_start < prod_start:
            continue
        seen_batch_ids.add(bid)
        filtered_wos.append(row)

    suspect_batches = [primary_batch_id] if primary_batch_id else []
    for row in filtered_wos:
        bid = str(row.get("batch_id", "")).strip()
        if bid and bid not in suspect_batches:
            suspect_batches.append(bid)

    evidence_ids: list[str] = [complaint_id]
    for row in filtered_wos:
        doc_id = str(row.get("doc_id", "")).strip()
        if doc_id and doc_id not in evidence_ids:
            evidence_ids.append(doc_id)

    problem_5w2h = (
        f"[What] 料号 {part_no} 不良现象：{defect_note}；"
        f"[When] 客诉时间 {event_ts}；"
        f"[Where] 涉事批次 {primary_batch_id}（机台 {wo_machine} / 模具 {wo_mold or 'N/A'} / "
        f"原料批号 {wo_lot or 'N/A'} / 模腔 {inspected_cavities}）；"
        f"[How Many] 不良 {defect_qty} / 抽检样本 {sample_size} 件。"
    )

    batches_str = "、".join(suspect_batches) if suspect_batches else primary_batch_id
    cavity_scope = (
        f"重点覆盖 {inspected_cavities} 模腔及同批全腔"
        if inspected_cavities not in ("ALL", "N/A", "")
        else "覆盖全模腔与同工艺风险批次"
    )
    containment_actions = [
        f"立即冻结并隔离可疑生产批次 [{batches_str}] 的成品仓库存、产线在制品(WIP)及在途品。",
        f"组织质量与车间团队对隔离批次按 {defect_note[:30]} 失效模式执行100%全检分选（{cavity_scope}）。",
        f"核查同模具({wo_mold or 'N/A'})与同原料批号({wo_lot or 'N/A'})当前机台({wo_machine})生产状态，待Gate 1人工确认后下发围堵执行单。",
        "24小时内向客户端提交D3临时围堵清单与断点标识(Clean Point)方案。",
    ]

    return D3ContainmentDraft(
        complaint_id=complaint_id,
        part_no=part_no,
        primary_batch_id=primary_batch_id,
        problem_5w2h=problem_5w2h,
        suspect_batches=suspect_batches,
        containment_actions=containment_actions,
        evidence_ids=evidence_ids,
    )
