#!/usr/bin/env python3
"""Release acceptance gate: run every required check and print a compact summary.

Usage:
    python verify/acceptance.py

Steps: help, version (metadata single source), list-operators, fixture drift,
example evidence sync, ruff check, full pytest. Exit code 0 only if all pass.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_OPERATORS = (
    "CMP_SWAP",
    "BOOL_FLIP",
    "BOOLOP_SWAP",
    "ARITH_SWAP",
    "COND_NEGATE",
    "RETURN_NONE",
    "INPLACE_SWAP",
)

Validator = Callable[[subprocess.CompletedProcess[str]], tuple[bool, str]]


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _tail(text: str, limit: int = 1200) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return "..." + text[-limit:]


def check_help(proc: subprocess.CompletedProcess[str]) -> tuple[bool, str]:
    if proc.returncode != 0:
        return False, f"exit {proc.returncode}"
    if "check" not in proc.stdout or "list-operators" not in proc.stdout:
        return False, "help output missing commands"
    return True, "shows check and list-operators"


def check_version(proc: subprocess.CompletedProcess[str]) -> tuple[bool, str]:
    expected = f"mutagate {version('mutagate')}"
    actual = proc.stdout.strip()
    if proc.returncode != 0 or actual != expected:
        return False, f"expected {expected!r}, got {actual!r}"
    return True, actual


def check_operators(proc: subprocess.CompletedProcess[str]) -> tuple[bool, str]:
    missing = [operator for operator in EXPECTED_OPERATORS if operator not in proc.stdout]
    if proc.returncode != 0 or missing:
        return False, f"missing operators: {missing}"
    return True, f"{len(EXPECTED_OPERATORS)} operators listed"


def check_exit_zero(proc: subprocess.CompletedProcess[str]) -> tuple[bool, str]:
    if proc.returncode != 0:
        return False, f"exit {proc.returncode}"
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return True, lines[-1] if lines else "ok"


def main() -> int:
    py = sys.executable
    steps: list[tuple[str, list[str], Validator]] = [
        ("help", [py, "-m", "mutagate", "--help"], check_help),
        ("version", [py, "-m", "mutagate", "--version"], check_version),
        ("operators", [py, "-m", "mutagate", "list-operators"], check_operators),
        ("fixtures", [py, "scripts/build_fixtures.py", "--check"], check_exit_zero),
        ("examples", [py, "scripts/generate_examples.py", "--check"], check_exit_zero),
        ("ruff", [py, "-m", "ruff", "check", "."], check_exit_zero),
        ("pytest", [py, "-m", "pytest", "-q"], check_exit_zero),
    ]

    passed = 0
    total = len(steps)
    for label, command, validator in steps:
        proc = _run(command)
        ok, detail = validator(proc)
        if proc.returncode != 0 and ok:
            ok, detail = False, f"exit {proc.returncode}"
        print(f"[{'PASS' if ok else 'FAIL'}] {label}: {detail}")
        if ok:
            passed += 1
        else:
            if proc.stdout.strip():
                print("  stdout:", _tail(proc.stdout), file=sys.stderr)
            if proc.stderr.strip():
                print("  stderr:", _tail(proc.stderr), file=sys.stderr)
    print(f"ACCEPTANCE: {'PASS' if passed == total else 'FAIL'} ({passed}/{total})")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
