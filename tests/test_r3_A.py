import ast
import json
from pathlib import Path

import pytest

from mutagate import impact as m
from mutagate.cli import main
from verify.fixture_repo import build_fixture_repo


@pytest.mark.parametrize(
    "path,name",
    [
        ("src/app/api.py", "app.api"),
        ("app/__init__.py", "app"),
        ("t.py", "t"),
        ("app/src/test.py", "app.src.test"),
    ],
)
def test_names(path, name):
    assert m.qualified_module(path) == name


def test_collisions():
    index, bad = m.aliases(["app.py", "src/app.py", "src/lib.py"])
    assert index == {"lib": "src/lib.py"} and bad == ["app"]


@pytest.mark.parametrize(
    "source",
    [
        "from . import impl",
        "from .impl import x",
        "import pkg.impl as p",
        "from pkg import impl as y",
    ],
)
def test_imports(source):
    index, _ = m.aliases(["pkg/impl.py", "pkg/__init__.py"])
    assert m.resolve_edges(ast.parse(source), "pkg/api.py", index) == {
        "pkg/impl.py": [1],
        "pkg/__init__.py": [1],
    }


def test_parent_import():
    tree = ast.parse("from .. import mathx")
    assert ("pkg.mathx", 1) in m.import_names(tree, "pkg/nested/mod.py")


def test_scopes():
    tree = ast.parse(
        "x=0\nclass C:\n @wrap\n async def f(self):\n  def g():\n   return 1\n  if a or b: return g()"
    )
    symbols = m.affected_symbols(tree, [1, 2, 3, 6, 7])
    assert [s.name for s in symbols] == ["<module>", "C", "C.f", "C.f.g"]
    assert symbols[2].branches == 2 and symbols[2].lines == (3, 7)


@pytest.fixture
def graph(tmp_path):
    for path, source in {
        "src/a.py": "def f(): return 1",
        "src/b.py": "import a\nimport c",
        "src/c.py": "import b",
        "tests/test_x.py": "import c\nimport b",
        "src/z.py": "x=1",
        "bad.py": "if",
        "dynamic.py": "__import__('a')",
    }.items():
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source)
    return tmp_path


def test_paths(graph):
    result = m.analyze(graph, {"src/a.py": [1], "src/z.py": [1]})
    test = result["files"][0]["tests"][0]
    assert test["chain"] == ["tests/test_x.py", "src/b.py", "src/a.py"]
    assert test["import_lines"] == [[2], [1]]
    assert result["unmapped"] == ["src/z.py"]
    assert len(result["warnings"]) == 2
    assert '"src/b.py" -> "src/a.py"' in m.dot(result)
    assert "def" not in m.terminal(result)


def test_depth(graph):
    data = m.analyze(graph, {"src/a.py": [1]}, 1)
    assert data["unmapped"] and "depth" in data["warnings"][-1]


def test_greedy(graph):
    data = m.analyze(graph, {"src/a.py": [1], "src/b.py": [1]})
    assert data["shortlist"] == [dict(test="tests/test_x.py", adds=["src/a.py", "src/b.py"])]


def test_cli(tmp_path, capsys):
    repo = tmp_path / "project"
    start, end = build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
    args = ["impact", "--repo", str(repo), "--base", start, "--head", end]
    assert main(args + ["--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["files"][0]["symbols"][0]["name"] == "can_access"
    assert data["shortlist"]
    dest = tmp_path / "out"
    assert main(args + ["--output", str(dest)]) == 0
    assert main(args + ["--output", str(dest)]) == 2
    assert "IMPACT" in dest.read_text()
