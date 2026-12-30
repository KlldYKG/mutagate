import json

import pytest

from mutagate.cli import main
from mutagate.models import MutantEvidence
from mutagate.store import ensure_schema, write_records
from mutagate.trends import analyze, transitions


def add(db, rid, **labels):
    write_records(
        db,
        [
            MutantEvidence(rid, k, "源.py", 2, 3, "CMP_SWAP", ">", ">=", v, 1, "ok", "date", "hash")
            for k, v in labels.items()
        ],
    )


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "history.db"
    add(path, "old", a="KILLED", b="SURVIVED", c="TIMEOUT")
    add(path, "new", a="SURVIVED", b="KILLED", d="SURVIVED")
    return path


def test_compare(db, capsys):
    assert main(["trend", "--db", str(db), "--format", "json", "--fail-on-regression"]) == 1
    rows = json.loads(capsys.readouterr().out)["runs"]
    assert rows[0]["changes"] is None
    assert rows[1]["changes"] == dict(
        matched=2,
        regressed=["a"],
        recovered=["b"],
        persistent=[],
        unmatched_survivors=["d"],
        missing=1,
    )
    assert rows[0]["groups"]["源.py"]["timeout"] == 1


def test_window(db):
    rows = analyze(db, 1, "operator")["runs"]
    assert len(rows) == 1 and rows[0]["changes"] is None
    assert rows[0]["groups"]["CMP_SWAP"]["total"] == 3


def test_latest_only(db):
    add(db, "last", a="SURVIVED")
    assert main(["trend", "--db", str(db), "--fail-on-regression"]) == 0
    assert analyze(db)["runs"][-1]["changes"]["persistent"] == ["a"]


def test_disjoint(db):
    add(db, "last", z="SURVIVED")
    assert main(["trend", "--db", str(db), "--fail-on-regression"]) == 2


@pytest.mark.parametrize("n", [0, -1, 1])
def test_short(db, n):
    assert main(["trend", "--db", str(db), "--limit", str(n), "--fail-on-regression"]) == 2


def test_empty(tmp_path):
    path = tmp_path / "x"
    assert main(["trend", "--db", str(path)]) == 2
    assert not path.exists()
    ensure_schema(path)
    assert analyze(path)["runs"] == []


def test_errors():
    assert transitions({"x": "ERROR"}, {"x": "SURVIVED"})["regressed"] == []


def test_round_trip(tmp_path, capsys):
    from pathlib import Path

    from verify.fixture_repo import build_fixture_repo

    repo = tmp_path / "repo"
    a, b = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    args = [
        "check",
        "--repo",
        str(repo),
        "--base",
        a,
        "--head",
        b,
        "--strategy",
        "pair",
        "--only",
        "CMP_SWAP",
    ]
    assert main(args + ["--plan", "--format", "json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    db = tmp_path / "runs.db"
    check = args + ["--db", str(db), "--baseline-runs", "2", "--mutant-runs", "2"]
    for age, status in [(18, 0), (19, 1)]:
        cmd = f'{{python}} -c "from app import can_access; assert can_access({age})"'
        assert main(check + ["--test-cmd", cmd, "--format", "dashboard"]) == status
        html = capsys.readouterr().out
        assert plan["selected"][0]["id"] in html
        assert "2 consistent verdicts" in html
    assert main(["trend", "--db", str(db), "--fail-on-regression", "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["runs"][-1]["changes"]["regressed"] == [plan["selected"][0]["id"]]
