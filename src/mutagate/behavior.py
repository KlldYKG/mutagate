"""Describe distinctions a reference panel of tests can actually observe."""

from collections import defaultdict
from itertools import combinations
from pathlib import Path

from .observations import read_matrix

BINARY = {"SURVIVED", "KILLED"}


def ratio(n, d):
    return round(n / d, 6) if d else None


def names_of(data):
    return tuple(sorted(s["name"] for s in data["suites"]))


def panel(data, names):
    all_names = names_of(data)
    chosen = tuple(sorted(set(names))) if names is not None else all_names
    if not chosen or not set(chosen) <= set(all_names):
        raise ValueError("empty or unknown suite selection")
    return chosen


def fingerprint(row, names):
    labels = tuple(row["cells"][n]["verdict"] for n in names)
    if not set(labels) <= BINARY:
        return None
    return tuple(name for name, label in zip(names, labels, strict=True) if label == "KILLED")


def partition(data, names):
    """Use the full observed kill set, never merge uncertain observations."""
    buckets = defaultdict(list)
    unknown = []
    for row in data["rows"]:
        key = fingerprint(row, names)
        if key is None:
            unknown.append(row["id"])
        else:
            buckets[key].append(row["id"])
    groups = []
    for i, (key, ids) in enumerate(sorted(buckets.items()), 1):
        groups.append(dict(cluster=f"C{i}", killers=list(key), members=sorted(ids), size=len(ids)))
    return groups, sorted(unknown)


def relations(groups):
    """Cover edges of strict inclusion; empty kill sets supply no subsumption evidence."""
    sets = {g["cluster"]: set(g["killers"]) for g in groups}
    edges = []
    pairs = []
    for x, y in combinations(sets, 2):
        a, b = sets[x], sets[y]
        pairs.append(
            dict(
                left=x, right=y, jaccard=ratio(len(a & b), len(a | b)), distinguishers=sorted(a ^ b)
            )
        )
        if not a or not b:
            continue
        if b < a:
            x, y, a, b = y, x, b, a
        if a < b and not any(a < mid < b for mid in sets.values()):
            edges.append(dict(harder=x, easier=y))
    return edges, pairs


def refinements(groups, chosen):
    """For an initial panel, identify which remaining suites separate tied rows."""
    projections = defaultdict(list)
    for g in groups:
        projections[tuple(sorted(set(g["killers"]) & set(chosen)))].append(g)
    splits = []
    for key, bucket in sorted(projections.items()):
        if len(bucket) < 2:
            continue
        separated = defaultdict(int)
        for a, b in combinations(bucket, 2):
            for name in set(a["killers"]) ^ set(b["killers"]):
                separated[name] += a["size"] * b["size"]
        splits.append(
            dict(
                initial_killers=list(key),
                children=[g["cluster"] for g in bucket],
                witnesses=[
                    dict(suite=n, pairs=count)
                    for n, count in sorted(separated.items(), key=lambda kv: (-kv[1], kv[0]))
                ],
            )
        )
    return splits


def weights(groups):
    return {member: 1 / g["size"] for g in groups for member in g["members"]}


def score(groups, selected):
    selected = set(selected)
    total = sum(g["size"] for g in groups)
    captured = [g for g in groups if selected.intersection(g["killers"])]
    killed = sum(g["size"] for g in captured)
    return dict(
        candidates=total,
        killed=killed,
        raw=ratio(killed, total),
        clusters=len(groups),
        covered_clusters=len(captured),
        normalized=ratio(len(captured), len(groups)),
        duplicate_fraction=ratio(total - len(groups), total),
    )


def analyze(data, selected=None, max_pairs=10000):
    names = names_of(data)
    chosen = panel(data, selected)
    groups, unknown = partition(data, names)
    n = len(groups)
    omitted = n * (n - 1) // 2 > max_pairs
    edges, pairs = ([], []) if omitted else relations(groups)
    return dict(
        schema="behavior/1",
        signature=data["signature"],
        reference=names,
        selected=chosen,
        score=score(groups, chosen),
        excluded=unknown,
        clusters=groups,
        pair_analysis_omitted=omitted,
        subsumption=edges,
        similarity=pairs,
        refinements=[] if omitted else refinements(groups, chosen),
    )


def render(report):
    score = report["score"]
    lines = [
        "Reference: " + ", ".join(report["reference"]),
        "Selected: " + ", ".join(report["selected"]),
        f"Raw {score['killed']}/{score['candidates']} | observed clusters {score['covered_clusters']}/{score['clusters']} | excluded {len(report['excluded'])}",
    ]
    for group in report["clusters"]:
        lines.append(f"{group['cluster']} killed by {', '.join(group['killers']) or 'none'}")
        lines.extend("  " + x for x in group["members"])
    for edge in report["subsumption"]:
        lines.append(f"{edge['harder']} -> {edge['easier']}")
    for split in report["refinements"]:
        lines.append(
            "Split "
            + ", ".join(split["children"])
            + " with "
            + ", ".join(t["suite"] for t in split["witnesses"])
        )
    if report["pair_analysis_omitted"]:
        lines.append("Pair analysis omitted: limit exceeded")
    return "\n".join(lines) + "\n"


def run(args):
    result = analyze(read_matrix(args.matrix), args.select, args.max_pairs)
    return (render(result) if args.format == "terminal" else result), 0


def register(sub):
    from .commands import output_options, positive

    p = sub.add_parser("behavior", help="按完整参考测试组分析行为指纹和冗余")
    p.add_argument("--matrix", type=Path, required=True)
    p.add_argument("--select", action="append", help="评估指定组，可重复；保持参考集固定")
    p.add_argument("--max-pairs", type=positive, default=10000)
    output_options(p)
    p.set_defaults(handler=run)
