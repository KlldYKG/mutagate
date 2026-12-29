import json
from pathlib import Path

import pytest

from mutagate.cli import main
from mutagate.config import Config, ConfigError
from mutagate.mutators.budget import restrict
from mutagate.mutators.extended import CATALOG, generate_extended
from verify.fixture_repo import build_fixture_repo


def produce(expr, ops=CATALOG, lines=(2,)):
    return generate_extended("lib.py", f"def f(x):\n    return {expr}  # unchanged\n", lines, ops)


@pytest.mark.parametrize("name", CATALOG)
def test_examples(name):
    rule = CATALOG[name]
    result = produce(rule.before, [name])
    assert len(result) == 1
    candidate = result[0]
    assert "".join(rule.after.split()) in "".join(candidate.mutated_source.split())
    assert candidate.mutated_source.endswith("# unchanged\n")
    compile(candidate.mutated_source, "lib.py", "exec")
    assert not produce(rule.before, [name], [1])


@pytest.mark.parametrize(
    "expr,op,expected",
    [
        ("x not in y", "MEMBER_SWAP", "x in y"),
        ("x is not None", "IDENTITY_SWAP", "x is None"),
        ("x < -2", "LIMIT_UP", "x < -1"),
        ("x < 0x12", "LIMIT_DOWN", "x < 17"),
        ("x[-1]", "INDEX_NEXT", "x[0]"),
        ("sorted(x,)", "SORT_ORDER", "sorted(x, reverse=True)"),
        ("range(1,n,1)", "RANGE_STOP", "range(1,(n) - 1,1)"),
        ("math.ceil(x)", "ROUND_SWAP", "math.floor(x)"),
        ("x | y", "BIT_SWAP", "x & y"),
        ("x >> 1", "SHIFT_SWAP", "x << 1"),
    ],
)
def test_variants(expr, op, expected):
    assert expected in produce(expr, [op])[0].mutated_source


@pytest.mark.parametrize(
    "expr",
    [
        "range(4,1,-1)",
        "sorted(x,reverse=False)",
        "range(*xs)",
        "x<True",
        "obj.min(a,b)",
        "obj.abs(x)",
        "xs[1:3:-1]",
        "x[y]",
        "sorted(x for x in xs)",
    ],
)
def test_skip(expr):
    assert not produce(expr, set(CATALOG) - {"SIGN_SWAP"})


def test_columns():
    a, b = produce("中文 < 3 < 4", ["LIMIT_UP"])
    assert a.col == len("    return 中文 < ") + 1
    assert a.original == "3" and b.original == "4"
    assert a.mutant_id != b.mutant_id
    assert "中文 < 4 < 4" in a.mutated_source


def test_scope():
    text = "x=min(1,2)\n@wrap(abs(x))\nasync def f(x=abs(2)):\n return max(x,1)"
    items = generate_extended("x.py", text, range(1, 5), CATALOG)
    assert len(items) == 1 and items[0].line == 4


def test_flags():
    assert not restrict(Config(), None).extended
    assert len(restrict(Config(), None, True).extended) == len(CATALOG)
    assert restrict(Config(), ["CMP_SWAP", "LIMIT_UP"], True).extended == ("LIMIT_UP",)
    with pytest.raises(ConfigError):
        restrict(Config(), ["BAD"])


def test_catalog(capsys):
    assert main(["extensions", "--family", "numeric", "--format", "json"]) == 0
    assert set(json.loads(capsys.readouterr().out)["rules"]) == {
        "BIT_SWAP",
        "SHIFT_SWAP",
        "SIGN_SWAP",
    }


def test_real_check(tmp_path, capsys):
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
        "--only",
        "LIMIT_UP",
        "--format",
        "json",
    ]
    assert main(args + ["--plan"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert (
        main(
            args + ["--test-cmd", '{python} -c "from app import can_access; assert can_access(18)"']
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["mutants"][0]["id"] == plan["selected"][0]["id"]
    assert result["summary"]["killed"] == 1 and "extended" in result["operator_catalog_version"]
