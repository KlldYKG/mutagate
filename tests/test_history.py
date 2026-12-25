"""Tests for evidence history, run resolution and before/after comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mutagate.history import (
    HistoryError,
    collect_history,
    compare_evidence,
    compare_runs,
    comparison_json,
    history_json,
    render_comparison,
    render_history,
    resolve_run,
    summarize_run,
)
from mutagate.models import MutantEvidence
from mutagate.store import fetch_records, write_records
from tests.helpers import run_cli
from verify.fixture_repo import build_fixture_repo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "fixtures"
WEAK_CMP_CMD = '{python} -c "import app; assert app.can_access(20)"'
STRONG_CMP_CMD = '{python} -c "import app; assert app.can_access(18)"'


def make_record(
    run_id: str,
    mutant_id: str,
    verdict: str,
    *,
    stable_hash: str,
    created_at: str = "2026-12-19T00:00:00Z",
) -> MutantEvidence:
    return MutantEvidence(
        run_id=run_id,
        mutant_id=mutant_id,
        file="app.py",
        line=2,
        col=19,
        operator_id="CMP_SWAP",
        original=">=",
        mutated=">",
        verdict=verdict,
        duration_ms=10,
        reason="test",
        created_at=created_at,
        stable_hash=stable_hash,
    )


def test_summarize_run_counts_gaps_and_rejects_invalid_input() -> None:
    records = [
        make_record("run-1", "M1", "KILLED", stable_hash="a" * 64),
        make_record("run-1", "M2", "SURVIVED", stable_hash="a" * 64),
        make_record("run-1", "M3", "TIMEOUT", stable_hash="a" * 64),
        make_record("run-1", "M4", "ERROR", stable_hash="a" * 64),
    ]
    summary = summarize_run(records)
    assert (summary.run_id, summary.total, summary.killed, summary.survived) == ("run-1", 4, 1, 1)
    assert (summary.timeout, summary.error, summary.score) == (1, 1, 0.25)
    assert summary.gap_ids == ("M2",)
    assert summary.created_at == "2026-12-19T00:00:00Z"
    assert summary.stable_hash == "a" * 64
    assert summary.to_dict()["gap_ids"] == ["M2"]

    with pytest.raises(HistoryError, match="empty run"):
        summarize_run([])
    with pytest.raises(HistoryError, match="multiple run_id"):
        summarize_run(
            [
                make_record("r1", "M1", "KILLED", stable_hash="a" * 64),
                make_record("r2", "M2", "KILLED", stable_hash="a" * 64),
            ]
        )
    with pytest.raises(HistoryError, match="unknown verdict"):
        summarize_run([make_record("r1", "M1", "MAYBE", stable_hash="a" * 64)])


def test_collect_history_and_resolve_run_by_id_or_hash_prefix(tmp_path) -> None:
    db = tmp_path / "evidence.db"
    records = [
        make_record("run-a", "M1", "SURVIVED", stable_hash="a" * 64, created_at="2026-12-19T01:00:00Z"),
        make_record("run-b", "M2", "KILLED", stable_hash="b" * 64, created_at="2026-12-19T02:00:00Z"),
        make_record("run-c", "M3", "KILLED", stable_hash="c" * 64, created_at="2026-12-19T03:00:00Z"),
        make_record("run-d", "M4", "SURVIVED", stable_hash="c" * 64, created_at="2026-12-19T04:00:00Z"),
    ]
    write_records(db, records)

    summaries = collect_history(db)
    assert [s.run_id for s in summaries] == ["run-a", "run-b", "run-c", "run-d"]
    assert summaries[0].gap_ids == ("M1",)
    assert summaries[1].score == 1.0

    summary, recs = resolve_run(db, "run-b")
    assert summary.run_id == "run-b" and recs[0].mutant_id == "M2"

    # Full hash and prefix resolve to the latest run with that stable_hash.
    summary, recs = resolve_run(db, "c" * 64)
    assert summary.run_id == "run-d" and recs[0].mutant_id == "M4"
    summary, _ = resolve_run(db, "cccc")
    assert summary.run_id == "run-d"

    with pytest.raises(HistoryError, match="must not be empty"):
        resolve_run(db, "   ")
    with pytest.raises(HistoryError, match="at least 4"):
        resolve_run(db, "abc")
    with pytest.raises(HistoryError, match="no run matches"):
        resolve_run(db, "deadbeef")
    with pytest.raises(HistoryError, match="evidence database not found"):
        collect_history(tmp_path / "missing.db")

    empty_db = tmp_path / "empty.db"
    write_records(empty_db, [])
    with pytest.raises(HistoryError, match="no mutant_evidence records"):
        resolve_run(empty_db, "anything")


def test_compare_evidence_classifies_changes_and_trends() -> None:
    before = [
        make_record("before", "A", "KILLED", stable_hash="1" * 64),
        make_record("before", "B", "SURVIVED", stable_hash="1" * 64),
        make_record("before", "C", "TIMEOUT", stable_hash="1" * 64),
        make_record("before", "Z", "KILLED", stable_hash="1" * 64),
    ]
    after = [
        make_record("after", "A", "SURVIVED", stable_hash="2" * 64),
        make_record("after", "B", "KILLED", stable_hash="2" * 64),
        make_record("after", "C", "KILLED", stable_hash="2" * 64),
        make_record("after", "E", "KILLED", stable_hash="2" * 64),
        make_record("after", "F", "ERROR", stable_hash="2" * 64),
    ]
    delta = compare_evidence(before, after)
    assert delta.same_stable_hash is False
    assert delta.new_mutants == ("E", "F")
    assert delta.removed_mutants == ("Z",)
    assert delta.new_gaps == ("A",)
    assert delta.resolved_gaps == ("B",)
    assert delta.new_incomplete == ("F",)
    assert delta.resolved_incomplete == ("C",)
    assert [(c.mutant_id, c.before, c.after) for c in delta.verdict_changes] == [
        ("A", "KILLED", "SURVIVED"),
        ("B", "SURVIVED", "KILLED"),
        ("C", "TIMEOUT", "KILLED"),
    ]
    assert delta.regressed is True and delta.improved is True and delta.trend == "mixed"
    payload = delta.to_dict()
    assert payload["trend"] == "mixed"
    assert payload["new_gaps"] == ["A"]
    assert len(payload["verdict_changes"]) == 3

    improved = compare_evidence(
        [make_record("b", "B", "SURVIVED", stable_hash="1" * 64)],
        [make_record("a", "B", "KILLED", stable_hash="2" * 64)],
    )
    assert improved.trend == "improved" and improved.improved and not improved.regressed

    regressed = compare_evidence(
        [make_record("b", "A", "KILLED", stable_hash="1" * 64)],
        [make_record("a", "A", "SURVIVED", stable_hash="2" * 64)],
    )
    assert regressed.trend == "regressed" and regressed.regressed and not regressed.improved

    unchanged = compare_evidence(
        [make_record("b", "A", "KILLED", stable_hash="9" * 64)],
        [make_record("a", "A", "KILLED", stable_hash="9" * 64)],
    )
    assert unchanged.trend == "unchanged"
    assert unchanged.same_stable_hash is True
    assert not unchanged.regressed and not unchanged.improved


def test_history_and_comparison_renderers_and_json(tmp_path) -> None:
    before = [make_record("run-before", "CMP_SWAP@app.py:2:19#f8683f9a", "SURVIVED", stable_hash="a" * 64)]
    after = [make_record("run-after", "CMP_SWAP@app.py:2:19#f8683f9a", "KILLED", stable_hash="b" * 64)]
    db = tmp_path / "evidence.db"
    write_records(db, [*before, *after])
    summaries = collect_history(db)

    text = render_history(summaries)
    assert "2 次运行" in text
    assert "run-before" in text and "run-after" in text
    assert "CMP_SWAP@app.py:2:19#f8683f9a" in text
    history_payload = json.loads(history_json(summaries))
    assert history_payload["schema_version"] == "1.0"
    assert [r["run_id"] for r in history_payload["runs"]] == ["run-before", "run-after"]
    assert "暂无 mutant_evidence 记录" in render_history([])

    delta = compare_runs(db, "run-before", "run-after")
    comp_text = render_comparison(delta)
    assert "趋势: 改善" in comp_text
    assert "已解决证据缺口（1）" in comp_text
    assert "CMP_SWAP@app.py:2:19#f8683f9a: SURVIVED -> KILLED" in comp_text
    comp_payload = json.loads(comparison_json(delta))
    assert comp_payload["schema_version"] == "1.0"
    assert comp_payload["trend"] == "improved"
    assert comp_payload["resolved_gaps"] == ["CMP_SWAP@app.py:2:19#f8683f9a"]


def test_history_and_compare_cli_end_to_end(tmp_path) -> None:
    weak_repo = tmp_path / "weak_repo"
    strong_repo = tmp_path / "strong_repo"
    weak_base, weak_head = build_fixture_repo(FIXTURES / "weak" / "CMP_SWAP", weak_repo)
    strong_base, strong_head = build_fixture_repo(FIXTURES / "strong" / "CMP_SWAP", strong_repo)
    db = tmp_path / "evidence.db"
    first_out = tmp_path / "first.json"
    second_out = tmp_path / "second.json"

    first = run_cli(
        "check", "--repo", weak_repo, "--base", weak_base, "--head", weak_head,
        "--test-cmd", WEAK_CMP_CMD, "--db", db, "--format", "json", "--output", first_out,
    )
    assert first.returncode == 1, first.stderr
    second = run_cli(
        "check", "--repo", strong_repo, "--base", strong_base, "--head", strong_head,
        "--test-cmd", STRONG_CMP_CMD, "--db", db, "--format", "json", "--output", second_out,
    )
    assert second.returncode == 0, second.stderr
    first_report = json.loads(first_out.read_text(encoding="utf-8"))
    second_report = json.loads(second_out.read_text(encoding="utf-8"))
    assert len(fetch_records(db)) == 2

    history_run = run_cli("history", "--db", db, "--format", "json")
    assert history_run.returncode == 0, history_run.stderr
    history_payload = json.loads(history_run.stdout)
    assert len(history_payload["runs"]) == 2
    before_run, after_run = history_payload["runs"]
    assert before_run["survived"] == 1 and before_run["killed"] == 0
    assert after_run["killed"] == 1 and after_run["survived"] == 0
    assert before_run["stable_hash"] == first_report["stable_hash"]
    assert after_run["stable_hash"] == second_report["stable_hash"]

    limited = run_cli("history", "--db", db, "--limit", "1", "--format", "json")
    assert limited.returncode == 0
    assert [r["run_id"] for r in json.loads(limited.stdout)["runs"]] == [after_run["run_id"]]
    assert "run_id=" in run_cli("history", "--db", db).stdout

    compare_run = run_cli(
        "compare", "--db", db,
        "--before", first_report["stable_hash"][:12],
        "--after", after_run["run_id"],
        "--format", "json",
    )
    assert compare_run.returncode == 0, compare_run.stderr
    comparison = json.loads(compare_run.stdout)
    assert comparison["trend"] == "improved"
    assert comparison["same_stable_hash"] is False
    assert comparison["before"]["run_id"] == before_run["run_id"]
    assert comparison["after"]["run_id"] == after_run["run_id"]
    assert comparison["resolved_gaps"] == ["CMP_SWAP@app.py:2:19#f8683f9a"]
    assert comparison["new_gaps"] == []
    terminal = run_cli(
        "compare", "--db", db,
        "--before", before_run["run_id"],
        "--after", after_run["run_id"],
    )
    assert terminal.returncode == 0
    assert "趋势: 改善" in terminal.stdout

    bad_selector = run_cli(
        "compare", "--db", db, "--before", "nope", "--after", before_run["run_id"],
    )
    assert bad_selector.returncode == 2
    assert "no run matches selector" in bad_selector.stderr
    missing = run_cli("history", "--db", tmp_path / "missing.db")
    assert missing.returncode == 2
    assert "evidence database not found" in missing.stderr
    bad_limit = run_cli("history", "--db", db, "--limit", "0")
    assert bad_limit.returncode == 2
    assert "--limit must be >= 1" in bad_limit.stderr
