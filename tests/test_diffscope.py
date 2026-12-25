"""Tests for diff-scope analysis: Git resolution, snapshots, hunks and path filters."""

from __future__ import annotations

import pytest

from mutagate.diffscope import (
    DiffScopeError,
    changed_python_files,
    export_snapshot,
    is_mutable_python_path,
    parse_changed_lines,
    resolve_commit,
    validate_repository,
)
from tests.helpers import build_two_commit_repo, commit_all, git, init_repo, tree_snapshot


def test_parse_changed_lines_handles_added_ranges() -> None:
    diff_text = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1 +1 @@
-old
+new
@@ -10,0 +11,3 @@ def f():
+a
+b
+c
@@ -20,2 +22,0 @@
-gone1
-gone2
@@ -30,2 +30,2 @@
-x
-y
+p
+q
"""
    assert parse_changed_lines(diff_text) == frozenset({1, 11, 12, 13, 30, 31})


def test_parse_changed_lines_ignores_non_hunk_lines() -> None:
    assert parse_changed_lines("@@ not-a-hunk\n+1\n") == frozenset()
    assert parse_changed_lines("") == frozenset()


def test_repository_validation_and_ref_resolution(tmp_path) -> None:
    repo = tmp_path / "repo"
    files = {"app.py": "def f():\n    return 1\n"}
    base_sha = init_repo(repo, files)
    files["app.py"] = "def f():\n    return 2\n"
    (repo / "app.py").write_text(files["app.py"], encoding="utf-8")
    head_sha = commit_all(repo, "head")

    validate_repository(repo)
    assert resolve_commit(repo, "HEAD") == head_sha
    assert resolve_commit(repo, base_sha[:10]) == base_sha

    non_repo = tmp_path / "plain"
    non_repo.mkdir()
    with pytest.raises(DiffScopeError, match="not a git repository"):
        validate_repository(non_repo)
    with pytest.raises(DiffScopeError, match="does not exist"):
        validate_repository(tmp_path / "missing")
    with pytest.raises(DiffScopeError, match="invalid git ref"):
        resolve_commit(repo, "--all")
    with pytest.raises(DiffScopeError, match="cannot resolve"):
        resolve_commit(repo, "no-such-ref")
    assert head_sha != base_sha


def test_export_snapshot_is_readonly_and_matches_head(tmp_path) -> None:
    repo = tmp_path / "repo"
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {"app.py": "VALUE = 1\n", "gone.py": "OLD = True\n", "keep.txt": "base\n"},
        {
            "app.py": "VALUE = 2\n",
            "gone.py": None,
            "pkg/mod.py": "def answer():\n    return 42\n",
            "tests/test_app.py": "def test_ok():\n    assert True\n",
            "keep.txt": "changed\n",
        },
    )
    before_hashes = tree_snapshot(repo)
    before_status = git(repo, "status", "--porcelain").stdout
    before_head = git(repo, "rev-parse", "HEAD").stdout.strip()

    snapshot = tmp_path / "snapshot"
    result = export_snapshot(repo, head_sha, snapshot)

    assert result == snapshot
    assert (snapshot / "app.py").read_text(encoding="utf-8") == "VALUE = 2\n"
    assert (snapshot / "pkg" / "mod.py").is_file()
    assert (snapshot / "keep.txt").read_text(encoding="utf-8") == "changed\n"
    assert not (snapshot / "gone.py").exists()
    assert not (snapshot / ".git").exists()
    assert not (snapshot / ".gitignore").exists()

    assert tree_snapshot(repo) == before_hashes
    assert git(repo, "status", "--porcelain").stdout == before_status == ""
    assert git(repo, "rev-parse", "HEAD").stdout.strip() == before_head == head_sha
    assert base_sha != head_sha
    with pytest.raises(DiffScopeError, match="already exists"):
        export_snapshot(repo, head_sha, snapshot)


def test_changed_python_files_maps_new_side_lines(tmp_path) -> None:
    repo = tmp_path / "repo"
    base_files = {
        "app.py": "def f(x):\n    a = 1\n    b = 2\n    c = 3\n    return x + a + b + c\n",
        "old.py": "OLD = 1\n",
        "renamed.py": "def r():\n    return 1\n",
        "pkg/mod.py": "def answer():\n    return 1\n",
        "tests/test_app.py": "def test_f():\n    assert True\n",
        "notes.txt": "hello\n",
    }
    head_files = {
        "app.py": "def f(x):\n    a = 1\n    b = 20\n    c = 3\n    return x + a + b + c\n",
        "old.py": None,
        "renamed.py": None,
        "renamed_new.py": "def r():\n    return 1\n",
        "pkg/mod.py": "def answer():\n    return 2\n",
        "new_file.py": "def new():\n    return 0\n",
        "tests/test_app.py": "def test_f():\n    assert 1 == 1\n",
        "notes.txt": "changed\n",
    }
    base_sha, head_sha = build_two_commit_repo(repo, base_files, head_files)

    changed = changed_python_files(repo, base_sha, head_sha)
    by_path = {item.path: item for item in changed}
    assert sorted(by_path) == [
        "app.py",
        "new_file.py",
        "pkg/mod.py",
        "renamed_new.py",
        "tests/test_app.py",
    ]
    assert by_path["app.py"].changed_lines == frozenset({3})
    assert by_path["pkg/mod.py"].changed_lines == frozenset({2})
    assert by_path["new_file.py"].changed_lines == frozenset({1, 2})
    assert by_path["renamed_new.py"].changed_lines == frozenset({1, 2})
    assert by_path["tests/test_app.py"].changed_lines == frozenset({2})
    assert "old.py" not in by_path
    assert all(item.path.endswith(".py") for item in changed)


def test_pure_deletion_file_has_no_new_side_lines(tmp_path) -> None:
    repo = tmp_path / "repo"
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {"app.py": "def f():\n    x = 1\n    return x\n", "keep.py": "A = 1\n"},
        {"app.py": "def f():\n    # comment only\n    return 1\n"},
    )
    changed = changed_python_files(repo, base_sha, head_sha)
    by_path = {item.path: item for item in changed}
    # The replacement hunk yields new side lines 2-3; keep.py has no diff.
    assert set(by_path) == {"app.py"}
    assert by_path["app.py"].changed_lines == frozenset({2, 3})


@pytest.mark.parametrize(
    ("relpath", "include", "exclude", "expected"),
    [
        ("app.py", (), (), True),
        ("src/pkg/app.py", (), (), True),
        ("tests/test_app.py", (), (), False),
        ("src/tests/helper.py", (), (), False),
        ("test_app.py", (), (), False),
        ("pkg/app_test.py", (), (), False),
        ("conftest.py", (), (), False),
        ("README.md", (), (), False),
        ("app.PY", (), (), False),
        (".venv/lib/site.py", (), (), False),
        ("src/__pycache__/x.py", (), (), False),
        ("build/gen.py", (), (), False),
        ("src/app.py", ("src",), (), True),
        ("src/pkg/app.py", ("src/*.py",), (), True),
        ("src/pkg/app.py", ("other",), (), False),
        ("src/gen/app.py", (), ("src/gen",), False),
        ("src/gen/app.py", (), ("gen",), True),
        ("src/gen/app.py", (), ("*/gen/*",), False),
        ("tests/test_app.py", ("tests",), (), False),
        ("tests/helper.py", ("**",), (), False),
    ],
)
def test_mutable_path_rules(relpath, include, exclude, expected) -> None:
    assert is_mutable_python_path(relpath, include, exclude) is expected


def test_changed_python_files_rejects_missing_ref(tmp_path) -> None:
    repo = tmp_path / "repo"
    sha = init_repo(repo, {"app.py": "A = 1\n"})
    with pytest.raises(DiffScopeError):
        changed_python_files(repo, sha, "does-not-exist")
