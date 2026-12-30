"""Append-only matrix archive and explicit evidence gates."""

import json
import re
import sqlite3
import tomllib
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .matrix import combine, digest, number, read_matrix, validate_matrix

TABLE = "mutagate_matrix_v1"
DDL = f"""CREATE TABLE IF NOT EXISTS {TABLE}(
 seq INTEGER PRIMARY KEY,
 name TEXT UNIQUE NOT NULL,
 created TEXT NOT NULL,
 checksum TEXT NOT NULL,
 payload TEXT NOT NULL
)"""


@contextmanager
def connect(path, create=False):
    if not create and not path.is_file():
        raise ValueError("archive not found")
    uri = path.resolve().as_uri() + ("?mode=rwc" if create else "?mode=ro")
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            with db:
                if create:
                    db.execute(DDL)
                yield db
    except sqlite3.IntegrityError as exc:
        raise ValueError("archive name already exists") from exc
    except sqlite3.Error as exc:
        raise ValueError(f"archive database error: {exc}") from exc


def validate_name(name):
    if not re.fullmatch(r"[\w.-]{1,80}", name):
        raise ValueError("expected a short archive label without spaces")
    return name


def seal(name, created, data):
    return digest([name, created, data])


def add(path, name, data):
    validate_name(name)
    validate_matrix(data)
    created = datetime.now(UTC).isoformat(timespec="seconds")
    checksum = seal(name, created, data)
    content = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    with connect(path, True) as db:
        db.execute(
            f"INSERT INTO {TABLE}(name,created,checksum,payload) VALUES(?,?,?,?)",
            (name, created, checksum, content),
        )
    return dict(name=name, created=created, checksum=checksum)


def unpack(row):
    if row is None:
        raise ValueError("archive entry not found")
    try:
        data = json.loads(row["payload"])
    except (ValueError, TypeError) as exc:
        raise ValueError("unreadable matrix entry") from exc
    if seal(row["name"], row["created"], data) != row["checksum"]:
        raise ValueError("archive checksum mismatch")
    return validate_matrix(data)


def get(path, name):
    with connect(path) as db:
        row = db.execute(f"SELECT * FROM {TABLE} WHERE name=?", (name,)).fetchone()
        return unpack(row)


def inventory(path, limit):
    items = []
    with connect(path) as db:
        for row in db.execute(f"SELECT * FROM {TABLE} ORDER BY seq DESC LIMIT ?", (limit,)):
            data = unpack(row)
            items.append(
                dict(
                    name=row["name"],
                    created=row["created"],
                    checksum=row["checksum"],
                    head=data["head"],
                    groups=len(data["suites"]),
                    **data["summary"],
                )
            )
    return items


def audit(path):
    problems = []
    total = 0
    with connect(path) as db:
        for result in db.execute("PRAGMA quick_check"):
            if result[0] != "ok":
                problems.append(dict(name="database", reason=result[0]))
        for row in db.execute(f"SELECT * FROM {TABLE} ORDER BY seq"):
            total += 1
            try:
                unpack(row)
            except ValueError as exc:
                problems.append(dict(name=row["name"], reason=str(exc)))
    return dict(entries=total, problems=problems)


def read_policy(text):
    raw = tomllib.loads(text)
    if set(raw) - {"gate", "operator"}:
        raise ValueError("unknown policy section")
    gate = raw.get("gate", {})
    if not isinstance(gate, dict):
        raise ValueError("expected [gate]")
    defaults = {
        "max_regressions": 0,
        "max_incomplete": 0,
        "min_matched": 1,
        "min_score": 0,
        "min_overlap": 0,
        "max_survivors": None,
        "max_lost_cells": None,
    }
    if gate.keys() - defaults.keys():
        raise ValueError("unknown gate setting")
    for key, value in gate.items():
        number(value, key, 1 if key == "min_matched" else 0)
        if key in ("min_score", "min_overlap") and value > 100:
            raise ValueError("percentage out of range")
    rules = raw.get("operator", {})
    if not isinstance(rules, dict):
        raise ValueError("expected [operator]")
    for name, threshold in rules.items():
        if number(threshold, name, 0) > 100:
            raise ValueError("operator minimum exceeds 100")
    return dict(**(defaults | gate), operator=rules)


def same_site(old, new):
    fields = ("id", "operator", "file", "line", "col", "original", "mutated", "source_digest")
    return all(old[k] == new[k] for k in fields)


def category(row):
    return combine(row["cells"].values())


def matched_groups(before, after):
    a = {s["name"]: s for s in before["suites"]}
    b = {s["name"]: s for s in after["suites"]}
    shared = set(a) & set(b)
    keys = ("command_digest", "kill_codes", "timeout")
    changed = {name for name in shared if any(a[name][key] != b[name][key] for key in keys)}
    return dict(
        added=sorted(b.keys() - a.keys()),
        removed=sorted(a.keys() - b.keys()),
        changed=sorted(changed),
        comparable=sorted(shared - changed),
    )


def transitions(before, after):
    old = {row["id"]: row for row in before["rows"]}
    new = {row["id"]: row for row in after["rows"]}
    shared = old.keys() & new.keys()
    sites = sorted(key for key in shared if same_site(old[key], new[key]))
    groups = matched_groups(before, after)
    lost = []
    regained = []
    changes = []
    regressions = []
    recoveries = []
    uncertain = []
    for key in sites:
        a, b = old[key], new[key]
        left, right = category(a), category(b)
        if left != right:
            changes.append(dict(id=key, before=left, after=right))
        if left == "KILLED" and right == "SURVIVED":
            regressions.append(key)
        if left == "SURVIVED" and right == "KILLED":
            recoveries.append(key)
        if left in ("ERROR", "TIMEOUT") or right in ("ERROR", "TIMEOUT"):
            uncertain.append(key)
        for name in groups["comparable"]:
            pair = (a["cells"][name]["verdict"], b["cells"][name]["verdict"])
            if pair == ("KILLED", "SURVIVED"):
                lost.append(dict(id=key, suite=name))
            if pair == ("SURVIVED", "KILLED"):
                regained.append(dict(id=key, suite=name))
    union_size = len(old) + len(new) - len(sites)
    return dict(
        groups=groups,
        matched=len(sites),
        union=union_size,
        overlap_pct=round(100 * len(sites) / union_size, 2) if union_size else None,
        added=sorted(new.keys() - old.keys()),
        missing=sorted(old.keys() - new.keys()),
        changed_sources=sorted(shared - set(sites)),
        changes=changes,
        regressions=regressions,
        recoveries=recoveries,
        uncertain=uncertain,
        lost_cells=lost,
        regained_cells=regained,
    )


def coverage(rows):
    total = len(rows)
    killed = sum(category(r) == "KILLED" for r in rows)
    return dict(
        total=total, killed=killed, score_pct=round(100 * killed / total, 2) if total else None
    )


def gate(before, after, policy):
    diff = transitions(before, after)
    summary = after["summary"]
    failed = []
    insufficient = []
    checks = []

    def assess(rule, value, threshold, passed, missing=False):
        state = "insufficient" if missing else "pass" if passed else "fail"
        checks.append(dict(rule=rule, actual=value, threshold=threshold, status=state))
        if missing:
            insufficient.append(rule)
        elif not passed:
            failed.append(rule)

    matched = diff["matched"]
    assess("min_matched", matched, policy["min_matched"], True, matched < policy["min_matched"])
    assess(
        "min_overlap",
        diff["overlap_pct"],
        policy["min_overlap"],
        True,
        diff["union"] == 0 or matched * 100 < policy["min_overlap"] * diff["union"],
    )
    limits = {
        "max_regressions": len(diff["regressions"]),
        "max_incomplete": summary["incomplete_cells"],
        "max_survivors": summary["survived"],
        "max_lost_cells": len(diff["lost_cells"]),
    }
    for key, actual in limits.items():
        threshold = policy[key]
        if threshold is not None:
            unavailable = key == "max_lost_cells" and not diff["groups"]["comparable"]
            assess(key, actual, threshold, actual <= threshold, unavailable)

    def minimum(key, rows, threshold):
        stat = coverage(rows)
        assess(
            key,
            stat["score_pct"],
            threshold,
            100 * stat["killed"] >= threshold * stat["total"],
            not rows,
        )

    minimum("min_score", after["rows"], policy["min_score"])
    for op, threshold in sorted(policy["operator"].items()):
        minimum("operator." + op, [r for r in after["rows"] if r["operator"] == op], threshold)
    status = 2 if insufficient else 1 if failed else 0
    context_changes = [
        key
        for key in (
            "base",
            "head",
            "tool",
            "python",
            "platform",
            "context",
            "baseline_runs",
            "mutant_runs",
            "jobs",
        )
        if before.get(key) != after.get(key)
    ]
    return dict(
        schema="gate/1",
        status=("PASS", "FAIL", "INSUFFICIENT")[status],
        before=before["summary"],
        after=after["summary"],
        context_changes=context_changes,
        checks=checks,
        failed=failed,
        insufficient=insufficient,
        comparison=diff,
    ), status


def present(result):
    diff = result["comparison"]
    lines = [f"{result['status']} | matched {diff['matched']}/{diff['union']}"]
    for check in result["checks"]:
        lines.append(
            f"{check['status']:12} {check['rule']}  actual={check['actual']} threshold={check['threshold']}"
        )
    for field in ("regressions", "recoveries", "uncertain", "changed_sources", "missing", "added"):
        for key in diff[field]:
            lines.append(f"{field}: {key}")
    for change in diff["lost_cells"]:
        lines.append(f"lost: {change['suite']} / {change['id']}")
    for field in ("removed", "added", "changed"):
        if diff["groups"][field]:
            lines.append(f"suites {field}: " + ", ".join(diff["groups"][field]))
    if result["context_changes"]:
        lines.append("context changed: " + ", ".join(result["context_changes"]))
    return "\n".join(lines) + "\n"


def run(args):
    path = args.db
    if args.output and args.output.exists():
        raise ValueError("output already exists")
    if args.output and path.resolve() == args.output.resolve():
        raise ValueError("choose another output")
    if args.action == "add":
        return add(path, args.name, read_matrix(args.matrix)), 0
    if args.action == "list":
        return inventory(path, args.limit), 0
    if args.action == "export":
        return get(path, args.name), 0
    if args.action == "audit":
        report = audit(path)
        return report, int(bool(report["problems"]))
    policy = read_policy(args.policy.read_text(encoding="utf-8-sig") if args.policy else "")
    before = get(path, args.before)
    after = get(path, args.after)
    result, status = gate(before, after, policy)
    result.update(before_name=args.before, after_name=args.after)
    return (present(result) if args.format == "terminal" else result), status


def register(sub):
    from .commands import output_options, positive

    p = sub.add_parser("archive", help="归档、核验和比较矩阵实验")
    actions = p.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("add", "保存新实验"),
        ("list", "列出最近实验"),
        ("export", "导出原始矩阵"),
        ("audit", "校验归档"),
        ("gate", "执行回归门禁"),
    ):
        cmd = actions.add_parser(action, help=help_text)
        cmd.add_argument("--db", type=Path, required=True)
        if action in ("add", "export"):
            cmd.add_argument("--name", required=True)
        if action == "add":
            cmd.add_argument("--matrix", type=Path, required=True)
        if action == "list":
            cmd.add_argument("--limit", type=positive, default=20)
        if action == "gate":
            cmd.add_argument("--before", required=True)
            cmd.add_argument("--after", required=True)
            cmd.add_argument("--policy", type=Path)
            output_options(cmd)
        else:
            output_options(cmd, ("json",))
        cmd.set_defaults(handler=run)
