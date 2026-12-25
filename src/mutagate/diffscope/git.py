"""Read-only Git helpers."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

_SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")


class DiffScopeError(RuntimeError):
    """Raised when the repository, refs, snapshot or diff cannot be processed."""


def run_git(
    repo: Path,
    args: Sequence[str],
    *,
    binary: bool = False,
) -> subprocess.CompletedProcess:
    """Run a read-only git command against ``repo`` without a shell."""
    cmd = ["git", "-C", str(repo), "-c", "core.quotepath=false", *args]
    try:
        if binary:
            return subprocess.run(cmd, capture_output=True, check=False)
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise DiffScopeError("git executable not found on PATH") from exc
    except OSError as exc:
        raise DiffScopeError(f"failed to run git: {type(exc).__name__}") from exc


def _stderr_detail(proc: subprocess.CompletedProcess, limit: int = 240) -> str:
    raw = proc.stderr
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = raw or ""
    text = " ".join(text.split())
    return text[:limit]


def validate_repository(repo: Path) -> None:
    """Ensure ``repo`` is a readable Git repository (bare or with worktree)."""
    if not repo.exists():
        raise DiffScopeError(f"repository path does not exist: {repo}")
    if not repo.is_dir():
        raise DiffScopeError(f"repository path is not a directory: {repo}")
    proc = run_git(repo, ["rev-parse", "--git-dir"])
    if proc.returncode != 0:
        detail = _stderr_detail(proc)
        suffix = f" ({detail})" if detail else ""
        raise DiffScopeError(f"not a git repository: {repo}{suffix}")


def resolve_commit(repo: Path, ref: str) -> str:
    """Resolve ``ref`` to a full commit SHA, rejecting option-like refs."""
    if not ref or ref.startswith("-") or "\x00" in ref or "\n" in ref or "\r" in ref:
        raise DiffScopeError(f"invalid git ref: {ref!r}")
    proc = run_git(repo, ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"])
    if proc.returncode != 0:
        detail = _stderr_detail(proc)
        suffix = f" ({detail})" if detail else ""
        raise DiffScopeError(f"cannot resolve ref '{ref}' to a commit{suffix}")
    sha = proc.stdout.strip()
    if not _SHA_RE.match(sha):
        raise DiffScopeError(f"unexpected commit id for ref '{ref}': {sha!r}")
    return sha.lower()
