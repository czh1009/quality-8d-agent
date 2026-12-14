"""Black-box tests for DS-01~DS-05 seeding, hybrid retrieval, and DS-05 isolation."""

from __future__ import annotations

import sqlite3

import pytest

from quality_8d_agent.config import Settings
from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.db.seed import get_table_counts, seed_database


def test_seed_counts_and_case_completeness(db_conn: sqlite3.Connection, repo: FactoryRepository) -> None:
    counts = get_table_counts(db_conn)
    assert counts["complaints_inspection"] >= 20
    assert counts["production_ecn"] >= 20
    assert counts["maintenance_logs"] >= 20
    assert counts["iqc_materials"] >= 15
    assert counts["historical_8d_archive"] >= 5
    # 5 benchmark cases (~30 case-specific rows) + >=60 background/noise records
    assert counts["total_factory_rows"] >= 90

    # Idempotency when reset=False
    counts_again = seed_database(db_conn, reset=False)
    assert counts_again == counts

    complaints = repo.list_complaints()
    complaint_ids = {c["record_id"] for c in complaints}
    assert {"CMP-2026-001", "CMP-2026-002", "CMP-2026-003", "CMP-2026-004", "CMP-2026-005"} <= complaint_ids


def test_ds05_unverified_draft_isolation(repo: FactoryRepository) -> None:
    # Direct lookup MUST hide verified_by_human=0 record
    assert repo.get_record_by_id("DS-05", "8D-2026-DRAFT-99") is None
    # Verified record MUST be retrievable
    verified = repo.get_record_by_id("DS-05", "8D-2025-089")
    assert verified is not None
    assert verified["case_id"] == "8D-2025-089"
    assert verified["verified_by_human"] == 1

    # Search MUST never return 8D-2026-DRAFT-99 even on exact part_no and symptom match
    res = repo.search_historical_8d_and_sisters(
        part_no="ECU-BRK-104",
        symptom_query="电控支架发白与熔接痕",
        limit=10,
    )
    returned_ids = {row["case_id"] for row in res["verified_cases"]}
    assert "8D-2026-DRAFT-99" not in returned_ids
    assert all(row["verified_by_human"] == 1 for row in res["verified_cases"])


def test_chinese_ngram_bm25_synonym_and_id_token_search(repo: FactoryRepository) -> None:
    # Torque / tightening synonym: "扭矩" matches "打螺丝紧固" / "螺丝拧紧"
    torque_hits = repo.query_complaints_inspection(part_no="CONN-HV-802", keyword="扭矩", limit=10)
    torque_ids = {r["record_id"] for r in torque_hits}
    assert "CMP-2026-002" in torque_ids or "OQC-20260405-019" in torque_ids

    # Fracture synonym: "开裂" matches "断裂"
    crack_hits = repo.query_complaints_inspection(part_no="SENS-HSG-301", keyword="开裂", limit=10)
    assert crack_hits[0]["record_id"] == "CMP-2026-001"

    # Leak synonym: "漏气" matches "渗漏" / "气密"
    leak_hits = repo.query_complaints_inspection(part_no="SEAL-PIN-509", keyword="漏气", limit=10)
    assert {r["record_id"] for r in leak_hits[:2]} & {"CMP-2026-003", "OQC-20260408-042"}

    # Moisture synonym: "受潮" / "干燥" matches "含水率"
    iqc_hits = repo.query_iqc_materials(material_lot_id="PA66-260328-B2", keyword="干燥", limit=5)
    assert iqc_hits and iqc_hits[0]["iqc_id"] == "IQC-2026-345"

    # Hyphenated ID token preserved during _expand_terms
    mnt_hits = repo.query_maintenance_logs(keyword="JIG-LEAK-02", limit=5)
    assert mnt_hits and mnt_hits[0]["log_id"] == "MNT-2026-112"


def test_query_production_and_ecn_filters(repo: FactoryRepository) -> None:
    by_mold = repo.query_production_and_ecn(mold_id="MOLD-301", limit=20)
    mold_doc_ids = {r["doc_id"] for r in by_mold}
    assert {"WO-260410-A", "WO-260411-A", "ECN-2026-021"} <= mold_doc_ids

    by_lot = repo.query_production_and_ecn(material_lot_id="PA66-260328-B2", limit=20)
    lot_doc_ids = {r["doc_id"] for r in by_lot}
    assert {"WO-260405-C", "WO-260406-C"} <= lot_doc_ids

    # Time window filters: before_time filters prod_start_time <= ?, after_time filters prod_end_time >= ?
    window = repo.query_production_and_ecn(
        mold_id="MOLD-301",
        before_time="2026-04-12 00:00:00",
        after_time="2026-04-10 00:00:00",
        limit=20,
    )
    window_ids = {r["doc_id"] for r in window}
    assert {"WO-260410-A", "WO-260411-A"} <= window_ids
    assert "ECN-2026-021" not in window_ids


def test_query_complaints_inspection_time_filters(repo: FactoryRepository) -> None:
    rows = repo.query_complaints_inspection(
        part_no="SENS-HSG-301",
        before_time="2026-04-11 00:00:00",
        after_time="2026-04-10 00:00:00",
        limit=20,
    )
    ids = {r["record_id"] for r in rows}
    assert "IPQC-20260410-088" in ids
    assert "CMP-2026-001" not in ids


class _CountingEmbeddingClient:
    """Fake EmbeddingClientProtocol verifying single-query embedding caching."""

    def __init__(self, should_fail: bool = False) -> None:
        self.calls: list[str] = []
        self.should_fail = should_fail

    def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        if self.should_fail:
            raise RuntimeError("Simulated DashScope embedding outage")
        if "含水率" in text or "干燥" in text:
            return [1.0, 0.0, 0.0]
        return [0.0, 1.0, 0.0]


def test_embedding_client_single_query_embed_and_fallback(db_conn: sqlite3.Connection) -> None:
    # Single-query embedding: embed(query) must be invoked once per search, NOT N times
    emb = _CountingEmbeddingClient(should_fail=False)
    repo_emb = FactoryRepository(db_conn, embedding_client=emb)

    query = "干燥"
    rows = repo_emb.query_iqc_materials(keyword=query, limit=10)
    assert len(rows) > 0
    query_calls = [c for c in emb.calls if c == query]
    assert len(query_calls) == 1

    emb.calls.clear()
    hist = repo_emb.search_historical_8d_and_sisters(part_no="CONN-HV-802", symptom_query="干燥", limit=5)
    assert len(hist["verified_cases"]) > 0
    assert len([c for c in emb.calls if c == "干燥"]) == 1

    # Fallback on embedding failure: must not raise and must still return lexical results
    failing_emb = _CountingEmbeddingClient(should_fail=True)
    repo_fail = FactoryRepository(db_conn, embedding_client=failing_emb)
    fallback_rows = repo_fail.query_iqc_materials(keyword="含水率", limit=5)
    assert len(fallback_rows) > 0


def test_write_verified_8d_memory_gate_and_settings_secret_safety(
    repo: FactoryRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(PermissionError):
        repo.write_verified_8d_memory(
            case_id="8D-UNVERIFIED-TEST",
            part_no="SENS-HSG-301",
            shared_process_parts=[],
            symptom_summary="未审核草稿",
            occurrence_root_cause="猜测",
            escape_root_cause="猜测",
            verified_by_human=False,
        )
    assert repo.get_record_by_id("DS-05", "8D-UNVERIFIED-TEST") is None

    written_id = repo.write_verified_8d_memory(
        case_id="8D-VERIFIED-TEST",
        part_no="SENS-HSG-301",
        shared_process_parts=["SENS-HSG-302"],
        symptom_summary="卡扣断裂测试",
        occurrence_root_cause="顶针拉毛",
        escape_root_cause="IPQC漏检3#腔",
        verified_by_human=True,
    )
    assert written_id == "8D-VERIFIED-TEST"
    fetched = repo.get_record_by_id("DS-05", "8D-VERIFIED-TEST")
    assert fetched is not None
    assert fetched["verified_by_human"] == 1

    # Verify Settings endpoint-aware API key routing and repr safety
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-secret-do-not-leak")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dash-secret-do-not-leak")
    s_glm = Settings(llm_api_key="", zhipu_api_key="", glm_api_key="", dashscope_api_key="", _env_file=None)
    assert s_glm.resolve_api_key() == "zhipu-secret-do-not-leak"
    assert "zhipu-secret-do-not-leak" not in repr(s_glm)

    # Even if DASHSCOPE_API_KEY exists, default GLM endpoint must NOT leak/misuse it
    monkeypatch.setenv("ZHIPU_API_KEY", "")
    monkeypatch.setenv("GLM_API_KEY", "")
    s_glm_missing = Settings(llm_api_key="", zhipu_api_key="", glm_api_key="", dashscope_api_key="", _env_file=None)
    assert s_glm_missing.resolve_api_key() == ""

    # DashScope endpoint selects DASHSCOPE_API_KEY
    s_dash = Settings(
        llm_api_key="",
        llm_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        dashscope_api_key="",
        _env_file=None,
    )
    assert s_dash.resolve_api_key() == "dash-secret-do-not-leak"
    assert "dash-secret-do-not-leak" not in repr(s_dash)
