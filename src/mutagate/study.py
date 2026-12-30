"""Paired, seeded evaluation of online policies on recorded observations."""

import math
import statistics
from pathlib import Path

from .adaptive import METHODS, replay
from .behavior import names_of, partition, ratio
from .observations import read_matrix


def evaluate(result, groups):
    captured = {k for k, r in result["rows"].items() if r["state"] == "KILLED"}
    observed = [g for g in groups if g["killers"]]
    reference = sum(g["size"] for g in observed)
    hits = sum(len(set(g["members"]) & captured) for g in observed)
    covered = sum(bool(set(g["members"]) & captured) for g in observed)
    return dict(
        executions=result["executed"],
        cost=result["spent"],
        recorded_ms=result["duration_ms"],
        valid_fraction=result["complete_fraction"],
        resolved=sum(r["state"] != "UNKNOWN" for r in result["rows"].values()),
        hits=hits,
        hit_recall=ratio(hits, reference),
        cluster_recall=ratio(covered, len(observed)),
        lower=result["score_bounds"][0],
        upper=result["score_bounds"][1],
        invalid=result["invalid"],
    )


def describe(values):
    data = [v for v in values if v is not None]
    if not data:
        return None
    return dict(
        mean=round(statistics.fmean(data), 6),
        median=statistics.median(data),
        minimum=min(data),
        maximum=max(data),
        sample_sd=round(statistics.stdev(data), 6) if len(data) > 1 else None,
    )


def paired(a, b, key):
    deltas = [
        x[key] - y[key]
        for x, y in zip(a, b, strict=True)
        if x[key] is not None and y[key] is not None
    ]
    return dict(
        delta=describe(deltas),
        wins=sum(x > 0 for x in deltas),
        ties=deltas.count(0),
        losses=sum(x < 0 for x in deltas),
    )


def benchmark(data, budgets=None, seeds=30, first=0, detail=False):
    if not 1 <= seeds <= 1000:
        raise ValueError("seeds must be 1..1000")
    names = names_of(data)
    total = len(data["rows"]) * len(names)
    if not total:
        raise ValueError("empty experiment")
    if not budgets:
        budgets = [math.ceil(total * x / 4) for x in (1, 2, 3, 4)]
    if any(b < 1 or b > total for b in budgets):
        raise ValueError("budget outside the observed matrix")
    groups, excluded = partition(data, names)
    reference = evaluate(replay(data, total, "round-robin", first, False), groups)
    rows = []
    for budget in sorted(set(budgets)):
        runs = {}
        for method in METHODS:
            runs[method] = [
                evaluate(replay(data, budget, method, seed), groups)
                for seed in range(first, first + seeds)
            ]
        stats = {
            method: {k: describe([r[k] for r in samples]) for k in reference}
            for method, samples in runs.items()
        }
        contrasts = {
            other: {
                key: paired(runs["adaptive"], runs[other], key)
                for key in ("hit_recall", "cluster_recall", "resolved")
            }
            for other in METHODS
            if other != "adaptive"
        }
        row = dict(budget=budget, methods=stats, adaptive_minus=contrasts)
        if detail:
            row["observations"] = runs
        rows.append(row)
    return dict(
        schema="study/1",
        signature=data["signature"],
        seeds=seeds,
        first_seed=first,
        full=reference,
        excluded=excluded,
        reference_clusters=len(groups),
        observable_clusters=sum(bool(g["killers"]) for g in groups),
        points=rows,
    )


def render(result):
    def show(value):
        return "-" if value is None else f"{value['mean']:.3f}"

    lines = [
        f"REFERENCE {result['full']['executions']} cells | seeds {result['seeds']} | excluded rows {len(result['excluded'])}",
        "Budget | Policy | Commands | Cost | Hit recall | Cluster recall | Resolved",
    ]
    for point in result["points"]:
        for method, m in point["methods"].items():
            metrics = " | ".join(
                show(m[key])
                for key in ("executions", "cost", "hit_recall", "cluster_recall", "resolved")
            )
            lines.append(f"{point['budget']} | {method} | {metrics}")
    return "\n".join(lines) + "\n"


def run(args):
    result = benchmark(
        read_matrix(args.matrix), args.budget, args.seeds, args.first_seed, args.detail
    )
    return (result if args.format == "json" else render(result)), 0


def register(sub):
    from .commands import output_options, positive

    p = sub.add_parser("study", help="离线对照实验：复用同一矩阵，按种子配对")
    p.add_argument("--matrix", required=True, type=Path)
    p.add_argument("--seeds", type=positive, default=30)
    p.add_argument("--first-seed", type=int, default=0)
    p.add_argument("--budget", type=positive, action="append", help="最大变异执行次数，可重复")
    p.add_argument("--detail", action="store_true", help="输出各次试验原始统计")
    output_options(p)
    p.set_defaults(handler=run)
