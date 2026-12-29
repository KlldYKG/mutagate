import json
from pathlib import Path

import pytest

from mutagate.cli import main
from verify.fixture_repo import build_fixture_repo


@pytest.fixture
def args(tmp_path):
    repo = tmp_path / "project"
    a, b = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    return [
        "check",
        "--repo",
        str(repo),
        "--base",
        a,
        "--head",
        b,
        "--test-cmd",
        "exit 55",
        "--plan",
    ]


@pytest.mark.parametrize("patch", [True, False])
def test_preview(args, patch, capsys):
    assert main(args + ["--format", "json"] + (["--patches"] if patch else [])) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["operators"] == {"CMP_SWAP": 1}
    assert ("diff" in data["selected"][0]) == patch
    if patch:
        assert "@@" in data["selected"][0]["diff"]


def test_file(args, tmp_path):
    p = tmp_path / "plan.txt"
    assert main(args + ["--output", str(p)]) == 0
    assert "eligible" in p.read_text(encoding="utf8")


@pytest.mark.parametrize("extra", [["--format", "html"], ["--db", "never.db"]])
def test_invalid(args, extra):
    assert main(args + extra) == 2


def test_empty(args, capsys):
    args[4] = args[6]
    assert main(args + ["--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["selected"] == []
