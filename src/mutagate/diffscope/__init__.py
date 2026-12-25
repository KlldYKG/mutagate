"""Diff-scope analysis: repository validation, snapshot export and changed-line mapping."""

from __future__ import annotations

from .changes import ChangedFile, changed_python_files, parse_changed_lines
from .git import DiffScopeError, resolve_commit, validate_repository
from .path_filter import (
    HARD_EXCLUDED_PARTS,
    is_mutable_python_path,
    is_test_path,
    matches_pattern,
    normalize_relpath,
)
from .snapshot import export_snapshot

__all__ = [
    "HARD_EXCLUDED_PARTS",
    "ChangedFile",
    "DiffScopeError",
    "changed_python_files",
    "export_snapshot",
    "is_mutable_python_path",
    "is_test_path",
    "matches_pattern",
    "normalize_relpath",
    "parse_changed_lines",
    "resolve_commit",
    "validate_repository",
]
