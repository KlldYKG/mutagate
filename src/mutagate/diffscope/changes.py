"""Map a Git diff to new-side changed lines per Python file."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .git import DiffScopeError, run_git

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True, slots=True)
class ChangedFile:
    """A Python file changed between base and head, with new-side line numbers."""

    path: str
    changed_lines: frozenset[int]


def parse_changed_lines(diff_text: str) -> frozenset[int]:
    """Parse unified=0 diff text and return new-side added/modified line numbers."""
    changed: set[int] = set()
    for line in diff_text.splitlines():
        match = _HUNK_RE.match(line)
        if match is None:
            continue
        start = int(match.group(1))
        count = 1 if match.group(2) is None else int(match.group(2))
        if count > 0:
            changed.update(range(start, start + count))
    return frozenset(changed)


def changed_python_files(repo: Path, base_sha: str, head_sha: str) -> list[ChangedFile]:
    """Return changed ``.py`` files (base..head) with their new-side changed lines.

    Rename detection is disabled: a renamed file is treated as a new file, so
    every line in the head version counts as changed. Deleted files have no
    new-side lines and are omitted. Results are sorted by POSIX relative path.
    """
    names_proc = run_git(
        repo,
        [
            "diff",
            "--name-only",
            "-z",
            "--diff-filter=ACMR",
            "--no-renames",
            base_sha,
            head_sha,
            "--",
            "*.py",
        ],
    )
    if names_proc.returncode != 0:
        raise DiffScopeError("git diff --name-only failed while listing changed files")
    raw_names = names_proc.stdout.split("\0")
    names = sorted({name for name in raw_names if name})

    changed_files: list[ChangedFile] = []
    for name in names:
        if not name.endswith(".py"):
            continue
        diff_proc = run_git(
            repo,
            [
                "diff",
                "--unified=0",
                "--no-color",
                "--no-ext-diff",
                "--no-renames",
                base_sha,
                head_sha,
                "--",
                name,
            ],
        )
        if diff_proc.returncode != 0:
            raise DiffScopeError(f"git diff failed for changed file: {name}")
        lines = parse_changed_lines(diff_proc.stdout)
        if lines:
            changed_files.append(ChangedFile(path=name, changed_lines=lines))
    return changed_files
