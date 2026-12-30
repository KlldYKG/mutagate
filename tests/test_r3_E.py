import copy
import json
import sqlite3
from pathlib import Path

import pytest

from mutagate import archive as a
from mutagate.cli import main
from mutagate.matrix import summary
from verify.fixture_repo import build_fixture_repo


def data(verdict="KILLED"):
    rows = [
        dict(
            id="k",
            file="app.py",
            operator="CMP_SWAP",
            line=2,
            col=5,
            original=">=",
            mutated=">",
            source_digest="abc",
            cells={"api": dict(reason="ok", duration_ms=2, verdict=verdict)},
        )
    ]
    return dict(
        schema="matrix/1",
        signature="s",
        tool="t",
        python="3",
        platform="p",
        base="a",
        head="b",
        rows=rows,
        summary=summary(rows),
        suites=[dict(name="api", cost=1, timeout=5, kill_codes=[1], command_digest="f")],
        baseline_runs=1,
        mutant_runs=1,
    )


def test_roundtrip(tmp_path):
    db = tmp_path / "db"
    a.add(db, "one", data())
    a.add(db, "two", data("TIMEOUT"))
    assert a.get(db, "one") == data()
    assert a.inventory(db, 1)[0]["name"] == "two"
    assert not a.audit(db)["problems"]
    with pytest.raises(ValueError):
        a.add(db, "one", data("ERROR"))
    assert a.get(db, "one") == data()
    with pytest.raises(ValueError):
        a.get(db, "nope")


def test_damage(tmp_path):
    db = tmp_path / "db"
    a.add(db, "t", data())
    with sqlite3.connect(db) as conn:
        conn.execute(f"UPDATE {a.TABLE} SET payload='{{}}'")
    assert a.audit(db)["problems"]
    with pytest.raises(ValueError):
        a.get(db, "t")


def test_missing(tmp_path):
    db = tmp_path / "missing"
    with pytest.raises(ValueError):
        a.inventory(db, 5)
    assert not db.exists()


@pytest.mark.parametrize("bad", ["", "a b", "a/b", "x;", "x" * 81])
def test_name(bad):
    with pytest.raises(ValueError):
        a.validate_name(bad)


@pytest.mark.parametrize(
    "text",
    [
        "[bad]",
        "gate=1",
        "[gate]\nfoo=3",
        "[gate]\nmin_score=101",
        "[gate]\nmin_matched=0",
        "[gate]\nmin_overlap=-1",
        "[operator]\nabc=true",
        "[operator]\na=101",
    ],
)
def test_bad_policy(text):
    with pytest.raises(ValueError):
        a.read_policy(text)


@pytest.mark.parametrize(
    "verdict,code", [("KILLED", 0), ("SURVIVED", 1), ("TIMEOUT", 1), ("ERROR", 1)]
)
def test_default(verdict, code):
    result, status = a.gate(data(), data(verdict), a.read_policy(""))
    assert status == code
    assert len(result["comparison"]["regressions"]) == int(verdict == "SURVIVED")
    assert result["status"] in a.present(result)


def test_changed():
    other = data()
    other["rows"][0]["source_digest"] = "new"
    result, code = a.gate(data(), other, a.read_policy(""))
    assert code == 2 and result["comparison"]["changed_sources"] == ["k"]


def test_groups():
    other = data()
    other["suites"][0]["command_digest"] = "new"
    result, code = a.gate(data(), other, a.read_policy("[gate]\nmax_lost_cells=0"))
    assert code == 2 and result["comparison"]["groups"]["changed"] == ["api"]


def test_missing_op():
    assert a.gate(data(), data(), a.read_policy("[operator]\nFOO=10"))[1] == 2


def test_cell_loss():
    old = data()
    old["suites"].append(dict(old["suites"][0], name="unit"))
    old["rows"][0]["cells"]["unit"] = dict(old["rows"][0]["cells"]["api"])
    new = copy.deepcopy(old)
    new["rows"][0]["cells"]["unit"]["verdict"] = "SURVIVED"
    result, code = a.gate(old, new, a.read_policy("[gate]\nmax_lost_cells=0"))
    assert code == 1 and result["failed"] == ["max_lost_cells"]
    assert not result["comparison"]["regressions"]


def test_overlap():
    old = data()
    new = copy.deepcopy(old)
    new["rows"].append(dict(new["rows"][0], id="k2"))
    new["summary"] = summary(new["rows"])
    assert a.gate(old, new, a.read_policy("[gate]\nmin_overlap=51"))[1] == 2
    assert a.gate(old, new, a.read_policy("[gate]\nmin_overlap=50"))[1] == 0


def test_pipeline(tmp_path, capsys):
    repo = tmp_path / "repo"
    start, end = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    common = ["--repo", str(repo), "--base", start, "--head", end]
    assert main(["impact", *common, "--strict"]) == 0
    db = tmp_path / "db"
    args = ["--db", str(db)]
    for name, code in [("suites", 0), ("weak", 1)]:
        path = tmp_path / (name + ".json")
        assert (
            main(
                [
                    "matrix",
                    *common,
                    "--suites",
                    f"examples/round3/{name}.toml",
                    "--only",
                    "CMP_SWAP",
                    "--only",
                    "LIMIT_UP",
                    "--only",
                    "LIMIT_DOWN",
                    "--output",
                    str(path),
                ]
            )
            == code
        )
        assert main(["archive", "add", *args, "--name", name, "--matrix", str(path)]) == 0
    assert main(["archive", "audit", *args]) == 0
    capsys.readouterr()
    assert (
        main(
            [
                "archive",
                "gate",
                *args,
                "--before",
                "suites",
                "--after",
                "weak",
                "--format",
                "json",
                "--policy",
                "examples/round3/gate.toml",
            ]
        )
        == 1
    )
    assert len(json.loads(capsys.readouterr().out)["comparison"]["regressions"]) == 3
    assert (
        main(
            [
                "archive",
                "gate",
                *args,
                "--before",
                "weak",
                "--after",
                "suites",
                "--policy",
                "examples/round3/gate.toml",
            ]
        )
        == 0
    )
    dest = tmp_path / "x.json"
    assert main(["archive", "export", *args, "--name", "suites", "--output", str(dest)]) == 0
    assert (
        main(
            [
                "portfolio",
                "--matrix",
                str(dest),
                "--budget",
                "3",
                "--format",
                "json",
                "--output",
                str(tmp_path / "plan"),
            ]
        )
        == 0
    )
    assert json.loads((tmp_path / "plan").read_text())["selected"] == ["both"]
