"""Human-readable terminal report renderer."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _short_sha(sha: str) -> str:
    return sha[:12]


def _conclusion_line(report: Mapping[str, Any]) -> str:
    summary = report["summary"]
    conclusion = report["conclusion"]
    survived = summary["survived"]
    incomplete = summary["timeout"] + summary["error"]
    if conclusion == "PASS":
        text = (
            f"PASS — 所有 {summary['total']} 个变异体均被测试杀死（KILLED）。"
            "KILLED 可能由断言失败或运行期异常导致。"
        )
    elif conclusion == "FAIL":
        text = (
            f"FAIL — 存在 {survived} 个存活变异体（证据缺口）；"
            "SURVIVED 不必然等于缺陷，但必须人工复核。"
        )
        if incomplete:
            text += f" 另有 {incomplete} 个 TIMEOUT/ERROR 导致证据不完整。"
    elif conclusion == "INCOMPLETE":
        text = f"INCOMPLETE — 无存活变异体，但存在 {incomplete} 个 TIMEOUT/ERROR，证据不完整。"
    else:
        text = "NO_MUTANTS — 基线通过，但本次变更未产生可变异位点（未形成测试有效性证据）。"
    if report.get("advisory"):
        text += "（advisory 模式：退出码按 0 处理，不影响本报告判定）"
    return text


def _score_percent(summary: Mapping[str, Any]) -> str:
    return f"{summary['score'] * 100:.1f}%"


def render_terminal(report: Mapping[str, Any]) -> str:
    """Render summary, every mutant, evidence gaps and conclusion as text."""
    baseline = report["baseline"]
    sampling = report["sampling"]
    summary = report["summary"]
    lines: list[str] = [
        f"Mutagate {report['tool_version']} — 补丁测试证据报告",
        f"Base: {_short_sha(report['base_sha'])}  Head: {_short_sha(report['head_sha'])}",
        f"Test: {report['test_cmd']}",
        (
            f"Baseline: PASS (exit {baseline['exit_code']}, "
            f"{baseline['duration_ms']} ms)"
        ),
    ]
    if sampling["sampled"]:
        sampling_line = (
            f"抽样: 已抽样 {sampling['selected']}/{sampling['total_candidates']}"
            f"（上限 {sampling['max_mutants']}，seed {sampling['seed']}）"
        )
    else:
        sampling_line = (
            f"抽样: 未抽样（候选 {sampling['total_candidates']}，"
            f"上限 {sampling['max_mutants']}，seed {sampling['seed']}）"
        )
    lines.append(sampling_line)
    lines.append("")

    mutants = list(report["mutants"])
    lines.append(f"变异体（{len(mutants)}）:")
    if not mutants:
        lines.append("  （无）")
    for mutant in mutants:
        lines.append(
            f"  [{mutant['verdict']}] {mutant['id']}  "
            f"{mutant['file']}:{mutant['line']}:{mutant['col']}  "
            f"{mutant['operator_id']}  {mutant['original']} -> {mutant['mutated']}  "
            f"({mutant['duration_ms']} ms)"
        )
        lines.append(f"      reason: {mutant['reason']}")
    lines.append("")

    gaps = [mutant for mutant in mutants if mutant["verdict"] == "SURVIVED"]
    lines.append(f"证据缺口（{len(gaps)}）:")
    if not gaps:
        lines.append("  （无）")
    for mutant in gaps:
        lines.append(
            f"  - {mutant['id']}  {mutant['file']}:{mutant['line']}:{mutant['col']}  "
            f"{mutant['operator_id']}  {mutant['original']} -> {mutant['mutated']}  [SURVIVED]"
        )

    incomplete = [mutant for mutant in mutants if mutant["verdict"] in ("TIMEOUT", "ERROR")]
    if incomplete:
        lines.append("")
        lines.append(f"证据不完整（{len(incomplete)}）:")
        for mutant in incomplete:
            lines.append(
                f"  - {mutant['id']}  [{mutant['verdict']}]  "
                f"{mutant['file']}:{mutant['line']}:{mutant['col']}  {mutant['reason']}"
            )

    lines.append("")
    lines.append(
        "汇总: "
        f"total={summary['total']} killed={summary['killed']} "
        f"survived={summary['survived']} timeout={summary['timeout']} "
        f"error={summary['error']} score={_score_percent(summary)}"
    )
    lines.append(f"结论: {_conclusion_line(report)}")
    lines.append(f"Stable hash: {report['stable_hash']}")
    return "\n".join(lines) + "\n"
