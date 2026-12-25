"""Path filtering rules for mutable Python files."""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase

HARD_EXCLUDED_PARTS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        ".tox",
        ".nox",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "build",
        "dist",
        "node_modules",
        "site-packages",
        "tests",
    }
)
_WILDCARD_CHARS = frozenset("*?[")


def normalize_relpath(path: str) -> str:
    """Normalize a repository-relative path to POSIX form without a leading ./."""
    normalized = path.replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def _normalize_pattern(pattern: str) -> str:
    normalized = pattern.replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.rstrip("/")


def matches_pattern(relpath: str, pattern: str) -> bool:
    """Match a relative POSIX path against a glob or literal path/prefix pattern."""
    normalized = _normalize_pattern(pattern)
    if not normalized:
        return False
    if any(ch in normalized for ch in _WILDCARD_CHARS):
        return fnmatchcase(relpath, normalized)
    return relpath == normalized or relpath.startswith(normalized + "/")


def is_test_path(relpath: str) -> bool:
    """Return True for test modules, test packages and pytest infrastructure."""
    parts = relpath.split("/")
    name = parts[-1]
    if "tests" in parts[:-1]:
        return True
    if name == "conftest.py":
        return True
    return fnmatchcase(name, "test_*.py") or fnmatchcase(name, "*_test.py")


def is_mutable_python_path(
    relpath: str,
    include: Iterable[str] = (),
    exclude: Iterable[str] = (),
) -> bool:
    """Apply hard exclusions, user excludes and optional user includes, in order."""
    normalized = normalize_relpath(relpath)
    if not normalized.endswith(".py"):
        return False
    parts = normalized.split("/")
    if any(part in HARD_EXCLUDED_PARTS for part in parts):
        return False
    if is_test_path(normalized):
        return False
    if any(matches_pattern(normalized, pattern) for pattern in exclude):
        return False
    include_patterns = tuple(include)
    if include_patterns and not any(
        matches_pattern(normalized, pattern) for pattern in include_patterns
    ):
        return False
    return True
