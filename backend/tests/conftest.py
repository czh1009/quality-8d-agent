"""Shared black-box pytest fixtures for quality-8d-agent offline test suite."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterator

import pytest

from quality_8d_agent.config import Settings
from quality_8d_agent.db.repository import FactoryRepository
from quality_8d_agent.db.seed import seed_database
from quality_8d_agent.engine.verifier import DeterministicVerifier
from quality_8d_agent.tools.registry import ToolRegistry


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Return an isolated temporary SQLite file path."""
    return tmp_path / "test_quality_8d.db"


@pytest.fixture
def db_conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Create and seed a fresh temporary SQLite database per test."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    seed_database(conn, reset=True)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def repo(db_conn: sqlite3.Connection) -> FactoryRepository:
    """FactoryRepository backed by the seeded temporary SQLite DB."""
    return FactoryRepository(db_conn)


@pytest.fixture
def settings(db_path: Path) -> Settings:
    """Offline Settings bound to the temporary SQLite DB."""
    return Settings(
        llm_api_key="",
        zhipu_api_key="",
        glm_api_key="",
        dashscope_api_key="",
        enable_embeddings=False,
        db_path=str(db_path),
        max_steps=10,
        max_repairs=2,
        _env_file=None,
    )


@pytest.fixture
def registry(repo: FactoryRepository) -> ToolRegistry:
    """Read-only CAP-03 tool registry."""
    return ToolRegistry(repo)


@pytest.fixture
def verifier(repo: FactoryRepository) -> DeterministicVerifier:
    """Deterministic CAP-04 verifier."""
    return DeterministicVerifier(repo)
