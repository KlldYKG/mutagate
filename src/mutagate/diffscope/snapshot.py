"""Export a read-only snapshot of a commit with ``git archive``."""

from __future__ import annotations

import io
import os
import shutil
import tarfile
from pathlib import Path, PurePosixPath

from .git import DiffScopeError, run_git


def export_snapshot(repo: Path, commit: str, dest: Path) -> Path:
    """Export ``commit`` into a new directory ``dest`` without touching ``repo``.

    The archive is extracted member by member. Absolute paths and parent
    traversal are rejected; symlinks and special files are skipped. Regular
    file bytes and permission bits are preserved.
    """
    dest = Path(dest)
    if dest.exists():
        raise DiffScopeError(f"snapshot destination already exists: {dest}")
    proc = run_git(repo, ["archive", "--format=tar", commit], binary=True)
    if proc.returncode != 0:
        raw = proc.stderr
        detail = raw.decode("utf-8", errors="replace").strip() if isinstance(raw, bytes) else ""
        suffix = f" ({detail[:240]})" if detail else ""
        raise DiffScopeError(f"git archive failed for commit {commit}{suffix}")

    try:
        dest.mkdir(parents=True, exist_ok=False)
        with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
            members = archive.getmembers()
            for member in members:
                pure = PurePosixPath(member.name)
                if pure.is_absolute() or ".." in pure.parts:
                    raise DiffScopeError(f"refusing unsafe archive member: {member.name!r}")
                if pure.parts in ((), (".",)):
                    continue
                target = dest.joinpath(*pure.parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    # Symlinks, devices and other special entries are not
                    # materialized in the snapshot.
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    continue
                with source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
                mode = member.mode & 0o777
                if mode:
                    try:
                        os.chmod(target, mode)
                    except OSError:
                        pass
    except DiffScopeError:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    except (tarfile.TarError, OSError) as exc:
        shutil.rmtree(dest, ignore_errors=True)
        raise DiffScopeError(f"failed to materialize snapshot: {type(exc).__name__}") from exc
    return dest
