"""Read-only factory queries, hybrid retrieval, and checkpoint persistence."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from ..models import CaseRunRecord, RunEvent, utc_now_iso
from .schema import configure_sqlite_connection


SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("开裂", "脆裂", "微裂纹", "裂纹", "断裂", "脆断", "破损"),
    ("漏气", "气密", "泄漏", "渗漏", "气密性", "密封"),
    ("发白", "应力发白", "熔接痕", "外观"),
    ("含水率", "受潮", "烘料", "干燥"),
    ("毛刺", "拉丝", "镀层"),
    ("顶针", "拉毛", "啃伤", "模腔"),
    ("超期", "校准", "老化", "治具"),
    ("扭矩", "拧紧", "紧固", "打螺丝", "装配"),
    ("巡检", "抽检", "出货", "漏检", "全检"),
)


def _expand_terms(query: str) -> list[str]:
    """Expand Chinese query into unigrams, bigrams, hyphenated IDs, and domain synonym tokens."""
    query_lower = query.lower()
    hyphenated_tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", query_lower)
    cleaned = re.sub(r"[\s,，。；;、()（）\[\]:：/\\\-_]+", " ", query_lower).strip()
    if not cleaned and not hyphenated_tokens:
        return []
    tokens: list[str] = list(hyphenated_tokens)
    for chunk in cleaned.split():
        tokens.append(chunk)
        cjk_runs = re.findall(r"[\u4e00-\u9fff]+", chunk)
        for run in cjk_runs:
            if len(run) == 1:
                tokens.append(run)
            else:
                for i in range(len(run) - 1):
                    tokens.append(run[i : i + 2])
                for ch in run:
                    tokens.append(ch)
    expanded = set(tokens)
    for group in SYNONYM_GROUPS:
        if any(term in query for term in group):
            for term in group:
                expanded.add(term.lower())
                if len(term) >= 2:
                    for i in range(len(term) - 1):
                        expanded.add(term[i : i + 2])
    return sorted(expanded)


def _bm25_like_score(query: str, text: str) -> float:
    """Compute lightweight in-process lexical + Chinese bigram relevance score."""
    terms = _expand_terms(query)
    if not terms:
        return 1.0
    doc_lower = text.lower()
    if query.strip().lower() in doc_lower:
        return 10.0
    score = 0.0
    doc_counts = Counter(
        [doc_lower[i : i + 2] for i in range(max(0, len(doc_lower) - 1))]
        + list(doc_lower)
    )
    for term in terms:
        if len(term) >= 2 and term in doc_lower:
            score += 2.0
        elif term in doc_counts:
            tf = doc_counts[term]
            score += (tf * 1.5) / (tf + 0.5)
    return score / math.sqrt(max(len(terms), 1))


class FactoryRepository:
    """SQLite repository enforcing read-only factory data access and gated memory write-back."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        embedding_client: Any = None,
        lock: threading.RLock | None = None,
    ) -> None:
        configure_sqlite_connection(conn)
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self.embedding_client = embedding_client
        self._lock = lock or threading.RLock()

    @classmethod
    def from_db_path(
        cls,
        db_path: str | Path,
        embedding_client: Any = None,
        lock: threading.RLock | None = None,
    ) -> FactoryRepository:
        """Create a thread-safe repository from a SQLite file path."""
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        return cls(conn=conn, embedding_client=embedding_client, lock=lock)

    # ------------------------------------------------------------------
    # DS-01 ~ DS-05 Read-Only Queries
    # ------------------------------------------------------------------
    def query_complaints_inspection(
        self,
        complaint_id: str | None = None,
        batch_id: str | None = None,
        part_no: str | None = None,
        record_type: str | None = None,
        before_time: str | None = None,
        after_time: str | None = None,
        keyword: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if complaint_id:
            clauses.append("record_id = ?")
            params.append(complaint_id.strip())
        if batch_id:
            clauses.append("batch_id = ?")
            params.append(batch_id.strip())
        if part_no:
            clauses.append("part_no = ?")
            params.append(part_no.strip())
        if record_type:
            clauses.append("record_type = ?")
            params.append(record_type.strip().upper())
        if before_time:
            clauses.append("event_timestamp <= ?")
            params.append(before_time.strip())
        if after_time:
            clauses.append("event_timestamp >= ?")
            params.append(after_time.strip())

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = [
                dict(r)
                for r in self.conn.execute(
                    f"SELECT * FROM complaints_inspection {where} ORDER BY event_timestamp DESC",
                    params,
                ).fetchall()
            ]
        return self._rank_rows(rows, keyword, ("defect_symptom_note", "inspected_cavities", "part_no"), limit)

    def query_production_and_ecn(
        self,
        batch_id: str | None = None,
        part_no: str | None = None,
        machine_id: str | None = None,
        doc_type: str | None = None,
        mold_id: str | None = None,
        material_lot_id: str | None = None,
        before_time: str | None = None,
        after_time: str | None = None,
        keyword: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if batch_id:
            clauses.append("(batch_id = ? OR doc_id = ?)")
            params.extend([batch_id.strip(), batch_id.strip()])
        if part_no:
            p = part_no.strip()
            clauses.append("(part_no = ? OR (doc_type = 'ECN' AND process_param_note LIKE ?))")
            params.extend([p, f"%{p}%"])
        if machine_id:
            clauses.append("machine_id = ?")
            params.append(machine_id.strip())
        if doc_type:
            clauses.append("doc_type = ?")
            params.append(doc_type.strip().upper())
        if mold_id:
            clauses.append("mold_id = ?")
            params.append(mold_id.strip())
        if material_lot_id:
            clauses.append("material_lot_id = ?")
            params.append(material_lot_id.strip())
        if before_time:
            clauses.append("prod_start_time <= ?")
            params.append(before_time.strip())
        if after_time:
            clauses.append("prod_end_time >= ?")
            params.append(after_time.strip())

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = [
                dict(r)
                for r in self.conn.execute(
                    f"SELECT * FROM production_ecn {where} ORDER BY prod_start_time DESC",
                    params,
                ).fetchall()
            ]
        return self._rank_rows(rows, keyword, ("process_param_note", "part_no", "material_lot_id", "mold_id"), limit)

    def query_maintenance_logs(
        self,
        asset_id: str | None = None,
        asset_type: str | None = None,
        mold_cavity: str | None = None,
        before_time: str | None = None,
        after_time: str | None = None,
        keyword: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if asset_id:
            clauses.append("asset_id = ?")
            params.append(asset_id.strip())
        if asset_type:
            clauses.append("asset_type = ?")
            params.append(asset_type.strip().upper())
        if mold_cavity:
            clauses.append("mold_cavity = ?")
            params.append(mold_cavity.strip())
        if before_time:
            clauses.append("event_timestamp <= ?")
            params.append(before_time.strip())
        if after_time:
            clauses.append("event_timestamp >= ?")
            params.append(after_time.strip())

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = [
                dict(r)
                for r in self.conn.execute(
                    f"SELECT * FROM maintenance_logs {where} ORDER BY event_timestamp DESC",
                    params,
                ).fetchall()
            ]
        return self._rank_rows(rows, keyword, ("technician_note", "asset_id", "mold_cavity"), limit)

    def query_iqc_materials(
        self,
        material_lot_id: str | None = None,
        supplier_name: str | None = None,
        material_spec: str | None = None,
        keyword: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if material_lot_id:
            clauses.append("material_lot_id = ?")
            params.append(material_lot_id.strip())
        if supplier_name:
            clauses.append("supplier_name LIKE ?")
            params.append(f"%{supplier_name.strip()}%")
        if material_spec:
            clauses.append("material_spec LIKE ?")
            params.append(f"%{material_spec.strip()}%")

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = [
                dict(r)
                for r in self.conn.execute(
                    f"SELECT * FROM iqc_materials {where} ORDER BY event_timestamp DESC",
                    params,
                ).fetchall()
            ]
        return self._rank_rows(rows, keyword, ("inspector_note", "measured_value", "material_spec"), limit)

    def search_historical_8d_and_sisters(
        self,
        part_no: str | None = None,
        symptom_query: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search verified_by_human=1 historical 8D cases and sister parts sharing processes."""
        with self._lock:
            rows = [
                dict(r)
                for r in self.conn.execute(
                    "SELECT * FROM historical_8d_archive WHERE verified_by_human = 1 ORDER BY closed_timestamp DESC"
                ).fetchall()
            ]
            sister_parts: set[str] = set()
            if part_no:
                p = part_no.strip()
                for r in rows:
                    shared = [s.strip() for s in r.get("shared_process_parts", "").split(",") if s.strip()]
                    if r["part_no"] == p:
                        sister_parts.update(shared)
                    elif p in shared:
                        sister_parts.add(r["part_no"])
                        sister_parts.update(s for s in shared if s != p)
                # Also inspect DS-02 ECN cross-part references
                ecn_rows = self.query_production_and_ecn(part_no=p, doc_type="ECN", limit=20)
                for ecn in ecn_rows:
                    for token in re.findall(r"[A-Z]{3,5}-[A-Z0-9]{2,4}-[0-9]{3}", ecn.get("process_param_note", "")):
                        if token != p:
                            sister_parts.add(token)

        vec_q: list[float] | None = None
        if self.embedding_client is not None and symptom_query and symptom_query.strip():
            vec_q = self._safe_embed(symptom_query.strip())

        scored: list[tuple[float, str, dict[str, Any]]] = []
        for idx, r in enumerate(rows):
            blob = " ".join([
                r.get("part_no", ""),
                r.get("shared_process_parts", ""),
                r.get("symptom_summary", ""),
                r.get("occurrence_root_cause", ""),
                r.get("escape_root_cause", ""),
            ])
            lexical = _bm25_like_score(symptom_query or "", blob)
            if part_no and (part_no.strip().lower() in blob.lower()):
                lexical += 3.0
            # Recency boost so newly verified write-backs (e.g. 8D-CMP-2026-002) rank above older cases
            lexical += 0.5 / (idx + 1)
            if vec_q:
                lexical += self._optional_embedding_bonus_from_vec(vec_q, blob)
            scored.append((lexical, r.get("closed_timestamp", ""), r))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        matches = [item[2] for item in scored[:limit]]
        return {
            "verified_cases": matches,
            "sister_parts": sorted(sister_parts),
        }

    def get_record_by_id(self, source_id: str, record_id: str) -> dict[str, Any] | None:
        """Exact primary-key lookup across DS-01~DS-05 for CAP-04 verification and UI preview."""
        mapping = {
            "DS-01": ("complaints_inspection", "record_id"),
            "DS-02": ("production_ecn", "doc_id"),
            "DS-03": ("maintenance_logs", "log_id"),
            "DS-04": ("iqc_materials", "iqc_id"),
            "DS-05": ("historical_8d_archive", "case_id"),
        }
        entry = mapping.get(source_id)
        if not entry:
            return None
        table, pk_col = entry
        with self._lock:
            row = self.conn.execute(
                f"SELECT * FROM {table} WHERE {pk_col} = ?",
                (record_id.strip(),),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        if source_id == "DS-05" and not bool(result.get("verified_by_human")):
            return None
        return result

    def list_complaints(self) -> list[dict[str, Any]]:
        """List all external complaints in DS-01."""
        with self._lock:
            return [
                dict(r)
                for r in self.conn.execute(
                    "SELECT * FROM complaints_inspection WHERE record_type = 'COMPLAINT' ORDER BY record_id ASC"
                ).fetchall()
            ]

    # ------------------------------------------------------------------
    # Gated CAP-06 Memory Write-Back
    # ------------------------------------------------------------------
    def write_verified_8d_memory(
        self,
        case_id: str,
        part_no: str,
        shared_process_parts: list[str],
        symptom_summary: str,
        occurrence_root_cause: str,
        escape_root_cause: str,
        verified_by_human: bool,
    ) -> str:
        """Persist closed 8D lessons to DS-05 ONLY when verified_by_human is True."""
        if not verified_by_human:
            raise PermissionError("Refusing to write unverified 8D conclusion to DS-05 historical memory.")
        now = utc_now_iso()
        shared_str = ",".join(sorted(set(p.strip() for p in shared_process_parts if p.strip())))
        with self._lock:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO historical_8d_archive
                (case_id, part_no, shared_process_parts, symptom_summary, occurrence_root_cause, escape_root_cause, verified_by_human, closed_timestamp)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    case_id,
                    part_no,
                    shared_str,
                    symptom_summary,
                    occurrence_root_cause,
                    escape_root_cause,
                    now,
                ),
            )
            self.conn.commit()
        return case_id

    # ------------------------------------------------------------------
    # State Machine Checkpoint & Event Log Persistence
    # ------------------------------------------------------------------
    def save_run(self, run: CaseRunRecord) -> None:
        run.updated_at = utc_now_iso()
        with self._lock:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO agent_runs
                (run_id, complaint_id, state, guardrails_enabled, snapshot_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.complaint_id,
                    run.state.value,
                    1 if run.guardrails_enabled else 0,
                    run.model_dump_json(),
                    run.created_at,
                    run.updated_at,
                ),
            )
            self.conn.commit()

    def get_run(self, run_id: str) -> CaseRunRecord | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT snapshot_json FROM agent_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if not row:
            return None
        return CaseRunRecord.model_validate_json(row["snapshot_json"])

    def list_runs(self, limit: int = 50) -> list[CaseRunRecord]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT snapshot_json FROM agent_runs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [CaseRunRecord.model_validate_json(r["snapshot_json"]) for r in rows]

    def append_event(self, event: RunEvent) -> RunEvent:
        with self._lock:
            cur = self.conn.execute(
                """
                INSERT INTO run_events (run_id, step_no, event_type, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    event.run_id,
                    event.step_no,
                    event.event_type,
                    json.dumps(event.payload, ensure_ascii=False),
                    event.created_at,
                ),
            )
            self.conn.commit()
            event.event_id = int(cur.lastrowid)
        return event

    def list_events(self, run_id: str, after_event_id: int = 0) -> list[RunEvent]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT event_id, run_id, step_no, event_type, payload_json, created_at
                FROM run_events
                WHERE run_id = ? AND event_id > ?
                ORDER BY event_id ASC
                """,
                (run_id, after_event_id),
            ).fetchall()
        return [
            RunEvent(
                event_id=int(r["event_id"]),
                run_id=r["run_id"],
                step_no=int(r["step_no"]),
                event_type=r["event_type"],
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Internal Ranking Helpers
    # ------------------------------------------------------------------
    def _rank_rows(
        self,
        rows: list[dict[str, Any]],
        keyword: str | None,
        fields: tuple[str, ...],
        limit: int,
    ) -> list[dict[str, Any]]:
        if not keyword or not keyword.strip():
            return rows[:limit]
        q = keyword.strip()
        vec_q: list[float] | None = None
        if self.embedding_client is not None:
            vec_q = self._safe_embed(q)

        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            blob = " ".join(str(r.get(f, "")) for f in fields)
            s = _bm25_like_score(q, blob)
            if vec_q:
                s += self._optional_embedding_bonus_from_vec(vec_q, blob)
            scored.append((s, r))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:limit]]

    def _safe_embed(self, text: str) -> list[float]:
        try:
            vec = self.embedding_client.embed(text)
            return list(vec) if vec else []
        except Exception:
            return []

    def _optional_embedding_bonus_from_vec(self, vec_q: list[float], text: str) -> float:
        try:
            vec_d = self.embedding_client.embed(text)
            if not vec_q or not vec_d or len(vec_q) != len(vec_d):
                return 0.0
            dot = sum(a * b for a, b in zip(vec_q, vec_d))
            nq = math.sqrt(sum(a * a for a in vec_q))
            nd = math.sqrt(sum(b * b for b in vec_d))
            if nq == 0 or nd == 0:
                return 0.0
            return max(0.0, (dot / (nq * nd)) * 3.0)
        except Exception:
            return 0.0

    def _optional_embedding_bonus(self, query: str, text: str) -> float:
        vec_q = self._safe_embed(query)
        if not vec_q:
            return 0.0
        return self._optional_embedding_bonus_from_vec(vec_q, text)
