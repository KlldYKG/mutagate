#!/usr/bin/env python3
"""Summarize repository work by ownership area using ``git log --numstat``.

Outputs a Markdown table for the paper appendix / contribution table. Member
names, student IDs and GitHub accounts follow docs/contributors.md.

Usage:
    python scripts/contribution_stats.py --repo .
    python scripts/contribution_stats.py --repo . --output contribution_stats.md
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# (owner label, scope description, path prefixes / exact root files)
AREAS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "成员A（于凯歌 / 20242081467 / KlldYKG）",
        "变更定位、流程编排、共享模型与配置",
        (
            "src/mutagate/diffscope/",
            "src/mutagate/engine.py",
            "src/mutagate/models.py",
            "src/mutagate/config.py",
            "src/mutagate/__init__.py",
            "src/mutagate/_version.py",
        ),
    ),
    (
        "成员B（边傲然 / 20242081646 / KLLDzs）",
        "定向变异算子库与所属夹具",
        (
            "src/mutagate/mutators/",
            "fixtures/weak/CMP_SWAP/",
            "fixtures/strong/CMP_SWAP/",
            "fixtures/weak/BOOL_FLIP/",
            "fixtures/strong/BOOL_FLIP/",
            "fixtures/weak/INPLACE_SWAP/",
            "fixtures/strong/INPLACE_SWAP/",
        ),
    ),
    (
        "成员C（曾彦瑾 / 20242081483 / Holy-Vivian）",
        "隔离执行、并行调度与所属夹具",
        (
            "src/mutagate/runner/",
            "fixtures/weak/BOOLOP_SWAP/",
            "fixtures/strong/BOOLOP_SWAP/",
            "fixtures/weak/ARITH_SWAP/",
            "fixtures/strong/ARITH_SWAP/",
        ),
    ),
    (
        "成员D（黄天恩 / 20232241039 / tteok11）",
        "报告渲染、CLI、示例报告与所属夹具",
        (
            "src/mutagate/report/__init__.py",
            "src/mutagate/report/html.py",
            "src/mutagate/report/json_report.py",
            "src/mutagate/report/markdown.py",
            "src/mutagate/report/terminal.py",
            "src/mutagate/cli.py",
            "src/mutagate/__main__.py",
            "examples/",
            "fixtures/weak/COND_NEGATE/",
            "fixtures/strong/COND_NEGATE/",
            "fixtures/weak/RETURN_NONE/",
            "fixtures/strong/RETURN_NONE/",
        ),
    ),
    (
        "成员E（梁贺铭 / 20242081280 / klldlhm）",
        "证据库（mutant_evidence）、报告核心、历史对比、验证、测试、CI、文档与发布",
        (
            "src/mutagate/store.py",
            "src/mutagate/report/core.py",
            "src/mutagate/history.py",
            "verify/",
            "tests/",
            "scripts/",
            ".github/",
            "docs/",
            "paper/",
            "demo/",
        ),
    ),
    (
        "组长/共享（成员A兼组长：于凯歌 / 20242081467 / KlldYKG）",
        "根配置与项目级文档",
        (
            "pyproject.toml",
            "README.md",
            "CONTRIBUTING.md",
            "CODEOWNERS",
            "LICENSE",
            "CHANGELOG.md",
            "ROADMAP.md",
            ".gitignore",
            ".gitattributes",
        ),
    ),
)
UNMAPPED_AREA: tuple[str, str, tuple[str, ...]] = (
    "未归类（待确认归属）",
    "尚未映射到成员目录的路径",
    (),
)


@dataclass
class AreaStats:
    owner: str
    scope: str
    commits: set[str] = field(default_factory=set)
    added: int = 0
    deleted: int = 0
    files: set[str] = field(default_factory=set)


@dataclass
class RepoStats:
    head_sha: str
    commit_count: int
    areas: list[AreaStats]
    authors: dict[str, int]
    total_added: int
    total_deleted: int
    total_files: int


def _run_git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _normalize_numstat_path(raw_path: str) -> str:
    path = raw_path.strip()
    if path.startswith('"') and path.endswith('"'):
        path = path[1:-1]
    if " => " in path:
        match = re.search(r"\{([^{}]+) => ([^{}]+)\}", path)
        if match:
            path = path[: match.start()] + match.group(2) + path[match.end() :]
        else:
            path = path.split(" => ", 1)[1]
    return path.replace("\\", "/")


def area_for_path(path: str) -> tuple[str, str, tuple[str, ...]]:
    """Return the ownership area definition for a repository-relative path."""
    normalized = path.replace("\\", "/")
    for area in AREAS:
        owner, scope, prefixes = area
        for prefix in prefixes:
            if prefix.endswith("/"):
                if normalized.startswith(prefix):
                    return area
            elif normalized == prefix:
                return area
    return UNMAPPED_AREA


def collect_stats(repo: Path) -> RepoStats:
    """Aggregate non-merge commits and numstat line changes by ownership area."""
    repo = Path(repo)
    head_sha = _run_git(repo, "rev-parse", "--short", "HEAD").strip()
    raw = _run_git(
        repo,
        "log",
        "--no-merges",
        "--numstat",
        "--date=short",
        "--format=%x1e%H%x1f%an%x1f%ae%x1f%ad%x1f%s",
    )
    area_order = [(owner, scope) for owner, scope, _ in (*AREAS, UNMAPPED_AREA)]
    stats_by_owner: dict[str, AreaStats] = {
        owner: AreaStats(owner=owner, scope=scope) for owner, scope in area_order
    }
    authors: dict[str, int] = {}
    commit_count = 0
    for raw_chunk in raw.split("\x1e"):
        chunk = raw_chunk.strip("\r\n")
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        fields = lines[0].split("\x1f")
        if len(fields) < 5:
            continue
        sha = fields[0].strip()
        author = fields[1].strip() or "(unknown)"
        commit_count += 1
        authors[author] = authors.get(author, 0) + 1
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            added_raw, deleted_raw, raw_path = parts
            path = _normalize_numstat_path(raw_path)
            if not path:
                continue
            owner, scope, _prefixes = area_for_path(path)
            area = stats_by_owner[owner]
            area.commits.add(sha)
            area.added += int(added_raw) if added_raw.isdigit() else 0
            area.deleted += int(deleted_raw) if deleted_raw.isdigit() else 0
            area.files.add(path)

    areas = list(stats_by_owner.values())
    total_files = len({path for area in areas for path in area.files})
    return RepoStats(
        head_sha=head_sha,
        commit_count=commit_count,
        areas=areas,
        authors=dict(sorted(authors.items(), key=lambda item: (-item[1], item[0]))),
        total_added=sum(area.added for area in areas),
        total_deleted=sum(area.deleted for area in areas),
        total_files=total_files,
    )


def render_markdown(stats: RepoStats, repo_label: str = ".") -> str:
    """Render statistics as a Markdown document with real member ownership labels."""
    lines = [
        "<!-- 贡献统计：成员信息见 docs/contributors.md；本表由 scripts/contribution_stats.py 自动生成。 -->",
        "## 贡献统计（`git log --numstat`）",
        "",
        "> **说明**：本表按当前仓库提交历史自动汇总，成员归属以 `docs/contributors.md` 与 `CODEOWNERS` 为准。"
        "统计数字只反映 Git 文本行变更，不等于工作量或技术难度评价；论文附录与贡献表须由组长结合真实提交与评审记录核对，禁止编造。",
        "",
        f"- 仓库：`{repo_label}`（HEAD `{stats.head_sha}`，非合并提交 {stats.commit_count} 个）",
        "- 统计口径：`git log --no-merges --numstat`；新增/删除行为 Git 文本行变更统计（二进制文件记 0）；"
        "提交数按“触及该归属区域的去重提交”计数；归属映射见 `CODEOWNERS` 与 `docs/plan.md`。",
        "",
        "| 归属 | 负责范围 | 提交数 | 新增行 | 删除行 | 变更行合计 | 涉及文件数 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for area in stats.areas:
        lines.append(
            f"| {area.owner} | {area.scope} | {len(area.commits)} | {area.added} | "
            f"{area.deleted} | {area.added + area.deleted} | {len(area.files)} |"
        )
    lines.append(
        f"| **合计（去重）** | — | {stats.commit_count} | {stats.total_added} | "
        f"{stats.total_deleted} | {stats.total_added + stats.total_deleted} | {stats.total_files} |"
    )
    lines.extend(
        [
            "",
            "### 提交者记录（Git 原始作者）",
            "",
            "| Git 作者 | 提交数 |",
            "|---|---:|",
        ]
    )
    for author, count in stats.authors.items():
        lines.append(f"| {author} | {count} |")
    lines.extend(
        [
            "",
            "> 说明：统计基于当前仓库 `git log --no-merges --numstat`；合并提交不计入，提交按实际 Git 作者记录。"
            "若后续补交提交，请重新运行本脚本更新。",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarize git log --numstat changes by ownership area as Markdown."
    )
    parser.add_argument("--repo", type=Path, default=Path("."), help="Git repository path (default: .)")
    parser.add_argument("--output", type=Path, default=None, help="write Markdown to this file")
    args = parser.parse_args(argv)
    try:
        stats = collect_stats(args.repo)
    except Exception as exc:
        print(f"contribution_stats: error: {exc}", file=sys.stderr)
        return 1
    markdown = render_markdown(stats, repo_label=str(args.repo))
    if args.output is not None:
        try:
            args.output.write_text(markdown, encoding="utf-8", newline="\n")
        except OSError as exc:
            print(f"contribution_stats: error: cannot write {args.output}: {type(exc).__name__}", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
