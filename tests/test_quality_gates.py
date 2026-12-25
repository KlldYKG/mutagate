"""Quality-gate tests: baseline gate, isolation, timeout, determinism, advisory, config, mutant_evidence."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

from mutagate.models import MUTANT_EVIDENCE_COLUMNS, MutantEvidence
from mutagate.mutators import generate_candidates, sample_candidates
from mutagate.report import compute_stable_hash
from mutagate.store import fetch_records
from tests.helpers import (
    build_two_commit_repo,
    git,
    init_repo,
    run_cli,
    tree_snapshot,
)
from verify.fixture_repo import build_fixture_repo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "fixtures"

WEAK_CMP_CMD = '{python} -c "import app; assert app.can_access(20)"'
MULTI_APP_BASE = """\
def f(a, b):
    x = a + b
    y = a < b
    return x
"""
MULTI_APP_HEAD = """\
def f(a, b):
    x = a + b + 1
    y = a >= b
    return x
"""
MULTI_TEST = """\
from app import f


def test_f_returns_non_negative():
    assert f(2, 1) >= 0
"""


def _weak_cmp_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "weak_cmp_repo"
    base_sha, head_sha = build_fixture_repo(FIXTURES / "weak" / "CMP_SWAP", repo)
    return repo, base_sha, head_sha


def _multi_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "multi_repo"
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {"app.py": MULTI_APP_BASE, "tests/test_app.py": MULTI_TEST},
        {"app.py": MULTI_APP_HEAD},
    )
    return repo, base_sha, head_sha


def test_baseline_failure_exits_two_without_report_db_or_mutants(tmp_path) -> None:
    repo = tmp_path / "failing_baseline"
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {
            "app.py": "def value():\n    return 1\n",
            "tests/test_app.py": "from app import value\n\n\ndef test_value():\n    assert value() == 1\n",
        },
        {"app.py": "def value():\n    return 2\n"},
    )
    before = tree_snapshot(repo)
    output = tmp_path / "report.json"
    db = tmp_path / "evidence.db"

    result = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--format",
        "json",
        "--output",
        output,
        "--db",
        db,
        "--advisory",
    )

    assert result.returncode == 2
    assert "基线测试未通过，不进行测试有效性评估" in result.stderr
    assert result.stdout == ""
    assert not output.exists()
    assert not db.exists()
    assert tree_snapshot(repo) == before
    assert git(repo, "status", "--porcelain").stdout == ""


def test_source_repo_is_never_modified(tmp_path) -> None:
    repo = tmp_path / "strong_cmp"
    base_sha, head_sha = build_fixture_repo(FIXTURES / "strong" / "CMP_SWAP", repo)
    before_hashes = tree_snapshot(repo)
    before_head = git(repo, "rev-parse", "HEAD").stdout.strip()
    before_refs = git(repo, "show-ref").stdout
    before_status = git(repo, "status", "--porcelain").stdout
    assert before_status == ""

    result = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--format",
        "json",
    )

    assert result.returncode == 0, result.stderr
    assert tree_snapshot(repo) == before_hashes
    assert git(repo, "status", "--porcelain").stdout == ""
    assert git(repo, "rev-parse", "HEAD").stdout.strip() == before_head == head_sha
    assert git(repo, "show-ref").stdout == before_refs
    assert sorted(repo.rglob("*.py"))  # sanity: files still exist


def test_timeout_kills_process_tree_and_reports_timeout(tmp_path) -> None:
    repo = tmp_path / "timeout_repo"
    # Direct script (no nested pytest startup) so the 1s baseline cannot flake
    # under load; the mutant branch sleeps longer than the timeout and would
    # write the marker if it or its shell survived.
    wrapper = """\
import os
import pathlib
import sys
import time

import app

failed = app.add(2, 1) != 3
if failed:
    time.sleep(2.0)
    pathlib.Path(os.environ["MUTAGATE_TIMEOUT_MARKER"]).write_text("survived", encoding="utf-8")
raise SystemExit(1 if failed else 0)
"""
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {
            "app.py": "def add(a, b):\n    x = a - b\n    return x\n",
            "tests/test_app.py": "from app import add\n\n\ndef test_add():\n    assert add(2, 1) == 3\n",
            "run_tests.py": wrapper,
        },
        {"app.py": "def add(a, b):\n    x = a + b\n    return x\n"},
    )
    marker = tmp_path / "marker.txt"
    before = tree_snapshot(repo)

    result = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        "{python} run_tests.py",
        "--timeout",
        "1",
        "--format",
        "json",
        env={"MUTAGATE_TIMEOUT_MARKER": str(marker)},
    )

    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert len(report["mutants"]) == 1
    mutant = report["mutants"][0]
    assert mutant["operator_id"] == "ARITH_SWAP"
    assert mutant["verdict"] == "TIMEOUT"
    assert mutant["reason"] == "test command exceeded timeout of 1s"
    assert mutant["duration_ms"] >= 500
    assert report["summary"] == {
        "total": 1,
        "killed": 0,
        "survived": 0,
        "timeout": 1,
        "error": 0,
        "score": 0.0,
    }
    assert report["conclusion"] == "INCOMPLETE"
    assert report["stable_hash"] == compute_stable_hash(report)

    # Wait longer than the wrapper's remaining sleep: a surviving child would
    # have written the marker by now.
    time.sleep(2.2)
    assert not marker.exists()
    assert tree_snapshot(repo) == before
    assert git(repo, "status", "--porcelain").stdout == ""


def test_deterministic_stable_hash_across_runs(tmp_path) -> None:
    repo, base_sha, head_sha = _weak_cmp_repo(tmp_path)
    args = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        WEAK_CMP_CMD,
        "--format",
        "json",
    )
    first = run_cli(*args)
    second = run_cli(*args)
    assert first.returncode == second.returncode == 1
    report_a = json.loads(first.stdout)
    report_b = json.loads(second.stdout)

    assert re.fullmatch(r"[0-9a-f]{64}", report_a["stable_hash"])
    assert report_a["stable_hash"] == report_b["stable_hash"]
    assert report_a["stable_hash"] == compute_stable_hash(report_a)
    assert [(m["id"], m["verdict"]) for m in report_a["mutants"]] == [
        (m["id"], m["verdict"]) for m in report_b["mutants"]
    ]
    assert report_a["mutants"][0]["verdict"] == "SURVIVED"
    assert report_a["summary"] == report_b["summary"]


def test_advisory_maps_one_to_zero_without_changing_evidence(tmp_path) -> None:
    repo, base_sha, head_sha = _weak_cmp_repo(tmp_path)
    common = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        WEAK_CMP_CMD,
        "--format",
        "json",
    )
    normal = run_cli(*common)
    advisory = run_cli(*common, "--advisory")
    assert normal.returncode == 1
    assert advisory.returncode == 0
    normal_report = json.loads(normal.stdout)
    advisory_report = json.loads(advisory.stdout)
    assert normal_report["advisory"] is False
    assert advisory_report["advisory"] is True
    assert advisory_report["conclusion"] == "FAIL"
    assert advisory_report["summary"] == normal_report["summary"]
    assert advisory_report["summary"]["survived"] == 1
    assert [m["id"] for m in advisory_report["mutants"]] == [
        m["id"] for m in normal_report["mutants"]
    ]
    assert [m["verdict"] for m in advisory_report["mutants"]] == ["SURVIVED"]
    assert advisory_report["stable_hash"] == normal_report["stable_hash"]

    terminal = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        WEAK_CMP_CMD,
        "--advisory",
    )
    assert terminal.returncode == 0
    assert "结论: FAIL" in terminal.stdout
    assert "advisory 模式" in terminal.stdout


def test_invalid_config_always_exits_two(tmp_path) -> None:
    _, base_sha, head_sha = _multi_repo(tmp_path)
    repo = tmp_path / "multi_repo"
    config_path = repo / "mutagate.toml"
    invalid_configs = [
        "timeout_sec = [\n",
        "max_mutant = 5\n",
        "timeout_sec = 0\n",
        "timeout_sec = true\n",
        "max_mutants = 0\n",
        "jobs = 0\n",
        'include = "src"\n',
        'ignore_operators = ["NOT_AN_OPERATOR"]\n',
    ]
    for index, text in enumerate(invalid_configs):
        config_path.write_text(text, encoding="utf-8")
        output = tmp_path / f"out_{index}.json"
        result = run_cli(
            "check",
            "--repo",
            repo,
            "--base",
            base_sha,
            "--head",
            head_sha,
            "--format",
            "json",
            "--output",
            output,
            "--advisory",
        )
        assert result.returncode == 2, (text, result.stderr)
        assert "error" in result.stderr
        assert not output.exists()
        assert result.stdout == ""
    config_path.unlink()

    missing = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--config",
        tmp_path / "missing.toml",
        "--format",
        "json",
        "--advisory",
    )
    assert missing.returncode == 2
    assert "config file not found" in missing.stderr


def test_config_is_discovered_and_cli_overrides_apply(tmp_path) -> None:
    repo, base_sha, head_sha = _multi_repo(tmp_path)
    (repo / "mutagate.toml").write_text(
        'seed = 11\nmax_mutants = 2\nignore_operators = ["CMP_SWAP"]\n',
        encoding="utf-8",
    )
    fast_cmd = '{python} -c "import app; assert app.f(2, 1) >= 0"'
    args = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
        "--format",
        "json",
    )
    configured = run_cli(*args)
    assert configured.returncode == 1, configured.stderr
    report = json.loads(configured.stdout)
    assert report["sampling"] == {
        "total_candidates": 2,
        "selected": 2,
        "max_mutants": 2,
        "seed": 11,
        "sampled": False,
    }
    assert [m["operator_id"] for m in report["mutants"]] == ["ARITH_SWAP", "ARITH_SWAP"]

    overridden = run_cli(*args, "--max-mutants", "1", "--seed", "3")
    assert overridden.returncode == 1, overridden.stderr
    override_report = json.loads(overridden.stdout)
    assert override_report["sampling"] == {
        "total_candidates": 2,
        "selected": 1,
        "max_mutants": 1,
        "seed": 3,
        "sampled": True,
    }
    assert len(override_report["mutants"]) == 1
    assert override_report["mutants"][0]["operator_id"] == "ARITH_SWAP"

    explicit = tmp_path / "explicit.toml"
    explicit.write_text("seed = 5\nmax_mutants = 3\n", encoding="utf-8")
    explicit_run = run_cli(*args, "--config", explicit)
    assert explicit_run.returncode == 1, explicit_run.stderr
    explicit_report = json.loads(explicit_run.stdout)
    # Explicit config replaces discovery: CMP_SWAP is no longer ignored.
    assert explicit_report["sampling"] == {
        "total_candidates": 3,
        "selected": 3,
        "max_mutants": 3,
        "seed": 5,
        "sampled": False,
    }
    assert sorted(m["operator_id"] for m in explicit_report["mutants"]) == [
        "ARITH_SWAP",
        "ARITH_SWAP",
        "CMP_SWAP",
    ]


def test_sampling_via_cli_matches_contract_and_is_deterministic(tmp_path) -> None:
    repo, base_sha, head_sha = _multi_repo(tmp_path)
    fast_cmd = '{python} -c "import app; assert app.f(2, 1) >= 0"'
    args = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
        "--max-mutants",
        "2",
        "--seed",
        "5",
        "--format",
        "json",
    )
    first = run_cli(*args)
    second = run_cli(*args)
    assert first.returncode == second.returncode == 1
    report = json.loads(first.stdout)
    report_again = json.loads(second.stdout)

    expected_candidates = generate_candidates("app.py", MULTI_APP_HEAD, {2, 3})
    expected_selected, expected_info = sample_candidates(expected_candidates, 2, 5)
    assert len(expected_candidates) == 3
    assert expected_info.sampled is True
    assert report["sampling"] == expected_info.to_dict()
    assert [m["id"] for m in report["mutants"]] == [c.mutant_id for c in expected_selected]
    assert len(report["mutants"]) == 2
    assert report["conclusion"] == "FAIL"
    assert report["stable_hash"] == report_again["stable_hash"] == compute_stable_hash(report)

    all_selected = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
        "--max-mutants",
        "3",
        "--seed",
        "5",
        "--format",
        "json",
    )
    full_report = json.loads(all_selected.stdout)
    assert all_selected.returncode == 1
    assert full_report["sampling"]["sampled"] is False
    assert full_report["sampling"]["total_candidates"] == 3
    assert full_report["sampling"]["selected"] == 3


def test_mutant_evidence_sqlite_roundtrip_through_cli_and_append(tmp_path) -> None:
    repo, base_sha, head_sha = _weak_cmp_repo(tmp_path)
    db = tmp_path / "evidence.db"
    args = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        WEAK_CMP_CMD,
        "--format",
        "json",
        "--db",
        db,
    )
    first = run_cli(*args)
    assert first.returncode == 1, first.stderr
    report = json.loads(first.stdout)
    assert db.is_file()
    assert MutantEvidence.__name__ == "MutantEvidence"

    with sqlite3.connect(db) as conn:
        columns = tuple(row[1] for row in conn.execute("PRAGMA table_info(mutant_evidence)").fetchall())
        rows = conn.execute("SELECT * FROM mutant_evidence").fetchall()
    assert columns == MUTANT_EVIDENCE_COLUMNS
    for required in (
        "run_id",
        "mutant_id",
        "file",
        "line",
        "col",
        "operator_id",
        "verdict",
        "duration_ms",
        "created_at",
        "stable_hash",
    ):
        assert required in columns
    assert len(rows) == 1
    db_record = MutantEvidence.from_row(rows[0])
    assert re.fullmatch(r"[0-9a-f]{32}", db_record.run_id)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", db_record.created_at)
    assert db_record.stable_hash == report["stable_hash"]
    mutant = report["mutants"][0]
    assert db_record.mutant_id == mutant["id"]
    assert db_record.file == mutant["file"]
    assert db_record.line == mutant["line"]
    assert db_record.col == mutant["col"]
    assert db_record.operator_id == mutant["operator_id"]
    assert db_record.original == mutant["original"]
    assert db_record.mutated == mutant["mutated"]
    assert db_record.verdict == mutant["verdict"]
    assert db_record.duration_ms == mutant["duration_ms"]
    assert db_record.reason == mutant["reason"]

    fetched = fetch_records(db)
    assert fetched == [db_record]
    first_run_id = db_record.run_id

    second = run_cli(*args)
    assert second.returncode == 1, second.stderr
    second_report = json.loads(second.stdout)
    assert second_report["stable_hash"] == report["stable_hash"]
    fetched_after = fetch_records(db)
    assert len(fetched_after) == 2
    assert fetched_after[0] == db_record
    assert fetched_after[1].run_id != first_run_id
    assert fetched_after[1].stable_hash == report["stable_hash"]
    assert fetched_after[1].mutant_id == db_record.mutant_id


def test_no_mutant_repo_cli_and_output_failures(tmp_path) -> None:
    repo = tmp_path / "no_mutants"
    fast_cmd = '{python} -c "import app; assert app.VALUE == 1"'
    base_sha, head_sha = build_two_commit_repo(
        repo,
        {"app.py": "VALUE = 1\n", "README.md": "base\n"},
        {"README.md": "head\n"},
    )
    common = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
        "--format",
        "json",
    )
    result = run_cli(*common)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["conclusion"] == "NO_MUTANTS"
    assert report["summary"] == {
        "total": 0,
        "killed": 0,
        "survived": 0,
        "timeout": 0,
        "error": 0,
        "score": 0.0,
    }
    assert report["mutants"] == []
    assert report["sampling"]["total_candidates"] == 0
    assert report["sampling"]["sampled"] is False
    assert re.fullmatch(r"[0-9a-f]{64}", report["stable_hash"])

    terminal = run_cli(
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
    )
    assert terminal.returncode == 0
    assert "NO_MUTANTS" in terminal.stdout
    assert "未形成测试有效性证据" in terminal.stdout

    bad_output = run_cli(*common, "--output", tmp_path / "missing_dir" / "report.json")
    assert bad_output.returncode == 2
    assert "无法写入报告文件" in bad_output.stderr
    assert bad_output.stdout == ""

    bad_db = run_cli(*common, "--db", tmp_path / "missing_dir" / "evidence.db")
    assert bad_db.returncode == 2
    assert "database directory does not exist" in bad_db.stderr
    assert bad_db.stdout == ""


def test_parallel_jobs_preserve_evidence_and_stable_hash(tmp_path) -> None:
    repo, base_sha, head_sha = _multi_repo(tmp_path)
    fast_cmd = '{python} -c "import app; assert app.f(2, 1) >= 0"'
    common = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        fast_cmd,
        "--max-mutants",
        "3",
        "--format",
        "json",
    )
    serial = run_cli(*common)
    parallel = run_cli(*common, "--jobs", "3")
    assert serial.returncode == parallel.returncode == 1, (serial.stderr, parallel.stderr)
    serial_report = json.loads(serial.stdout)
    parallel_report = json.loads(parallel.stdout)
    assert len(serial_report["mutants"]) == len(parallel_report["mutants"]) == 3
    assert parallel_report["stable_hash"] == serial_report["stable_hash"]
    assert parallel_report["summary"] == serial_report["summary"]
    assert [(m["id"], m["verdict"]) for m in parallel_report["mutants"]] == [
        (m["id"], m["verdict"]) for m in serial_report["mutants"]
    ]
    assert parallel_report["stable_hash"] == compute_stable_hash(parallel_report)

    bad_jobs = run_cli(*common, "--jobs", "0")
    assert bad_jobs.returncode == 2
    assert "--jobs" in bad_jobs.stderr


def test_cli_writes_offline_html_and_json_files(tmp_path) -> None:
    repo, base_sha, head_sha = _weak_cmp_repo(tmp_path)
    html_path = tmp_path / "report.html"
    json_path = tmp_path / "report.json"
    common = (
        "check",
        "--repo",
        repo,
        "--base",
        base_sha,
        "--head",
        head_sha,
        "--test-cmd",
        WEAK_CMP_CMD,
    )
    html_run = run_cli(*common, "--format", "html", "--output", html_path)
    assert html_run.returncode == 1, html_run.stderr
    assert html_run.stdout == ""
    html_text = html_path.read_text(encoding="utf-8")
    lowered = html_text.lower()
    assert html_text.startswith("<!DOCTYPE html>")
    assert "证据缺口" in html_text
    assert "CMP_SWAP@app.py:2:19#f8683f9a" in html_text
    assert "mutagate check --repo . --base " + base_sha in html_text
    assert "http://" not in lowered and "https://" not in lowered
    assert "<script" not in lowered
    assert "<link" not in lowered
    assert "src=" not in lowered
    assert str(tmp_path) not in html_text

    json_run = run_cli(*common, "--format", "json", "--output", json_path)
    assert json_run.returncode == 1, json_run.stderr
    assert json_run.stdout == ""
    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert report["schema_version"] == "1.0"
    assert report["mutants"][0]["id"] == "CMP_SWAP@app.py:2:19#f8683f9a"
    assert report["mutants"][0]["verdict"] == "SURVIVED"

    md_path = tmp_path / "report.md"
    md_run = run_cli(*common, "--format", "markdown", "--output", md_path)
    assert md_run.returncode == 1, md_run.stderr
    assert md_run.stdout == ""
    md_text = md_path.read_text(encoding="utf-8")
    assert md_text.startswith("# Mutagate 补丁证验报告")
    assert "## 证据缺口（SURVIVED）" in md_text
    assert "CMP_SWAP@app.py:2:19#f8683f9a" in md_text
    assert "mutagate check --repo . --base " + base_sha in md_text
    assert str(tmp_path) not in md_text


def test_invalid_repo_and_refs_exit_two(tmp_path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    non_repo = run_cli("check", "--repo", plain, "--base", "HEAD", "--head", "HEAD")
    assert non_repo.returncode == 2
    assert "not a git repository" in non_repo.stderr

    missing = run_cli("check", "--repo", tmp_path / "missing", "--base", "HEAD", "--head", "HEAD")
    assert missing.returncode == 2
    assert "does not exist" in missing.stderr

    repo = tmp_path / "repo"
    sha = init_repo(repo, {"app.py": "VALUE = 1\n"})
    bad_base = run_cli("check", "--repo", repo, "--base", "no-such-ref", "--head", sha)
    assert bad_base.returncode == 2
    assert "cannot resolve ref" in bad_base.stderr
    bad_head = run_cli("check", "--repo", repo, "--base", sha, "--head=--all")
    assert bad_head.returncode == 2
    assert "invalid git ref" in bad_head.stderr
