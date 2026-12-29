import itertools
import random

import pytest

from mutagate import portfolio as p


def sample():
    names = ["b", "a", "both", "none"]
    rows = []
    for i in range(2):
        cells = {
            name: dict(
                verdict="KILLED" if name in (names[i], "both") else "SURVIVED",
                duration_ms=2,
                reason="why",
            )
            for name in names
        }
        rows.append(
            dict(
                id=str(i),
                file="a.py",
                operator="op",
                line=1,
                col=2,
                original="1",
                mutated="2",
                cells=cells,
            )
        )
    return dict(
        rows=rows,
        signature="s",
        head="h",
        suites=[dict(name=n, cost=c) for n, c in zip(names, [2, 2, 3, 1], strict=True)],
        summary={"incomplete_cells": 0},
    )


@pytest.mark.parametrize(
    "budget,kills,cost,chosen",
    [(0, 0, 0, []), (1, 0, 0, []), (2, 1, 2, ["a"]), (3, 2, 3, ["both"]), (8, 2, 3, ["both"])],
)
def test_frontier(budget, kills, cost, chosen):
    result = p.solve(sample(), budget)
    assert (result["killed"], result["cost"], result["selected"]) == (kills, cost, chosen)
    assert result["frontier"][-1]["cost"] == cost


@pytest.mark.parametrize("seed", range(20))
def test_exact_against_exhaustive(seed):
    rng = random.Random(seed)
    items = [p.Option(str(i), rng.randrange(1, 8), rng.randrange(256)) for i in range(7)]
    budget = rng.randrange(1, 20)
    choices = []
    for n in range(len(items) + 1):
        for group in itertools.combinations(items, n):
            cost = sum(x.cost for x in group)
            if cost <= budget:
                choices.append((-p.union(group).bit_count(), cost, n, tuple(s.name for s in group)))
    result, frontier = p.exact(items, budget)
    assert result == min(choices)[3]
    assert all(
        a["cost"] < b["cost"] and a["killed"] < b["killed"]
        for a, b in zip(frontier, frontier[1:], strict=False)
    )


def test_required():
    result = p.solve(sample(), 4, required=["none"])
    assert result["selected"] == ["both", "none"]
    assert result["frontier"][0]["cost"] == 1
    with pytest.raises(ValueError):
        p.solve(sample(), 1, required=["a"])
    with pytest.raises(ValueError):
        p.solve(sample(), 1, required=["bad"])


def test_fallback(monkeypatch):
    assert p.exact(p.options(sample()), 8, limit=1) is None
    monkeypatch.setattr(p, "exact", lambda *_: None)
    assert p.solve(sample())["method"] == "greedy"
    with pytest.raises(ValueError):
        p.solve(sample(), method="exact")


def test_unknown():
    d = sample()
    for cell in d["rows"][0]["cells"].values():
        cell["verdict"] = "TIMEOUT"
    report = p.solve(d, 0)
    assert [r["state"] for r in report["rows"]] == ["unknown", "omitted"]
    assert report["metrics"][0]["incomplete"] == 1


def test_overlap():
    data = sample()
    report = p.solve(data)
    assert report["overlap"][0]["common"] == 0
    assert not report["metrics"][-1]["alternatives"]
    data["suites"][-1]["cost"] = 2
    assert "a" in p.solve(data)["metrics"][-1]["alternatives"]
    assert not any(x["unique"] for x in report["metrics"])


def test_escaping():
    data = sample()
    data["rows"][0]["file"] = "=bad</script>"
    report = p.solve(data)
    page = p.html(data, report)
    assert page.count("</script>") == 1 and "&lt;/script&gt;" in page
    assert "'=bad" in p.export_csv(data, report)
    assert "observable" in p.terminal(report)


def test_empty():
    data = sample()
    data["rows"] = []
    assert p.solve(data)["selected"] == []
    assert all(pair["jaccard"] is None for pair in p.solve(data)["overlap"])
