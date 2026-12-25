"""JSON report renderer."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any


def render_json(report: Mapping[str, Any]) -> str:
    """Serialize the report deterministically as UTF-8 JSON text."""
    return json.dumps(report, ensure_ascii=False, indent=2) + "\n"
