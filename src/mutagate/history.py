"""Evidence history and run-to-run comparison over the SQLite ``mutant_evidence`` table."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import MutantEvidence
from .store import StoreError, fetch_runs

HISTORY_SCHEMA_VERSION = "1.0"


class HistoryError(RuntimeError):
    """Raised when history cannot be read, resolved or compared."""


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Aggregated evidence for one ``run_id`` stored in ``mutant_evidence``."""

    run_id: str
    created_at: str
    stable_hash: str
    total: int
    killed: int
    survived: int
    timeout: int
    error: int
    score: float
    gap_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "stable_hash": self.stable_hash,
            "total": self.total,
            "killed": self.killed,
            "survived": self.survived,
            "timeout": self.timeout,
            "error": self.error,
            "score": self.score,
            "gap_ids": list(self.gap_ids),
        }


@dataclass(frozen=True, slots=True)
class VerdictChange:
    """A mutant present in both runs whose verdict changed."""

    mutant_id: str
    before: str
    after: str

    def to_dict(self) -> dict[str, str]:
        return {"mutant_id": self.mutant_id, "before": self.before, "after": self.after}


@dataclass(frozen=True, slots=True)
class Comparison:
    """Difference between two evidence runs (before → after)."""

    before: RunSummary
    after: RunSummary
    same_stable_hash: bool
    trend: str
    regressed: bool
    improved: bool
    new_mutants: tuple[str, ...]
    removed_mutants: tuple[str, ...]
    new_gaps: tuple[str, ...]
    resolved_gaps: tuple[str, ...]
    new_incomplete: tuple[str, ...]
    resolved_incomplete: tuple[str, ...]
    verdict_changes: tuple[VerdictChange, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "same_stable_hash": self.same_stable_hash,
            "trend": self.trend,
            "regressed": self.regressed,
            "improved": self.improved,
            "new_mutants": list(self.new_mutants),
            "removed_mutants": list(self.removed_mutants),
            "new_gaps": list(self.new_gaps),
            "resolved_gaps": list(self.resolved_gaps),
            "new_incomplete": list(self.new_incomplete),
            "resolved_incomplete": list(self.resolved_incomplete),
            "verdict_changes": [change.to_dict() for change in self.verdict_changes],
        }


def summarize_run(records: Sequence[MutantEvidence]) -> RunSummary:
    """Aggregate one run's records; empty or mixed-run input is rejected."""
    if not records:
        raise HistoryError("cannot summarize an empty run")
    run_ids = {record.run_id for record in records}
    if len(run_ids) != 1:
        raise HistoryError("records belong to multiple run_id values")
    counts = {"KILLED": 0, "SURVIVED": 0, "TIMEOUT": 0, "ERROR": 0}
    for record in records:
        if record.verdict not in counts:
            raise HistoryError(f"unknown verdict in evidence store: {record.verdict!r}")
        counts[record.verdict] += 1
    first = records[0]
    total = len(records)
    score = round(counts["KILLED"] / total, 4) if total else 0.0
    return RunSummary(
        run_id=first.run_id,
        created_at=first.created_at,
        stable_hash=first.stable_hash,
        total=total,
        killed=counts["KILLED"],
        survived=counts["SURVIVED"],
        timeout=counts["TIMEOUT"],
        error=counts["ERROR"],
        score=score,
        gap_ids=tuple(record.mutant_id for record in records if record.verdict == "SURVIVED"),
    )


def _load_runs(db_path: Path) -> list[tuple[str, list[MutantEvidence]]]:
    try:
        return fetch_runs(Path(db_path))
    except StoreError as exc:
        raise HistoryError(str(exc)) from exc


def collect_history(db_path: Path) -> list[RunSummary]:
    """Return summaries for all runs in first-insertion (chronological) order."""
    return [summarize_run(records) for _run_id, records in _load_runs(db_path)]


def resolve_run(db_path: Path, selector: str) -> tuple[RunSummary, list[MutantEvidence]]:
    """Resolve a full ``run_id`` or a ``stable_hash`` prefix (>= 4 chars).

    For a hash prefix matching multiple runs (for example repeated deterministic
    runs), the latest matching run in insertion order is returned.
    """
    selector = selector.strip()
    if not selector:
        raise HistoryError("run selector must not be empty")
    runs = _load_runs(db_path)
    if not runs:
        raise HistoryError("evidence database has no mutant_evidence records")
    by_run_id = {run_id: records for run_id, records in runs}
    if selector in by_run_id:
        records = by_run_id[selector]
        return summarize_run(records), records
    if len(selector) < 4:
        raise HistoryError("stable_hash prefix must contain at least 4 characters")
    matches = [
        (run_id, records)
        for run_id, records in runs
        if records and records[0].stable_hash.startswith(selector)
    ]
    if not matches:
        raise HistoryError(f"no run matches selector: {selector}")
    _run_id, records = matches[-1]
    return summarize_run(records), records


def compare_evidence(
    before_records: Sequence[MutantEvidence],
    after_records: Sequence[MutantEvidence],
) -> Comparison:
    """Compare two runs by stable ``mutant_id`` and classify gaps/incomplete changes."""
    before_summary = summarize_run(before_records)
    after_summary = summarize_run(after_records)
    before_map = {record.mutant_id: record for record in before_records}
    after_map = {record.mutant_id: record for record in after_records}
    before_ids = set(before_map)
    after_ids = set(after_map)

    new_mutants = tuple(sorted(after_ids - before_ids))
    removed_mutants = tuple(sorted(before_ids - after_ids))
    new_gaps = tuple(
        sorted(
            mutant_id
            for mutant_id, record in after_map.items()
            if record.verdict == "SURVIVED"
            and (mutant_id not in before_map or before_map[mutant_id].verdict != "SURVIVED")
        )
    )
    resolved_gaps = tuple(
        sorted(
            mutant_id
            for mutant_id, record in before_map.items()
            if record.verdict == "SURVIVED"
            and (mutant_id not in after_map or after_map[mutant_id].verdict != "SURVIVED")
        )
    )
    new_incomplete = tuple(
        sorted(
            mutant_id
            for mutant_id, record in after_map.items()
            if record.verdict in ("TIMEOUT", "ERROR")
            and (
                mutant_id not in before_map
                or before_map[mutant_id].verdict not in ("TIMEOUT", "ERROR")
            )
        )
    )
    resolved_incomplete = tuple(
        sorted(
            mutant_id
            for mutant_id, record in before_map.items()
            if record.verdict in ("TIMEOUT", "ERROR")
            and (
                mutant_id not in after_map
                or after_map[mutant_id].verdict not in ("TIMEOUT", "ERROR")
            )
        )
    )
    verdict_changes = tuple(
        VerdictChange(mutant_id=mutant_id, before=before_map[mutant_id].verdict, after=after_map[mutant_id].verdict)
        for mutant_id in sorted(before_ids & after_ids)
        if before_map[mutant_id].verdict != after_map[mutant_id].verdict
    )
    regressed = bool(new_gaps or new_incomplete)
    improved = bool(resolved_gaps or resolved_incomplete)
    if regressed and improved:
        trend = "mixed"
    elif regressed:
        trend = "regressed"
    elif improved:
        trend = "improved"
    else:
        trend = "unchanged"
    return Comparison(
        before=before_summary,
        after=after_summary,
        same_stable_hash=before_summary.stable_hash == after_summary.stable_hash,
        trend=trend,
        regressed=regressed,
        improved=improved,
        new_mutants=new_mutants,
        removed_mutants=removed_mutants,
        new_gaps=new_gaps,
        resolved_gaps=resolved_gaps,
        new_incomplete=new_incomplete,
        resolved_incomplete=resolved_incomplete,
        verdict_changes=verdict_changes,
    )


def compare_runs(db_path: Path, before_selector: str, after_selector: str) -> Comparison:
    """Resolve two runs from ``mutant_evidence`` and compare them."""
    _before_summary, before_records = resolve_run(db_path, before_selector)
    _after_summary, after_records = resolve_run(db_path, after_selector)
    return compare_evidence(before_records, after_records)


def history_json(summaries: Sequence[RunSummary]) -> str:
    """Serialize history as deterministic JSON text."""
    payload = {
        "schema_version": HISTORY_SCHEMA_VERSION,
        "runs": [summary.to_dict() for summary in summaries],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def comparison_json(comparison: Comparison) -> str:
    """Serialize a comparison as deterministic JSON text."""
    payload = {"schema_version": HISTORY_SCHEMA_VERSION, **comparison.to_dict()}
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render_history(summaries: Sequence[RunSummary]) -> str:
    """Render run history for the terminal (chronological, oldest → newest)."""
    lines = [f"Mutagate 证据历史（{len(summaries)} 次运行，按写入顺序：早 → 晚）"]
    if not summaries:
        lines.append("（暂无 mutant_evidence 记录）")
        return "\n".join(lines) + "\n"
    for index, summary in enumerate(summaries, start=1):
        lines.append(
            f"[{index}] run_id={summary.run_id} created_at={summary.created_at} "
            f"total={summary.total} killed={summary.killed} survived={summary.survived} "
            f"timeout={summary.timeout} error={summary.error} "
            f"score={summary.score * 100:.1f}%"
        )
        lines.append(f"    stable_hash={summary.stable_hash}")
        if summary.gap_ids:
            lines.append("    证据缺口=" + ", ".join(summary.gap_ids))
        else:
            lines.append("    证据缺口=（无）")
    return "\n".join(lines) + "\n"


def _trend_label(comparison: Comparison) -> str:
    return {
        "improved": "改善（缺口减少）",
        "regressed": "回退（出现新缺口或不完整）",
        "mixed": "有改善也有回退",
        "unchanged": "无缺口变化",
    }[comparison.trend]


def render_comparison(comparison: Comparison) -> str:
    """Render a before → after evidence comparison for the terminal."""
    before = comparison.before
    after = comparison.after
    lines = [
        f"Mutagate 证据对比：{before.run_id} → {after.run_id}",
        f"Before: stable_hash={before.stable_hash} total={before.total} killed={before.killed} "
        f"survived={before.survived} timeout={before.timeout} error={before.error} "
        f"score={before.score * 100:.1f}%",
        f"After:  stable_hash={after.stable_hash} total={after.total} killed={after.killed} "
        f"survived={after.survived} timeout={after.timeout} error={after.error} "
        f"score={after.score * 100:.1f}%",
        f"same_stable_hash: {'true' if comparison.same_stable_hash else 'false'}",
        f"趋势: {_trend_label(comparison)}",
        "",
        f"新增变异体（{len(comparison.new_mutants)}）: " + (", ".join(comparison.new_mutants) or "（无）"),
        f"移除变异体（{len(comparison.removed_mutants)}）: " + (", ".join(comparison.removed_mutants) or "（无）"),
        f"新增证据缺口（{len(comparison.new_gaps)}）: " + (", ".join(comparison.new_gaps) or "（无）"),
        f"已解决证据缺口（{len(comparison.resolved_gaps)}）: " + (", ".join(comparison.resolved_gaps) or "（无）"),
        f"新增不完整（{len(comparison.new_incomplete)}）: " + (", ".join(comparison.new_incomplete) or "（无）"),
        f"已解决不完整（{len(comparison.resolved_incomplete)}）: " + (", ".join(comparison.resolved_incomplete) or "（无）"),
    ]
    if comparison.verdict_changes:
        lines.append(f"判定变化（{len(comparison.verdict_changes)}）:")
        for change in comparison.verdict_changes:
            lines.append(f"  - {change.mutant_id}: {change.before} -> {change.after}")
    else:
        lines.append("判定变化（0）: （无）")
    return "\n".join(lines) + "\n"
