"""Shared, versioned data models for Mutagate."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Literal

SCHEMA_VERSION = "1.0"
OPERATOR_CATALOG_VERSION = "1.1"

Verdict = Literal["KILLED", "SURVIVED", "TIMEOUT", "ERROR"]
VERDICTS: tuple[str, ...] = ("KILLED", "SURVIVED", "TIMEOUT", "ERROR")


@dataclass(frozen=True, slots=True)
class MutantEvidence:
    """One mutant evidence record.

    Its fields mirror the SQLite table ``mutant_evidence`` in ``evidence.db``
    one-to-one and in the same order.
    """

    run_id: str
    mutant_id: str
    file: str
    line: int
    col: int
    operator_id: str
    original: str
    mutated: str
    verdict: str
    duration_ms: int
    reason: str
    created_at: str
    stable_hash: str

    def to_row(self) -> tuple[Any, ...]:
        """Return field values in table-column order."""
        return tuple(getattr(self, name) for name in MUTANT_EVIDENCE_COLUMNS)

    def to_dict(self) -> dict[str, Any]:
        """Return a plain dict with field order preserved."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Sequence[Any]) -> MutantEvidence:
        """Build a record from a SQLite row in table-column order."""
        if len(row) != len(MUTANT_EVIDENCE_COLUMNS):
            raise ValueError(
                f"mutant_evidence row has {len(row)} values, expected {len(MUTANT_EVIDENCE_COLUMNS)}"
            )
        return cls(**dict(zip(MUTANT_EVIDENCE_COLUMNS, row, strict=True)))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MutantEvidence:
        """Build a record from a mapping containing every contract field."""
        return cls(**{name: data[name] for name in MUTANT_EVIDENCE_COLUMNS})


MUTANT_EVIDENCE_COLUMNS: tuple[str, ...] = tuple(f.name for f in fields(MutantEvidence))
MUTANT_EVIDENCE_REQUIRED_COLUMNS: tuple[str, ...] = (
    "run_id",
    "mutant_id",
    "file",
    "line",
    "col",
    "operator_id",
    "verdict",
    "duration_ms",
    "created_at",
    "stable_hash",
)


@dataclass(frozen=True, slots=True)
class MutantCandidate:
    """A single generated mutant, before it is executed."""

    mutant_id: str
    operator_id: str
    file: str
    line: int
    col: int
    occurrence_index: int
    original: str
    mutated: str
    mutated_source: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class BaselineResult:
    """Outcome of running the test command on the unmutated snapshot copy."""

    passed: bool
    exit_code: int | None
    duration_ms: int
    timed_out: bool
    reason: str = ""
