"""Command-line interface for Mutagate."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from ._version import get_version
from .config import ConfigError, load_config, resolve_config
from .engine import BaselineFailed, CheckError, run_check
from .history import (
    HistoryError,
    collect_history,
    compare_runs,
    comparison_json,
    history_json,
    render_comparison,
    render_history,
)
from .mutators import format_operator_catalog
from .report import render_html, render_json, render_markdown, render_terminal
from .store import StoreError, write_records


def _emit(stream: TextIO, text: str, *, end: str = "") -> None:
    """Write text, falling back to UTF-8 bytes if the console encoding rejects it."""
    payload = text + end
    try:
        stream.write(payload)
        stream.flush()
    except UnicodeEncodeError:
        buffer = getattr(stream, "buffer", None)
        if buffer is None:
            raise
        buffer.write(payload.encode("utf-8"))
        buffer.flush()


def _error(message: str) -> None:
    _emit(sys.stderr, f"mutagate: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mutagate",
        description="Mutagate — 补丁级定向变异证据门禁：验证本次改动的测试能否在改动出错时失败。",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {get_version()}",
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="{check,list-operators,history,compare}",
    )

    check = subparsers.add_parser(
        "check",
        help="对 base..head 改动生成定向变异体并输出证据报告",
        description="导出 head 只读快照，通过基线门后只变异改动行，在隔离副本中运行测试。",
    )
    check.add_argument("--repo", required=True, type=Path, metavar="PATH", help="本地 Git 仓库路径")
    check.add_argument("--base", required=True, metavar="REF", help="base commit/ref")
    check.add_argument("--head", required=True, metavar="REF", help="head commit/ref")
    check.add_argument(
        "--test-cmd",
        dest="test_cmd",
        default=None,
        metavar="CMD",
        help='测试命令；默认 "{python} -m pytest -q"（{python} 替换为当前解释器）',
    )
    check.add_argument(
        "--timeout",
        dest="timeout_sec",
        type=int,
        default=None,
        metavar="SEC",
        help="单次测试命令超时秒数（默认 120，整数 >= 1）",
    )
    check.add_argument(
        "--max-mutants",
        dest="max_mutants",
        type=int,
        default=None,
        metavar="N",
        help="最多执行的变异体数量（默认 50，整数 >= 1）",
    )
    check.add_argument(
        "--seed",
        type=int,
        default=None,
        metavar="INT",
        help="确定性抽样种子（默认 0）",
    )
    check.add_argument(
        "--jobs",
        type=int,
        default=None,
        metavar="N",
        help="并行执行变异体的工作线程数（默认 1，整数 >= 1；结果顺序与哈希不变）",
    )
    check.add_argument(
        "--format",
        dest="report_format",
        choices=("terminal", "json", "html", "markdown", "dashboard"),
        default="terminal",
        help="报告格式（默认 terminal）",
    )
    check.add_argument(
        "--output",
        type=Path,
        default=None,
        metavar="FILE",
        help="报告输出文件（省略时写到标准输出）",
    )
    check.add_argument(
        "--db",
        type=Path,
        default=None,
        metavar="PATH",
        help="SQLite 证据库路径；指定后写入 mutant_evidence 表",
    )
    check.add_argument(
        "--advisory",
        action="store_true",
        help="提示性门禁：除退出码 2 外一律返回 0，报告仍完整输出",
    )
    check.add_argument(
        "--config",
        type=Path,
        default=None,
        metavar="PATH",
        help="显式配置文件（mutagate.toml）；省略时自动发现 <repo>/mutagate.toml",
    )

    from .mutators.budget import STRATEGIES

    check.add_argument("--extended", action="store_true", help="启用全部扩展算子，--only 优先")
    check.add_argument("--only", action="append", metavar="OP", help="仅启用指定算子，可重复")
    check.add_argument("--baseline-runs", type=int, default=1, help="基线运行次数 1–10")
    check.add_argument("--mutant-runs", type=int, default=1, help="变异体运行次数 1–10")
    check.add_argument(
        "--repeat-scope", choices=("all", "survivors"), default="all", help="复测范围"
    )
    check.add_argument("--strategy", choices=STRATEGIES, default="random", help="抽样分组策略")
    check.add_argument("--plan", action="store_true", help="预览候选，跳过测试和证据库")
    check.add_argument("--patches", action="store_true", help="在计划中展示源码差异")
    trend = subparsers.add_parser("trend", help="分组趋势和相邻运行回归")
    trend.add_argument("--db", type=Path, required=True)
    trend.add_argument("--group", choices=("operator", "file"), default="file")
    trend.add_argument("--limit", type=int, default=10)
    trend.add_argument("--format", choices=("terminal", "json"), default="terminal")
    trend.add_argument(
        "--fail-on-regression", action="store_true", help="最近两轮出现杀死转存活时返回 1"
    )
    history_parser = subparsers.add_parser(
        "history",
        help="查看 mutant_evidence 证据库中的历史运行摘要",
        description="按写入顺序列出 evidence.db 的 mutant_evidence 表中每次运行的统计与证据缺口。",
    )
    history_parser.add_argument(
        "--db", type=Path, required=True, metavar="PATH", help="SQLite 证据库路径"
    )
    history_parser.add_argument(
        "--format",
        dest="history_format",
        choices=("terminal", "json"),
        default="terminal",
        help="输出格式（默认 terminal）",
    )
    history_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="只显示最近 N 次运行（整数 >= 1）",
    )

    compare_parser = subparsers.add_parser(
        "compare",
        help="对比 mutant_evidence 证据库中的两次运行",
        description="按 mutant_id 对比两次运行，列出新增/解决证据缺口与判定变化。",
    )
    compare_parser.add_argument(
        "--db", type=Path, required=True, metavar="PATH", help="SQLite 证据库路径"
    )
    compare_parser.add_argument(
        "--before",
        required=True,
        metavar="SELECTOR",
        help="基线运行：完整 run_id，或 stable_hash（至少 4 位前缀，匹配多次时取最新）",
    )
    compare_parser.add_argument(
        "--after",
        required=True,
        metavar="SELECTOR",
        help="对比运行：完整 run_id，或 stable_hash（至少 4 位前缀，匹配多次时取最新）",
    )
    compare_parser.add_argument(
        "--format",
        dest="compare_format",
        choices=("terminal", "json"),
        default="terminal",
        help="输出格式（默认 terminal）",
    )

    subparsers.add_parser(
        "list-operators",
        help="列出算子目录的 ID、说明与示例",
        description="列出冻结的算子目录（v1.1 共 7 个算子）。",
    )
    from .commands import register

    register(subparsers)
    return parser


def _render_report(report_format: str, report: dict) -> str:
    if report_format == "terminal":
        return render_terminal(report)
    if report_format == "json":
        return render_json(report)
    if report_format == "markdown":
        return render_markdown(report)
    if report_format == "dashboard":
        from .report.dashboard import render_dashboard

        return render_dashboard(report)
    return render_html(report)


def _run_check_command(args: argparse.Namespace) -> int:
    try:
        config, _config_path = load_config(args.repo, args.config)
        config = resolve_config(
            config,
            test_cmd=args.test_cmd,
            timeout_sec=args.timeout_sec,
            max_mutants=args.max_mutants,
            seed=args.seed,
            jobs=args.jobs,
        )
        from .mutators.budget import restrict

        config = restrict(config, args.only, args.extended)
    except ConfigError as exc:
        _error(str(exc))
        return 2

    from .runner.stability import validate_runs

    try:
        validate_runs(args.baseline_runs)
        validate_runs(args.mutant_runs)
    except ValueError as exc:
        _error(str(exc))
        return 2
    if args.patches and not args.plan:
        _error("--patches requires --plan")
        return 2
    if args.plan:
        from .diffscope import DiffScopeError
        from .preview import preview, render

        try:
            if args.db is not None:
                raise ValueError("--plan cannot write --db")
            text = render(
                preview(args.repo, args.base, args.head, config, args.patches, args.strategy),
                args.report_format,
            )
            if args.output is None:
                _emit(sys.stdout, text)
            else:
                args.output.write_text(text, encoding="utf8")
            return 0
        except (ValueError, OSError, CheckError, DiffScopeError) as exc:
            _error(str(exc))
            return 2
    try:
        outcome = run_check(
            args.repo,
            args.base,
            args.head,
            config,
            advisory=args.advisory,
            strategy=args.strategy,
            baseline_runs=args.baseline_runs,
            mutant_runs=args.mutant_runs,
            repeat_scope=args.repeat_scope,
        )
    except BaselineFailed as exc:
        _emit(
            sys.stderr,
            f"mutagate: 基线测试未通过，不进行测试有效性评估（{exc.baseline.reason}）\n",
        )
        return 2
    except CheckError as exc:
        _error(str(exc))
        return 2

    if args.db is not None:
        try:
            write_records(args.db, outcome.records)
        except StoreError as exc:
            _error(str(exc))
            return 2

    try:
        text = _render_report(args.report_format, outcome.report)
    except Exception as exc:
        _error(f"无法生成报告: {type(exc).__name__}")
        return 2

    if args.db is not None and args.report_format == "terminal":
        text = (
            text.rstrip("\n")
            + f"\n已写入证据库: {args.db}（表 mutant_evidence，{len(outcome.records)} 行）\n"
        )

    if args.output is not None:
        try:
            args.output.write_text(text, encoding="utf-8", newline="\n")
        except OSError as exc:
            _error(f"无法写入报告文件 {args.output}: {type(exc).__name__}")
            return 2
    else:
        _emit(sys.stdout, text)

    return outcome.exit_code


def _run_history_command(args: argparse.Namespace) -> int:
    if args.limit is not None and args.limit < 1:
        _error("--limit must be >= 1")
        return 2
    try:
        summaries = collect_history(args.db)
    except HistoryError as exc:
        _error(str(exc))
        return 2
    if args.limit is not None:
        summaries = summaries[-args.limit :]
    output = history_json(summaries) if args.history_format == "json" else render_history(summaries)
    _emit(sys.stdout, output)
    return 0


def _run_compare_command(args: argparse.Namespace) -> int:
    try:
        comparison = compare_runs(args.db, args.before, args.after)
    except HistoryError as exc:
        _error(str(exc))
        return 2
    output = (
        comparison_json(comparison)
        if args.compare_format == "json"
        else render_comparison(comparison)
    )
    _emit(sys.stdout, output)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "handler"):
        from .commands import dispatch

        return dispatch(args, lambda text: _emit(sys.stdout, text), _error)
    if args.command == "list-operators":
        _emit(sys.stdout, format_operator_catalog() + "\n")
        return 0
    if args.command == "check":
        return _run_check_command(args)
    if args.command == "trend":
        from .trends import command

        try:
            output, status = command(args)
        except (ValueError, HistoryError, StoreError) as exc:
            _error(str(exc))
            return 2
        _emit(sys.stdout, output)
        return status
    if args.command == "history":
        return _run_history_command(args)
    if args.command == "compare":
        return _run_compare_command(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
