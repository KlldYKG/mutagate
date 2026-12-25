"""Shell command resolution and timeout/process-tree handling."""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

PYTHON_PLACEHOLDER = "{python}"


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Result of one test-command invocation."""

    exit_code: int | None
    timed_out: bool
    duration_ms: int
    start_error: str | None = None


def resolve_test_command(template: str) -> str:
    """Replace every ``{python}`` placeholder with the current interpreter."""
    if PYTHON_PLACEHOLDER not in template:
        return template
    if os.name == "nt":
        python = subprocess.list2cmdline([sys.executable])
    else:
        python = shlex.quote(sys.executable)
    return template.replace(PYTHON_PLACEHOLDER, python)


def _kill_process_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        taskkill = shutil.which("taskkill")
        if taskkill:
            try:
                subprocess.run(
                    [taskkill, "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            pass


def _reap_after_kill(proc: subprocess.Popen) -> None:
    try:
        proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


def run_test_command(
    command_template: str,
    cwd: Path,
    timeout_sec: int,
    *,
    env: Mapping[str, str] | None = None,
) -> CommandResult:
    """Run the test command through the shell with a hard timeout.

    Output is discarded because reports never include full test logs. On
    timeout, the whole process tree is terminated before returning.
    """
    if timeout_sec < 1:
        raise ValueError("timeout_sec must be >= 1")
    command = resolve_test_command(command_template)
    child_env = os.environ.copy()
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env:
        child_env.update(env)

    popen_kwargs: dict[str, object] = {
        "cwd": str(cwd),
        "shell": True,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "env": child_env,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    started = time.perf_counter()
    try:
        proc: subprocess.Popen = subprocess.Popen(command, **popen_kwargs)  # noqa: S603
    except OSError:
        duration_ms = int(round((time.perf_counter() - started) * 1000))
        return CommandResult(
            exit_code=None,
            timed_out=False,
            duration_ms=duration_ms,
            start_error="failed to start test command",
        )

    try:
        proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        _reap_after_kill(proc)
        duration_ms = int(round((time.perf_counter() - started) * 1000))
        return CommandResult(exit_code=None, timed_out=True, duration_ms=duration_ms)

    duration_ms = int(round((time.perf_counter() - started) * 1000))
    return CommandResult(exit_code=proc.returncode, timed_out=False, duration_ms=duration_ms)
