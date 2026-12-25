"""Tests for the SQLite evidence store and its mutant_evidence table."""

from __future__ import annotations

import re
import sqlite3

import pytest

from mutagate.models import (
    MUTANT_EVIDENCE_COLUMNS,
    MUTANT_EVIDENCE_REQUIRED_COLUMNS,
    MutantEvidence,
)
from mutagate.store import (
    StoreError,
    ensure_schema,
    fetch_records,
    new_run_id,
    table_columns,
    utc_now_iso,
    write_records,
)


def make_record(run_id: str = "run-a", mutant_id: str = "m1", verdict: str = "SURVIVED") -> MutantEvidence:
    return MutantEvidence(
        run_id=run_id,
        mutant_id=mutant_id,
        file="app.py",
        line=2,
        col=19,
        operator_id="CMP_SWAP",
        original=">=",
        mutated=">",
        verdict=verdict,
        duration_ms=25,
        reason="test command exited with code 0",
        created_at="2026-12-18T00:00:00Z",
        stable_hash="b" * 64,
    )


def test_run_id_and_timestamp_formats() -> None:
    first, second = new_run_id(), new_run_id()
    assert re.fullmatch(r"[0-9a-f]{32}", first)
    assert first != second
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", utc_now_iso())


def test_schema_columns_match_dataclass_and_required_columns() -> None:
    assert table_columns_for_memory() == MUTANT_EVIDENCE_COLUMNS
    for required in MUTANT_EVIDENCE_REQUIRED_COLUMNS:
        assert required in MUTANT_EVIDENCE_COLUMNS


def table_columns_for_memory() -> tuple[str, ...]:
    conn = sqlite3.connect(":memory:")
    try:
        from mutagate.store import _ensure_schema

        _ensure_schema(conn)
        rows = conn.execute("PRAGMA table_info(mutant_evidence)").fetchall()
        return tuple(row[1] for row in rows)
    finally:
        conn.close()


def test_write_and_fetch_roundtrip_across_runs(tmp_path) -> None:
    db = tmp_path / "evidence.db"
    first = [
        make_record("run-a", "m1", "SURVIVED"),
        make_record("run-a", "m2", "KILLED"),
    ]
    write_records(db, first)
    assert db.is_file()
    assert table_columns(db) == MUTANT_EVIDENCE_COLUMNS

    with sqlite3.connect(db) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "mutant_evidence" in tables
        assert "idx_mutant_evidence_stable_hash" in indexes
        rows = conn.execute("SELECT * FROM mutant_evidence").fetchall()
    assert len(rows) == 2
    # Row length equals dataclass field count and column order matches.
    assert len(rows[0]) == len(MUTANT_EVIDENCE_COLUMNS)

    fetched = fetch_records(db)
    assert fetched == first
    assert all(isinstance(record, MutantEvidence) for record in fetched)
    assert fetch_records(db, run_id="run-a") == first
    assert fetch_records(db, run_id="missing") == []

    second = [make_record("run-b", "m1", "KILLED")]
    write_records(db, second)
    all_records = fetch_records(db)
    assert len(all_records) == 3
    assert fetch_records(db, run_id="run-b") == second
    assert fetch_records(db, run_id="run-a") == first


def test_empty_records_still_create_schema(tmp_path) -> None:
    db = tmp_path / "evidence.db"
    write_records(db, [])
    assert db.is_file()
    assert table_columns(db) == MUTANT_EVIDENCE_COLUMNS
    assert fetch_records(db) == []
    ensure_schema(db)


def test_store_errors_are_explicit(tmp_path) -> None:
    missing_parent = tmp_path / "nope" / "evidence.db"
    with pytest.raises(StoreError, match="database directory does not exist"):
        write_records(missing_parent, [])
    with pytest.raises(StoreError, match="evidence database not found"):
        fetch_records(tmp_path / "missing.db")
    with pytest.raises(StoreError, match="evidence database not found"):
        table_columns(tmp_path / "missing.db")

    incompatible = tmp_path / "old.db"
    with sqlite3.connect(incompatible) as conn:
        conn.execute("CREATE TABLE mutant_evidence (run_id TEXT, mutant_id TEXT)")
        conn.commit()
    with pytest.raises(StoreError, match="incompatible schema"):
        write_records(incompatible, [make_record()])
    with pytest.raises(StoreError, match="incompatible schema"):
        ensure_schema(incompatible)
