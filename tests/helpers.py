"""Shared helpers for building throwaway Git repositories in tests."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

FIXED_GIT_ENV: dict[str, str] = {
    "GIT_AUTHOR_NAME": "Mutagate Fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "Mutagate Fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
}


def git(
    repo: Path,
    *args: str,
    check: bool = True,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run git in ``repo`` with signing/autocrlf disabled and fixed identity."""
    full_env = os.environ.copy()
    full_env.update(FIXED_GIT_ENV)
    if env:
        full_env.update(env)
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.autocrlf=false",
            "-c",
            "core.safecrlf=false",
            *args,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=full_env,
        check=False,
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )
    return proc


def apply_files(root: Path, files: Mapping[str, str | None]) -> None:
    """Write ``str`` values as UTF-8 files and delete ``None`` entries."""
    for relpath, content in files.items():
        target = root / relpath
        if content is None:
            if target.exists():
                target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")


def commit_all(repo: Path, message: str) -> str:
    """Stage everything and create a commit; return the full HEAD SHA."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def init_repo(
    repo: Path,
    files: Mapping[str, str | None] | None = None,
    *,
    message: str = "base",
    commit: bool = True,
) -> str:
    """Initialize a fresh repository, optionally applying files and committing."""
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    if files:
        apply_files(repo, files)
    if commit:
        return commit_all(repo, message)
    return ""


def build_two_commit_repo(
    repo: Path,
    base_files: Mapping[str, str | None],
    head_files: Mapping[str, str | None],
    *,
    base_message: str = "base",
    head_message: str = "head",
) -> tuple[str, str]:
    """Create base commit, apply head changes (None deletes), create head commit."""
    base_sha = init_repo(repo, base_files, message=base_message)
    apply_files(repo, head_files)
    head_sha = commit_all(repo, head_message)
    return base_sha, head_sha


def run_cli(
    *args: object,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Invoke ``python -m mutagate ...`` and capture UTF-8 output."""
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, "-m", "mutagate", *(str(arg) for arg in args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd) if cwd is not None else None,
        env=full_env,
        check=False,
    )


def tree_snapshot(root: Path) -> dict[str, str]:
    """Return relative POSIX path -> sha256 for every non-.git file in ``root``."""
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        result[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _parse_yaml_scalar(raw: str) -> object:
    text = raw.strip()
    if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
        return json.loads(text)
    if text == "true":
        return True
    if text == "false":
        return False
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


def parse_expected_yaml(text: str) -> dict[str, object]:
    """Parse the small YAML subset used by fixture expected.yaml files.

    Supports top-level scalars, one level of ``key:`` lists of mappings and
    JSON-quoted strings / booleans / integers. No third-party YAML library is
    needed to keep the test dependency set minimal.
    """
    result: dict[str, object] = {}
    current_list_key: str | None = None
    current_item: dict[str, object] | None = None
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()
        if indent == 0:
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"invalid expected.yaml line: {raw_line!r}")
            key = key.strip()
            if value.strip() == "":
                result[key] = []
                current_list_key = key
                current_item = None
            else:
                result[key] = _parse_yaml_scalar(value)
                current_list_key = None
                current_item = None
        elif stripped.startswith("- "):
            if current_list_key is None or not isinstance(result.get(current_list_key), list):
                raise ValueError(f"list item without list key: {raw_line!r}")
            key, sep, value = stripped[2:].partition(":")
            if not sep:
                raise ValueError(f"invalid expected.yaml item: {raw_line!r}")
            current_item = {key.strip(): _parse_yaml_scalar(value)}
            result[current_list_key].append(current_item)  # type: ignore[union-attr]
        else:
            if current_item is None:
                raise ValueError(f"continuation without list item: {raw_line!r}")
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"invalid expected.yaml continuation: {raw_line!r}")
            current_item[key.strip()] = _parse_yaml_scalar(value)
    return result


def load_expected(path: Path) -> dict[str, object]:
    """Read and parse a fixture's expected.yaml."""
    return parse_expected_yaml(path.read_text(encoding="utf-8"))
