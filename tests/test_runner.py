"""Tests for isolated execution, process-tree cleanup and verdict mapping."""

from __future__ import annotations

import time

from mutagate.models import MutantCandidate
from mutagate.runner import (
    IsolatedExecutor,
    MutantOutcome,
    resolve_test_command,
    run_mutants,
    run_test_command,
)


def _candidate(file: str, mutated_source: str, line: int = 1) -> MutantCandidate:
    return MutantCandidate(
        mutant_id=f"TEST@snapshot:{line}#00000000",
        operator_id="TEST",
        file=file,
        line=line,
        col=1,
        occurrence_index=0,
        original="old",
        mutated="new",
        mutated_source=mutated_source,
    )


def test_resolve_test_command_replaces_all_python_placeholders() -> None:
    resolved = resolve_test_command("{python} -m pytest -q")
    assert "{python}" not in resolved
    assert resolved.endswith(" -m pytest -q")
    twice = resolve_test_command("{python} -c pass && {python} -V")
    assert "{python}" not in twice
    assert twice.count("-") >= 2
    assert resolve_test_command("echo plain command") == "echo plain command"


def test_run_test_command_success_and_failure(tmp_path) -> None:
    ok = run_test_command("{python} -c \"print('ok')\"", tmp_path, 10)
    assert ok.exit_code == 0
    assert ok.timed_out is False
    assert ok.start_error is None
    assert ok.duration_ms >= 0

    failed = run_test_command(
        "{python} -c \"import sys; sys.exit(3)\"", tmp_path, 10
    )
    assert failed.exit_code == 3
    assert failed.timed_out is False
    assert failed.start_error is None


def test_timeout_kills_shell_parent_and_grandchild(tmp_path) -> None:
    marker = tmp_path / "marker.txt"
    (tmp_path / "child.py").write_text(
        "import os, pathlib, time\n"
        "time.sleep(2.0)\n"
        "pathlib.Path(os.environ['MUTAGATE_TEST_MARKER']).write_text('alive')\n",
        encoding="utf-8",
    )
    (tmp_path / "parent.py").write_text(
        "import subprocess, sys\n"
        "raise SystemExit(subprocess.run([sys.executable, 'child.py']).returncode)\n",
        encoding="utf-8",
    )
    result = run_test_command(
        "{python} parent.py",
        tmp_path,
        1,
        env={"MUTAGATE_TEST_MARKER": str(marker)},
    )
    assert result.timed_out is True
    assert result.exit_code is None
    assert result.duration_ms >= 500
    # If the grandchild survived the kill, it would write the marker after 2s
    # (allow extra time for slow process startup on loaded machines).
    time.sleep(2.2)
    assert not marker.exists()


def test_executor_baseline_and_all_verdicts(tmp_path) -> None:
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    runs = tmp_path / "runs"
    check_cmd = "{python} -c \"import app; assert app.VALUE == 1\""

    executor = IsolatedExecutor(snapshot, check_cmd, 10, temp_root=runs)
    baseline = executor.run_baseline()
    assert baseline.passed is True
    assert baseline.exit_code == 0
    assert baseline.timed_out is False
    assert baseline.duration_ms >= 0
    assert baseline.reason == "test command exited with code 0"

    killed = executor.run_mutant(_candidate("app.py", "VALUE = 2\n"))
    assert killed.verdict == "KILLED"
    assert killed.exit_code == 1
    assert killed.reason == "test command failed with exit code 1"
    assert killed.exit_code != 0

    survived = executor.run_mutant(_candidate("app.py", "VALUE = 1\n"))
    assert survived.verdict == "SURVIVED"
    assert survived.exit_code == 0
    assert survived.reason == "test command exited with code 0"

    missing = executor.run_mutant(_candidate("missing.py", "VALUE = 1\n"))
    assert missing.verdict == "ERROR"
    assert missing.reason == "failed to apply mutation"

    escaped = executor.run_mutant(_candidate("../escape.py", "VALUE = 1\n"))
    assert escaped.verdict == "ERROR"
    assert escaped.reason == "failed to apply mutation"

    # Snapshot and temp directories are left clean.
    assert (snapshot / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert sorted(snapshot.iterdir()) == [snapshot / "app.py"]
    assert list(runs.iterdir()) == []


class _FakeExecutor:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def run_mutant(self, candidate: MutantCandidate) -> MutantOutcome:
        # Earlier candidates deliberately finish slower to catch reordering bugs.
        time.sleep(0.06 if candidate.line == 1 else 0.01)
        self.calls.append(candidate.mutant_id)
        if candidate.line == 3:
            raise RuntimeError("boom")
        return MutantOutcome(verdict="KILLED", duration_ms=1, reason="fake", exit_code=1)


def test_run_mutants_parallel_preserves_order_and_converts_worker_errors() -> None:
    candidates = [_candidate("app.py", "x\n", line=line) for line in (1, 2, 3)]
    fake = _FakeExecutor()
    outcomes = run_mutants(fake, candidates, jobs=3)  # type: ignore[arg-type]
    assert [outcome.verdict for outcome in outcomes] == ["KILLED", "KILLED", "ERROR"]
    assert outcomes[2].reason == "unexpected runner error: RuntimeError"
    assert set(fake.calls) == {candidate.mutant_id for candidate in candidates}
    assert run_mutants(fake, [], jobs=4) == []
    try:
        run_mutants(fake, candidates, jobs=0)
    except ValueError as exc:
        assert "jobs" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("jobs=0 must be rejected")


def test_run_mutants_parallel_real_executor_matches_serial_and_cleans_up(tmp_path) -> None:
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    runs = tmp_path / "runs"
    command = "{python} -c \"import app; assert app.VALUE == 1\""
    candidates = [
        _candidate("app.py", "VALUE = 1\n", line=1),  # SURVIVED
        _candidate("app.py", "VALUE = 2\n", line=2),  # KILLED
        _candidate("app.py", "VALUE = 1\n", line=3),  # SURVIVED
    ]
    serial_executor = IsolatedExecutor(snapshot, command, 10, temp_root=runs)
    parallel_executor = IsolatedExecutor(snapshot, command, 10, temp_root=runs)
    serial = run_mutants(serial_executor, candidates, jobs=1)
    parallel = run_mutants(parallel_executor, candidates, jobs=2)
    assert [o.verdict for o in serial] == ["SURVIVED", "KILLED", "SURVIVED"]
    assert [o.verdict for o in parallel] == [o.verdict for o in serial]
    assert [o.reason for o in parallel] == [o.reason for o in serial]
    assert list(runs.iterdir()) == []
    assert (snapshot / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_executor_timeout_verdict_and_baseline_failure(tmp_path) -> None:
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    runs = tmp_path / "runs"

    slow_on_mutant = (
        "{python} -c \"import app, time; "
        "time.sleep(5 if app.VALUE == 2 else 0); assert app.VALUE == 1\""
    )
    executor = IsolatedExecutor(snapshot, slow_on_mutant, 1, temp_root=runs)
    assert executor.run_baseline().passed is True
    timed_out = executor.run_mutant(_candidate("app.py", "VALUE = 2\n"))
    assert timed_out.verdict == "TIMEOUT"
    assert timed_out.timed_out is True
    assert timed_out.exit_code is None
    assert timed_out.reason == "test command exceeded timeout of 1s"
    assert list(runs.iterdir()) == []

    failing_baseline = IsolatedExecutor(
        snapshot, "{python} -c \"import sys; sys.exit(4)\"", 10, temp_root=runs
    )
    baseline = failing_baseline.run_baseline()
    assert baseline.passed is False
    assert baseline.exit_code == 4
    assert baseline.timed_out is False
    assert baseline.reason == "test command failed with exit code 4"
    assert list(runs.iterdir()) == []

    slow_baseline = IsolatedExecutor(
        snapshot,
        "{python} -c \"import time; time.sleep(5)\"",
        1,
        temp_root=runs,
    )
    baseline = slow_baseline.run_baseline()
    assert baseline.passed is False
    assert baseline.timed_out is True
    assert baseline.exit_code is None
    assert baseline.reason == "test command exceeded timeout of 1s"
    assert list(runs.iterdir()) == []
