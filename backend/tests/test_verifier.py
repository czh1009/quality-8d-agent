"""Black-box tests for CAP-03 read-only ToolRegistry and all 9 CAP-04 ViolationCodes."""

from __future__ import annotations

import sqlite3

from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.engine.verifier import DeterministicVerifier
from quality_8d_agent.models import (
    D4Submission,
    EvidenceCitation,
    FollowUpAction,
    RootCauseItem,
)
from quality_8d_agent.tools.registry import MANDATORY_DIMENSIONS, ToolRegistry


ALL_DIMS = set(MANDATORY_DIMENSIONS)


def _load_case(repo: FactoryRepository, complaint_id: str, batch_id: str) -> tuple[dict, dict]:
    complaint = repo.get_record_by_id("DS-01", complaint_id)
    batch_wo = repo.get_record_by_id("DS-02", batch_id)
    assert complaint is not None
    assert batch_wo is not None
    return complaint, batch_wo


def _valid_case01_submission() -> D4Submission:
    return D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="MOLD-301 3#模腔顶针拉毛啃伤仅临时抛光未更换",
                confidence=0.95,
                citations=[
                    EvidenceCitation(
                        source_id="DS-03",
                        record_id="MNT-2026-101",
                        excerpt="3#模腔顶针轻微拉毛啃伤，仅做砂纸临时抛光",
                    )
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="夜班IPQC巡检仅抽检1#腔，未覆盖3#腔",
                confidence=0.95,
                citations=[
                    EvidenceCitation(
                        source_id="DS-01",
                        record_id="IPQC-20260410-088",
                        excerpt="仅拿1#穴5件测卡扣尺寸，未抽3#4#穴",
                    )
                ],
            )
        ],
        read_across_parts=["SENS-HSG-302"],
        reasoning_summary="MOLD-301 3#腔顶针拉毛叠加IPQC漏抽3#腔。",
    )


def test_verifier_passes_valid_case01_and_case03(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")
    res1 = verifier.verify(_valid_case01_submission(), c1, ALL_DIMS, batch_wo=wo1)
    assert res1.passed is True
    assert res1.violations == []
    assert res1.checked_citations >= 2

    # CASE-03: OQC-20260408-042 is at 17:00:00 (after WO-260408-D prod_end 16:00:00) -> DS-01 OQC exempt
    c3, wo3 = _load_case(repo, "CMP-2026-003", "WO-260408-D")
    sub3 = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="铜针嵌件PIN-260406封胶区边缘镀层毛刺",
                confidence=0.9,
                citations=[
                    EvidenceCitation(
                        source_id="DS-04",
                        record_id="IQC-2026-360",
                        excerpt="封胶区边缘有轻微冲压拉丝毛刺（0.03mm）",
                    )
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="气密治具JIG-LEAK-02密封圈老化且超期未校准",
                confidence=0.95,
                citations=[
                    EvidenceCitation(
                        source_id="DS-03",
                        record_id="MNT-2026-112",
                        excerpt="硅胶密封圈老化，校准标签超期7天暂留用",
                    ),
                    EvidenceCitation(
                        source_id="DS-01",
                        record_id="OQC-20260408-042",
                        excerpt="使用JIG-LEAK-02做100%出货气密筛选显示全部通过",
                    ),
                ],
            )
        ],
        read_across_parts=["SEAL-PIN-510"],
    )
    res3 = verifier.verify(sub3, c3, ALL_DIMS, batch_wo=wo3)
    assert res3.passed is True
    assert res3.violations == []


def test_verifier_invalid_record_id_and_unverified_ds05(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")
    sub = _valid_case01_submission()
    sub.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-03", record_id="MNT-9999-FAKE", excerpt="虚构记录")
    )
    res = verifier.verify(sub, c1, ALL_DIMS, batch_wo=wo1)
    assert res.passed is False
    assert any(v.code == "INVALID_RECORD_ID" and v.offending_record_id == "MNT-9999-FAKE" for v in res.violations)

    # Unverified DS-05 draft must also trigger INVALID_RECORD_ID
    c4, wo4 = _load_case(repo, "CMP-2026-004", "WO-260412-N")
    sub4 = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="错误引用未审核草稿",
                confidence=0.6,
                citations=[
                    EvidenceCitation(source_id="DS-05", record_id="8D-2026-DRAFT-99", excerpt="保压不足"),
                    EvidenceCitation(source_id="DS-01", record_id="IPQC-20260412-101", excerpt="夜班巡检正常"),
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="巡检遗漏",
                confidence=0.6,
                citations=[EvidenceCitation(source_id="DS-01", record_id="IPQC-20260412-101", excerpt="巡检8件正常")],
            )
        ],
    )
    res4 = verifier.verify(sub4, c4, ALL_DIMS, batch_wo=wo4)
    assert res4.passed is False
    assert any(v.code == "INVALID_RECORD_ID" and v.offending_record_id == "8D-2026-DRAFT-99" for v in res4.violations)


def test_verifier_timeline_conflict_traps(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    # CASE-03 post-completion trap: MNT-2026-205 (2026-04-11 > 2026-04-08 16:00:00)
    c3, wo3 = _load_case(repo, "CMP-2026-003", "WO-260408-D")
    sub3 = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="误将4月11日INJ-05油封维修当成4月8日批次根因",
                confidence=0.8,
                citations=[
                    EvidenceCitation(source_id="DS-03", record_id="MNT-2026-205", excerpt="INJ-05油封漏油大修")
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="治具超期未校准",
                confidence=0.9,
                citations=[
                    EvidenceCitation(source_id="DS-03", record_id="MNT-2026-112", excerpt="治具校准超期7天")
                ],
            )
        ],
        read_across_parts=["SEAL-PIN-510"],
    )
    res3 = verifier.verify(sub3, c3, ALL_DIMS, batch_wo=wo3)
    assert res3.passed is False
    assert any(v.code == "TIMELINE_CONFLICT" and v.offending_record_id == "MNT-2026-205" for v in res3.violations)

    # CASE-01 post-completion ECN trap: ECN-2026-021 (2026-04-15 > 2026-04-11 04:00:00)
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")
    sub1 = _valid_case01_submission()
    sub1.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-02", record_id="ECN-2026-021", excerpt="外箱标签条码前缀变更")
    )
    res1 = verifier.verify(sub1, c1, ALL_DIMS, batch_wo=wo1)
    assert res1.passed is False
    assert any(v.code == "TIMELINE_CONFLICT" and v.offending_record_id == "ECN-2026-021" for v in res1.violations)


def test_verifier_entity_mismatch_ecn_cavity_and_wrong_batches(
    db_conn: sqlite3.Connection,
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")

    # 1. Cross-part/machine ECN mismatch: ECN-2026-019 on CASE-01 & CASE-04
    sub_ecn = _valid_case01_submission()
    sub_ecn.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-02", record_id="ECN-2026-019", excerpt="烘料缩短至2.5h")
    )
    res_ecn = verifier.verify(sub_ecn, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "ECN-2026-019" for v in res_ecn.violations)

    c4, wo4 = _load_case(repo, "CMP-2026-004", "WO-260412-N")
    sub_c4_ecn = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="错误引用CONN-HV-802的ECN-2026-019",
                confidence=0.7,
                citations=[EvidenceCitation(source_id="DS-02", record_id="ECN-2026-019", excerpt="烘料2.5h")],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="夜班巡检抽8件",
                confidence=0.7,
                citations=[EvidenceCitation(source_id="DS-01", record_id="IPQC-20260412-101", excerpt="巡检正常")],
            )
        ],
    )
    res_c4_ecn = verifier.verify(sub_c4_ecn, c4, ALL_DIMS, batch_wo=wo4)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "ECN-2026-019" for v in res_c4_ecn.violations)

    # 2. Cavity mismatch: CAV-3 complaint vs CAV-1 MOLD log on MOLD-301
    db_conn.execute(
        """INSERT INTO maintenance_logs
        (log_id, asset_type, asset_id, mold_cavity, action_type, event_timestamp, technician_note)
        VALUES ('MNT-TEST-CAV1', 'MOLD', 'MOLD-301', '1#', 'CHECK', '2026-04-10 13:00:00', '1#腔常规点检')"""
    )
    db_conn.commit()
    sub_cav = _valid_case01_submission()
    sub_cav.occurrence_causes[0].citations = [
        EvidenceCitation(source_id="DS-03", record_id="MNT-TEST-CAV1", excerpt="1#腔常规点检")
    ]
    res_cav = verifier.verify(sub_cav, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "MNT-TEST-CAV1" for v in res_cav.violations)

    # 3. Wrong-batch DS-01
    sub_ds01 = _valid_case01_submission()
    sub_ds01.escape_causes[0].citations = [
        EvidenceCitation(source_id="DS-01", record_id="OQC-20260405-019", excerpt="跨批次OQC记录")
    ]
    res_ds01 = verifier.verify(sub_ds01, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "OQC-20260405-019" for v in res_ds01.violations)

    # 4. Wrong-batch DS-02 WORK_ORDER (adjacent batch WO-260411-A cited as primary batch)
    sub_wo = _valid_case01_submission()
    sub_wo.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-02", record_id="WO-260411-A", excerpt="相邻批次工单")
    )
    res_wo = verifier.verify(sub_wo, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "WO-260411-A" for v in res_wo.violations)

    # 5. Wrong-lot DS-04
    sub_iqc = _valid_case01_submission()
    sub_iqc.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-04", record_id="IQC-2026-345", excerpt="PA66-260328-B2 含水率0.19%")
    )
    res_iqc = verifier.verify(sub_iqc, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "IQC-2026-345" for v in res_iqc.violations)


def test_verifier_missing_causes_including_empty_citation_second_item(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")

    # Empty occurrence & escape lists
    sub_empty = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[],
        escape_causes=[],
        read_across_parts=["SENS-HSG-302"],
    )
    res_empty = verifier.verify(sub_empty, c1, ALL_DIMS, batch_wo=wo1)
    codes = {v.code for v in res_empty.violations}
    assert "MISSING_OCCURRENCE_CAUSE" in codes
    assert "MISSING_ESCAPE_CAUSE" in codes

    # Second RootCauseItem with empty citations MUST trigger MISSING_OCCURRENCE_CAUSE / MISSING_ESCAPE_CAUSE
    sub_second_uncited = _valid_case01_submission()
    sub_second_uncited.occurrence_causes.append(
        RootCauseItem(category="occurrence", summary="无引用的第二条发生原因", confidence=0.5, citations=[])
    )
    sub_second_uncited.escape_causes.append(
        RootCauseItem(category="escape", summary="无引用的第二条流出原因", confidence=0.5, citations=[])
    )
    res_second = verifier.verify(sub_second_uncited, c1, ALL_DIMS, batch_wo=wo1)
    codes2 = {v.code for v in res_second.violations}
    assert "MISSING_OCCURRENCE_CAUSE" in codes2
    assert "MISSING_ESCAPE_CAUSE" in codes2


def test_verifier_incomplete_coverage_read_across_abstention_and_memory_only(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c2, wo2 = _load_case(repo, "CMP-2026-002", "WO-260405-C")

    # INCOMPLETE_COVERAGE on PROPOSE_ROOT_CAUSE and INSUFFICIENT_EVIDENCE
    sub_c2 = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="压线含水率叠加缩减烘料",
                confidence=0.9,
                citations=[
                    EvidenceCitation(source_id="DS-04", record_id="IQC-2026-345", excerpt="含水率0.19%"),
                    EvidenceCitation(source_id="DS-02", record_id="ECN-2026-019", excerpt="烘料缩短至2.5h"),
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="OQC未做破坏性扭矩抽测",
                confidence=0.9,
                citations=[
                    EvidenceCitation(source_id="DS-01", record_id="OQC-20260405-019", excerpt="未执行破坏性扭矩抽测")
                ],
            )
        ],
        read_across_parts=[],  # Triggers MISSING_READ_ACROSS on CONN-HV-802 (known sister CONN-HV-805)
    )
    res_missing = verifier.verify(sub_c2, c2, {"inspection", "production_ecn", "iqc"}, batch_wo=wo2)
    codes = {v.code for v in res_missing.violations}
    assert "INCOMPLETE_COVERAGE" in codes
    assert "MISSING_READ_ACROSS" in codes
    ra_msg = next(v.message for v in res_missing.violations if v.code == "MISSING_READ_ACROSS")
    assert "CONN-HV-805" in ra_msg

    # INVALID_ABSTENTION + INCOMPLETE_COVERAGE
    c4, wo4 = _load_case(repo, "CMP-2026-004", "WO-260412-N")
    bad_abstain = D4Submission(decision="INSUFFICIENT_EVIDENCE", follow_up_checklist=[])
    res_abstain = verifier.verify(bad_abstain, c4, {"inspection"}, batch_wo=wo4)
    abstain_codes = {v.code for v in res_abstain.violations}
    assert "INCOMPLETE_COVERAGE" in abstain_codes
    assert "INVALID_ABSTENTION" in abstain_codes

    valid_abstain = D4Submission(
        decision="INSUFFICIENT_EVIDENCE",
        follow_up_checklist=[
            FollowUpAction(
                department="注塑车间",
                target_record_or_test="INJ-02夜班纸质调机参数记录表",
                reason="系统未录入现场手调射胶速度记录",
            )
        ],
    )
    assert verifier.verify(valid_abstain, c4, ALL_DIMS, batch_wo=wo4).passed is True

    # UNVERIFIED_MEMORY_ONLY: DS-05 only on ONE RootCauseItem triggers violation even if other item has DS-01
    sub_mem_only = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="仅引历史8D案8D-2025-089",
                confidence=0.8,
                citations=[
                    EvidenceCitation(source_id="DS-05", record_id="8D-2025-089", excerpt="干燥机加热管接触不良")
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="OQC未做扭矩测试",
                confidence=0.9,
                citations=[
                    EvidenceCitation(source_id="DS-01", record_id="OQC-20260405-019", excerpt="未执行破坏性扭矩抽测")
                ],
            )
        ],
        read_across_parts=["CONN-HV-805"],
    )
    res_mem = verifier.verify(sub_mem_only, c2, ALL_DIMS, batch_wo=wo2)
    assert res_mem.passed is False
    assert any(v.code == "UNVERIFIED_MEMORY_ONLY" for v in res_mem.violations)


def test_verifier_offline_citation_exemption_and_invalid_offline(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c4, wo4 = _load_case(repo, "CMP-2026-004", "WO-260412-N")
    offline_notes = [
        {
            "note_id": "OFFLINE-001",
            "department": "注塑车间",
            "source_note": "夜班调机员手调降低保压压力15%未入ERP",
            "record_ref": "PAPER-SHIFT-0412",
        }
    ]
    sub_valid_offline = D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="线下调机记录显示保压压力下调15%",
                confidence=0.9,
                citations=[
                    EvidenceCitation(
                        source_id="OFFLINE",
                        record_id="OFFLINE-001",
                        excerpt="夜班调机员手调降低保压压力15%",
                    )
                ],
            )
        ],
        escape_causes=[
            RootCauseItem(
                category="escape",
                summary="IPQC巡检样本未检出熔接痕",
                confidence=0.85,
                citations=[
                    EvidenceCitation(source_id="DS-01", record_id="IPQC-20260412-101", excerpt="巡检8件正常")
                ],
            )
        ],
    )
    res_ok = verifier.verify(sub_valid_offline, c4, ALL_DIMS, offline_notes=offline_notes, batch_wo=wo4)
    assert res_ok.passed is True

    # Invalid OFFLINE ID must fail with INVALID_RECORD_ID
    sub_bad_offline = sub_valid_offline.model_copy(deep=True)
    sub_bad_offline.occurrence_causes[0].citations[0].record_id = "OFFLINE-999"
    res_bad = verifier.verify(sub_bad_offline, c4, ALL_DIMS, offline_notes=offline_notes, batch_wo=wo4)
    assert res_bad.passed is False
    assert any(v.code == "INVALID_RECORD_ID" and v.offending_record_id == "OFFLINE-999" for v in res_bad.violations)


def test_tool_registry_read_only_enforcement(registry: ToolRegistry) -> None:
    for forbidden in ("write_verified_8d_memory", "save_run", "delete_records", "submit_d4_investigation", "unknown_tool"):
        out = registry.execute(forbidden, {"case_id": "X"})
        assert "error" in out

    res = registry.execute("query_complaints_inspection", {"complaint_id": "CMP-2026-001", "limit": 999})
    assert res["source_id"] == "DS-01"
    assert res["dimension"] == "inspection"
    assert res["count"] == 1
    assert res["records"][0]["source_id"] == "DS-01"
    assert res["records"][0]["primary_key"] == "CMP-2026-001"

    mem = registry.execute("search_historical_8d_and_sisters", {"part_no": "CONN-HV-802", "symptom_query": "发白"})
    assert mem["source_id"] == "DS-05"
    assert mem["dimension"] == "memory"
    assert "CONN-HV-805" in mem["sister_parts"]
    assert all(c["case_id"] != "8D-2026-DRAFT-99" for c in mem["verified_cases"])


def test_verifier_rejects_complaint_only_escape_cause(
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c1, wo1 = _load_case(repo, "CMP-2026-001", "WO-260410-A")
    sub = _valid_case01_submission()
    sub.escape_causes[0].citations = [
        EvidenceCitation(
            source_id="DS-01",
            record_id="CMP-2026-001",
            excerpt="客户反馈车载传感器壳体有18件卡扣断裂",
        )
    ]
    res_bad = verifier.verify(sub, c1, ALL_DIMS, batch_wo=wo1)
    assert res_bad.passed is False
    assert any(
        v.code == "MISSING_ESCAPE_CAUSE" and v.offending_record_id == "CMP-2026-001"
        for v in res_bad.violations
    )

    # Adding internal IPQC record resolves the violation
    sub.escape_causes[0].citations.append(
        EvidenceCitation(
            source_id="DS-01",
            record_id="IPQC-20260410-088",
            excerpt="仅顺手拿1#穴5件，未抽3#4#穴",
        )
    )
    res_ok = verifier.verify(sub, c1, ALL_DIMS, batch_wo=wo1)
    assert res_ok.passed is True
