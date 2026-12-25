"""Build a deterministic two-commit temporary Git repository from a fixture pair.

Each fixture directory has ``base/`` and ``head/`` trees. This module (and its
CLI) copies ``base/`` into a fresh repository, commits it, applies the ``head/``
tree (including deletions), and commits again. Commit identity, dates and
messages are fixed so the resulting SHAs are reproducible across machines.

No ``.git`` directory is ever written inside ``fixtures/``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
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


def _git(repo: Path, *args: str) -> str:
    env = os.environ.copy()
    env.update(FIXED_GIT_ENV)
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
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed with exit code {proc.returncode}: {proc.stderr.strip()}"
        )
    return proc.stdout


def _tree_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    if not root.is_dir():
        raise FileNotFoundError(f"fixture tree not found: {root}")
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            raise ValueError(f"fixture tree must not contain .git: {rel.as_posix()}")
        if path.is_file():
            files[rel.as_posix()] = path
    return files


def _copy_files(files: Mapping[str, Path], dest: Path) -> None:
    for rel, source in files.items():
        target = dest.joinpath(*Path(rel).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def _remove_stale(dest: Path, keep_relpaths: set[str]) -> None:
    for path in sorted(dest.rglob("*"), reverse=True):
        rel = path.relative_to(dest)
        if ".git" in rel.parts:
            continue
        rel_posix = rel.as_posix()
        if path.is_file():
            if rel_posix not in keep_relpaths:
                path.unlink()
        elif path.is_dir():
            try:
                next(path.iterdir())
            except StopIteration:
                path.rmdir()


def build_fixture_repo(fixture_dir: Path, dest: Path) -> tuple[str, str]:
    """Create ``dest`` (must not exist) and return ``(base_sha, head_sha)``."""
    fixture_dir = Path(fixture_dir).resolve()
    base_files = _tree_files(fixture_dir / "base")
    head_files = _tree_files(fixture_dir / "head")
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(f"destination already exists: {dest}")
    dest.mkdir(parents=True)
    try:
        _git(dest, "init", "-q", "-b", "main")
        _copy_files(base_files, dest)
        _git(dest, "add", "-A")
        _git(dest, "commit", "-q", "-m", "base")
        base_sha = _git(dest, "rev-parse", "HEAD").strip()

        _copy_files(head_files, dest)
        _remove_stale(dest, set(head_files))
        _git(dest, "add", "-A")
        _git(dest, "commit", "-q", "-m", "head")
        head_sha = _git(dest, "rev-parse", "HEAD").strip()
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    return base_sha, head_sha


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a deterministic temporary Git repo from a fixture dir (base + head)."
    )
    parser.add_argument("fixture_dir", type=Path, help="fixture directory containing base/ and head/")
    parser.add_argument("dest", type=Path, help="new destination directory (must not exist)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of key=value lines")
    args = parser.parse_args(argv)
    try:
        base_sha, head_sha = build_fixture_repo(args.fixture_dir, args.dest)
    except Exception as exc:
        print(f"fixture_repo: error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(
            json.dumps(
                {"repo": str(args.dest), "base_sha": base_sha, "head_sha": head_sha},
                ensure_ascii=False,
            )
        )
    else:
        print(f"repo={args.dest}")
        print(f"base_sha={base_sha}")
        print(f"head_sha={head_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
