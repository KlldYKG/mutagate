"""Online experiment: scheduling sees only metadata and completed observations."""

import math
import random
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from .behavior import ratio
from .diffscope import export_snapshot
from .engine import _collect_candidates
from .matrix import SuiteExecutor, candidate_info, parse_suites, suite_info, validate_cell
from .mutators.budget import allocate, restrict
from .runner.stability import probe_baseline, validate_runs

METHODS = ("adaptive", "random", "round-robin", "yield", "information")
VALID = ("KILLED", "SURVIVED")


def entropy(p):
    if p <= 0 or p >= 1:
        return 0.0
    return -p * math.log2(p) - (1 - p) * math.log2(1 - p)


def information(hits, misses):
    """Mutual information between next Bernoulli sample and its Beta posterior parameter."""
    a, b = hits + 1, misses + 1
    n = a + b
    expected = (
        sum(1 / i for i in range(a + 1, n + 1)) * a + sum(1 / i for i in range(b + 1, n + 1)) * b
    ) / (n * math.log(2))
    return max(0.0, entropy(a / n) - expected)


class Scheduler:
    def __init__(self, candidates, suites, method, seed):
        if method not in METHODS:
            raise ValueError("unknown scheduler")
        self.method = method
        self.groups = {s["name"]: s["cost"] for s in suites}
        self.ops = {c["id"]: c["operator"] for c in candidates}
        self.stats = defaultdict(Counter)
        self.history = {k: {} for k in self.ops}
        self.tries = Counter()
        self.killed = set()
        self.rng = random.Random(seed)
        self.ties = {(i, g): self.rng.random() for i in self.ops for g in self.groups}

    def observe(self, key, cell):
        i, g = key
        validate_cell(cell)
        if g in self.history[i]:
            raise ValueError("duplicate observation")
        label = cell["verdict"]
        self.history[i][g] = cell
        self.stats[g, self.ops[i]][label] += 1
        self.tries[g] += 1
        if label == "KILLED":
            self.killed.add(i)

    def choose(self, remaining, stop_on_kill):
        pending = [
            (i, g)
            for i in self.ops
            if not (stop_on_kill and i in self.killed)
            for g, cost in self.groups.items()
            if g not in self.history[i] and cost <= remaining
        ]
        if not pending:
            return None
        if self.method == "random":
            return self.rng.choice(pending), {}
        if self.method == "round-robin":

            def order(key):
                i, g = key
                return len(self.history[i]), self.tries[g], self.ties[key]

            return min(pending, key=order), {}
        estimates = {}

        def estimate(key):
            i, g = key
            bucket = g, self.ops[i]
            if bucket not in estimates:
                counts = self.stats[bucket]
                h, m = counts["KILLED"], counts["SURVIVED"]
                estimates[bucket] = (
                    (h + 1) / (h + m + 2),
                    information(h, m),
                    (h + m + 1) / (counts.total() + 1),
                )
            p, gain, valid = estimates[bucket]
            reward = p if i not in self.killed and self.method != "information" else 0
            exploration = gain if self.method != "yield" else 0
            priority = valid * (reward + exploration) / self.groups[g]
            return priority, p, gain, valid

        def order(key):
            return estimate(key)[0], -len(self.history[key[0]]), self.ties[key]

        key = max(pending, key=order)
        score, p, gain, valid = estimate(key)
        return key, dict(
            priority=score, kill_probability=p, information_bits=gain, valid_probability=valid
        )


def schedule(
    candidates, suites, observe, budget, method="adaptive", seed=0, stop_on_kill=True, max_cost=None
):
    if budget < 1 or (max_cost is not None and max_cost < 1):
        raise ValueError("invalid experiment budget")
    planner = Scheduler(candidates, suites, method, seed)
    cost = 0
    trace = []
    reason = "budget"
    while len(trace) < budget:
        next_step = planner.choose(math.inf if max_cost is None else max_cost - cost, stop_on_kill)
        if next_step is None:
            if all(len(row) == len(suites) for row in planner.history.values()):
                reason = "complete"
            elif stop_on_kill and all(
                i in planner.killed or len(row) == len(suites) for i, row in planner.history.items()
            ):
                reason = "decided"
            else:
                reason = "cost"
            break
        key, estimate = next_step
        i, g = key
        cell = observe(i, g)
        planner.observe(key, cell)
        cost += planner.groups[g]
        trace.append(
            dict(
                id=i,
                suite=g,
                cost=cost,
                verdict=cell["verdict"],
                kills=len(planner.killed),
                **estimate,
            )
        )
    outcomes = {}
    unknown = 0
    invalid = 0
    elapsed = 0
    for i, history in planner.history.items():
        unseen = sorted(set(planner.groups) - history.keys())
        unknown += len(unseen)
        invalid += sum(c["verdict"] not in VALID for c in history.values())
        elapsed += sum(c["duration_ms"] for c in history.values())
        if i in planner.killed:
            state = "KILLED"
        elif unseen or any(c["verdict"] not in VALID for c in history.values()):
            state = "UNKNOWN"
        else:
            state = "SURVIVED"
        outcomes[i] = dict(state=state, cells=history, unseen=unseen)
    total = len(candidates)
    counts = Counter(row["state"] for row in outcomes.values())
    if len(trace) == len(suites) * total:
        reason = "complete"
    return dict(
        schema="adaptive/1",
        method=method,
        seed=seed,
        stop=reason,
        budget=budget,
        max_cost=max_cost,
        stop_on_kill=stop_on_kill,
        spent=cost,
        executed=len(trace),
        unseen=unknown,
        invalid=invalid,
        duration_ms=elapsed,
        complete_fraction=ratio(len(trace) - invalid, total * len(suites)),
        killed=counts["KILLED"],
        survived=counts["SURVIVED"],
        unknown=counts["UNKNOWN"],
        score_bounds=[ratio(counts["KILLED"], total), ratio(total - counts["SURVIVED"], total)],
        rows=outcomes,
        trace=trace,
    )


def replay(data, budget, method="adaptive", seed=0, stop_on_kill=True, max_cost=None):
    """Expose a one-cell oracle. Do not send verdicts or future durations to the planner."""
    items = [{"id": r["id"], "operator": r["operator"]} for r in data["rows"]]
    groups = [{"name": s["name"], "cost": s["cost"]} for s in data["suites"]]
    index = {row["id"]: row for row in data["rows"]}

    def observe(i, g):
        return dict(index[i]["cells"][g])

    return schedule(items, groups, observe, budget, method, seed, stop_on_kill, max_cost)


def live(args):
    from .commands import revisions

    cfg, start, end = revisions(args)
    cfg = restrict(cfg, args.only, args.extended)
    validate_runs(args.baseline_runs)
    suites = parse_suites(args.suites.read_text(encoding="utf-8-sig"), cfg.timeout_sec)
    with tempfile.TemporaryDirectory(prefix="mutagate-online-") as tmp:
        root = Path(tmp) / "snapshot"
        export_snapshot(args.repo, end, root)
        pool = _collect_candidates(args.repo, root, start, end, cfg)
        selected, sampling = allocate(pool, cfg.max_mutants, cfg.seed, "pair")
        index = {c.mutant_id: c for c in selected}
        candidates = [candidate_info(c) for c in selected]
        metadata = [suite_info(s) for s in suites]
        runners = {}
        baselines = {}
        for n, suite in enumerate(suites):
            executor = SuiteExecutor(root, suite, Path(tmp) / f"test-{n}")
            status = probe_baseline(executor, args.baseline_runs)
            if not status.passed:
                raise ValueError(f"baseline failed: {suite.name}: {status.reason}")
            runners[suite.name] = executor
            baselines[suite.name] = status.duration_ms

        def observe(i, g):
            result = runners[g].run_mutant(index[i])
            return dict(
                verdict=result.verdict, reason=result.reason, duration_ms=result.duration_ms
            )

        report = schedule(
            candidates,
            metadata,
            observe,
            args.budget,
            args.method,
            cfg.seed,
            not args.keep_testing,
            args.max_cost,
        )
        report.update(
            base=start,
            head=end,
            suites=metadata,
            candidates=candidates,
            sampling=sampling.to_dict(),
            baseline_ms=baselines,
            baseline_commands=len(suites) * args.baseline_runs,
        )
    return report


def run(args):
    if args.output and args.output.exists():
        raise ValueError("output exists")
    result = live(args)
    status = int(
        bool(result["survived"] or result["invalid"] or result["unknown"] or not result["rows"])
    )
    if args.format == "json":
        return result, status
    return (
        f"{result['method']} / {result['stop']}\n"
        f"Executed {result['executed']} + {result['baseline_commands']} baseline commands; cost {result['spent']}\n"
        f"Killed {result['killed']}, survived {result['survived']}, unknown {result['unknown']}\n"
        f"Score bounds: {result['score_bounds']}\n"
    ), status


def register(sub):
    from .commands import output_options, positive, repository_options

    p = sub.add_parser("adaptive", help="按预算在线执行变异体和测试组")
    repository_options(p)
    output_options(p, ("json", "terminal"))
    p.add_argument("--suites", required=True, type=Path)
    p.add_argument(
        "--budget", type=positive, required=True, help="变异执行次数上限，不含所有组的基线"
    )
    p.add_argument("--max-cost", type=positive)
    p.add_argument("--method", choices=METHODS, default="adaptive")
    p.add_argument("--keep-testing", action="store_true", help="杀死后仍继续测其他组")
    p.add_argument("--only", action="append")
    p.add_argument("--extended", action="store_true")
    p.add_argument("--max-mutants", type=positive)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--baseline-runs", type=positive, default=1)
    p.set_defaults(handler=run)
