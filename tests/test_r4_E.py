import pytest

from mutagate.adaptive import METHODS
from mutagate.study import benchmark, paired, render


def sample():
    rows = []
    for i in range(4):
        cells = {}
        for name in "ab":
            cells[name] = dict(
                verdict="KILLED" if i == 0 or name == "b" else "SURVIVED",
                duration_ms=3,
                reason="verified",
            )
        rows.append(dict(id=str(i), operator="OP", cells=cells))
    return dict(signature="demo", rows=rows, suites=[dict(name=n, cost=1) for n in "ab"])


def test_full():
    report = benchmark(sample(), [8], 3)
    assert report["full"]["executions"] == 8
    for method in METHODS:
        stats = report["points"][0]["methods"][method]
        assert stats["hit_recall"]["mean"] == 1
        assert stats["cluster_recall"]["mean"] == 1
        assert stats["executions"]["maximum"] <= 8
    assert "Cluster recall" in render(report)


def test_paired():
    result = paired([{"x": 3}, {"x": 0}], [{"x": 1}, {"x": 1}], "x")
    assert result["wins"] == result["losses"] == 1
    assert result["delta"]["mean"] == 0.5


def test_reproduce():
    d = sample()
    a = benchmark(d, [3], 5, 10, True)
    assert a == benchmark(d, [3], 5, 10, True)
    assert len(a["points"][0]["observations"]["adaptive"]) == 5


def test_exclusions():
    d = sample()
    d["rows"][0]["cells"]["a"]["verdict"] = "TIMEOUT"
    assert benchmark(d, [1], 1)["excluded"] == ["0"]


def test_no_kills():
    d = sample()
    for row in d["rows"]:
        for cell in row["cells"].values():
            cell["verdict"] = "SURVIVED"
    assert benchmark(d, [2], 1)["full"]["hit_recall"] is None


@pytest.mark.parametrize("budget,seeds", [(0, 1), (9, 1), (1, 0), (1, 1001)])
def test_invalid(budget, seeds):
    with pytest.raises(ValueError):
        benchmark(sample(), [budget], seeds)


def test_sensitivity():
    from mutagate.sensitivity import boundary_trial, instability_trial

    assert [r["result"] for r in instability_trial()] == [
        "SURVIVED",
        "KILLED",
        "ERROR",
        "ERROR",
        "ERROR",
    ]
    hits = boundary_trial()["hits"]
    assert hits["boundary"] == 360 and hits["linear"] == 60 and 0 < hits["random"] < 60
