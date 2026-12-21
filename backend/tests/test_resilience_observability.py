"""Tests for F-14 resilience (WAL, exponential backoff, crash-safe rollback) and observability."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from quality_8d_agent.api.app import create_app
from quality_8d_agent.config import Settings
from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.db.seed import seed_database
from quality_8d_agent.engine.state_machine import (
    InvestigationExecutionError,
    Quality8DStateMachine,
)
from quality_8d_agent.eval.benchmark import build_offline_case_script
from quality_8d_agent.eval.runner import run_eval
from quality_8d_agent.llm.client import (
    LLMResponse,
    OpenAICompatibleClient,
    ScriptedLLMClient,
    ToolCallRequest,
)
from quality_8d_agent.models import RunState


def test_sqlite_wal_mode_enabled_on_file_db(tmp_path: Path) -> None:
    db_file = tmp_path / "wal_check.db"
    conn = sqlite3.connect(str(db_file), check_same_thread=False)
    try:
        seed_database(conn, reset=True)
        mode_row = conn.execute("PRAGMA journal_mode").fetchone()
        fk_row = conn.execute("PRAGMA foreign_keys").fetchone()
        assert mode_row is not None and str(mode_row[0]).lower() == "wal"
        assert fk_row is not None and int(fk_row[0]) == 1
    finally:
        conn.close()


def test_openai_client_exponential_backoff_retries_transient_and_skips_billing_error() -> None:
    delays: list[float] = []
    client = OpenAICompatibleClient(
        api_key="dummy-secret-token-xyz",
        max_retries=2,
        retry_base_delay=1.0,
        sleep_fn=delays.append,
    )

    attempts = 0
    dummy_req = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    dummy_resp = httpx.Response(429, request=dummy_req)

    def flaky_create(**_kwargs: Any) -> Any:
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise openai.RateLimitError(
                "rate limit hit", response=dummy_resp, body={"error": "rate_limit"}
            )
        return SimpleNamespace(
            model="glm-test",
            usage=SimpleNamespace(prompt_tokens=120, completion_tokens=45, total_tokens=165),
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"ok": true}', tool_calls=None)
                )
            ],
        )

    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=flaky_create))
    )

    res = client.chat(messages=[{"role": "user", "content": "hi"}])
    assert attempts == 3
    assert len(delays) == 2
    assert delays[0] >= 1.0 and delays[0] <= 1.25
    assert delays[1] >= 2.0 and delays[1] <= 2.25
    assert res.usage == {"prompt_tokens": 120, "completion_tokens": 45, "total_tokens": 165}
    assert res.latency_ms >= 0

    # Billing / quota errors must fail fast with 0 retries and redact key if echoed
    billing_delays: list[float] = []
    client_billing = OpenAICompatibleClient(
        api_key="dummy-secret-token-xyz",
        max_retries=2,
        retry_base_delay=1.0,
        sleep_fn=billing_delays.append,
    )
    billing_attempts = 0

    def billing_create(**_kwargs: Any) -> Any:
        nonlocal billing_attempts
        billing_attempts += 1
        raise RuntimeError("HTTP 429 余额不足 key=dummy-secret-token-xyz")

    client_billing._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=billing_create))
    )

    with pytest.raises(RuntimeError) as exc_info:
        client_billing.chat(messages=[{"role": "user", "content": "hi"}])
    assert billing_attempts == 1
    assert billing_delays == []
    assert "dummy-secret-token-xyz" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_state_machine_crash_safe_rollback_and_recovery_across_all_gates(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "rollback.db"
    conn = sqlite3.connect(str(db_file), check_same_thread=False)
    try:
        seed_database(conn, reset=True)
        repo = FactoryRepository(conn=conn)
        settings = Settings(db_path=str(db_file), zhipu_api_key="secret-rollback-key")

        # 1. Fail on Gate 1 -> D4_INVESTIGATE must roll back to GATE1_D3 & emit ERROR event
        def failing_handler(_msgs: Any, _tools: Any) -> LLMResponse:
            raise ConnectionError("network drop containing secret-rollback-key")

        failing_llm = ScriptedLLMClient(handler=failing_handler)
        sm_fail = Quality8DStateMachine(repo=repo, llm=failing_llm, settings=settings)

        run = sm_fail.start_run("CMP-2026-001", guardrails_enabled=True)
        assert run.state == RunState.GATE1_D3

        with pytest.raises(InvestigationExecutionError) as exc1:
            sm_fail.approve_gate1(run.run_id, approved=True, note="retryable gate1")
        assert "secret-rollback-key" not in str(exc1.value)
        assert "[REDACTED]" in str(exc1.value)

        persisted_after_g1_fail = repo.get_run(run.run_id)
        assert persisted_after_g1_fail is not None
        assert persisted_after_g1_fail.state == RunState.GATE1_D3
        assert persisted_after_g1_fail.last_error is not None
        assert "[REDACTED]" in persisted_after_g1_fail.last_error

        events = repo.list_events(run.run_id)
        assert any(
            ev.event_type == "ERROR" and ev.payload.get("rollback_to") == "GATE1_D3"
            for ev in events
        )

        # Retry Gate 1 with healthy LLM -> succeeds cleanly and clears last_error
        healthy_script = build_offline_case_script("CASE-01", guardrails_enabled=True)
        sm_ok = Quality8DStateMachine(
            repo=repo,
            llm=ScriptedLLMClient(script=healthy_script),
            settings=settings,
        )
        recovered = sm_ok.approve_gate1(run.run_id, approved=True, note="recovered")
        assert recovered.state == RunState.GATE2_D4
        assert recovered.last_error is None

        # 2. Fail on Gate 2 reject -> rolls back safely to GATE2_D4
        with pytest.raises(InvestigationExecutionError):
            sm_fail.approve_gate2(run.run_id, approved=False, rejection_reason="recheck")
        persisted_g2 = repo.get_run(run.run_id)
        assert persisted_g2 is not None
        assert persisted_g2.state == RunState.GATE2_D4

        # 3. Fail on NEED_INFO resume -> rolls back safely to NEED_INFO
        c4 = sm_fail.start_run("CMP-2026-004", guardrails_enabled=True)
        sm_c4_ok = Quality8DStateMachine(
            repo=repo,
            llm=ScriptedLLMClient(script=build_offline_case_script("CASE-04", True)),
            settings=settings,
        )
        c4 = sm_c4_ok.approve_gate1(c4.run_id, approved=True)
        assert c4.state == RunState.NEED_INFO

        with pytest.raises(InvestigationExecutionError):
            sm_fail.submit_offline_evidence(
                c4.run_id,
                department="注塑车间",
                source_note="手调记录",
                record_ref="LOG-01",
            )
        persisted_c4 = repo.get_run(c4.run_id)
        assert persisted_c4 is not None
        assert persisted_c4.state == RunState.NEED_INFO
        assert len(persisted_c4.offline_evidence_notes) == 1
    finally:
        conn.close()


def test_api_returns_502_records_error_event_and_recovers_on_retry(tmp_path: Path) -> None:
    calls = 0

    def intermittent_handler(messages: list[dict[str, Any]], tools: Any) -> LLMResponse:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("upstream timeout on attempt 1")
        has_tool_results = any(m.get("role") == "tool" for m in messages)
        script = build_offline_case_script("CASE-01", True)
        turn = script[1] if has_tool_results else script[0]
        assert isinstance(turn, LLMResponse)
        return LLMResponse(
            content=turn.content,
            tool_calls=list(turn.tool_calls),
            model="flaky-model",
            usage={"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            latency_ms=12,
        )

    settings = Settings(db_path=str(tmp_path / "api_recovery.db"), llm_api_key="")
    app = create_app(
        settings=settings, llm_client=ScriptedLLMClient(handler=intermittent_handler)
    )
    client = TestClient(app)

    created = client.post(
        "/api/runs", json={"complaint_id": "CMP-2026-001", "guardrails_enabled": True}
    )
    assert created.status_code == 201
    run_id = created.json()["run_id"]

    # First Gate 1 call hits upstream failure -> HTTP 502 + rolled back to GATE1_D3
    failed_g1 = client.post(f"/api/runs/{run_id}/gate1", json={"approved": True})
    assert failed_g1.status_code == 502

    run_after_fail = client.get(f"/api/runs/{run_id}").json()
    assert run_after_fail["state"] == "GATE1_D3"
    assert "upstream timeout" in (run_after_fail["last_error"] or "")

    events_after_fail = client.get(f"/api/runs/{run_id}/events").json()["events"]
    assert any(ev["event_type"] == "ERROR" for ev in events_after_fail)

    # Retrying Gate 1 succeeds without recreating run
    ok_g1 = client.post(f"/api/runs/{run_id}/gate1", json={"approved": True})
    assert ok_g1.status_code == 200
    body = ok_g1.json()
    assert body["state"] == "GATE2_D4"
    assert body["last_error"] is None
    assert body["llm_calls"] == 2
    assert body["total_tokens"] == 280
    assert body["total_latency_ms"] >= 24


def test_planner_and_eval_accumulate_tokens_and_latency(
    settings: Settings, tmp_path: Path
) -> None:
    def metered_factory(case_id: str, guardrails: bool) -> ScriptedLLMClient:
        raw_script = build_offline_case_script(case_id, guardrails)
        metered_script: list[LLMResponse] = []
        for idx, item in enumerate(raw_script):
            assert isinstance(item, LLMResponse)
            metered_script.append(
                LLMResponse(
                    content=item.content,
                    tool_calls=list(item.tool_calls),
                    model="metered-script",
                    usage={
                        "prompt_tokens": 200 + idx * 50,
                        "completion_tokens": 60,
                        "total_tokens": 260 + idx * 50,
                    },
                    latency_ms=15,
                )
            )
        # Provide fallback turns for Gate 2 D5-D7 synthesis if invoked
        metered_script.append(LLMResponse(content="", model="metered-script", latency_ms=5))
        return ScriptedLLMClient(script=metered_script)

    out_path = tmp_path / "metered_eval.json"
    report, _ = run_eval(
        mode="ablation",
        live=False,
        settings=settings,
        output_path=out_path,
        llm_factory=metered_factory,
    )
    full_arm = report["arms"]["full"]
    assert full_arm["summary"]["avg_tokens"] > 0
    assert full_arm["summary"]["avg_latency_ms"] >= 30.0
    for case in full_arm["per_case"]:
        assert case["llm_calls"] == 2
        assert case["total_tokens"] == 260 + 310
        assert case["total_latency_ms"] == 30


def test_openai_client_disables_sdk_hidden_retries_and_forwards_reasoning_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    init_kwargs: list[dict[str, Any]] = []

    class FakeOpenAI:
        def __init__(self, **kwargs: Any) -> None:
            init_kwargs.append(kwargs)
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )
            self.captured_calls: list[dict[str, Any]] = []

        def _create(self, **kwargs: Any) -> Any:
            self.captured_calls.append(kwargs)
            return SimpleNamespace(
                model="glm-test",
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="OK", tool_calls=None)
                    )
                ],
            )

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    # Default (empty reasoning_effort) omits the field and forces SDK max_retries=0
    c_default = OpenAICompatibleClient(api_key="dummy-key")
    assert init_kwargs[-1]["max_retries"] == 0
    c_default.chat(messages=[{"role": "user", "content": "hi"}])
    assert "reasoning_effort" not in c_default._client.captured_calls[-1]

    # Explicit reasoning_effort is forwarded
    c_low = OpenAICompatibleClient(api_key="dummy-key", reasoning_effort="low")
    assert init_kwargs[-1]["max_retries"] == 0
    c_low.chat(messages=[{"role": "user", "content": "hi"}])
    assert c_low._client.captured_calls[-1]["reasoning_effort"] == "low"
