"""Rebuild course experiments in a new output directory from repository root."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mutagate.cli import main  # noqa: E402
from verify.fixture_repo import build_fixture_repo  # noqa: E402


def run(args, path, allowed=(0, 1)):
    code = main([*map(str, args), "--output", str(path)])
    if code not in allowed:
        raise RuntimeError(f"unexpected exit {code}: {args}")
    print(path.name, code)


def combined(root):
    """Put all seven weak/strong pairs in one repository, removing no assertions."""
    fixture = root / "fixture"
    for stage in ("base", "head"):
        folder = fixture / stage
        folder.mkdir(parents=True)
        sources = []
        for case in sorted(Path("fixtures/weak").iterdir()):
            if not case.is_dir():
                continue
            source = (case / stage / "app.py").read_text(encoding="utf8")
            if source != (Path("fixtures/strong") / case.name / stage / "app.py").read_text(
                encoding="utf8"
            ):
                raise ValueError(case.name)
            sources.append(source)
        (folder / "app.py").write_text("\n\n".join(sources), encoding="utf8")
        for level in ("weak", "strong"):
            tests = []
            for path in sorted(Path("fixtures", level).glob("*/head/tests/test_app.py")):
                tests.append(path.read_text(encoding="utf8"))
            script = (
                "\n\n".join(tests)
                + "\nfor name, fn in list(globals().items()):\n    if name.startswith('test_'): fn()\n"
            )
            (folder / f"{level}.py").write_text(script, encoding="utf8")
    repo = root / "combined"
    build_fixture_repo(fixture, repo)
    return repo


def build(out, history):
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = root / "age"
        build_fixture_repo(Path("fixtures/weak/CMP_SWAP"), repo)
        base = [
            "--repo",
            repo,
            "--base",
            "HEAD~1",
            "--only",
            "CMP_SWAP",
            "--only",
            "LIMIT_UP",
            "--only",
            "LIMIT_DOWN",
        ]
        suites = ["--suites", "examples/round3/suites.toml"]
        run(["matrix", *base, *suites], out / "age.json")
        run(["adaptive", *base, *suites, "--budget", "6"], out / "online.json")
        for domain in ("int", "half"):
            run(
                [
                    "witness",
                    *base,
                    "--file",
                    "app.py",
                    "--function",
                    "can_access",
                    "--domain",
                    domain,
                    "--low",
                    "0",
                    "--high",
                    "30",
                ],
                out / f"{domain}.json",
            )
        run(
            ["behavior", "--matrix", out / "age.json", "--select", "at_limit", "--format", "json"],
            out / "clusters.json",
        )
        run(["contribution", "--matrix", out / "age.json", "--format", "html"], out / "review.html")
        run(
            ["contribution", "--matrix", out / "age.json", "--format", "json", "--samples", "5000"],
            out / "shares.json",
        )
        run(
            [
                "matrix",
                "--repo",
                combined(root),
                "--base",
                "HEAD~1",
                "--suites",
                "examples/round4/combined.toml",
                "--extended",
                "--jobs",
                "2",
            ],
            out / "combined.json",
        )
        from mutagate.sensitivity import controls

        controls(out)
        datasets = ["age", "combined"]
        if history:
            cfg = Path("examples/round4")
            stronger = root / "stronger.toml"
            stronger.write_text(
                (cfg / "self.toml").read_text(encoding="utf8")
                + "\n"
                + (cfg / "serialization.toml").read_text(encoding="utf8"),
                encoding="utf8",
            )
            for name, path in [("self", cfg / "self.toml"), ("stronger", stronger)]:
                run(
                    [
                        "matrix",
                        "--repo",
                        ".",
                        "--base",
                        "d14911a",
                        "--head",
                        "522dddd",
                        "--config",
                        cfg / "scope.toml",
                        "--suites",
                        path,
                        "--max-mutants",
                        "12",
                        "--jobs",
                        "3",
                    ],
                    out / f"{name}.json",
                )
                datasets.append(name)
            for name in ("self", "stronger"):
                run(
                    [
                        "archive",
                        "add",
                        "--db",
                        out / "lab.db",
                        "--matrix",
                        out / f"{name}.json",
                        "--name",
                        name,
                    ],
                    out / f"{name}-entry.json",
                )
            run(
                [
                    "archive",
                    "gate",
                    "--db",
                    out / "lab.db",
                    "--before",
                    "self",
                    "--after",
                    "stronger",
                    "--format",
                    "json",
                ],
                out / "recovery.json",
            )
        for name in datasets:
            run(
                ["study", "--matrix", out / f"{name}.json", "--seeds", "30", "--format", "json"],
                out / f"{name}-study.json",
            )
            info = json.loads((out / f"{name}.json").read_text(encoding="utf8"))
            print(name, info["summary"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument(
        "--history", action="store_true", help="requires original Git history d14911a..522dddd"
    )
    args = p.parse_args()
    build(args.output, args.history)
