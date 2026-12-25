"""Deterministic scheduler for executing selected mutants, optionally in parallel."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from ..models import MutantCandidate
from .executor import IsolatedExecutor, MutantOutcome


def run_mutants(
    executor: IsolatedExecutor,
    candidates: Sequence[MutantCandidate],
    *,
    jobs: int = 1,
) -> list[MutantOutcome]:
    """Execute mutants and return outcomes in the exact order of ``candidates``.

    Each mutant already runs in its own temporary snapshot copy, so worker
    threads do not share mutable state. Results are collected through
    ``ThreadPoolExecutor.map`` which preserves input order, keeping reports and
    ``stable_hash`` identical for any ``jobs`` value. An unexpected worker
    exception is converted into an ``ERROR`` outcome with a path-free reason
    instead of crashing the whole run.
    """
    if jobs < 1:
        raise ValueError("jobs must be >= 1")
    selected = list(candidates)
    if not selected:
        return []
    if jobs == 1 or len(selected) == 1:
        return [executor.run_mutant(candidate) for candidate in selected]

    def safe_run(candidate: MutantCandidate) -> MutantOutcome:
        try:
            return executor.run_mutant(candidate)
        except Exception as exc:  # pragma: no cover - defensive worker guard
            return MutantOutcome(
                verdict="ERROR",
                duration_ms=0,
                reason=f"unexpected runner error: {type(exc).__name__}",
            )

    workers = min(jobs, len(selected))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="mutagate-worker") as pool:
        return list(pool.map(safe_run, selected))
