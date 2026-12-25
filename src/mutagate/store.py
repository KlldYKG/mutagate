"""SQLite evidence store: table ``mutant_evidence`` mirrors the ``MutantEvidence`` dataclass."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from .models import MUTANT_EVIDENCE_COLUMNS, MutantEvidence

TABLE_NAME = "mutant_evidence"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS mutant_evidence (
    run_id      TEXT    NOT NULL,
    mutant_id   TEXT    NOT NULL,
    file        TEXT    NOT NULL,
    line        INTEGER NOT NULL,
    col         INTEGER NOT NULL,
    operator_id TEXT    NOT NULL,
    original    TEXT    NOT NULL,
    mutated     TEXT    NOT NULL,
    verdict     TEXT    NOT NULL,
    duration_ms INTEGER NOT NULL,
    reason      TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    stable_hash TEXT    NOT NULL,
    PRIMARY KEY (run_id, mutant_id)
);
"""

INDEX_SQL = "CREATE INDEX IF NOT EXISTS idx_mutant_evidence_stable_hash ON mutant_evidence(stable_hash)"

_SELECT_COLUMNS = ", ".join(MUTANT_EVIDENCE_COLUMNS)


class StoreError(RuntimeError):
    """Raised when the evidence database cannot be read or written."""


def new_run_id() -> str:
    """Return a fresh UUID4 hex string (32 lowercase characters)."""
    return uuid.uuid4().hex


def utc_now_iso() -> str:
    """Return the current UTC timestamp as ``YYYY-MM-DDTHH:MM:SSZ``."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_columns(conn: sqlite3.Connection) -> None:
    rows = conn.execute(f"PRAGMA table_info({TABLE_NAME})").fetchall()
    actual = tuple(row[1] for row in rows)
    if actual != MUTANT_EVIDENCE_COLUMNS:
        raise StoreError("existing mutant_evidence table has an incompatible schema")


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    # Validate before creating the index so an older/incompatible mutant_evidence table
    # is reported as a schema mismatch rather than a missing-column error.
    _validate_columns(conn)
    conn.execute(INDEX_SQL)
    conn.commit()


def ensure_schema(path: Path) -> None:
    """Create the database/table if needed and verify the mutant_evidence columns."""
    db_path = Path(path)
    if not db_path.parent.exists():
        raise StoreError("database directory does not exist")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path))
        _ensure_schema(conn)
    except StoreError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise StoreError(f"failed to initialize evidence database: {type(exc).__name__}") from exc
    finally:
        if conn is not None:
            conn.close()


def write_records(path: Path, records: Sequence[MutantEvidence]) -> None:
    """Append records to ``mutant_evidence``; create the schema when missing."""
    db_path = Path(path)
    if not db_path.parent.exists():
        raise StoreError("database directory does not exist")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path))
        _ensure_schema(conn)
        if records:
            columns = ", ".join(MUTANT_EVIDENCE_COLUMNS)
            placeholders = ", ".join("?" for _ in MUTANT_EVIDENCE_COLUMNS)
            conn.executemany(
                f"INSERT INTO {TABLE_NAME} ({columns}) VALUES ({placeholders})",
                [record.to_row() for record in records],
            )
            conn.commit()
    except StoreError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise StoreError(f"failed to write evidence database: {type(exc).__name__}") from exc
    finally:
        if conn is not None:
            conn.close()


def fetch_records(path: Path, run_id: str | None = None) -> list[MutantEvidence]:
    """Read evidence records in insertion order, optionally filtered by run_id."""
    db_path = Path(path)
    if not db_path.is_file():
        raise StoreError("evidence database not found")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path))
        if run_id is None:
            cursor = conn.execute(
                f"SELECT {_SELECT_COLUMNS} FROM {TABLE_NAME} ORDER BY rowid"
            )
        else:
            cursor = conn.execute(
                f"SELECT {_SELECT_COLUMNS} FROM {TABLE_NAME} WHERE run_id = ? ORDER BY rowid",
                (run_id,),
            )
        return [MutantEvidence.from_row(row) for row in cursor.fetchall()]
    except (sqlite3.Error, OSError) as exc:
        raise StoreError(f"failed to read evidence database: {type(exc).__name__}") from exc
    finally:
        if conn is not None:
            conn.close()


def fetch_runs(path: Path) -> list[tuple[str, list[MutantEvidence]]]:
    """Return ``(run_id, records)`` groups in first-insertion order.

    Runs with zero mutants have no rows in ``mutant_evidence`` and therefore cannot be
    reconstructed from the evidence table.
    """
    db_path = Path(path)
    if not db_path.is_file():
        raise StoreError("evidence database not found")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.execute(
            f"SELECT {_SELECT_COLUMNS} FROM {TABLE_NAME} ORDER BY rowid"
        )
        grouped: dict[str, list[MutantEvidence]] = {}
        for row in cursor.fetchall():
            record = MutantEvidence.from_row(row)
            grouped.setdefault(record.run_id, []).append(record)
        return list(grouped.items())
    except (sqlite3.Error, OSError) as exc:
        raise StoreError(f"failed to read evidence database: {type(exc).__name__}") from exc
    finally:
        if conn is not None:
            conn.close()


def table_columns(path: Path) -> tuple[str, ...]:
    """Return the column names of the ``mutant_evidence`` table in definition order."""
    db_path = Path(path)
    if not db_path.is_file():
        raise StoreError("evidence database not found")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path))
        rows = conn.execute(f"PRAGMA table_info({TABLE_NAME})").fetchall()
        columns = tuple(row[1] for row in rows)
        if not columns:
            raise StoreError("table mutant_evidence not found")
        return columns
    except StoreError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise StoreError(f"failed to inspect evidence database: {type(exc).__name__}") from exc
    finally:
        if conn is not None:
            conn.close()
