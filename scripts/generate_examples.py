#!/usr/bin/env python3
"""Generate real JSON/HTML example reports by running the installed ``mutagate`` CLI.

Examples are produced from deterministic temporary Git repositories built from
the frozen fixtures (never by handing-written JSON). ``--check`` regenerates
JSON reports in a temporary directory and verifies that the committed examples
still carry the same evidence (same stable_hash, conclusion, summary and
mutant id/verdict pairs).

Usage:
    python scripts/generate_examples.py
    python scripts/generate_examples.py --check
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = PROJECT_ROOT / "examples"

# (strength, operator_id, file stem, expected exit code)
EXAMPLES: tuple[tuple[str, str, str, int], ...] = (
    ("weak", "CMP_SWAP", "weak_cmp_swap", 1),
    ("strong", "BOOLOP_SWAP", "strong_boolop_swap", 0),
)


def _run_cli(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mutagate", *(str(arg) for arg in args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(PROJECT_ROOT),
        check=False,
    )


def _build_repo(strength: str, operator_id: str, temp_root: Path) -> tuple[Path, str, str]:
    sys.path.insert(0, str(PROJECT_ROOT))
    from verify.fixture_repo import build_fixture_repo

    fixture_dir = PROJECT_ROOT / "fixtures" / strength / operator_id
    repo = temp_root / f"{strength}_{operator_id}"
    base_sha, head_sha = build_fixture_repo(fixture_dir, repo)
    return repo, base_sha, head_sha


def generate(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mutagate-examples-") as temp:
        temp_root = Path(temp)
        for strength, operator_id, stem, expected_exit in EXAMPLES:
            repo, base_sha, head_sha = _build_repo(strength, operator_id, temp_root)
            for report_format, suffix in (("json", "json"), ("html", "html")):
                output = out_dir / f"{stem}.{suffix}"
                proc = _run_cli(
                    "check",
                    "--repo",
                    repo,
                    "--base",
                    base_sha,
                    "--head",
                    head_sha,
                    "--format",
                    report_format,
                    "--output",
                    output,
                )
                if proc.returncode != expected_exit:
                    print(
                        f"generate_examples: {stem}.{suffix} exited {proc.returncode}, "
                        f"expected {expected_exit}: {proc.stderr.strip()}",
                        file=sys.stderr,
                    )
                    return 1
                if not output.is_file():
                    print(f"generate_examples: missing output {output}", file=sys.stderr)
                    return 1
            report = json.loads((out_dir / f"{stem}.json").read_text(encoding="utf-8"))
            html_text = (out_dir / f"{stem}.html").read_text(encoding="utf-8")
            if report["stable_hash"] not in html_text:
                print(f"generate_examples: stable_hash missing from {stem}.html", file=sys.stderr)
                return 1
            print(
                f"{stem}: exit={expected_exit} conclusion={report['conclusion']} "
                f"mutants={len(report['mutants'])} score={report['summary']['score']} "
                f"stable_hash={report['stable_hash']} base={base_sha} head={head_sha}"
            )
    return 0


def check(out_dir: Path) -> int:
    """Regenerate JSON in a temp dir and compare evidence with committed examples."""
    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="mutagate-examples-check-") as temp:
        temp_root = Path(temp)
        for strength, operator_id, stem, expected_exit in EXAMPLES:
            json_path = out_dir / f"{stem}.json"
            html_path = out_dir / f"{stem}.html"
            if not json_path.is_file() or not html_path.is_file():
                problems.append(f"missing example files for {stem}")
                continue
            stored = json.loads(json_path.read_text(encoding="utf-8"))
            repo, base_sha, head_sha = _build_repo(strength, operator_id, temp_root)
            regenerated_path = temp_root / f"{stem}.json"
            proc = _run_cli(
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
                regenerated_path,
            )
            if proc.returncode != expected_exit:
                problems.append(
                    f"{stem}: regenerated run exited {proc.returncode}, expected {expected_exit}"
                )
                continue
            fresh = json.loads(regenerated_path.read_text(encoding="utf-8"))
            for key in ("schema_version", "conclusion", "stable_hash", "summary"):
                if stored.get(key) != fresh.get(key):
                    problems.append(f"{stem}: {key} drifted (stored={stored.get(key)!r})")
            stored_mutants = [(m["id"], m["verdict"]) for m in stored.get("mutants", [])]
            fresh_mutants = [(m["id"], m["verdict"]) for m in fresh.get("mutants", [])]
            if stored_mutants != fresh_mutants:
                problems.append(f"{stem}: mutant id/verdict list drifted")
            html_text = html_path.read_text(encoding="utf-8")
            if stored["stable_hash"] not in html_text:
                problems.append(f"{stem}.html: stable_hash missing")
            lowered = html_text.lower()
            if any(token in lowered for token in ("http://", "https://", "<script", "<link")):
                problems.append(f"{stem}.html: external resource or script marker found")
            for mutant_id, _ in stored_mutants:
                if mutant_id not in html_text:
                    problems.append(f"{stem}.html: mutant id {mutant_id} missing")
            if stored["stable_hash"] == fresh["stable_hash"]:
                print(
                    f"example in sync: {stem} (conclusion={fresh['conclusion']}, "
                    f"stable_hash={fresh['stable_hash']})"
                )
    if problems:
        for problem in problems:
            print(f"EXAMPLE PROBLEM: {problem}", file=sys.stderr)
        return 1
    print(f"examples in sync: {len(EXAMPLES)} runs ({len(EXAMPLES) * 2} files)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--check", action="store_true", help="verify committed examples without writing")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="directory for example reports (default: examples/)",
    )
    args = parser.parse_args(argv)
    out_dir = args.out_dir if args.out_dir.is_absolute() else (PROJECT_ROOT / args.out_dir)
    return check(out_dir) if args.check else generate(out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
