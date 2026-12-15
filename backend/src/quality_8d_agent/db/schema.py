"""SQLite schema definitions for the 5 factory data sources and run persistence."""

from __future__ import annotations

import sqlite3


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS complaints_inspection (
    record_id TEXT PRIMARY KEY,
    record_type TEXT NOT NULL,
    part_no TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    defect_qty INTEGER NOT NULL DEFAULT 0,
    sample_size INTEGER NOT NULL DEFAULT 0,
    inspected_cavities TEXT NOT NULL DEFAULT 'N/A',
    defect_symptom_note TEXT NOT NULL,
    event_timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS production_ecn (
    doc_id TEXT PRIMARY KEY,
    doc_type TEXT NOT NULL,
    part_no TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    mold_id TEXT NOT NULL,
    material_lot_id TEXT NOT NULL,
    shift TEXT NOT NULL,
    prod_start_time TEXT NOT NULL,
    prod_end_time TEXT NOT NULL,
    process_param_note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_logs (
    log_id TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    mold_cavity TEXT NOT NULL DEFAULT 'N/A',
    action_type TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    technician_note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS iqc_materials (
    iqc_id TEXT PRIMARY KEY,
    material_lot_id TEXT NOT NULL,
    supplier_name TEXT NOT NULL,
    material_spec TEXT NOT NULL,
    measured_value TEXT NOT NULL,
    spec_limit TEXT NOT NULL,
    iqc_result TEXT NOT NULL,
    inspector_note TEXT NOT NULL,
    event_timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_8d_archive (
    case_id TEXT PRIMARY KEY,
    part_no TEXT NOT NULL,
    shared_process_parts TEXT NOT NULL DEFAULT '',
    symptom_summary TEXT NOT NULL,
    occurrence_root_cause TEXT NOT NULL,
    escape_root_cause TEXT NOT NULL,
    verified_by_human INTEGER NOT NULL DEFAULT 0,
    closed_timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    complaint_id TEXT NOT NULL,
    state TEXT NOT NULL,
    guardrails_enabled INTEGER NOT NULL DEFAULT 1,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    step_no INTEGER NOT NULL DEFAULT 0,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ci_batch ON complaints_inspection(batch_id);
CREATE INDEX IF NOT EXISTS idx_ci_part ON complaints_inspection(part_no);
CREATE INDEX IF NOT EXISTS idx_pe_batch ON production_ecn(batch_id);
CREATE INDEX IF NOT EXISTS idx_pe_part ON production_ecn(part_no);
CREATE INDEX IF NOT EXISTS idx_ml_asset ON maintenance_logs(asset_id);
CREATE INDEX IF NOT EXISTS idx_iqc_lot ON iqc_materials(material_lot_id);
CREATE INDEX IF NOT EXISTS idx_events_run ON run_events(run_id, event_id);
"""


def configure_sqlite_connection(conn: sqlite3.Connection) -> None:
    """Enable foreign keys, busy timeout, and WAL concurrency mode when supported."""
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    row = conn.execute("PRAGMA journal_mode = WAL").fetchone()
    mode = str(row[0]).lower() if row and len(row) > 0 else ""
    if mode == "wal":
        conn.execute("PRAGMA synchronous = NORMAL")


def init_schema(conn: sqlite3.Connection, reset: bool = False) -> None:
    """Create tables and indexes, optionally wiping existing tables first."""
    configure_sqlite_connection(conn)
    if reset:
        conn.executescript(
            """
            DROP TABLE IF EXISTS run_events;
            DROP TABLE IF EXISTS agent_runs;
            DROP TABLE IF EXISTS historical_8d_archive;
            DROP TABLE IF EXISTS iqc_materials;
            DROP TABLE IF EXISTS maintenance_logs;
            DROP TABLE IF EXISTS production_ecn;
            DROP TABLE IF EXISTS complaints_inspection;
            """
        )
    conn.executescript(SCHEMA_SQL)
    conn.commit()
