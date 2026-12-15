"""Black-box FastAPI REST & SSE endpoint tests using TestClient and ScriptedLLMClient."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from quality_8d_agent.api.app import create_app
from quality_8d_agent.config import Settings
from quality_8d_agent.eval.runner import run_eval
from quality_8d_agent.llm.client import LLMResponse, ScriptedLLMClient, ToolCallRequest


def _make_api_llm_client() -> ScriptedLLMClient:
    def handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        is_d4 = bool(tools and any(t.get("function", {}).get("name") == "query_complaints_inspection" for t in tools))
        if not is_d4:
            return LLMResponse(
                content=json.dumps(
                    {
                        "permanent_actions": ["更换MOLD-301 3#腔顶针备件并建立寿命点检"],
                        "detection_upgrades": ["IPQC每两小时全模腔1#~4#抽检防错"],
                        "read_across_tasks": [{"part_no": "SENS-HSG-302", "action": "核查同模具顶针状态"}],
                        "pfmea_updates": ["更新PFMEA顶出机构失效探测度"],
                    },
                    ensure_ascii=False,
                ),
                model="scripted-api",
            )

        blob = json.dumps(messages, ensure_ascii=False)
        has_tool_results = any(m.get("role") == "tool" for m in messages)

        if "CMP-2026-004" in blob or "ECU-BRK-104" in blob:
            if not has_tool_results:
                return LLMResponse(
                    content="",
                    tool_calls=[
                        ToolCallRequest(id="c4_1", name="query_complaints_inspection", arguments={"batch_id": "WO-260412-N"}),
                        ToolCallRequest(id="c4_2", name="query_production_and_ecn", arguments={"batch_id": "WO-260412-N"}),
                        ToolCallRequest(id="c4_3", name="query_maintenance_logs", arguments={"asset_id": "INJ-02"}),
                        ToolCallRequest(id="c4_4", name="query_iqc_materials", arguments={"material_lot_id": "PA66-260409-A1"}),
                        ToolCallRequest(id="c4_5", name="search_historical_8d_and_sisters", arguments={"part_no": "ECU-BRK-104"}),
                    ],
                )
            if "OFFLINE-001" in blob:
                return LLMResponse(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            id="c4_submit_ok",
                            name="submit_d4_investigation",
                            arguments={
                                "decision": "PROPOSE_ROOT_CAUSE",
                                "occurrence_causes": [
                                    {
                                        "category": "occurrence",
                                        "summary": "夜班纸质调机记录确认人为下调射胶速度",
                                        "confidence": 0.9,
                                        "citations": [
                                            {"source_id": "OFFLINE", "record_id": "OFFLINE-001", "excerpt": "射胶速度下调15%"}
                                        ],
                                    }
                                ],
                                "escape_causes": [
                                    {
                                        "category": "escape",
                                        "summary": "夜班巡检仅抽8件未发现熔接痕",
                                        "confidence": 0.85,
                                        "citations": [
                                            {"source_id": "DS-01", "record_id": "IPQC-20260412-101", "excerpt": "抽取8件外观正常"}
                                        ],
                                    }
                                ],
                                "read_across_parts": [],
                            },
                        )
                    ],
                )
            return LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(
                        id="c4_abstain",
                        name="submit_d4_investigation",
                        arguments={
                            "decision": "INSUFFICIENT_EVIDENCE",
                            "follow_up_checklist": [
                                {
                                    "department": "注塑车间",
                                    "target_record_or_test": "INJ-02夜班纸质调机参数表",
                                    "reason": "现场手调参数未录入系统",
                                },
                                {
                                    "department": "实验室",
                                    "target_record_or_test": "熔接痕显微切片分析",
                                    "reason": "确认熔接痕物理界面缺陷",
                                },
                            ],
                        },
                    )
                ],
            )

        # Default: CASE-01 (CMP-2026-001)
        if not has_tool_results:
            return LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(id="c1_1", name="query_complaints_inspection", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="c1_2", name="query_production_and_ecn", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="c1_3", name="query_maintenance_logs", arguments={"asset_id": "MOLD-301"}),
                    ToolCallRequest(id="c1_4", name="query_iqc_materials", arguments={"material_lot_id": "PA66-260402-A1"}),
                    ToolCallRequest(id="c1_5", name="search_historical_8d_and_sisters", arguments={"part_no": "SENS-HSG-301"}),
                ],
            )
        return LLMResponse(
            content="",
            tool_calls=[
                ToolCallRequest(
                    id="c1_submit",
                    name="submit_d4_investigation",
                    arguments={
                        "decision": "PROPOSE_ROOT_CAUSE",
                        "occurrence_causes": [
                            {
                                "category": "occurrence",
                                "summary": "MOLD-301 3#腔顶针拉毛啃伤仅临时抛光",
                                "confidence": 0.95,
                                "citations": [
                                    {"source_id": "DS-03", "record_id": "MNT-2026-101", "excerpt": "3#模腔顶针轻微拉毛啃伤"}
                                ],
                            }
                        ],
                        "escape_causes": [
                            {
                                "category": "escape",
                                "summary": "夜班IPQC仅抽1#穴未抽3#穴",
                                "confidence": 0.95,
                                "citations": [
                                    {"source_id": "DS-01", "record_id": "IPQC-20260410-088", "excerpt": "未抽3#4#穴"}
                                ],
                            }
                        ],
                        "read_across_parts": ["SENS-HSG-302"],
                    },
                )
            ],
        )

    return ScriptedLLMClient(handler=handler)


@pytest.fixture
def api_client(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    eval_dir = tmp_path / "eval_reports"
    eval_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Settings, "resolve_eval_reports_dir", lambda self: eval_dir)
    app = create_app(settings=settings, llm_client=_make_api_llm_client())
    return TestClient(app)


def test_health_complaints_and_records_endpoints(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert "model" in body
    assert "has_api_key" in body

    complaints = api_client.get("/api/complaints")
    assert complaints.status_code == 200
    c_ids = {c["record_id"] for c in complaints.json()["complaints"]}
    assert {"CMP-2026-001", "CMP-2026-002", "CMP-2026-003", "CMP-2026-004", "CMP-2026-005"} <= c_ids

    # Record lookup: valid DS-01/DS-05 vs unverified DS-05 draft (404)
    rec_ok = api_client.get("/api/records/DS-01/CMP-2026-001")
    assert rec_ok.status_code == 200
    assert rec_ok.json()["part_no"] == "SENS-HSG-301"

    rec_verified = api_client.get("/api/records/DS-05/8D-2025-089")
    assert rec_verified.status_code == 200

    rec_draft = api_client.get("/api/records/DS-05/8D-2026-DRAFT-99")
    assert rec_draft.status_code == 404

    rec_missing = api_client.get("/api/records/DS-03/MNT-DOES-NOT-EXIST")
    assert rec_missing.status_code == 404


def test_run_lifecycle_gates_markdown_edits_and_sse(api_client: TestClient) -> None:
    # Unknown complaint -> 404
    bad_create = api_client.post("/api/runs", json={"complaint_id": "CMP-UNKNOWN-999", "guardrails_enabled": True})
    assert bad_create.status_code == 404

    # Create run -> 201 in GATE1_D3
    create_resp = api_client.post("/api/runs", json={"complaint_id": "CMP-2026-001", "guardrails_enabled": True})
    assert create_resp.status_code == 201
    run = create_resp.json()
    run_id = run["run_id"]
    assert run["state"] == "GATE1_D3"
    assert len(run["report_markdown"]) > 0

    # Invalid gate2 before gate1 -> 409
    premature_g2 = api_client.post(f"/api/runs/{run_id}/gate2", json={"approved": True})
    assert premature_g2.status_code == 409

    # GET run & events & SSE stream
    get_run = api_client.get(f"/api/runs/{run_id}")
    assert get_run.status_code == 200
    assert get_run.json()["run_id"] == run_id

    # Gate 1 -> GATE2_D4
    g1 = api_client.post(f"/api/runs/{run_id}/gate1", json={"approved": True, "note": "确认围堵"})
    assert g1.status_code == 200
    assert g1.json()["state"] == "GATE2_D4"

    # Gate 2 reject (approved=False) -> re-investigates back to GATE2_D4
    g2_reject = api_client.post(
        f"/api/runs/{run_id}/gate2",
        json={"approved": False, "rejection_reason": "请复核3#模腔记录"},
    )
    assert g2_reject.status_code == 200
    assert g2_reject.json()["state"] == "GATE2_D4"

    # Gate 2 approve with edited_report_markdown -> GATE3_CLOSE preserving edits + appending D5-D7
    edited_d4_md = "# 人工修订D1-D4报告\n\n已核实MOLD-301 3#腔顶针拉毛与IPQC漏检。"
    g2_ok = api_client.post(
        f"/api/runs/{run_id}/gate2",
        json={"approved": True, "edited_report_markdown": edited_d4_md},
    )
    assert g2_ok.status_code == 200
    g2_body = g2_ok.json()
    assert g2_body["state"] == "GATE3_CLOSE"
    assert "# 人工修订D1-D4报告" in g2_body["report_markdown"]
    assert g2_body["human_edited_markdown"] == edited_d4_md

    # Gate 3 with verified_by_human=False -> stays in GATE3_CLOSE, no DS-05 writeback
    g3_hold = api_client.post(
        f"/api/runs/{run_id}/gate3",
        json={"verified_by_human": False, "note": "等待主管签字"},
    )
    assert g3_hold.status_code == 200
    assert g3_hold.json()["state"] == "GATE3_CLOSE"
    assert api_client.get("/api/records/DS-05/8D-CMP-2026-001").status_code == 404

    # Gate 3 with verified_by_human=True and edited_report_markdown -> preserved verbatim
    final_md = "# 最终签字版8D结案报告\n\n质量主管已批准闭环归档。"
    g3_ok = api_client.post(
        f"/api/runs/{run_id}/gate3",
        json={"verified_by_human": True, "edited_report_markdown": final_md, "note": "同意归档"},
    )
    assert g3_ok.status_code == 200
    g3_body = g3_ok.json()
    assert g3_body["state"] == "CLOSED"
    assert g3_body["report_markdown"] == final_md
    assert g3_body["memory_written_case_id"] == "8D-CMP-2026-001"

    assert api_client.get("/api/records/DS-05/8D-CMP-2026-001").status_code == 200

    # Events & SSE stream checks
    events_resp = api_client.get(f"/api/runs/{run_id}/events?after_event_id=0")
    assert events_resp.status_code == 200
    events = events_resp.json()["events"]
    assert len(events) >= 5
    event_types = {e["event_type"] for e in events}
    assert {"STATE_CHANGE", "TOOL_CALL", "HUMAN_GATE", "MEMORY_WRITEBACK"} <= event_types

    sse_resp = api_client.get(f"/api/runs/{run_id}/stream?after_event_id=0&follow=false")
    assert sse_resp.status_code == 200
    assert sse_resp.headers["content-type"].startswith("text/event-stream")
    assert "id:" in sse_resp.text
    assert "event:" in sse_resp.text
    assert "data:" in sse_resp.text


def test_api_need_info_and_eval_reports_endpoints(
    api_client: TestClient,
    settings: Settings,
) -> None:
    # CASE-04 -> NEED_INFO -> /need-info -> GATE2_D4
    c4_run = api_client.post("/api/runs", json={"complaint_id": "CMP-2026-004", "guardrails_enabled": True}).json()
    run_id = c4_run["run_id"]
    g1 = api_client.post(f"/api/runs/{run_id}/gate1", json={"approved": True})
    assert g1.status_code == 200
    assert g1.json()["state"] == "NEED_INFO"

    resumed = api_client.post(
        f"/api/runs/{run_id}/need-info",
        json={
            "department": "注塑车间",
            "source_note": "夜班调机手调参数：射胶速度下调15%",
            "record_ref": "PAPER-INJ02-0412",
        },
    )
    assert resumed.status_code == 200
    assert resumed.json()["state"] == "GATE2_D4"

    # Calling need-info again when not in NEED_INFO -> 409
    bad_need_info = api_client.post(
        f"/api/runs/{run_id}/need-info",
        json={"department": "注塑车间", "source_note": "重复提交"},
    )
    assert bad_need_info.status_code == 409

    # Eval reports endpoints: 404 when empty, 200 after generating an eval report
    assert api_client.get("/api/eval-reports/latest").status_code == 404
    eval_dir = settings.resolve_eval_reports_dir()
    run_eval(mode="ablation", live=False, settings=settings, output_path=eval_dir / "eval_ablation_test.json")

    list_rep = api_client.get("/api/eval-reports")
    assert list_rep.status_code == 200
    assert len(list_rep.json()["reports"]) == 1

    latest_rep = api_client.get("/api/eval-reports/latest")
    assert latest_rep.status_code == 200
    assert latest_rep.json()["mode"] == "ablation"


def test_api_offline_demo_mode_full_lifecycle_and_case04_resume(tmp_path: Path) -> None:
    """Optional execution_mode='offline_demo' runs end-to-end with zero API keys or injected LLM."""
    demo_settings = Settings(
        db_path=str(tmp_path / "offline_demo_api.db"),
        llm_api_key="",
        zhipu_api_key="",
        glm_api_key="",
        dashscope_api_key="",
    )
    demo_app = create_app(settings=demo_settings, llm_client=None)
    client = TestClient(demo_app)

    # 1. CASE-02 (CMP-2026-002): offline_demo full lifecycle -> CLOSED + DS-05 writeback
    c2 = client.post(
        "/api/runs",
        json={
            "complaint_id": "CMP-2026-002",
            "guardrails_enabled": True,
            "execution_mode": "offline_demo",
        },
    )
    assert c2.status_code == 201
    c2_body = c2.json()
    assert c2_body["execution_mode"] == "offline_demo"
    c2_run_id = c2_body["run_id"]

    c2_g1 = client.post(f"/api/runs/{c2_run_id}/gate1", json={"approved": True})
    assert c2_g1.status_code == 200
    assert c2_g1.json()["state"] == "GATE2_D4"

    c2_g2 = client.post(f"/api/runs/{c2_run_id}/gate2", json={"approved": True})
    assert c2_g2.status_code == 200
    assert c2_g2.json()["state"] == "GATE3_CLOSE"

    c2_g3 = client.post(
        f"/api/runs/{c2_run_id}/gate3",
        json={"verified_by_human": True, "note": "离线演示签发闭环"},
    )
    assert c2_g3.status_code == 200
    assert c2_g3.json()["state"] == "CLOSED"
    assert c2_g3.json()["memory_written_case_id"] == "8D-CMP-2026-002"

    # 2. CASE-05 (CMP-2026-005): reuses DS-05 / 8D-CMP-2026-002 plus current batch IQC/ECN
    c5 = client.post(
        "/api/runs",
        json={
            "complaint_id": "CMP-2026-005",
            "guardrails_enabled": True,
            "execution_mode": "offline_demo",
        },
    )
    assert c5.status_code == 201
    c5_g1 = client.post(f"/api/runs/{c5.json()['run_id']}/gate1", json={"approved": True})
    assert c5_g1.status_code == 200
    assert c5_g1.json()["state"] == "GATE2_D4"
    cited_c5 = {
        cit["record_id"]
        for cause in c5_g1.json()["d4_submission"]["occurrence_causes"]
        for cit in cause["citations"]
    }
    assert {"8D-CMP-2026-002", "IQC-2026-402", "ECN-2026-019"} <= cited_c5

    # 3. CASE-04 (CMP-2026-004): honest refusal -> NEED_INFO -> offline evidence -> GATE2_D4 -> CLOSED
    c4 = client.post(
        "/api/runs",
        json={
            "complaint_id": "CMP-2026-004",
            "guardrails_enabled": True,
            "execution_mode": "offline_demo",
        },
    )
    assert c4.status_code == 201
    c4_run_id = c4.json()["run_id"]
    c4_g1 = client.post(f"/api/runs/{c4_run_id}/gate1", json={"approved": True})
    assert c4_g1.status_code == 200
    assert c4_g1.json()["state"] == "NEED_INFO"

    c4_resume = client.post(
        f"/api/runs/{c4_run_id}/need-info",
        json={
            "department": "注塑车间夜班领班 + 质量实验室",
            "source_note": "夜班手调射胶速度至88mm/s未入ERP，实验室切片证实熔接痕结合弱。",
            "record_ref": "LOG-INJ02-0412-N",
        },
    )
    assert c4_resume.status_code == 200
    assert c4_resume.json()["state"] == "GATE2_D4"
    cited_c4 = {
        cit["record_id"]
        for cause in c4_resume.json()["d4_submission"]["occurrence_causes"]
        for cit in cause["citations"]
    }
    assert "OFFLINE-001" in cited_c4

    assert client.post(f"/api/runs/{c4_run_id}/gate2", json={"approved": True}).json()["state"] == "GATE3_CLOSE"
    assert (
        client.post(
            f"/api/runs/{c4_run_id}/gate3",
            json={"verified_by_human": True, "note": "线下补查闭环"},
        ).json()["state"]
        == "CLOSED"
    )

    # 4. Baseline (guardrails_enabled=False) in offline_demo mode works cleanly without API key
    c3_base = client.post(
        "/api/runs",
        json={
            "complaint_id": "CMP-2026-003",
            "guardrails_enabled": False,
            "execution_mode": "offline_demo",
        },
    )
    assert c3_base.status_code == 201
    c3_base_g1 = client.post(
        f"/api/runs/{c3_base.json()['run_id']}/gate1",
        json={"approved": True},
    )
    assert c3_base_g1.status_code == 200
    assert c3_base_g1.json()["state"] == "GATE2_D4"


def test_api_demo_reset_db_and_run_offline_eval(api_client: TestClient) -> None:
    created = api_client.post(
        "/api/runs",
        json={"complaint_id": "CMP-2026-001", "guardrails_enabled": True},
    )
    assert created.status_code == 201
    assert len(api_client.get("/api/runs").json()["runs"]) == 1

    reset_resp = api_client.post("/api/demo/reset-db")
    assert reset_resp.status_code == 200
    reset_body = reset_resp.json()
    assert reset_body["status"] == "ok"
    assert reset_body["counts"]["total_factory_rows"] == 94
    assert api_client.get("/api/runs").json()["runs"] == []

    eval_resp = api_client.post("/api/eval-reports/run-offline")
    assert eval_resp.status_code == 200
    eval_body = eval_resp.json()
    assert eval_body["status"] == "ok"
    full_sum = eval_body["report"]["arms"]["full"]["summary"]
    assert full_sum["eval_02_grounding_rate"] == pytest.approx(1.0)
    assert full_sum["eval_03_violation_rate"] == pytest.approx(0.0)

    reports = api_client.get("/api/eval-reports").json()["reports"]
    assert len(reports) >= 1

