"""Tests for summary, conclusion, stable hash and report renderers."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from mutagate.report import (
    build_summary,
    canonical_stable_material,
    compute_stable_hash,
    derive_conclusion,
    render_html,
    render_json,
    render_markdown,
    render_terminal,
)


def sample_mutant(
    mutant_id: str,
    verdict: str,
    *,
    original: str = ">=",
    mutated: str = ">",
    duration_ms: int = 10,
) -> dict[str, Any]:
    reasons = {
        "KILLED": "test command failed with exit code 1",
        "SURVIVED": "test command exited with code 0",
        "TIMEOUT": "test command exceeded timeout of 1s",
        "ERROR": "failed to apply mutation",
    }
    return {
        "id": mutant_id,
        "file": "app.py",
        "line": 2,
        "col": 19,
        "operator_id": "CMP_SWAP",
        "original": original,
        "mutated": mutated,
        "verdict": verdict,
        "duration_ms": duration_ms,
        "reason": reasons[verdict],
    }


def make_report(verdicts: list[str], *, advisory: bool = False) -> dict[str, Any]:
    mutants = [
        sample_mutant(
            f"CMP_SWAP@app.py:{index + 2}:19#0000000{index}",
            verdict,
            duration_ms=10 + index,
        )
        for index, verdict in enumerate(verdicts)
    ]
    summary = build_summary(verdicts)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "tool_version": "1.0.0",
        "operator_catalog_version": "1.0",
        "base_sha": "1" * 40,
        "head_sha": "2" * 40,
        "test_cmd": "{python} -m pytest -q",
        "baseline": {"passed": True, "exit_code": 0, "duration_ms": 123, "timed_out": False},
        "sampling": {
            "total_candidates": len(verdicts),
            "selected": len(verdicts),
            "max_mutants": 50,
            "seed": 0,
            "sampled": False,
        },
        "mutants": mutants,
        "summary": summary,
        "conclusion": derive_conclusion(summary),
        "advisory": advisory,
    }
    report["stable_hash"] = compute_stable_hash(report)
    return report


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        (["KILLED", "KILLED"], {"total": 2, "killed": 2, "survived": 0, "timeout": 0, "error": 0, "score": 1.0}),
        (["KILLED", "SURVIVED"], {"total": 2, "killed": 1, "survived": 1, "timeout": 0, "error": 0, "score": 0.5}),
        (["KILLED", "SURVIVED", "TIMEOUT"], {"total": 3, "killed": 1, "survived": 1, "timeout": 1, "error": 0, "score": 0.3333}),
        ([], {"total": 0, "killed": 0, "survived": 0, "timeout": 0, "error": 0, "score": 0.0}),
    ],
)
def test_build_summary(verdicts, expected) -> None:
    assert build_summary(verdicts) == expected


def test_derive_conclusion_all_states() -> None:
    assert derive_conclusion(build_summary([])) == "NO_MUTANTS"
    assert derive_conclusion(build_summary(["KILLED", "KILLED"])) == "PASS"
    assert derive_conclusion(build_summary(["KILLED", "SURVIVED"])) == "FAIL"
    assert derive_conclusion(build_summary(["KILLED", "SURVIVED", "TIMEOUT"])) == "FAIL"
    assert derive_conclusion(build_summary(["KILLED", "TIMEOUT"])) == "INCOMPLETE"
    assert derive_conclusion(build_summary(["ERROR"])) == "INCOMPLETE"


def test_unknown_verdict_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown verdict"):
        build_summary(["MAYBE"])


def test_stable_hash_excludes_durations_reasons_and_order() -> None:
    report = make_report(["KILLED", "SURVIVED"])
    original_hash = report["stable_hash"]
    assert len(original_hash) == 64
    assert original_hash == compute_stable_hash(report)

    material = canonical_stable_material(report)
    assert set(material) == {
        "tool_version",
        "base_sha",
        "head_sha",
        "test_cmd",
        "operator_catalog_version",
        "mutants",
        "summary",
    }
    assert all(
        set(m) == {"id", "file", "line", "col", "operator_id", "original", "mutated", "verdict"}
        for m in material["mutants"]
    )
    assert [m["id"] for m in material["mutants"]] == sorted(m["id"] for m in material["mutants"])

    changed = copy.deepcopy(report)
    changed["baseline"]["duration_ms"] = 99999
    changed["mutants"][0]["duration_ms"] = 777
    changed["mutants"][1]["reason"] = "different wording"
    changed["advisory"] = True
    changed["mutants"].reverse()  # report order should not affect hash
    assert compute_stable_hash(changed) == original_hash


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r["mutants"][0].__setitem__("verdict", "SURVIVED"),
        lambda r: r["summary"].__setitem__("killed", 0),
        lambda r: r.__setitem__("test_cmd", "pytest -x"),
        lambda r: r.__setitem__("tool_version", "1.0.1"),
        lambda r: r.__setitem__("base_sha", "3" * 40),
        lambda r: r.__setitem__("head_sha", "4" * 40),
        lambda r: r.__setitem__("operator_catalog_version", "2.0"),
    ],
)
def test_stable_hash_changes_when_evidence_material_changes(mutate) -> None:
    report = make_report(["KILLED", "KILLED"])
    changed = copy.deepcopy(report)
    mutate(changed)
    assert compute_stable_hash(changed) != report["stable_hash"]


def test_json_renderer_roundtrip() -> None:
    report = make_report(["KILLED", "SURVIVED"])
    rendered = render_json(report)
    assert rendered.endswith("\n")
    parsed = json.loads(rendered)
    assert parsed == report
    assert parsed["schema_version"] == "1.0"
    assert set(parsed["mutants"][0]) == {
        "id",
        "file",
        "line",
        "col",
        "operator_id",
        "original",
        "mutated",
        "verdict",
        "duration_ms",
        "reason",
    }


def test_terminal_renderer_contains_summary_gaps_and_conclusion() -> None:
    report = make_report(["KILLED", "SURVIVED"])
    text = render_terminal(report)
    assert "Mutagate 1.0.0" in text
    assert "Baseline: PASS" in text
    for mutant in report["mutants"]:
        assert mutant["id"] in text
        assert mutant["operator_id"] in text
    assert "证据缺口（1）" in text
    assert "SURVIVED" in text
    assert "结论: FAIL" in text
    assert report["stable_hash"] in text
    assert "score=50.0%" in text

    advisory = render_terminal(make_report(["SURVIVED"], advisory=True))
    assert "advisory 模式" in advisory
    assert "结论: FAIL" in advisory

    no_mutants = render_terminal(make_report([]))
    assert "NO_MUTANTS" in no_mutants
    assert "未形成测试有效性证据" in no_mutants
    assert "100.0%" not in no_mutants

    incomplete = render_terminal(make_report(["KILLED", "TIMEOUT", "ERROR"]))
    assert "结论: INCOMPLETE" in incomplete
    assert "证据不完整（2）" in incomplete


def test_html_renderer_is_offline_single_file_and_escapes_content() -> None:
    report = make_report(["KILLED", "SURVIVED"])
    report["mutants"][0]["original"] = "<script>alert('x')</script>"
    report["mutants"][0]["reason"] = '<img src=x onerror="boom">'
    html = render_html(report)

    lowered = html.lower()
    assert html.startswith("<!DOCTYPE html>")
    assert '<html lang="zh-CN">' in html
    assert "<style>" in html and "</style>" in html
    assert "<svg" in html and "<circle" in html
    assert "http://" not in lowered and "https://" not in lowered
    assert "<script" not in lowered
    assert "<link" not in lowered
    assert "<img" not in lowered
    assert "href=" not in lowered
    assert '<img src=x onerror="boom">' not in html
    assert "证据缺口" in html
    assert report["mutants"][1]["id"] in html
    assert report["stable_hash"] in html
    assert "mutagate check --repo . --base " + report["base_sha"] in html
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=&quot;boom&quot;&gt;" in html
    assert "<script>alert" not in html


def test_markdown_renderer_contains_tables_gaps_and_escapes_table_cells() -> None:
    import re

    report = make_report(["KILLED", "SURVIVED", "TIMEOUT"])
    report["mutants"][1]["original"] = "a|b\nc"
    report["mutants"][1]["reason"] = "bad | reason"
    text = render_markdown(report)
    assert text.startswith("# Mutagate 补丁证验报告")
    assert "## 汇总" in text
    assert "## 证据缺口（SURVIVED）" in text
    assert "## 证据不完整（TIMEOUT / ERROR）" in text
    assert "## 全部变异体" in text
    assert "## 复现命令" in text
    assert "a\\|b c" in text
    assert "bad \\| reason" in text
    for mutant in report["mutants"]:
        assert mutant["id"] in text
    assert f"mutagate check --repo . --base {report['base_sha']}" in text
    assert "```bash" in text
    assert report["stable_hash"] in text
    gap_row = next(
        line for line in text.splitlines() if line.startswith("| SURVIVED |")
    )
    # 7 columns => 8 unescaped pipes => 9 split parts; the escaped pipe in the
    # snippet must not create an extra cell.
    assert len(re.split(r"(?<!\\)\|", gap_row)) == 9


def test_markdown_renderer_handles_no_mutants_and_advisory() -> None:
    no_mutants = render_markdown(make_report([]))
    assert "NO_MUTANTS" in no_mutants
    assert "未形成测试有效性证据" in no_mutants
    assert "（无）" in no_mutants
    assert "100.0%" not in no_mutants

    advisory = render_markdown(make_report(["SURVIVED"], advisory=True))
    assert "advisory 模式" in advisory
    assert "FAIL" in advisory


@pytest.mark.parametrize(
    ("verdicts", "conclusion", "headline"),
    [
        (["KILLED"], "PASS", "全部变异体被杀死"),
        (["SURVIVED"], "FAIL", "发现证据缺口"),
        (["TIMEOUT"], "INCOMPLETE", "证据不完整"),
        ([], "NO_MUTANTS", "未产生可变异位点"),
    ],
)
def test_html_renderer_covers_all_conclusions(verdicts, conclusion, headline) -> None:
    html = render_html(make_report(verdicts, advisory=True))
    assert headline in html
    assert conclusion in html
    assert "advisory 模式" in html
    if conclusion == "NO_MUTANTS":
        assert "未形成测试有效性证据" in html
        assert 'class="donut-value">—</text>' in html
        assert 'class="donut-value">100%</text>' not in html


def test_html_renderer_escapes_advisory_and_metadata_fields() -> None:
    report = make_report(["KILLED"])
    report["test_cmd"] = 'pytest -k "<x>"'
    html = render_html(report)
    assert "pytest -k &quot;&lt;x&gt;&quot;" in html
    assert "<x>" not in html
