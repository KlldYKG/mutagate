"""Report rendering and deterministic hashing."""

from __future__ import annotations

from .core import build_summary, canonical_stable_material, compute_stable_hash, derive_conclusion
from .html import render_html
from .json_report import render_json
from .markdown import render_markdown
from .terminal import render_terminal

__all__ = [
    "build_summary",
    "canonical_stable_material",
    "compute_stable_hash",
    "derive_conclusion",
    "render_html",
    "render_json",
    "render_markdown",
    "render_terminal",
]
