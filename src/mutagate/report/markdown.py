"""GitHub-flavored Markdown report renderer (no timestamps, table-safe escaping)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_HEADLINES = {
    "PASS": ("全部变异体被杀死", "本次改动上的每个变异体都被测试捕获。"),
    "FAIL": ("发现证据缺口", "有变异体存活：测试通过，但未能发现这处改动。"),
    "INCOMPLETE": ("证据不完整", "无存活变异体，但存在超时或工具错误，无法形成完整证据。"),
    "NO_MUTANTS": ("未产生可变异位点", "基线通过，但本次变更没有生成变异体，未形成测试有效性证据。"),
}


def _cell(value: Any) -> str:
    """Escape a value for a Markdown table cell."""
    text = str(value).replace("\\", "\\\\").replace("|", "\\|")
    return " ".join(text.split())


def _code(value: Any) -> str:
    """Render a safe inline code span (pipes escaped for tables, newlines collapsed)."""
    return "`" + _cell(value).replace("`", "\\`") + "`"


def _footer(text: str) -> str:
    return text.replace("`", "\\`")


def _reproduce_command(report: Mapping[str, Any]) -> str:
    sampling = report["sampling"]
    command = (
        "mutagate check --repo . "
        f"--base {report['base_sha']} --head {report['head_sha']} "
        f'--test-cmd "{report["test_cmd"]}" '
        f"--seed {sampling['seed']} --max-mutants {sampling['max_mutants']}"
    )
    if report.get("advisory"):
        command += " --advisory"
    return command


def _mutant_table(mutants: list[Mapping[str, Any]]) -> list[str]:
    if not mutants:
        return ["（无）"]
    lines = [
        "| 判定 | 变异体 ID | 位置 | 算子 | 变异 | 耗时 | 原因 |",
        "|---|---|---|---|---|---:|---|",
    ]
    for mutant in mutants:
        lines.append(
            "| {verdict} | {id} | {loc} | {op} | {orig} → {mut} | {ms} ms | {reason} |".format(
                verdict=_cell(mutant["verdict"]),
                id=_code(mutant["id"]),
                loc=_code(f"{mutant['file']}:{mutant['line']}:{mutant['col']}"),
                op=_code(mutant["operator_id"]),
                orig=_code(mutant["original"]),
                mut=_code(mutant["mutated"]),
                ms=_cell(mutant["duration_ms"]),
                reason=_cell(mutant["reason"]),
            )
        )
    return lines


def render_markdown(report: Mapping[str, Any]) -> str:
    """Render a deterministic Markdown report suitable for PR comments or docs."""
    summary = report["summary"]
    baseline = report["baseline"]
    sampling = report["sampling"]
    mutants = list(report["mutants"])
    gaps = [m for m in mutants if m["verdict"] == "SURVIVED"]
    incomplete = [m for m in mutants if m["verdict"] in ("TIMEOUT", "ERROR")]
    headline, lead = _HEADLINES.get(str(report["conclusion"]), ("未知结论", ""))
    if report["conclusion"] == "FAIL":
        headline = f"{headline}：{summary['survived']} 个"
    elif report["conclusion"] == "INCOMPLETE":
        headline = f"{headline}：{summary['timeout'] + summary['error']} 个"
    advisory = "；advisory 模式（退出码按 0 处理）" if report.get("advisory") else ""

    lines: list[str] = [
        "# Mutagate 补丁证验报告",
        "",
        f"> **结论：{report['conclusion']} — {headline}。** {lead}{advisory}",
        "",
        f"- **Base**：`{report['base_sha']}`",
        f"- **Head**：`{report['head_sha']}`",
        f"- **测试命令**：`{_footer(str(report['test_cmd']))}`",
        f"- **Stable hash**：`{report['stable_hash']}`",
        f"- **工具版本**：Mutagate {report['tool_version']} · schema {report['schema_version']} · "
        f"算子目录 v{report['operator_catalog_version']}",
        f"- **基线**：{'通过' if baseline['passed'] else '未通过'}（退出码 {baseline['exit_code']}，"
        f"{baseline['duration_ms']} ms）",
        f"- **抽样**：{_cell(sampling['selected'])}/{_cell(sampling['total_candidates'])}，"
        f"上限 {sampling['max_mutants']}，seed {sampling['seed']}，"
        f"sampled={'true' if sampling['sampled'] else 'false'}",
        "",
        "## 汇总",
        "",
        "| 变异体总数 | KILLED | SURVIVED | TIMEOUT | ERROR | score |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {summary['total']} | {summary['killed']} | {summary['survived']} | "
        f"{summary['timeout']} | {summary['error']} | {summary['score'] * 100:.1f}% |",
        "",
        "## 证据缺口（SURVIVED）",
        "",
    ]
    lines.extend(_mutant_table(gaps))
    if incomplete:
        lines.extend(["", "## 证据不完整（TIMEOUT / ERROR）", ""])
        lines.extend(_mutant_table(incomplete))
    lines.extend(["", "## 全部变异体", ""])
    lines.extend(_mutant_table(mutants))
    lines.extend(
        [
            "",
            "## 复现命令",
            "",
            "```bash",
            _reproduce_command(report),
            "```",
            "",
            "在仓库根目录执行（若存在 `mutagate.toml` 请保留同一配置）。",
            "",
            "## 判读说明",
            "",
            "- **KILLED** 表示变异后测试命令以非 0 退出，包含断言失败与运行期异常；不保证断言精确。",
            "- **SURVIVED** 是证据缺口；可能是等价变异体、死代码或测试盲区，必须人工复核。",
            "- **TIMEOUT / ERROR** 表示证据不完整，需要检查超时设置或工具错误。",
            "- 本报告为离线 Markdown 文本，不包含脚本、外部资源、时间戳或临时目录绝对路径。",
            "",
        ]
    )
    return "\n".join(lines)
