"""Summary, conclusion and deterministic stable-hash helpers."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from ..models import VERDICTS

_SUMMARY_KEYS = ("total", "killed", "survived", "timeout", "error", "score")
_HASH_MUTANT_KEYS = ("id", "file", "line", "col", "operator_id", "original", "mutated", "verdict")


def build_summary(verdicts: Iterable[str]) -> dict[str, Any]:
    """Count verdicts and compute score = killed / total (0.0 when total is 0)."""
    counts = {verdict: 0 for verdict in VERDICTS}
    for verdict in verdicts:
        if verdict not in counts:
            raise ValueError(f"unknown verdict: {verdict!r}")
        counts[verdict] += 1
    total = sum(counts.values())
    score = round(counts["KILLED"] / total, 4) if total else 0.0
    return {
        "total": total,
        "killed": counts["KILLED"],
        "survived": counts["SURVIVED"],
        "timeout": counts["TIMEOUT"],
        "error": counts["ERROR"],
        "score": score,
    }


def derive_conclusion(summary: Mapping[str, Any]) -> str:
    """Derive PASS / FAIL / INCOMPLETE / NO_MUTANTS from contract §6."""
    if summary["total"] == 0:
        return "NO_MUTANTS"
    if summary["survived"] > 0:
        return "FAIL"
    if summary["timeout"] > 0 or summary["error"] > 0:
        return "INCOMPLETE"
    return "PASS"


def canonical_stable_material(report: Mapping[str, Any]) -> dict[str, Any]:
    """Build the exact object hashed into ``stable_hash``."""
    mutants = [
        {key: mutant[key] for key in _HASH_MUTANT_KEYS}
        for mutant in sorted(report["mutants"], key=lambda item: item["id"])
    ]
    summary = {key: report["summary"][key] for key in _SUMMARY_KEYS}
    return {
        "tool_version": report["tool_version"],
        "base_sha": report["base_sha"],
        "head_sha": report["head_sha"],
        "test_cmd": report["test_cmd"],
        "operator_catalog_version": report["operator_catalog_version"],
        "mutants": mutants,
        "summary": summary,
    }


def compute_stable_hash(report: Mapping[str, Any]) -> str:
    """SHA-256 of canonical JSON; excludes timings, baseline, reason, advisory."""
    material = canonical_stable_material(report)
    canonical = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
