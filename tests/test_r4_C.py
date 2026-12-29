import json
from pathlib import Path

import pytest

from mutagate import adaptive as a
from mutagate.cli import main
from verify.fixture_repo import build_fixture_repo

items = [dict(id=str(i), operator="OP") for i in range(4)]
groups = [dict(name="a", cost=1), dict(name="b", cost=3)]


def cell(v):
    return dict(verdict=v, duration_ms=2, reason="ok")


def test_bits():
    assert 0 < a.information(1, 1) < a.information(0, 0) < 1
    assert a.information(4, 2) == pytest.approx(a.information(2, 4))


@pytest.mark.parametrize("method", a.METHODS)
def test_budget(method):
    calls = []

    def observe(i, g):
        assert (i, g) not in calls
        calls.append((i, g))
        return cell("SURVIVED")

    result = a.schedule(items, groups, observe, 3, method)
    assert len(calls) == 3 and result["unseen"] == 5
    assert sum(len(row["cells"]) for row in result["rows"].values()) == 3
    assert result["survived"] + result["unknown"] == 4
    assert result["score_bounds"][0] == 0


def test_early_exit():
    result = a.schedule(items, groups, lambda i, g: cell("KILLED"), 8)
    assert result["executed"] == 4 and result["killed"] == 4
    assert result["stop"] == "decided" and result["score_bounds"] == [1, 1]
    assert result["complete_fraction"] == 0.5


def test_error():
    result = a.schedule(items, groups, lambda i, g: cell("ERROR"), 8)
    assert result["invalid"] == 8 and result["unknown"] == 4
    assert result["complete_fraction"] == 0


def test_cost():
    result = a.schedule(items, groups, lambda i, g: cell("SURVIVED"), 8, max_cost=2)
    assert result["executed"] == 2 and result["stop"] == "cost"


def test_no_peeking():
    class Guard(dict):
        def __getitem__(self, key):
            if key == "b":
                raise AssertionError("unobserved cell read")
            return super().__getitem__(key)

    data = dict(rows=[dict(item, cells=Guard(a=cell("SURVIVED"))) for item in items], suites=groups)
    assert a.replay(data, 2)["executed"] == 2


def test_live(tmp_path, capsys):
    repo = tmp_path / "r"
    start, end = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    args = [
        "adaptive",
        "--repo",
        str(repo),
        "--base",
        start,
        "--head",
        end,
        "--suites",
        "examples/round3/suites.toml",
        "--budget",
        "1",
        "--only",
        "CMP_SWAP",
    ]
    assert main(args) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["executed"] == 1 and r["unknown"] == 1
    assert r["baseline_commands"] == 4 and r["trace"][0]["suite"] == "adult"
