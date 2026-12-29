"""End-to-end check orchestration: snapshot, baseline gate, mutants, report."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ._version import get_version
from .config import Config
from .diffscope import (
    DiffScopeError,
    changed_python_files,
    export_snapshot,
    is_mutable_python_path,
    resolve_commit,
    validate_repository,
)
from .models import (
    OPERATOR_CATALOG_VERSION,
    SCHEMA_VERSION,
    BaselineResult,
    MutantCandidate,
    MutantEvidence,
)
from .mutators import (
    MutationGenerationError,
    canonical_sort_key,
    generate_candidates,
)
from .mutators.budget import allocate
from .mutators.extended import VERSION, generate_extended
from .report import build_summary, compute_stable_hash, derive_conclusion
from .runner import IsolatedExecutor, MutantOutcome
from .runner.stability import probe_baseline, repeat_mutants, validate_runs
from .store import new_run_id, utc_now_iso


class CheckError(RuntimeError):
    """Any usage/environment/analysis failure that must exit with code 2."""


class BaselineFailed(CheckError):
    """Baseline tests did not pass, so no mutation evidence may be produced."""

    def __init__(self, baseline: BaselineResult) -> None:
        self.baseline = baseline
        super().__init__("基线测试未通过，不进行测试有效性评估")


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    """Report object, final exit code and matching MutantEvidence records for one run."""

    report: dict[str, Any]
    exit_code: int
    records: tuple[MutantEvidence, ...]


def _collect_candidates(
    repo: Path,
    snapshot_dir: Path,
    base_sha: str,
    head_sha: str,
    config: Config,
) -> list[MutantCandidate]:
    try:
        changed_files = changed_python_files(repo, base_sha, head_sha)
    except DiffScopeError as exc:
        raise CheckError(f"变更定位失败: {exc}") from exc

    candidates: list[MutantCandidate] = []
    for changed in changed_files:
        if not is_mutable_python_path(changed.path, config.include, config.exclude):
            continue
        pure = PurePosixPath(changed.path)
        source_path = snapshot_dir.joinpath(*pure.parts)
        if not source_path.is_file():
            raise CheckError(f"变更文件在 head 快照中不存在: {changed.path}")
        try:
            source = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise CheckError(f"无法读取变更文件 {changed.path}: {type(exc).__name__}") from exc
        try:
            candidates.extend(
                generate_candidates(
                    changed.path,
                    source,
                    changed.changed_lines,
                    ignore_operators=config.ignore_operators,
                )
            )
            if config.extended:
                candidates.extend(
                    generate_extended(changed.path, source, changed.changed_lines, config.extended)
                )
        except MutationGenerationError as exc:
            raise CheckError(f"变异生成失败: {exc}") from exc
    candidates.sort(key=canonical_sort_key)
    return candidates


def _mutant_dict(candidate: MutantCandidate, outcome: MutantOutcome) -> dict[str, Any]:
    return {
        "id": candidate.mutant_id,
        "file": candidate.file,
        "line": candidate.line,
        "col": candidate.col,
        "operator_id": candidate.operator_id,
        "original": candidate.original,
        "mutated": candidate.mutated,
        "verdict": outcome.verdict,
        "duration_ms": outcome.duration_ms,
        "reason": outcome.reason,
    }


def run_check(
    repo: Path,
    base: str,
    head: str,
    config: Config,
    *,
    advisory: bool = False,
    strategy: str = "random",
    baseline_runs: int = 1,
    mutant_runs: int = 1,
    repeat_scope: str = "all",
) -> CheckOutcome:
    """Execute the full contract pipeline for ``repo`` at ``base..head``."""
    repo_path = Path(repo)
    try:
        validate_repository(repo_path)
        base_sha = resolve_commit(repo_path, base)
        head_sha = resolve_commit(repo_path, head)
    except DiffScopeError as exc:
        raise CheckError(str(exc)) from exc

    with tempfile.TemporaryDirectory(prefix="mutagate-check-") as temp_dir:
        temp_root = Path(temp_dir)
        snapshot_dir = temp_root / "snapshot"
        try:
            export_snapshot(repo_path, head_sha, snapshot_dir)
        except DiffScopeError as exc:
            raise CheckError(f"导出 head 快照失败: {exc}") from exc

        executor = IsolatedExecutor(
            snapshot_dir,
            config.test_cmd,
            config.timeout_sec,
            temp_root=temp_root / "runs",
        )
        validate_runs(mutant_runs)
        baseline = probe_baseline(executor, baseline_runs)
        if not baseline.passed:
            raise BaselineFailed(baseline)

        all_candidates = _collect_candidates(repo_path, snapshot_dir, base_sha, head_sha, config)
        selected, sampling = allocate(all_candidates, config.max_mutants, config.seed, strategy)

        outcomes: list[MutantOutcome] = repeat_mutants(
            executor, selected, jobs=config.jobs, count=mutant_runs, scope=repeat_scope
        )

    mutants = [
        _mutant_dict(candidate, outcome)
        for candidate, outcome in zip(selected, outcomes, strict=True)
    ]
    summary = build_summary(outcome.verdict for outcome in outcomes)
    conclusion = derive_conclusion(summary)

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool_version": get_version(),
        "operator_catalog_version": VERSION if config.extended else OPERATOR_CATALOG_VERSION,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "test_cmd": config.test_cmd,
        "baseline": {
            "passed": True,
            "exit_code": baseline.exit_code if baseline.exit_code is not None else 0,
            "duration_ms": baseline.duration_ms,
            "timed_out": False,
        },
        "sampling": sampling.to_dict(),
        "mutants": mutants,
        "summary": summary,
        "conclusion": conclusion,
        "advisory": bool(advisory),
    }
    stable_hash = compute_stable_hash(report)
    report["stable_hash"] = stable_hash

    run_id = new_run_id()
    created_at = utc_now_iso()
    records = tuple(
        MutantEvidence(
            run_id=run_id,
            mutant_id=candidate.mutant_id,
            file=candidate.file,
            line=candidate.line,
            col=candidate.col,
            operator_id=candidate.operator_id,
            original=candidate.original,
            mutated=candidate.mutated,
            verdict=outcome.verdict,
            duration_ms=outcome.duration_ms,
            reason=outcome.reason,
            created_at=created_at,
            stable_hash=stable_hash,
        )
        for candidate, outcome in zip(selected, outcomes, strict=True)
    )

    raw_exit = 0 if conclusion in ("PASS", "NO_MUTANTS") else 1
    final_exit = 0 if advisory else raw_exit
    return CheckOutcome(report=report, exit_code=final_exit, records=records)
