"""Small controlled experiments, explicitly separated from actual command executions."""

import json
from dataclasses import replace

from .observations import read_matrix
from .runner import MutantOutcome
from .runner.stability import consensus
from .study import benchmark
from .witness import grid, search


def boundary_trial():
    cases = []
    for threshold in (3, 18, 25, 50, 85, 97):
        for comparison in (">=", "<="):
            expr = f"x {comparison} {threshold}"
            original = f"def check(x): return {expr}"
            variant = original.replace(comparison, comparison[0])
            for method in ("boundary", "random", "linear"):
                first = []
                for seed in range(30):
                    result = search(
                        original, {"m": variant}, "check", grid(0, 100, "int"), 5, method, seed
                    )
                    hit = result["results"][0]["witness"]
                    first.append(hit["first_probe"] if hit else None)
                cases.append(dict(predicate=expr, method=method, first=first))
    return dict(
        domain=[0, 100],
        probes=5,
        trials=cases,
        hits={
            method: sum(i is not None for r in cases if r["method"] == method for i in r["first"])
            for method in ("boundary", "random", "linear")
        },
    )


def instability_trial():
    passed = MutantOutcome("SURVIVED", 1, "observed")
    killed = replace(passed, verdict="KILLED")
    timeout = replace(passed, verdict="TIMEOUT", timed_out=True)
    runs = []
    for sequence in (
        (passed, passed),
        (killed, killed),
        (passed, killed),
        (killed, passed),
        (passed, timeout),
    ):
        combined = consensus(sequence)
        runs.append(
            dict(
                inputs=[r.verdict for r in sequence],
                result=combined.verdict,
                reason=combined.reason,
            )
        )
    return runs


def controls(out):
    data = read_matrix(out / "age.json")
    equal = dict(data, suites=[dict(s, cost=1) for s in data["suites"]])
    study = benchmark(equal, [6], 30)
    report = dict(
        synthetic_boundaries=boundary_trial(),
        simulated_repeats=instability_trial(),
        equal_cost_replay=study,
    )
    with (out / "controls.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2)
    return report
