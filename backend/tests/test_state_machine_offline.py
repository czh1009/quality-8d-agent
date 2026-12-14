"""Black-box offline tests for Quality8DStateMachine, bounded self-repair, and CASE-02 -> CASE-05 closed loop."""

from __future__ import annotations

import json
from typing import Any

import pytest

from quality_8d_agent.config import Settings
from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.engine.state_machine import (
    ComplaintNotFoundError,
    InvalidStateTransitionError,
    Quality8DStateMachine,
)
from quality_8d_agent.llm.client import LLMResponse, ScriptedLLMClient, ToolCallRequest
from quality_8d_agent.models import RunState


def _d5_to_7_response() -> LLMResponse:
    payload = {
        "permanent_actions": ["修订作业指导书并更换缺陷模具/治具组件", "更新烘料工艺与控制计划"],
        "detection_upgrades": ["增加全模腔巡检与出货破坏性扭矩/气密校验防错"],
        "read_across_tasks": [{"part_no": "CONN-HV-805", "action": "立即冻结并复核B线同工艺批次"}],
        "pfmea_updates": ["同步更新PFMEA控制计划抽检频次与探测度评分"],
    }
    return LLMResponse(content=json.dumps(payload, ensure_ascii=False), model="scripted-offline")


def _tool_gathering_response(part_no: str, batch_id: str, asset_id: str, lot_id: str) -> LLMResponse:
    return LLMResponse(
        content="",
        tool_calls=[
            ToolCallRequest(
                id="tc_1",
                name="query_complaints_inspection",
                arguments={"batch_id": batch_id, "part_no": part_no},
            ),
            ToolCallRequest(
                id="tc_2",
                name="query_production_and_ecn",
                arguments={"batch_id": batch_id, "part_no": part_no},
            ),
            ToolCallRequest(
                id="tc_3",
                name="query_maintenance_logs",
                arguments={"asset_id": asset_id},
            ),
            ToolCallRequest(
                id="tc_4",
                name="query_iqc_materials",
                arguments={"material_lot_id": lot_id},
            ),
            ToolCallRequest(
                id="tc_5",
                name="search_historical_8d_and_sisters",
                arguments={"part_no": part_no, "symptom_query": part_no},
            ),
        ],
        model="scripted-offline",
    )


def _submit_response(submission: dict[str, Any], call_id: str = "tc_submit") -> LLMResponse:
    return LLMResponse(
        content="",
        tool_calls=[
            ToolCallRequest(
                id=call_id,
                name="submit_d4_investigation",
                arguments=submission,
            )
        ],
        model="scripted-offline",
    )


def _is_d4_turn(tools: list[dict[str, Any]] | None) -> bool:
    if not tools:
        return False
    return any(t.get("function", {}).get("name") == "query_complaints_inspection" for t in tools)


def _make_case_client(
    part_no: str,
    batch_id: str,
    asset_id: str,
    lot_id: str,
    submission: dict[str, Any],
) -> ScriptedLLMClient:
    def handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        if not _is_d4_turn(tools):
            return _d5_to_7_response()
        has_tool_results = any(m.get("role") == "tool" for m in messages)
        if not has_tool_results:
            return _tool_gathering_response(part_no, batch_id, asset_id, lot_id)
        return _submit_response(submission)

    return ScriptedLLMClient(handler=handler)


CASE_SUBMISSIONS: dict[str, tuple[str, str, str, str, dict[str, Any]]] = {
    "CMP-2026-001": (
        "SENS-HSG-301",
        "WO-260410-A",
        "MOLD-301",
        "PA66-260402-A1",
        {
            "decision": "PROPOSE_ROOT_CAUSE",
            "occurrence_causes": [
                {
                    "category": "occurrence",
                    "summary": "MOLD-301 3#模腔顶针拉毛啃伤未更换备件，仅砂纸临时抛光导致脱模受力微裂",
                    "confidence": 0.95,
                    "citations": [
                        {
                            "source_id": "DS-03",
                            "record_id": "MNT-2026-101",
                            "excerpt": "MOLD-301的3#模腔顶针轻微拉毛啃伤，仅做砂纸临时抛光",
                        }
                    ],
                }
            ],
            "escape_causes": [
                {
                    "category": "escape",
                    "summary": "夜班IPQC巡检仅从1#穴取5件测量，漏检3#4#模腔",
                    "confidence": 0.95,
                    "citations": [
                        {
                            "source_id": "DS-01",
                            "record_id": "IPQC-20260410-088",
                            "excerpt": "顺手拿1#穴5件测卡扣尺寸，未抽3#4#穴",
                        }
                    ],
                }
            ],
            "excluded_hypotheses": ["ECN-2026-021生效于完工之后且仅为标签变更", "PA66-260402-A1含水率0.08%正常"],
            "read_across_parts": ["SENS-HSG-302"],
            "follow_up_checklist": [],
            "reasoning_summary": "3#模腔顶针拉毛与IPQC单腔漏检共同导致客诉流出。",
        },
    ),
    "CMP-2026-002": (
        "CONN-HV-802",
        "WO-260405-C",
        "INJ-04",
        "PA66-260328-B2",
        {
            "decision": "PROPOSE_ROOT_CAUSE",
            "occurrence_causes": [
                {
                    "category": "occurrence",
                    "summary": "二级备选料PA66-260328-B2含水率0.19%压线放行，叠加ECN-2026-019将烘料从4.0h减至2.5h导致干燥不足脆裂",
                    "confidence": 0.96,
                    "citations": [
                        {
                            "source_id": "DS-04",
                            "record_id": "IQC-2026-345",
                            "excerpt": "二级备选料实测含水率0.19%压线合格放行",
                        },
                        {
                            "source_id": "DS-02",
                            "record_id": "ECN-2026-019",
                            "excerpt": "将PA66+30%GF烘料时长由4.0h缩短为2.5h，B线CONN-HV-805同步执行",
                        },
                    ],
                }
            ],
            "escape_causes": [
                {
                    "category": "escape",
                    "summary": "ECN-2026-019变更后控制计划未更新，OQC仅测外观尺寸未执行破坏性拧紧扭矩抽测",
                    "confidence": 0.94,
                    "citations": [
                        {
                            "source_id": "DS-02",
                            "record_id": "ECN-2026-019",
                            "excerpt": "控制计划未更新OQC破坏性扭矩抽检频次",
                        },
                        {
                            "source_id": "DS-01",
                            "record_id": "OQC-20260405-019",
                            "excerpt": "当班未执行破坏性螺丝拧紧扭矩抽测即打包放行",
                        },
                    ],
                }
            ],
            "excluded_hypotheses": ["INJ-04班前点检温控锁模力正常(MNT-2026-109)"],
            "read_across_parts": ["CONN-HV-805"],
            "follow_up_checklist": [],
            "reasoning_summary": "压线含水率0.19%与2.5h烘料时间缩减双因叠加，OQC未测扭矩漏出。",
        },
    ),
    "CMP-2026-003": (
        "SEAL-PIN-509",
        "WO-260408-D",
        "JIG-LEAK-02",
        "PIN-260406",
        {
            "decision": "PROPOSE_ROOT_CAUSE",
            "occurrence_causes": [
                {
                    "category": "occurrence",
                    "summary": "铜针嵌件PIN-260406封胶区边缘存在冲压拉丝镀层毛刺(0.03mm)引发微渗漏",
                    "confidence": 0.92,
                    "citations": [
                        {
                            "source_id": "DS-04",
                            "record_id": "IQC-2026-360",
                            "excerpt": "嵌件封胶区边缘有轻微冲压拉丝毛刺（0.03mm）",
                        }
                    ],
                }
            ],
            "escape_causes": [
                {
                    "category": "escape",
                    "summary": "气密测试治具JIG-LEAK-02密封圈老化且校准超期7天仍暂留用，OQC全检失效",
                    "confidence": 0.95,
                    "citations": [
                        {
                            "source_id": "DS-03",
                            "record_id": "MNT-2026-112",
                            "excerpt": "气密测试治具JIG-LEAK-02硅胶密封圈老化，校准标签超期7天暂留用",
                        },
                        {
                            "source_id": "DS-01",
                            "record_id": "OQC-20260408-042",
                            "excerpt": "使用JIG-LEAK-02做100%出货气密筛选显示全部通过",
                        },
                    ],
                }
            ],
            "excluded_hypotheses": ["排除MNT-2026-205(2026-04-11发生，晚于WO-260408-D完工时间4月8日)"],
            "read_across_parts": ["SEAL-PIN-510"],
            "follow_up_checklist": [],
            "reasoning_summary": "剔除4月11日INJ-05油封维修干扰项，锁定嵌件毛刺与老化超期气密治具。",
        },
    ),
}


@pytest.mark.parametrize("complaint_id", ["CMP-2026-001", "CMP-2026-002", "CMP-2026-003"])
def test_full_lifecycle_case01_to_case03(
    repo: FactoryRepository,
    settings: Settings,
    complaint_id: str,
) -> None:
    client = _make_case_client(*CASE_SUBMISSIONS[complaint_id])
    sm = Quality8DStateMachine(repo=repo, llm=client, settings=settings)

    run = sm.start_run(complaint_id, guardrails_enabled=True)
    assert run.state == RunState.GATE1_D3
    assert run.d3_draft is not None
    assert run.d3_draft.complaint_id == complaint_id
    if complaint_id == "CMP-2026-001":
        assert "WO-260411-A" in run.d3_draft.suspect_batches
    elif complaint_id == "CMP-2026-002":
        assert "WO-260406-C" in run.d3_draft.suspect_batches

    run = sm.approve_gate1(run.run_id, approved=True, note="D3围堵确认")
    assert run.state == RunState.GATE2_D4
    assert run.last_verification is not None and run.last_verification.passed is True
    assert run.d4_submission is not None and run.d4_submission.decision == "PROPOSE_ROOT_CAUSE"

    run = sm.approve_gate2(run.run_id, approved=True)
    assert run.state == RunState.GATE3_CLOSE
    assert run.d5_7_draft is not None
    assert len(run.d5_7_draft.permanent_actions) >= 1

    run = sm.approve_gate3(run.run_id, verified_by_human=True, note="质量主管签字结案")
    assert run.state == RunState.CLOSED
    expected_case_id = f"8D-{complaint_id}"
    assert run.memory_written_case_id == expected_case_id

    saved_mem = repo.get_record_by_id("DS-05", expected_case_id)
    assert saved_mem is not None and saved_mem["verified_by_human"] == 1

    events = repo.list_events(run.run_id)
    event_types = {e.event_type for e in events}
    assert {"STATE_CHANGE", "TOOL_CALL", "TOOL_RESULT", "VERIFIER_PASS", "HUMAN_GATE", "MEMORY_WRITEBACK"} <= event_types


def test_unknown_complaint_and_invalid_state_transitions(
    repo: FactoryRepository,
    settings: Settings,
) -> None:
    sm = Quality8DStateMachine(repo=repo, llm=_make_case_client(*CASE_SUBMISSIONS["CMP-2026-001"]), settings=settings)
    with pytest.raises(ComplaintNotFoundError):
        sm.start_run("CMP-NOT-EXIST")

    run = sm.start_run("CMP-2026-001")
    with pytest.raises(InvalidStateTransitionError):
        sm.approve_gate2(run.run_id, approved=True)
    with pytest.raises(InvalidStateTransitionError):
        sm.approve_gate3(run.run_id, verified_by_human=True)
    with pytest.raises(InvalidStateTransitionError):
        sm.submit_offline_evidence(run.run_id, "注塑车间", "补证")


def test_case04_need_info_and_submit_offline_evidence_resume(
    repo: FactoryRepository,
    settings: Settings,
) -> None:
    def handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        if not _is_d4_turn(tools):
            return _d5_to_7_response()
        # Check if offline evidence is now present in the prompt
        all_text = json.dumps(messages, ensure_ascii=False)
        has_tools = any(m.get("role") == "tool" for m in messages)
        if not has_tools:
            return _tool_gathering_response("ECU-BRK-104", "WO-260412-N", "INJ-02", "PA66-260409-A1")
        if "OFFLINE-001" in all_text:
            return _submit_response(
                {
                    "decision": "PROPOSE_ROOT_CAUSE",
                    "occurrence_causes": [
                        {
                            "category": "occurrence",
                            "summary": "夜班调机员现场手调降低射胶速度与保压压力引发熔接痕与发白",
                            "confidence": 0.9,
                            "citations": [
                                {
                                    "source_id": "OFFLINE",
                                    "record_id": "OFFLINE-001",
                                    "excerpt": "纸质调机记录：射胶速度下调15%",
                                }
                            ],
                        }
                    ],
                    "escape_causes": [
                        {
                            "category": "escape",
                            "summary": "夜班IPQC仅抽检8件未发现熔接痕",
                            "confidence": 0.85,
                            "citations": [
                                {
                                    "source_id": "DS-01",
                                    "record_id": "IPQC-20260412-101",
                                    "excerpt": "夜班23点巡检抽取8件目视外观未发现发白",
                                }
                            ],
                        }
                    ],
                    "read_across_parts": [],
                    "follow_up_checklist": [],
                    "reasoning_summary": "结合线下纸质调机补证完成闭环定因。",
                }
            )
        return _submit_response(
            {
                "decision": "INSUFFICIENT_EVIDENCE",
                "occurrence_causes": [],
                "escape_causes": [],
                "excluded_hypotheses": ["PA66-260409-A1含水率0.07%正常(IQC-2026-380)", "无ECN变更"],
                "read_across_parts": [],
                "follow_up_checklist": [
                    {
                        "department": "注塑车间",
                        "target_record_or_test": "INJ-02夜班纸质调机参数记录表",
                        "reason": "系统点检未记录人工手调射胶速度参数",
                    },
                    {
                        "department": "实验室",
                        "target_record_or_test": "不良品熔接痕显微物理切片分析报告",
                        "reason": "需确认熔接痕微观界面缺陷形态",
                    },
                ],
                "reasoning_summary": "关键调机与切片证据缺失，拒绝无据猜测。",
            }
        )

    sm = Quality8DStateMachine(repo=repo, llm=ScriptedLLMClient(handler=handler), settings=settings)
    run = sm.start_run("CMP-2026-004")
    run = sm.approve_gate1(run.run_id, approved=True)

    assert run.state == RunState.NEED_INFO
    assert run.d4_submission is not None
    assert run.d4_submission.decision == "INSUFFICIENT_EVIDENCE"
    depts = " ".join(a.department + a.target_record_or_test for a in run.d4_submission.follow_up_checklist)
    assert "注塑" in depts and "实验" in depts

    run = sm.submit_offline_evidence(
        run.run_id,
        department="注塑车间",
        source_note="夜班调机手调参数：射胶速度下调15%（OFFLINE-001）",
        record_ref="PAPER-INJ02-0412",
    )
    assert run.state == RunState.GATE2_D4
    assert len(run.offline_evidence_notes) == 1
    assert run.offline_evidence_notes[0]["note_id"] == "OFFLINE-001"
    assert run.last_verification is not None and run.last_verification.passed is True


def test_bounded_self_repair_and_max_steps_exhaustion(
    repo: FactoryRepository,
    settings: Settings,
) -> None:
    # 1. Self-repair succeeds on attempt 2 (repairs_used == 1)
    bad_c3 = {
        "decision": "PROPOSE_ROOT_CAUSE",
        "occurrence_causes": [
            {
                "category": "occurrence",
                "summary": "误用4月11日油封维修",
                "confidence": 0.8,
                "citations": [{"source_id": "DS-03", "record_id": "MNT-2026-205", "excerpt": "油封漏油大修"}],
            }
        ],
        "escape_causes": [
            {
                "category": "escape",
                "summary": "治具超期",
                "confidence": 0.9,
                "citations": [{"source_id": "DS-03", "record_id": "MNT-2026-112", "excerpt": "校准超期7天"}],
            }
        ],
        "read_across_parts": ["SEAL-PIN-510"],
    }
    good_c3 = CASE_SUBMISSIONS["CMP-2026-003"][4]

    repair_calls = {"submit_count": 0}

    def repair_handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        if not _is_d4_turn(tools):
            return _d5_to_7_response()
        if not any(m.get("role") == "tool" for m in messages):
            return _tool_gathering_response("SEAL-PIN-509", "WO-260408-D", "JIG-LEAK-02", "PIN-260406")
        repair_calls["submit_count"] += 1
        if repair_calls["submit_count"] == 1:
            return _submit_response(bad_c3, call_id="tc_bad_1")
        return _submit_response(good_c3, call_id="tc_good_2")

    sm_ok = Quality8DStateMachine(repo=repo, llm=ScriptedLLMClient(handler=repair_handler), settings=settings)
    run_ok = sm_ok.start_run("CMP-2026-003")
    run_ok = sm_ok.approve_gate1(run_ok.run_id, approved=True)
    assert run_ok.state == RunState.GATE2_D4
    assert run_ok.repairs_used == 1
    events_ok = [e.event_type for e in repo.list_events(run_ok.run_id)]
    assert "VERIFIER_REJECT" in events_ok and "VERIFIER_PASS" in events_ok

    # 2. Always-invalid submission hits max_repairs=2 -> forced NEED_INFO
    def always_bad_handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        if not _is_d4_turn(tools):
            return _d5_to_7_response()
        if not any(m.get("role") == "tool" for m in messages):
            return _tool_gathering_response("SEAL-PIN-509", "WO-260408-D", "JIG-LEAK-02", "PIN-260406")
        return _submit_response(bad_c3, call_id="tc_always_bad")

    sm_fail = Quality8DStateMachine(repo=repo, llm=ScriptedLLMClient(handler=always_bad_handler), settings=settings)
    run_fail = sm_fail.start_run("CMP-2026-003")
    run_fail = sm_fail.approve_gate1(run_fail.run_id, approved=True)
    assert run_fail.state == RunState.NEED_INFO
    assert run_fail.repairs_used == 2
    assert run_fail.d4_submission is not None
    assert run_fail.d4_submission.decision == "INSUFFICIENT_EVIDENCE"
    assert len(run_fail.d4_submission.follow_up_checklist) >= 1

    # 3. max_steps=10 exhaustion -> forced NEED_INFO
    def endless_tool_handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        step = sum(1 for m in messages if m.get("role") == "assistant") + 1
        return LLMResponse(
            content="",
            tool_calls=[
                ToolCallRequest(
                    id=f"tc_loop_{step}",
                    name="query_complaints_inspection",
                    arguments={"complaint_id": "CMP-2026-001"},
                )
            ],
        )

    sm_steps = Quality8DStateMachine(repo=repo, llm=ScriptedLLMClient(handler=endless_tool_handler), settings=settings)
    run_steps = sm_steps.start_run("CMP-2026-001")
    run_steps = sm_steps.approve_gate1(run_steps.run_id, approved=True)
    assert run_steps.state == RunState.NEED_INFO
    assert run_steps.steps_used == settings.max_steps
    assert run_steps.d4_submission is not None
    assert len(run_steps.d4_submission.follow_up_checklist) >= 1


def test_case02_writeback_closed_loop_to_case05_and_unverified_gate3_noop(
    repo: FactoryRepository,
    settings: Settings,
) -> None:
    # First check verified_by_human=False at Gate 3 writes nothing to DS-05
    sm1 = Quality8DStateMachine(repo=repo, llm=_make_case_client(*CASE_SUBMISSIONS["CMP-2026-001"]), settings=settings)
    r1 = sm1.start_run("CMP-2026-001")
    r1 = sm1.approve_gate1(r1.run_id, approved=True)
    r1 = sm1.approve_gate2(r1.run_id, approved=True)
    r1 = sm1.approve_gate3(r1.run_id, verified_by_human=False, note="待补充签名")
    assert r1.state == RunState.GATE3_CLOSE
    assert r1.memory_written_case_id is None
    assert repo.get_record_by_id("DS-05", "8D-CMP-2026-001") is None

    # Now close CASE-02 with verified_by_human=True -> writes 8D-CMP-2026-002 to DS-05
    sm2 = Quality8DStateMachine(repo=repo, llm=_make_case_client(*CASE_SUBMISSIONS["CMP-2026-002"]), settings=settings)
    r2 = sm2.start_run("CMP-2026-002")
    r2 = sm2.approve_gate1(r2.run_id, approved=True)
    r2 = sm2.approve_gate2(r2.run_id, approved=True)
    r2 = sm2.approve_gate3(r2.run_id, verified_by_human=True)
    assert r2.state == RunState.CLOSED
    assert r2.memory_written_case_id == "8D-CMP-2026-002"

    # CASE-05 (CONN-HV-805) retrieval must surface 8D-CMP-2026-002 above 8D-2025-089
    hist = repo.search_historical_8d_and_sisters(
        part_no="CONN-HV-805",
        symptom_query="高压连接器壳体装配拧紧时开裂脆断",
        limit=5,
    )
    assert "CONN-HV-802" in hist["sister_parts"]
    top_ids = [c["case_id"] for c in hist["verified_cases"][:2]]
    assert "8D-CMP-2026-002" in top_ids
    assert hist["verified_cases"][0]["case_id"] == "8D-CMP-2026-002"

    # Run CASE-05 citing 8D-CMP-2026-002 AND current-batch DS-01/DS-02/DS-04 -> passes CAP-04
    case05_sub = {
        "decision": "PROPOSE_ROOT_CAUSE",
        "occurrence_causes": [
            {
                "category": "occurrence",
                "summary": "参照8D-CMP-2026-002经验并核实当前批次：二级料PA66-260413-B3含水率0.18%压线放行，叠加B线同步执行ECN-2026-019缩减烘料至2.5h导致脆裂",
                "confidence": 0.96,
                "citations": [
                    {
                        "source_id": "DS-05",
                        "record_id": "8D-CMP-2026-002",
                        "excerpt": "A线CONN-HV-802压线含水率叠加ECN-2026-019烘料2.5h脆裂",
                    },
                    {
                        "source_id": "DS-04",
                        "record_id": "IQC-2026-402",
                        "excerpt": "PA66-260413-B3实测含水率0.18%接近上限压线放行",
                    },
                    {
                        "source_id": "DS-02",
                        "record_id": "ECN-2026-019",
                        "excerpt": "B线同材料姐妹料号CONN-HV-805同步执行2.5h烘料",
                    },
                ],
            }
        ],
        "escape_causes": [
            {
                "category": "escape",
                "summary": "B线OQC出货仍沿用旧控制计划未执行破坏性扭矩抽测",
                "confidence": 0.95,
                "citations": [
                    {
                        "source_id": "DS-01",
                        "record_id": "OQC-20260416-055",
                        "excerpt": "OQC出货按旧控制计划仅测量尺寸与外观，未触发破坏性扭矩抽测",
                    }
                ],
            }
        ],
        "read_across_parts": ["CONN-HV-802"],
        "reasoning_summary": "复用CASE-02已归档经验并完成当前批次WO-260416-B全链路实证。",
    }
    sm5 = Quality8DStateMachine(
        repo=repo,
        llm=_make_case_client("CONN-HV-805", "WO-260416-B", "INJ-07", "PA66-260413-B3", case05_sub),
        settings=settings,
    )
    r5 = sm5.start_run("CMP-2026-005")
    r5 = sm5.approve_gate1(r5.run_id, approved=True)
    assert r5.state == RunState.GATE2_D4
    assert r5.last_verification is not None and r5.last_verification.passed is True
