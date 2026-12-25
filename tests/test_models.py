"""Tests for shared models and the MutantEvidence dataclass."""

from __future__ import annotations

import dataclasses

import pytest

from mutagate.models import (
    MUTANT_EVIDENCE_COLUMNS,
    MUTANT_EVIDENCE_REQUIRED_COLUMNS,
    OPERATOR_CATALOG_VERSION,
    SCHEMA_VERSION,
    MutantEvidence,
)


def make_record(**overrides: object) -> MutantEvidence:
    data: dict[str, object] = {
        "run_id": "run-1",
        "mutant_id": "CMP_SWAP@app.py:2:19#deadbeef",
        "file": "app.py",
        "line": 2,
        "col": 19,
        "operator_id": "CMP_SWAP",
        "original": ">=",
        "mutated": ">",
        "verdict": "SURVIVED",
        "duration_ms": 12,
        "reason": "test command exited with code 0",
        "created_at": "2026-12-18T00:00:00Z",
        "stable_hash": "a" * 64,
    }
    data.update(overrides)
    return MutantEvidence(**data)  # type: ignore[arg-type]


def test_mutant_evidence_is_frozen_dataclass_with_contract_columns() -> None:
    assert MutantEvidence.__name__ == "MutantEvidence"
    assert dataclasses.is_dataclass(MutantEvidence)
    assert MUTANT_EVIDENCE_COLUMNS == (
        "run_id",
        "mutant_id",
        "file",
        "line",
        "col",
        "operator_id",
        "original",
        "mutated",
        "verdict",
        "duration_ms",
        "reason",
        "created_at",
        "stable_hash",
    )
    for required in MUTANT_EVIDENCE_REQUIRED_COLUMNS:
        assert required in MUTANT_EVIDENCE_COLUMNS


def test_mutant_evidence_roundtrip_row_and_dict() -> None:
    record = make_record()
    assert MutantEvidence.from_row(record.to_row()) == record
    assert MutantEvidence.from_dict(record.to_dict()) == record
    assert list(record.to_dict()) == list(MUTANT_EVIDENCE_COLUMNS)


def test_mutant_evidence_row_length_is_checked() -> None:
    with pytest.raises(ValueError, match="expected"):
        MutantEvidence.from_row(("too", "short"))


def test_mutant_evidence_is_immutable() -> None:
    record = make_record()
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.verdict = "KILLED"  # type: ignore[misc]


def test_schema_and_catalog_versions_are_frozen() -> None:
    assert SCHEMA_VERSION == "1.0"
    assert OPERATOR_CATALOG_VERSION == "1.1"
