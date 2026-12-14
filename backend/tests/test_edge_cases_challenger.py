"""Adversarial boundary, concurrency, planner fallback, and secret-safety regression tests."""

from __future__ import annotations

import concurrent.futures
import io
import json
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from quality_8d_agent.api.app import create_app
from quality_8d_agent.config import Settings
from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.engine.planner import InvestigationPlanner, parse_d4_submission
from quality_8d_agent.engine.state_machine import Quality8DStateMachine
from quality_8d_agent.engine.verifier import DeterministicVerifier
from quality_8d_agent.llm.client import (
    LLMResponse,
    OpenAICompatibleClient,
    ScriptedLLMClient,
    ToolCallRequest,
    create_llm_client,
)
from quality_8d_agent.llm.embeddings import DashScopeEmbeddingClient
from quality_8d_agent.models import (
    CaseRunRecord,
    D4Submission,
    EvidenceCitation,
    FollowUpAction,
    RootCauseItem,
    RunState,
)
from quality_8d_agent.tools.registry import MANDATORY_DIMENSIONS, ToolRegistry

ALL_DIMS = set(MANDATORY_DIMENSIONS)


def _valid_case01_sub() -> D4Submission:
    return D4Submission(
        decision="PROPOSE_ROOT_CAUSE",
        occurrence_causes=[
            RootCauseItem(
                category="occurrence",
                summary="MOLD-301 3#模腔顶针拉毛啃伤仅临时抛光",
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
                summary="夜班IPQC仅抽1#穴未抽3#4#穴",
                confidence=0.95,
                citations=[
                    EvidenceCitation(
                        source_id="DS-01",
                        record_id="IPQC-20260410-088",
                        excerpt="未抽3#4#穴",
                    )
                ],
            )
        ],
        read_across_parts=["SENS-HSG-302"],
    )


def test_verifier_exact_prod_end_boundary_and_jig_and_mixed_ds05(
    db_conn: sqlite3.Connection,
    repo: FactoryRepository,
    verifier: DeterministicVerifier,
) -> None:
    c3 = repo.get_record_by_id("DS-01", "CMP-2026-003")
    wo3 = repo.get_record_by_id("DS-02", "WO-260408-D")
    assert c3 is not None and wo3 is not None
    prod_end = wo3["prod_end_time"]  # 2026-04-08 16:00:00

    db_conn.execute(
        "INSERT INTO maintenance_logs VALUES ('MNT-BOUND-EQ', 'MACHINE', 'INJ-05', 'N/A', 'CHECK', ?, 'exact boundary')",
        (prod_end,),
    )
    db_conn.execute(
        "INSERT INTO maintenance_logs VALUES ('MNT-BOUND-GT', 'MACHINE', 'INJ-05', 'N/A', 'CHECK', '2026-04-08 16:00:01', '1s after')"
    )
    db_conn.commit()

    def _sub_c3(mnt_id: str) -> D4Submission:
        return D4Submission(
            decision="PROPOSE_ROOT_CAUSE",
            occurrence_causes=[
                RootCauseItem(
                    category="occurrence",
                    summary="test",
                    confidence=0.9,
                    citations=[EvidenceCitation(source_id="DS-03", record_id=mnt_id, excerpt="note")],
                )
            ],
            escape_causes=[
                RootCauseItem(
                    category="escape",
                    summary="JIG-LEAK-02超期",
                    confidence=0.9,
                    citations=[EvidenceCitation(source_id="DS-03", record_id="MNT-2026-112", excerpt="超期7天")],
                )
            ],
            read_across_parts=["SEAL-PIN-510"],
        )

    res_eq = verifier.verify(_sub_c3("MNT-BOUND-EQ"), c3, ALL_DIMS, batch_wo=wo3)
    assert res_eq.passed is True
    res_gt = verifier.verify(_sub_c3("MNT-BOUND-GT"), c3, ALL_DIMS, batch_wo=wo3)
    assert res_gt.passed is False
    assert any(v.code == "TIMELINE_CONFLICT" and v.offending_record_id == "MNT-BOUND-GT" for v in res_gt.violations)

    # ECN boundary == prod_end vs +1s on CASE-01
    c1 = repo.get_record_by_id("DS-01", "CMP-2026-001")
    wo1 = repo.get_record_by_id("DS-02", "WO-260410-A")
    assert c1 is not None and wo1 is not None
    db_conn.execute(
        "INSERT INTO production_ecn VALUES ('ECN-BOUND-EQ', 'ECN', 'SENS-HSG-301', 'N/A', 'INJ-02', 'MOLD-301', 'PA66-ALL', 'NIGHT', '2026-04-11 04:00:00', '2099-12-31 23:59:59', 'eq')"
    )
    db_conn.execute(
        "INSERT INTO production_ecn VALUES ('ECN-BOUND-GT', 'ECN', 'SENS-HSG-301', 'N/A', 'INJ-02', 'MOLD-301', 'PA66-ALL', 'NIGHT', '2026-04-11 04:00:01', '2099-12-31 23:59:59', 'gt')"
    )
    db_conn.commit()

    sub_ecn_eq = _valid_case01_sub()
    sub_ecn_eq.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-02", record_id="ECN-BOUND-EQ", excerpt="eq")
    )
    assert verifier.verify(sub_ecn_eq, c1, ALL_DIMS, batch_wo=wo1).passed is True

    sub_ecn_gt = _valid_case01_sub()
    sub_ecn_gt.occurrence_causes[0].citations.append(
        EvidenceCitation(source_id="DS-02", record_id="ECN-BOUND-GT", excerpt="gt")
    )
    res_ecn_gt = verifier.verify(sub_ecn_gt, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "TIMELINE_CONFLICT" and v.offending_record_id == "ECN-BOUND-GT" for v in res_ecn_gt.violations)

    # Unrelated JIG-* must fail ENTITY_MISMATCH (JIG-CHK-01 on CASE-03; JIG-LEAK-02 on CASE-01)
    res_bad_jig = verifier.verify(_sub_c3("MNT-2026-303"), c3, ALL_DIMS, batch_wo=wo3)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "MNT-2026-303" for v in res_bad_jig.violations)

    sub_c1_jig = _valid_case01_sub()
    sub_c1_jig.escape_causes[0].citations.append(
        EvidenceCitation(source_id="DS-03", record_id="MNT-2026-112", excerpt="JIG-LEAK-02")
    )
    res_c1_jig = verifier.verify(sub_c1_jig, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "ENTITY_MISMATCH" and v.offending_record_id == "MNT-2026-112" for v in res_c1_jig.violations)

    # Mixed DS-05 only on 2nd RootCauseItem while 1st has DS-03 -> UNVERIFIED_MEMORY_ONLY
    sub_mix = _valid_case01_sub()
    sub_mix.occurrence_causes.append(
        RootCauseItem(
            category="occurrence",
            summary="第二条仅引DS-05",
            confidence=0.7,
            citations=[EvidenceCitation(source_id="DS-05", record_id="8D-2025-102", excerpt="积碳")],
        )
    )
    res_mix = verifier.verify(sub_mix, c1, ALL_DIMS, batch_wo=wo1)
    assert any(v.code == "UNVERIFIED_MEMORY_ONLY" and v.offending_record_id == "8D-2025-102" for v in res_mix.violations)

    # Whitespace-only FollowUpAction -> INVALID_ABSTENTION
    c4 = repo.get_record_by_id("DS-01", "CMP-2026-004")
    wo4 = repo.get_record_by_id("DS-02", "WO-260412-N")
    assert c4 is not None and wo4 is not None
    ws_abstain = D4Submission(
        decision="INSUFFICIENT_EVIDENCE",
        follow_up_checklist=[
            FollowUpAction(department="   ", target_record_or_test="纸质表", reason="缺记录")
        ],
    )
    res_ws = verifier.verify(ws_abstain, c4, ALL_DIMS, batch_wo=wo4)
    assert any(v.code == "INVALID_ABSTENTION" for v in res_ws.violations)


def test_planner_parallel_tools_parse_error_and_fenced_json_fallback(
    repo: FactoryRepository,
    registry: ToolRegistry,
    verifier: DeterministicVerifier,
) -> None:
    c1 = repo.get_record_by_id("DS-01", "CMP-2026-001")
    wo1 = repo.get_record_by_id("DS-02", "WO-260410-A")
    assert c1 is not None and wo1 is not None

    valid_json = json.dumps(_valid_case01_sub().model_dump(), ensure_ascii=False)
    assert parse_d4_submission(f"分析如下：\n```json\n{valid_json}\n```") is not None
    assert parse_d4_submission(f"```json\n{{\"bad\": 1}}\n```\n```json\n{valid_json}\n```") is not None
    assert parse_d4_submission("no structured json") is None

    # Turn 1: mix 4 read-only tools + parse_error tool + disallowed tool + submit(parse_error)
    turn1 = LLMResponse(
        content="",
        tool_calls=[
            ToolCallRequest(id="t1", name="query_complaints_inspection", arguments={"batch_id": "WO-260410-A"}),
            ToolCallRequest(id="t_err", name="query_maintenance_logs", arguments={}, raw_arguments="{bad", parse_error="bad json"),
            ToolCallRequest(id="t_write", name="write_verified_8d_memory", arguments={"case_id": "X"}),
            ToolCallRequest(id="t2", name="query_production_and_ecn", arguments={"batch_id": "WO-260410-A"}),
            ToolCallRequest(id="t3", name="query_maintenance_logs", arguments={"asset_id": "MOLD-301"}),
            ToolCallRequest(id="t4", name="query_iqc_materials", arguments={"material_lot_id": "PA66-260402-A1"}),
            ToolCallRequest(id="t_sub_err", name="submit_d4_investigation", arguments={}, raw_arguments="{broken", parse_error="bad submit json"),
        ],
    )
    # Turn 2: markdown-fenced JSON fallback submission in assistant text
    turn2 = LLMResponse(content=f"综合取证结论如下：\n```json\n{valid_json}\n```", tool_calls=[])

    client = ScriptedLLMClient(script=[turn1, turn2])
    planner = InvestigationPlanner(llm=client, repo=repo, registry=registry, verifier=verifier, max_steps=10, max_repairs=2)
    run = CaseRunRecord(run_id="RUN-EDGE-PLANNER", complaint_id="CMP-2026-001", state=RunState.D4_INVESTIGATE, guardrails_enabled=True)
    outcome = planner.run_d4(run, c1, batch_wo=wo1)

    assert outcome.verification is not None and outcome.verification.passed is True
    assert outcome.steps_used == 2
    assert set(MANDATORY_DIMENSIONS) <= set(outcome.tools_covered)

    # Every tool call in turn 1 must have a matching role='tool' reply in order
    tool_msgs = [m for m in client.calls[1]["messages"] if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["t1", "t_err", "t_write", "t2", "t3", "t4", "t_sub_err"]


def test_gate2_reject_rebuilds_markdown_and_fastapi_concurrency(
    db_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    eval_dir = tmp_path / "eval_reports"
    eval_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Settings, "resolve_eval_reports_dir", lambda self: eval_dir)

    settings = Settings(llm_api_key="", dashscope_api_key="", enable_embeddings=False, db_path=str(db_path))

    def handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        is_d4 = bool(tools and any(t.get("function", {}).get("name") == "query_complaints_inspection" for t in tools))
        if not is_d4:
            return LLMResponse(
                content=json.dumps(
                    {
                        "permanent_actions": ["更换MOLD-301 3#腔顶针"],
                        "detection_upgrades": ["全模腔巡检"],
                        "read_across_tasks": [{"part_no": "SENS-HSG-302", "action": "横向排查"}],
                        "pfmea_updates": ["更新PFMEA"],
                    },
                    ensure_ascii=False,
                )
            )
        if not any(m.get("role") == "tool" for m in messages):
            return LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(id="1", name="query_complaints_inspection", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="2", name="query_production_and_ecn", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="3", name="query_maintenance_logs", arguments={"asset_id": "MOLD-301"}),
                    ToolCallRequest(id="4", name="query_iqc_materials", arguments={"material_lot_id": "PA66-260402-A1"}),
                    ToolCallRequest(id="5", name="search_historical_8d_and_sisters", arguments={"part_no": "SENS-HSG-301"}),
                ],
            )
        sub = _valid_case01_sub().model_dump()
        if "复核ECN" in json.dumps(messages, ensure_ascii=False):
            sub["occurrence_causes"][0]["summary"] = "MOLD-301 3#腔顶针拉毛（已复核ECN排除）"
        return LLMResponse(content="", tool_calls=[ToolCallRequest(id="sub", name="submit_d4_investigation", arguments=sub)])

    app = create_app(settings=settings, llm_client=ScriptedLLMClient(handler=handler))
    try:
        client = TestClient(app)

        # Gate 2 reject rebuilds markdown cleanly
        r0 = client.post("/api/runs", json={"complaint_id": "CMP-2026-001", "guardrails_enabled": True}).json()
        client.post(f"/api/runs/{r0['run_id']}/gate1", json={"approved": True})
        rej = client.post(
            f"/api/runs/{r0['run_id']}/gate2",
            json={"approved": False, "rejection_reason": "复核ECN"},
        )
        assert rej.status_code == 200
        assert "已复核ECN排除" in rej.json()["report_markdown"]

        # Concurrent multi-threaded 8D runs via TestClient
        def worker(idx: int) -> str:
            r = client.post("/api/runs", json={"complaint_id": "CMP-2026-001", "guardrails_enabled": True})
            assert r.status_code == 201
            rid = r.json()["run_id"]
            assert client.post(f"/api/runs/{rid}/gate1", json={"approved": True}).status_code == 200
            assert client.post(
                f"/api/runs/{rid}/gate2",
                json={"approved": True, "edited_report_markdown": f"# Human Edit {idx}"},
            ).status_code == 200
            g3 = client.post(f"/api/runs/{rid}/gate3", json={"verified_by_human": True})
            assert g3.status_code == 200
            assert g3.json()["state"] == "CLOSED"
            assert f"# Human Edit {idx}" in g3.json()["report_markdown"]
            return rid

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(worker, range(8)))
        assert len(set(ids)) == 8
    finally:
        app.state.db_conn.close()


def test_clients_and_settings_never_leak_dummy_key(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy = "sk-dummy-secret-do-not-leak-98765"
    monkeypatch.setenv("ZHIPU_API_KEY", dummy)
    monkeypatch.setenv("GLM_API_KEY", dummy)
    monkeypatch.setenv("DASHSCOPE_API_KEY", dummy)
    log_buf = io.StringIO()
    handler = logging.StreamHandler(log_buf)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        s = Settings(
            llm_api_key=dummy,
            zhipu_api_key=dummy,
            glm_api_key=dummy,
            dashscope_api_key=dummy,
            _env_file=None,
        )
        assert dummy not in repr(s)
        assert dummy not in str(s)

        llm = OpenAICompatibleClient(api_key=dummy)
        assert dummy not in repr(llm)
        assert dummy not in str(llm)

        def fail_chat(**kwargs: Any) -> Any:
            raise RuntimeError(f"Auth error with token {dummy}")

        llm._client.chat.completions.create = fail_chat  # type: ignore[method-assign]
        with pytest.raises(RuntimeError) as exc_info:
            llm.chat([{"role": "user", "content": "ping"}])
        assert dummy not in str(exc_info.value)
        assert "[REDACTED]" in str(exc_info.value)

        # Malformed non-object tool args produce parse_error without crashing
        bad_resp = SimpleNamespace(
            model="qwen-plus",
            usage=None,
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="",
                        tool_calls=[
                            SimpleNamespace(
                                id="c1",
                                function=SimpleNamespace(name="query_iqc_materials", arguments='["arr"]'),
                            )
                        ],
                    )
                )
            ],
        )
        llm._client.chat.completions.create = lambda **kwargs: bad_resp  # type: ignore[method-assign]
        parsed = llm.chat([{"role": "user", "content": "ping"}])
        assert parsed.tool_calls[0].parse_error is not None

        emb = DashScopeEmbeddingClient(api_key=dummy)
        assert dummy not in repr(emb)
        assert dummy not in str(emb)
        emb._client.embeddings.create = lambda **kwargs: (_ for _ in ()).throw(RuntimeError(f"leak {dummy}"))  # type: ignore[method-assign]
        assert emb.embed("含水率") == []

        monkeypatch.setenv("ZHIPU_API_KEY", "")
        monkeypatch.setenv("GLM_API_KEY", "")
        monkeypatch.setenv("DASHSCOPE_API_KEY", "")
        monkeypatch.setenv("LLM_API_KEY", "")
        with pytest.raises(RuntimeError):
            create_llm_client(
                Settings(
                    llm_api_key="",
                    zhipu_api_key="",
                    glm_api_key="",
                    dashscope_api_key="",
                    _env_file=None,
                )
            )

        assert dummy not in log_buf.getvalue()
    finally:
        root_logger.removeHandler(handler)


def test_gate2_reject_with_edited_markdown_clears_stale_human_edit(
    repo: FactoryRepository,
    settings: Settings,
) -> None:
    def handler(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        is_d4 = bool(tools and any(t.get("function", {}).get("name") == "query_complaints_inspection" for t in tools))
        if not is_d4:
            return LLMResponse(
                content=json.dumps(
                    {
                        "permanent_actions": ["更换MOLD-301 3#腔顶针"],
                        "detection_upgrades": ["全模腔巡检"],
                        "read_across_tasks": [{"part_no": "SENS-HSG-302", "action": "横向排查"}],
                        "pfmea_updates": ["更新PFMEA"],
                    },
                    ensure_ascii=False,
                )
            )
        if not any(m.get("role") == "tool" for m in messages):
            return LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(id="1", name="query_complaints_inspection", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="2", name="query_production_and_ecn", arguments={"batch_id": "WO-260410-A"}),
                    ToolCallRequest(id="3", name="query_maintenance_logs", arguments={"asset_id": "MOLD-301"}),
                    ToolCallRequest(id="4", name="query_iqc_materials", arguments={"material_lot_id": "PA66-260402-A1"}),
                    ToolCallRequest(id="5", name="search_historical_8d_and_sisters", arguments={"part_no": "SENS-HSG-301"}),
                ],
            )
        sub = _valid_case01_sub().model_dump()
        if "补充ECN核查" in json.dumps(messages, ensure_ascii=False):
            sub["occurrence_causes"][0]["summary"] = "MOLD-301 3#腔顶针拉毛（已复核ECN排除）"
        return LLMResponse(content="", tool_calls=[ToolCallRequest(id="sub", name="submit_d4_investigation", arguments=sub)])

    sm = Quality8DStateMachine(repo=repo, llm=ScriptedLLMClient(handler=handler), settings=settings)
    run = sm.start_run("CMP-2026-001")
    run = sm.approve_gate1(run.run_id, approved=True)
    assert run.state == RunState.GATE2_D4

    run = sm.approve_gate2(
        run.run_id,
        approved=False,
        rejection_reason="补充ECN核查",
        edited_report_markdown="STALE DRAFT",
    )
    assert run.state == RunState.GATE2_D4
    assert run.human_edited_markdown is None
    assert "STALE DRAFT" not in run.report_markdown
    assert "已复核ECN排除" in run.report_markdown

    run = sm.approve_gate2(run.run_id, approved=True, edited_report_markdown=None)
    assert run.state == RunState.GATE3_CLOSE
    assert run.human_edited_markdown is None

    run = sm.approve_gate3(run.run_id, verified_by_human=True, edited_report_markdown=None)
    assert run.state == RunState.CLOSED
    assert run.human_edited_markdown is None
    assert run.memory_written_case_id == "8D-CMP-2026-001"
    assert "8D-CMP-2026-001" in run.report_markdown
    assert "已由人工在 Gate 3 签发结案" in run.report_markdown
    assert "尚未完成 Gate 3 人工签发" not in run.report_markdown

