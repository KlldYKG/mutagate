"""Basic CLI tests: version, help, operator listing and argument errors."""

from __future__ import annotations

from importlib.metadata import version

import pytest

from mutagate import __version__
from mutagate.mutators import OPERATOR_IDS
from tests.helpers import run_cli


def test_version_comes_from_installed_metadata() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == f"mutagate {version('mutagate')}"
    assert __version__ == version("mutagate")


def test_help_exits_zero_and_lists_commands() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "check" in result.stdout
    assert "list-operators" in result.stdout
    assert "history" in result.stdout
    assert "compare" in result.stdout
    check_help = run_cli("check", "--help")
    assert check_help.returncode == 0
    for option in (
        "--repo",
        "--base",
        "--head",
        "--test-cmd",
        "--timeout",
        "--max-mutants",
        "--seed",
        "--jobs",
        "--format",
        "--output",
        "--db",
        "--advisory",
        "--config",
    ):
        assert option in check_help.stdout


def test_list_operators_prints_all_seven_ids() -> None:
    result = run_cli("list-operators")
    assert result.returncode == 0
    assert "Operator catalog v1.1 (7 operators)" in result.stdout
    positions = [result.stdout.index(operator_id) for operator_id in OPERATOR_IDS]
    assert positions == sorted(positions)


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("check",),
        ("check", "--repo", ".", "--base", "HEAD"),
        ("nonsense",),
        ("check", "--repo", ".", "--base", "HEAD", "--head", "HEAD", "--format", "pdf"),
        ("check", "--repo", ".", "--base", "HEAD", "--head", "HEAD", "--timeout", "abc"),
        ("history",),
        ("compare", "--db", "evidence.db"),
    ],
)
def test_usage_errors_exit_two(args) -> None:
    result = run_cli(*args)
    assert result.returncode == 2
