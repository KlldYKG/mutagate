"""Isolated snapshot execution: baseline gate and per-mutant verdicts."""

from __future__ import annotations

import shutil
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..models import BaselineResult, MutantCandidate
from .process import run_test_command

_COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "*.pyc",
    "*.pyo",
)


@dataclass(frozen=True, slots=True)
class MutantOutcome:
    """Verdict and diagnostic fields for one executed mutant."""

    verdict: str
    duration_ms: int
    reason: str
    exit_code: int | None = None
    timed_out: bool = False


class IsolatedExecutor:
    """Run baseline and mutants in fresh copies of an immutable snapshot."""

    def __init__(
        self,
        snapshot_dir: Path,
        test_cmd: str,
        timeout_sec: int,
        *,
        temp_root: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        if timeout_sec < 1:
            raise ValueError("timeout_sec must be >= 1")
        self.snapshot_dir = Path(snapshot_dir)
        self.test_cmd = test_cmd
        self.timeout_sec = timeout_sec
        self.temp_root = Path(temp_root) if temp_root is not None else None
        self.env = dict(env) if env else None
        if self.temp_root is not None:
            self.temp_root.mkdir(parents=True, exist_ok=True)

    def _make_workdir(self) -> Path:
        parent = str(self.temp_root) if self.temp_root is not None else None
        workdir = Path(tempfile.mkdtemp(prefix="mutagate-run-", dir=parent))
        try:
            shutil.copytree(self.snapshot_dir, workdir, ignore=_COPY_IGNORE, dirs_exist_ok=True)
        except Exception:
            shutil.rmtree(workdir, ignore_errors=True)
            raise
        return workdir

    @staticmethod
    def _cleanup(workdir: Path | None) -> None:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)

    def run_baseline(self) -> BaselineResult:
        """Run the test command once on an unmutated copy of the snapshot."""
        started = time.perf_counter()
        workdir: Path | None = None
        try:
            try:
                workdir = self._make_workdir()
            except Exception:
                elapsed = int(round((time.perf_counter() - started) * 1000))
                return BaselineResult(
                    passed=False,
                    exit_code=None,
                    duration_ms=elapsed,
                    timed_out=False,
                    reason="failed to prepare isolated snapshot",
                )
            result = run_test_command(
                self.test_cmd, workdir, self.timeout_sec, env=self.env
            )
            if result.start_error is not None:
                return BaselineResult(
                    passed=False,
                    exit_code=None,
                    duration_ms=result.duration_ms,
                    timed_out=False,
                    reason=result.start_error,
                )
            if result.timed_out:
                return BaselineResult(
                    passed=False,
                    exit_code=None,
                    duration_ms=result.duration_ms,
                    timed_out=True,
                    reason=f"test command exceeded timeout of {self.timeout_sec}s",
                )
            passed = result.exit_code == 0
            reason = (
                "test command exited with code 0"
                if passed
                else f"test command failed with exit code {result.exit_code}"
            )
            return BaselineResult(
                passed=passed,
                exit_code=result.exit_code,
                duration_ms=result.duration_ms,
                timed_out=False,
                reason=reason,
            )
        finally:
            self._cleanup(workdir)

    def _apply_mutation(self, workdir: Path, candidate: MutantCandidate) -> bool:
        pure = PurePosixPath(candidate.file)
        parts = pure.parts
        if pure.is_absolute() or not parts or ".." in parts:
            return False
        target = workdir.joinpath(*parts)
        try:
            root_resolved = workdir.resolve()
            target_resolved = target.resolve()
            if root_resolved not in target_resolved.parents:
                return False
            if not target.is_file():
                return False
            target.write_bytes(candidate.mutated_source.encode())
            return True
        except OSError:
            return False

    def run_mutant(self, candidate: MutantCandidate) -> MutantOutcome:
        """Apply one mutant to a fresh copy and classify the test result."""
        started = time.perf_counter()
        workdir: Path | None = None
        try:
            try:
                workdir = self._make_workdir()
            except Exception:
                elapsed = int(round((time.perf_counter() - started) * 1000))
                return MutantOutcome(
                    verdict="ERROR",
                    duration_ms=elapsed,
                    reason="failed to prepare isolated snapshot",
                )

            if not self._apply_mutation(workdir, candidate):
                elapsed = int(round((time.perf_counter() - started) * 1000))
                return MutantOutcome(
                    verdict="ERROR",
                    duration_ms=elapsed,
                    reason="failed to apply mutation",
                )

            result = run_test_command(
                self.test_cmd, workdir, self.timeout_sec, env=self.env
            )
            if result.start_error is not None:
                return MutantOutcome(
                    verdict="ERROR",
                    duration_ms=result.duration_ms,
                    reason="failed to start test command",
                )
            if result.timed_out:
                return MutantOutcome(
                    verdict="TIMEOUT",
                    duration_ms=result.duration_ms,
                    reason=f"test command exceeded timeout of {self.timeout_sec}s",
                    timed_out=True,
                )
            if result.exit_code == 0:
                return MutantOutcome(
                    verdict="SURVIVED",
                    duration_ms=result.duration_ms,
                    reason="test command exited with code 0",
                    exit_code=0,
                )
            return MutantOutcome(
                verdict="KILLED",
                duration_ms=result.duration_ms,
                reason=f"test command failed with exit code {result.exit_code}",
                exit_code=result.exit_code,
            )
        finally:
            self._cleanup(workdir)
