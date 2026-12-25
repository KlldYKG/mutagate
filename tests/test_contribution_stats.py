"""Tests for scripts/contribution_stats.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tests.helpers import apply_files, commit_all, init_repo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "contribution_stats.py"


def _run_script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_contribution_stats_aggregates_by_owner_area(tmp_path) -> None:
    repo = tmp_path / "stats_repo"
    init_repo(
        repo,
        {
            "src/mutagate/mutators/__init__.py": "A = 1\n",
            "docs/contracts.md": "# contract\nline1\nline2\n",
            "README.md": "base\n",
        },
        message="init",
    )
    apply_files(
        repo,
        {
            "src/mutagate/mutators/__init__.py": "A = 1\nB = 2\nC = 3\n",
            "docs/contracts.md": "# contract\nline1\n",
            "README.md": "base\nmore\n",
        },
    )
    commit_all(repo, "second")
    apply_files(repo, {"src/mutagate/mutators/__init__.py": "A = 1\nC = 3\n"})
    commit_all(repo, "third")

    result = _run_script("--repo", str(repo))
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "成员归属以 `docs/contributors.md` 与 `CODEOWNERS` 为准" in out
    assert "于凯歌 / 20242081467 / KlldYKG" in out
    assert "边傲然 / 20242081646 / KLLDzs" in out
    assert "| 归属 | 负责范围 | 提交数 | 新增行 | 删除行 | 变更行合计 | 涉及文件数 |" in out
    assert "【待填" not in out
    assert "非合并提交 3 个" in out

    mutator_row = next(line for line in out.splitlines() if line.startswith("| 成员B"))
    cells = [cell.strip() for cell in mutator_row.strip("|").split("|")]
    # 成员B touched in 3 commits; added lines 1+2+0=3; deleted 0+0+1=1; 1 file.
    assert cells[2:] == ["3", "3", "1", "4", "1"]

    docs_row = next(line for line in out.splitlines() if line.startswith("| 成员E"))
    doc_cells = [cell.strip() for cell in docs_row.strip("|").split("|")]
    # docs/contracts.md touched in commits 1 and 2; +3 / -1 lines; 1 file.
    assert doc_cells[2:] == ["2", "3", "1", "4", "1"]

    root_row = next(line for line in out.splitlines() if line.startswith("| 组长/共享"))
    root_cells = [cell.strip() for cell in root_row.strip("|").split("|")]
    assert root_cells[2:] == ["2", "2", "0", "2", "1"]

    total_row = next(line for line in out.splitlines() if line.startswith("| **合计（去重）**"))
    total_cells = [cell.strip() for cell in total_row.strip("|").split("|")]
    assert total_cells[2:] == ["3", "8", "2", "10", "3"]
    assert "Git 原始作者" in out


def test_contribution_stats_can_write_output_file(tmp_path) -> None:
    repo = tmp_path / "repo"
    init_repo(repo, {"docs/a.md": "hello\n"}, message="init")
    output = tmp_path / "stats.md"
    result = _run_script("--repo", str(repo), "--output", str(output))
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    text = output.read_text(encoding="utf-8")
    assert "贡献统计" in text
    assert "于凯歌 / 20242081467 / KlldYKG" in text
    assert "【待填" not in text


def test_contribution_stats_reports_non_repository(tmp_path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    result = _run_script("--repo", str(plain))
    assert result.returncode == 1
    assert "error" in result.stderr
