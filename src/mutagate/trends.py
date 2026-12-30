"""Historical evidence windows with matched-ID regression gates."""

import json
from collections import defaultdict

from .history import HistoryError
from .report import build_summary
from .store import fetch_runs


def transitions(previous, current):
    shared = previous.keys() & current.keys()
    return {
        "matched": len(shared),
        "regressed": sorted(
            k for k in shared if previous[k] == "KILLED" and current[k] == "SURVIVED"
        ),
        "recovered": sorted(
            k for k in shared if previous[k] == "SURVIVED" and current[k] == "KILLED"
        ),
        "persistent": sorted(k for k in shared if previous[k] == current[k] == "SURVIVED"),
        "unmatched_survivors": sorted(
            k for k in current.keys() - previous.keys() if current[k] == "SURVIVED"
        ),
        "missing": len(previous.keys() - current.keys()),
    }


def analyze(db, limit=10, group="file"):
    if limit < 1 or group not in ("file", "operator"):
        raise ValueError("invalid window or group")
    runs = fetch_runs(db)[-limit:]
    result = []
    previous = {}
    for rid, records in runs:
        groups = defaultdict(list)
        current = {}
        for r in records:
            if r.mutant_id in current:
                raise HistoryError("duplicate mutant ID in run")
            current[r.mutant_id] = r.verdict
            groups[r.file if group == "file" else r.operator_id].append(r.verdict)
        result.append(
            dict(
                run_id=rid,
                created_at=records[0].created_at,
                summary=build_summary(current.values()),
                groups={k: build_summary(v) for k, v in sorted(groups.items())},
                changes=transitions(previous, current) if result else None,
            )
        )
        previous = current
    return {"group": group, "runs": result}


def render(data):
    lines = ["RUN | KILLED/TOTAL | SCORE | SURVIVED | ERROR+TIMEOUT"]
    for run in data["runs"]:
        s = run["summary"]
        lines.append(
            f"{run['run_id']} | {s['killed']}/{s['total']} | {s['score']:.2%} | {s['survived']} | {s['error'] + s['timeout']}"
        )
        for name, g in run["groups"].items():
            lines.append(f"  {name}: {g['killed']}/{g['total']} killed, {g['survived']} survived")
        changes = run["changes"]
        if changes is not None:
            for key, value in changes.items():
                lines.append(
                    f"  {key}: {', '.join(value) or '-' if isinstance(value, list) else value}"
                )
    if not data["runs"]:
        lines.append("No recorded runs")
    return "\n".join(lines) + "\n"


def command(args):
    data = analyze(args.db, args.limit, args.group)
    status = 0
    if args.fail_on_regression:
        runs = data["runs"]
        if len(runs) < 2 or not runs[-1]["changes"]["matched"]:
            raise HistoryError("need two runs with overlapping mutant IDs")
        status = int(bool(runs[-1]["changes"]["regressed"]))
    return (
        json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if args.format == "json"
        else render(data)
    ), status
