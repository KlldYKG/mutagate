"""Shared pytest configuration.

All CLI/script tests capture UTF-8 output. On Windows, child Python processes
default to the legacy ANSI code page when stdout is a pipe, which corrupts
Chinese text before the test decodes it as UTF-8. Enabling Python UTF-8 mode
for subprocesses keeps the test suite platform-independent without changing
the CLI's interactive-console behaviour.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _utf8_subprocesses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONUTF8", "1")
