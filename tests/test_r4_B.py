import json
from pathlib import Path

import pytest

from mutagate import witness as w
from mutagate.cli import main
from verify.fixture_repo import build_fixture_repo

SOURCE = "def f(age):\n allowed=age>=18\n return allowed"
VARIANTS = {"x": SOURCE.replace(">=", ">"), "y": SOURCE.replace("18", "19")}


@pytest.mark.parametrize("domain,expected", [("int", None), ("half", 18.5)])
def test_difference(domain, expected):
    result = w.search(SOURCE, VARIANTS, "f", w.grid(0, 30, domain), 100)
    pair = result["pairs"][0]["witness"]
    assert (pair["input"] if pair else None) == expected
    assert result["results"][0]["witness"]["first_probe"] == 1
    assert result["exhausted"]


def test_branch():
    fn = w.function("def f(price):\n if price>=100: return price*0.8\n return price", "f")
    assert w.evaluate(fn, 100)["value"] == 80
    assert w.evaluate(fn, 99)["value"] == 99


@pytest.mark.parametrize(
    "s",
    [
        "return input()",
        "return x.a",
        "return [x]",
        "while x: pass",
        "import os",
        "return x**100",
        "return (lambda: x)()",
    ],
)
def test_reject(s):
    with pytest.raises(ValueError):
        w.function("def f(x):\n " + s, "f")


def test_errors():
    fn = w.function("def f(x):return 1/x", "f")
    assert w.evaluate(fn, 0)["value"] == "ZeroDivisionError"
    assert w.draft("f", 0, w.evaluate(fn, 0)) is None


def test_boolean():
    fn = w.function("def f(x):return x and 1/x", "f")
    assert w.evaluate(fn, False)["value"] is False
    assert w.grid(0, 1, "bool") == [False, True]


def test_budget():
    r = w.search(SOURCE, VARIANTS, "f", list(range(20)), 2, "linear")
    assert not r["exhausted"] and r["results"][0]["status"] == "not_observed"


def test_bad_domain():
    with pytest.raises(ValueError):
        w.grid(-10000, 10000, "half")


def test_real(tmp_path, capsys):
    repo = tmp_path / "repo"
    a, b = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    assert (
        main(
            [
                "witness",
                "--repo",
                str(repo),
                "--base",
                a,
                "--head",
                b,
                "--function",
                "can_access",
                "--file",
                "app.py",
                "--domain",
                "half",
                "--only",
                "CMP_SWAP",
                "--only",
                "LIMIT_UP",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["pairs"][0]["witness"]["input"] == 18.5
