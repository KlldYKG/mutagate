"""Single version source: installed package metadata."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

DISTRIBUTION_NAME = "mutagate"


def get_version() -> str:
    """Return the installed distribution version, or a clear source-tree marker."""
    try:
        return version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return "0.0.0+not-installed"
