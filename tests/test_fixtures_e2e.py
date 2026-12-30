"""End-to-end tests for all fixture pairs (every operator x weak/strong)."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

from mutagate.mutators import OPERATOR_IDS, make_mutant_id
from mutagate.report import build_summary, compute_stable_hash, derive_conclusion
from tests.helpers import git, load_expected, run_cli
from verify.fixture_repo import build_fixture_repo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = PROJECT_ROOT / "fixtures"
CASE_IDS = [
    f"{strength}-{operator_id}"
    for strength in ("weak", "strong")
    for operator_id in OPERATOR_IDS
]


def _expected(fixture_dir: Path) -> dict[str, object]:
    return load_expected(fixture_dir / "expected.yaml")


def test_fixture_matrix_is_complete_and_redlines_are_well_formed() -> None:
    cases: list[tuple[str, str]] = []
    for strength in ("weak", "strong"):
        for operator_id in OPERATOR_IDS:
            fixture_dir = FIXTURES_ROOT / strength / operator_id
            assert fixture_dir.is_dir(), fixture_dir
            assert not list(fixture_dir.rglob(".git")), "fixtures must not embed .git"
            expected = _expected(fixture_dir)
            assert expected["fixture"] == f"{strength}/{operator_id}"
            assert expected["operator_id"] == operator_id
            assert expected["strength"] == strength
            mutants = expected["expected_mutants"]
            assert isinstance(mutants, list) and mutants, f"no expected mutants for {fixture_dir}"
            all_killed = expected["expected_all_killed"]
            if strength == "weak":
                assert expected["expected_exit_code"] == 1
                assert all_killed is False
                assert any(m["verdict"] == "SURVIVED" for m in mutants)
                assert all(m["operator_id"] == operator_id for m in mutants)
                assert all(m["file"] == "app.py" for m in mutants)
            else:
                assert expected["expected_exit_code"] == 0
                assert all_killed is True
                assert all(m["verdict"] == "KILLED" for m in mutants)
            assert (fixture_dir / "base" / "app.py").is_file()
            assert (fixture_dir / "head" / "app.py").is_file()
            assert (fixture_dir / "base" / "tests" / "test_app.py").is_file()
            assert (fixture_dir / "head" / "tests" / "test_app.py").is_file()
            cases.append((strength, operator_id))
    assert len(cases) == 2 * len(OPERATOR_IDS) == 14
    assert sorted(CASE_IDS) == sorted(f"{s}-{o}" for s, o in cases)


def test_fixture_repo_helper_builds_deterministic_two_commit_repo(tmp_path) -> None:
    fixture_dir = FIXTURES_ROOT / "strong" / "CMP_SWAP"
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    base_a, head_a = build_fixture_repo(fixture_dir, repo_a)
    base_b, head_b = build_fixture_repo(fixture_dir, repo_b)
    assert base_a == base_b and head_a == head_b
    assert re.fullmatch(r"[0-9a-f]{40}", base_a)
    assert re.fullmatch(r"[0-9a-f]{40}", head_a)
    assert base_a != head_a
    log = git(repo_a, "log", "--format=%s").stdout.splitlines()
    assert log == ["head", "base"]
    assert git(repo_a, "status", "--porcelain").stdout == ""
    assert git(repo_a, "show", f"{base_a}:app.py").stdout == (
        fixture_dir / "base" / "app.py"
    ).read_text(encoding="utf-8")
    assert git(repo_a, "show", f"{head_a}:app.py").stdout == (
        fixture_dir / "head" / "app.py"
    ).read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        build_fixture_repo(fixture_dir, repo_a)


@pytest.mark.parametrize(("strength", "operator_id"), [
    (case.split("-", 1)[0], case.split("-", 1)[1]) for case in CASE_IDS
], ids=CASE_IDS)
def test_fixture_end_to_end(strength: str, operator_id: str, tmp_path) -> None:
    fixture_dir = FIXTURES_ROOT / strength / operator_id
    expected = _expected(fixture_dir)
    expected_mutants = expected["expected_mutants"]
    assert isinstance(expected_mutants, list)

    repo = tmp_path / "repo"
    base_sha, head_sha = build_fixture_repo(fixture_dir, repo)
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

    assert result.returncode == expected["expected_exit_code"], result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)

    assert report["schema_version"] == "1.0"
    assert report["operator_catalog_version"] == "1.1"
    assert report["tool_version"] == tomllib.loads(
        (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]
    assert report["base_sha"] == base_sha
    assert report["head_sha"] == head_sha
    assert report["test_cmd"] == "{python} -m pytest -q"
    assert report["baseline"] == {
        "passed": True,
        "exit_code": 0,
        "duration_ms": report["baseline"]["duration_ms"],
        "timed_out": False,
    }
    assert report["baseline"]["duration_ms"] >= 0
    assert report["sampling"] == {
        "total_candidates": len(expected_mutants),
        "selected": len(expected_mutants),
        "max_mutants": 50,
        "seed": 0,
        "sampled": False,
    }
    assert report["advisory"] is False

    # Exact mutant list assertion: operator_id + file + line (+ col/original/mutated/verdict).
    actual = report["mutants"]
    assert len(actual) == len(expected_mutants)
    for expected_m, actual_m in zip(expected_mutants, actual, strict=True):
        assert actual_m["operator_id"] == expected_m["operator_id"]
        assert actual_m["file"] == expected_m["file"]
        assert actual_m["line"] == expected_m["line"]
        assert actual_m["col"] == expected_m["col"]
        assert actual_m["original"] == expected_m["original"]
        assert actual_m["mutated"] == expected_m["mutated"]
        assert actual_m["verdict"] == expected_m["verdict"]
        expected_id = make_mutant_id(
            expected_m["operator_id"],
            expected_m["file"],
            expected_m["line"],
            expected_m["col"],
            0,
        )
        assert actual_m["id"] == expected_id
        assert actual_m["id"].startswith(
            f"{expected_m['operator_id']}@{expected_m['file']}:{expected_m['line']}:{expected_m['col']}#"
        )
        assert re.fullmatch(r"[0-9a-f]{8}", actual_m["id"].rsplit("#", 1)[1])
        assert actual_m["duration_ms"] >= 0
        if expected_m["verdict"] == "SURVIVED":
            assert actual_m["reason"] == "test command exited with code 0"
        else:
            assert actual_m["reason"].startswith("test command failed with exit code ")
            assert actual_m["reason"] != "test command failed with exit code 0"

    expected_verdicts = [m["verdict"] for m in expected_mutants]
    assert report["summary"] == build_summary(expected_verdicts)
    assert report["summary"]["total"] == len(expected_mutants)
    assert report["conclusion"] == derive_conclusion(report["summary"])

    if strength == "weak":
        assert result.returncode == 1
        assert report["conclusion"] == "FAIL"
        assert report["summary"]["survived"] >= 1
        for expected_m in expected_mutants:
            if expected_m["verdict"] == "SURVIVED":
                survivors = [m for m in actual if m["verdict"] == "SURVIVED"]
                assert any(
                    (m["operator_id"], m["file"], m["line"])
                    == (expected_m["operator_id"], expected_m["file"], expected_m["line"])
                    for m in survivors
                )
    else:
        assert result.returncode == 0
        assert report["conclusion"] == "PASS"
        assert all(m["verdict"] == "KILLED" for m in actual)
        assert report["summary"]["score"] == 1.0

    assert re.fullmatch(r"[0-9a-f]{64}", report["stable_hash"])
    assert report["stable_hash"] == compute_stable_hash(report)
    # No absolute paths from the temporary repository leak into the report.
    assert str(tmp_path) not in result.stdout
    assert tmp_path.as_posix() not in result.stdout
    assert str(repo) not in result.stdout
