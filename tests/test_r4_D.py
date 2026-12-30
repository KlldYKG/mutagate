from itertools import permutations

import pytest

from mutagate import contribution as c


def matrix():
    return dict(
        signature="s",
        suites=[dict(name=n, cost=1) for n in "abcd"],
        rows=[
            dict(
                id=str(i),
                cells={n: dict(verdict="KILLED" if n in owners else "SURVIVED") for n in "abcd"},
            )
            for i, owners in enumerate(["ab", "ab", "ac", "c", "d", ""])
        ],
    )


@pytest.mark.parametrize("mode", ["raw", "behavior"])
def test_exact_by_permutation(mode):
    report = c.analyze(matrix(), mode)
    rows = report["units"]
    for metric in report["metrics"]:
        amount = 0
        for order in permutations("abcd"):
            before = order[: order.index(metric["name"])]
            amount += c.value(rows, (*before, metric["name"])) - c.value(rows, before)
        assert metric["shapley"] == pytest.approx(amount / 24)
    assert report["allocation"] == report["covered"]


def test_removal():
    result = c.analyze(matrix(), "raw", remove=["a", "b"])
    assert result["scenario"]["lost_ids"] == ["0", "1"]
    assert result["pairs"][0]["extra_joint_loss"] == 2
    assert all(m["exclusive"] == 0 for m in result["metrics"] if m["name"] in "ab")


def test_mc():
    result = c.analyze(matrix(), samples=3000, seed=12)
    for m in result["metrics"]:
        assert abs(m["estimate"]["mean"] - m["shapley"]) < 0.08
    assert result == c.analyze(matrix(), samples=3000, seed=12)


def test_subset():
    result = c.analyze(matrix(), select=["b"], remove=["b"])
    assert result["covered"] == 1 and result["scenario"]["remaining"] == 0
    with pytest.raises(ValueError):
        c.analyze(matrix(), select=["b"], remove=["a"])


def test_invalid():
    with pytest.raises(ValueError):
        c.analyze(matrix(), samples=0)


def test_escape():
    data = matrix()
    data["rows"][0]["id"] = "</script><img>"
    page = c.html(c.analyze(data))
    assert page.count("</script>") == 1 and "&lt;img&gt;" in page


def test_incomplete():
    data = matrix()
    data["rows"][0]["cells"]["a"]["verdict"] = "ERROR"
    assert c.analyze(data)["excluded"] == ["0"]
