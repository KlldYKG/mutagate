"""Shared matrix reader. Does not run test commands."""

import json

from .models import VERDICTS
from .report import build_summary

SCHEMA = "matrix/1"


def validate_runs(count):
    if type(count) is not int or not 1 <= count <= 10:
        raise ValueError("bad run count")


def number(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"invalid {label}")
    return value


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("non-empty text required")
    return value


def validate_cell(cell):
    if not isinstance(cell, dict) or cell.get("verdict") not in VERDICTS:
        raise ValueError("bad cell verdict")
    number(cell.get("duration_ms"), "duration", 0)
    label(cell.get("reason"))
    return cell


def combine(cells):
    """A kill by any suite suffices. Keep individual errors visible separately."""
    verdicts = {c["verdict"] for c in cells}
    for verdict in ("KILLED", "ERROR", "TIMEOUT", "SURVIVED"):
        if verdict in verdicts:
            return verdict
    raise ValueError("missing observations")


def summary(rows):
    verdicts = []
    incomplete = 0
    for item in rows:
        cells = item["cells"].values()
        verdicts.append(combine(cells))
        incomplete += sum(c["verdict"] in ("TIMEOUT", "ERROR") for c in cells)
    return dict(**build_summary(verdicts), incomplete_cells=incomplete)


def validate_matrix(data):
    """Validate consumer input without executing commands or trusting derived totals."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("expected matrix/1")
    for field in ("base", "head", "signature", "tool", "python", "platform"):
        label(data.get(field))
    for key in ("baseline_runs", "mutant_runs"):
        validate_runs(data.get(key))
    if not isinstance(data.get("suites"), list) or not data["suites"]:
        raise ValueError("no suites")
    names = set()
    for suite in data["suites"]:
        if not isinstance(suite, dict):
            raise ValueError("bad suite")
        name = label(suite.get("name"))
        if name in names:
            raise ValueError("duplicate suite name")
        names.add(name)
        number(suite.get("cost"), "cost")
        number(suite.get("timeout"), "timeout")
        label(suite.get("command_digest"))
        codes = suite.get("kill_codes")
        if (
            not isinstance(codes, list)
            or not codes
            or any(type(n) is not int or not 1 <= n <= 255 for n in codes)
        ):
            raise ValueError("bad kill codes")
    ids = set()
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise ValueError("bad rows")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("bad candidate")
        for field in ("file", "operator", "id", "source_digest"):
            label(row.get(field))
        for field in ("original", "mutated"):
            if not isinstance(row.get(field), str):
                raise ValueError("bad mutation snippet")
        for field in ("line", "col"):
            number(row.get(field), field)
        if row["id"] in ids:
            raise ValueError("duplicate candidate")
        ids.add(row["id"])
        cells = row.get("cells")
        if not isinstance(cells, dict) or set(cells) != names:
            raise ValueError("incomplete matrix")
        for cell in cells.values():
            validate_cell(cell)
    if summary(rows) != data.get("summary"):
        raise ValueError("matrix totals disagree")
    return data


def read_matrix(path):
    return validate_matrix(json.loads(path.read_text(encoding="utf-8-sig")))
