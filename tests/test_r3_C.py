import json
from pathlib import Path

import pytest

from mutagate import matrix as m
from mutagate.cli import main
from verify.fixture_repo import build_fixture_repo


@pytest.fixture(scope="module")
def args(tmp_path_factory):
    repo = tmp_path_factory.mktemp("matrix") / "r"
    a, b = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    return [
        "matrix",
        "--repo",
        str(repo),
        "--base",
        a,
        "--head",
        b,
        "--suites",
        "examples/round3/suites.toml",
        "--only",
        "CMP_SWAP",
        "--only",
        "LIMIT_UP",
        "--only",
        "LIMIT_DOWN",
        "--jobs",
        "2",
    ]


@pytest.mark.parametrize(
    "extra",
    [
        "cost=0",
        "timeout=true",
        "kill_codes=[]",
        "kill_codes=[0]",
        "kill_codes=[true]",
        "abc=2",
        '[[suite]]\nname="s"\ncommand="x"',
    ],
)
def test_bad_suite(extra):
    with pytest.raises(ValueError):
        m.parse_suites('[[suite]]\nname="s"\ncommand="ok"\n' + extra, 3)


@pytest.mark.parametrize(
    "text", ["", "suite=[]", "[[suite]]", '[[suite]]\nname="x y"\ncommand="c"', "suite=[1]"]
)
def test_invalid(text):
    with pytest.raises(ValueError):
        m.parse_suites(text, 2)


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("SURVIVED", "TIMEOUT", "TIMEOUT"),
        ("TIMEOUT", "ERROR", "ERROR"),
        ("ERROR", "KILLED", "KILLED"),
        ("SURVIVED", "SURVIVED", "SURVIVED"),
    ],
)
def test_merge(a, b, expected):
    assert m.combine([{"verdict": a}, {"verdict": b}]) == expected


def test_budget(args, capsys):
    assert main(args + ["--max-executions", "15"]) == 2
    assert "16 executions" in capsys.readouterr().err


def test_checkpoint(args, tmp_path, capsys):
    cp = tmp_path / "progress"
    cmd = args + ["--checkpoint", str(cp), "--batch-size", "1"]
    assert main(cmd) == 0
    result = m.validate_matrix(json.loads(capsys.readouterr().out))
    assert result["executions"] == 16 and result["summary"]["killed"] == 3
    assert result["rows"][0]["cells"]["adult"]["verdict"] == "SURVIVED"
    assert "from app" not in json.dumps(result)
    assert main(cmd) == 2
    assert main(cmd + ["--resume"]) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert resumed["rows"] == result["rows"]
    assert resumed["executions"] == 4 and resumed["reused"] == 12
    assert main(cmd + ["--resume", "--context", "changed"]) == 2
    data = json.loads(cp.read_text())
    data["rows"]["adult"] = {}
    cp.write_text(json.dumps(data))
    assert main(cmd + ["--resume"]) == 2
    assert "damaged" in capsys.readouterr().err


def test_partial_resume(args, tmp_path, capsys):
    cp = tmp_path / "partial"
    cmd = args + ["--checkpoint", str(cp), "--max-mutants", "1"]
    assert main(cmd) == 0
    capsys.readouterr()
    data = json.loads(cp.read_text())
    data["rows"]["adult"] = {}
    data["checksum"] = m.digest(data["rows"])
    cp.write_text(json.dumps(data))
    assert main(cmd + ["--resume"]) == 0
    assert json.loads(capsys.readouterr().out)["reused"] == 3


def test_bad_baseline(args, tmp_path, capsys):
    p = tmp_path / "bad"
    p.write_text("""[[suite]]
name='bad'
command='{python} -c "raise SystemExit(1)"'
""")
    assert main(args + ["--suites", str(p)]) == 2
    assert "baseline failed" in capsys.readouterr().err


def test_exit_policy(args, tmp_path, capsys):
    p = tmp_path / "custom"
    p.write_text("""[[suite]]
name='custom'
command='{python} -c "from app import can_access; raise SystemExit(0 if can_access(18) else 2)"'
""")
    assert main(args + ["--suites", str(p)]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["incomplete_cells"] == 2
    p.write_text(p.read_text() + "kill_codes=[2]\n")
    assert main(args + ["--suites", str(p)]) == 1
    assert json.loads(capsys.readouterr().out)["summary"]["killed"] == 2


def test_invalid_resume(args):
    assert main(args + ["--resume"]) == 2


@pytest.mark.parametrize("data", [None, {}, {"schema": "matrix/1"}])
def test_consumer(data):
    with pytest.raises(ValueError):
        m.validate_matrix(data)
