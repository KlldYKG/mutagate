"""Execute one immutable candidate pool against several named test suites."""

import hashlib
import json
import os
import re
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ._version import get_version
from .diffscope import export_snapshot
from .engine import _collect_candidates
from .mutators.budget import STRATEGIES, allocate, restrict
from .observations import (
    SCHEMA,
    label,
    number,
    summary,
    validate_cell,
)
from .observations import combine as combine
from .observations import read_matrix as read_matrix
from .observations import validate_matrix as validate_matrix
from .runner import IsolatedExecutor
from .runner.stability import probe_baseline, repeat_mutants, validate_runs


@dataclass(frozen=True)
class Suite:
    name: str
    command: str
    timeout: int
    cost: int
    kill_codes: tuple[int, ...]


def parse_suites(text, default_timeout):
    data = tomllib.loads(text)
    if set(data) != {"suite"} or not isinstance(data["suite"], list) or not data["suite"]:
        raise ValueError("expected one or more [[suite]] tables")
    suites = []
    names = set()
    for row in data["suite"]:
        if not isinstance(row, dict) or row.keys() - {
            "name",
            "command",
            "timeout",
            "cost",
            "kill_codes",
        }:
            raise ValueError("unknown suite fields")
        name = label(row.get("name"))
        if not re.fullmatch(r"[\w.-]{1,64}", name) or name in names:
            raise ValueError(f"invalid or duplicate suite: {name}")
        names.add(name)
        command = label(row.get("command"))
        if any(c in command for c in ("\r", "\n", "\0")):
            raise ValueError("single-line commands only")
        codes = row.get("kill_codes", [1])
        if (
            not isinstance(codes, list)
            or not codes
            or any(type(n) is not int or not 1 <= n <= 255 for n in codes)
        ):
            raise ValueError("kill_codes must contain exit codes in 1..255")
        suites.append(
            Suite(
                name,
                command,
                number(row.get("timeout", default_timeout), "timeout"),
                number(row.get("cost", 1), "cost"),
                tuple(sorted(set(codes))),
            )
        )
    return suites


def digest(value):
    data = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(data.encode()).hexdigest()


def candidate_info(item):
    return dict(
        id=item.mutant_id,
        file=item.file,
        line=item.line,
        col=item.col,
        operator=item.operator_id,
        original=item.original,
        mutated=item.mutated,
        source_digest=digest(item.mutated_source),
    )


def suite_info(suite):
    return dict(
        name=suite.name,
        cost=suite.cost,
        timeout=suite.timeout,
        command_digest=digest(suite.command),
        kill_codes=list(suite.kill_codes),
    )


class SuiteExecutor(IsolatedExecutor):
    """Unrecognized non-zero exits are not evidence that an assertion failed."""

    def __init__(self, root, suite, temp_root):
        super().__init__(root, suite.command, suite.timeout, temp_root=temp_root)
        self.kill_codes = suite.kill_codes

    def run_mutant(self, candidate):
        from dataclasses import replace

        outcome = super().run_mutant(candidate)
        if outcome.verdict == "KILLED" and outcome.exit_code not in self.kill_codes:
            return replace(
                outcome, verdict="ERROR", reason=f"unrecognized test exit {outcome.exit_code}"
            )
        return outcome


def write_checkpoint(path, data):
    if path is None:
        return
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf8", dir=path.parent, delete=False
    ) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_checkpoint(path, resume, signature, suites, ids):
    if resume and path is None:
        raise ValueError("--resume requires --checkpoint")
    if not resume:
        if path and path.exists():
            raise ValueError("checkpoint already exists; use --resume")
        return {s.name: {} for s in suites}
    data = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("signature") != signature:
        raise ValueError("checkpoint plan differs")
    rows = data.get("rows")
    if not isinstance(rows, dict) or set(rows) != {s.name for s in suites}:
        raise ValueError("checkpoint suites differ")
    if digest(rows) != data.get("checksum"):
        raise ValueError("checkpoint damaged")
    for cells in rows.values():
        if not isinstance(cells, dict) or cells.keys() - ids:
            raise ValueError("checkpoint candidate mismatch")
        for cell in cells.values():
            validate_cell(cell)
    return rows


def run_batches(selected, suites, executors, cache, signature, checkpoint, jobs, runs, batch_size):
    for suite in suites:
        cells = cache[suite.name]
        pending = [c for c in selected if c.mutant_id not in cells]
        for offset in range(0, len(pending), batch_size):
            batch = pending[offset : offset + batch_size]
            results = repeat_mutants(
                executors[suite.name], batch, jobs=jobs, count=runs, scope="all"
            )
            for item, outcome in zip(batch, results, strict=True):
                cells[item.mutant_id] = dict(
                    verdict=outcome.verdict, duration_ms=outcome.duration_ms, reason=outcome.reason
                )
            write_checkpoint(
                checkpoint, dict(signature=signature, rows=cache, checksum=digest(cache))
            )


def experiment(args, root, temp, cfg, start, end, suites):
    pool = _collect_candidates(args.repo, root, start, end, cfg)
    selected, sampling = allocate(pool, cfg.max_mutants, cfg.seed, args.strategy)
    descriptors = [candidate_info(c) for c in selected]
    metadata = [suite_info(s) for s in suites]
    workload = len(suites) * (args.baseline_runs + len(selected) * args.mutant_runs)
    if args.max_executions and workload > args.max_executions:
        raise ValueError(f"plan requires {workload} executions, over budget")
    plan = dict(
        schema=SCHEMA,
        base=start,
        head=end,
        tool=get_version(),
        python=sys.version,
        platform=sys.platform,
        context=args.context,
        sampling=sampling.to_dict(),
        strategy=args.strategy,
        baseline_runs=args.baseline_runs,
        mutant_runs=args.mutant_runs,
        jobs=cfg.jobs,
        suites=metadata,
    )
    signature = digest([plan, descriptors])
    cache = read_checkpoint(
        args.checkpoint, args.resume, signature, suites, {c.mutant_id for c in selected}
    )
    reused = sum(map(len, cache.values()))
    executors = {}
    baselines = {}
    for i, suite in enumerate(suites):
        executor = SuiteExecutor(root, suite, temp / f"runs-{i}")
        executors[suite.name] = executor
        baseline = probe_baseline(executor, args.baseline_runs)
        if not baseline.passed:
            raise ValueError(f"{suite.name} baseline failed: {baseline.reason}")
        baselines[suite.name] = baseline.duration_ms
    run_batches(
        selected,
        suites,
        executors,
        cache,
        signature,
        args.checkpoint,
        cfg.jobs,
        args.mutant_runs,
        args.batch_size,
    )
    rows = []
    for item in descriptors:
        cells = {s.name: cache[s.name][item["id"]] for s in suites}
        rows.append(dict(**item, cells=cells))
    data = dict(
        **plan,
        signature=signature,
        baselines_ms=baselines,
        reused=reused,
        executions=workload - reused * args.mutant_runs,
        rows=rows,
        summary=summary(rows),
    )
    return data


def render(data):
    names = [s["name"] for s in data["suites"]]
    lines = ["MUTANT | " + " | ".join(names)]
    for row in data["rows"]:
        lines.append(
            row["id"] + " | " + " | ".join(row["cells"][name]["verdict"] for name in names)
        )
    stats = data["summary"]
    lines.append(
        f"{stats['killed']}/{stats['total']} killed, {stats['incomplete_cells']} incomplete, {data['reused']} reused"
    )
    return "\n".join(lines) + "\n"


def run(args):
    from .commands import revisions

    validate_runs(args.baseline_runs)
    validate_runs(args.mutant_runs)
    if args.output and args.output.exists():
        raise ValueError("output already exists")
    if args.output and args.checkpoint and args.output.resolve() == args.checkpoint.resolve():
        raise ValueError("output and checkpoint must differ")
    cfg, start, end = revisions(args)
    cfg = restrict(cfg, args.only, args.extended)
    suites = parse_suites(args.suites.read_text(encoding="utf-8-sig"), cfg.timeout_sec)
    with tempfile.TemporaryDirectory(prefix="mutagate-matrix-") as tmp:
        temp = Path(tmp)
        snapshot = temp / "head"
        export_snapshot(args.repo, end, snapshot)
        data = experiment(args, snapshot, temp, cfg, start, end, suites)
    stats = data["summary"]
    status = int(bool(stats["incomplete_cells"] or stats["survived"]))
    return data if args.format == "json" else render(data), status


def register(sub):
    from .commands import output_options, positive, repository_options

    p = sub.add_parser("matrix", help="对固定变异集合执行多套测试")
    repository_options(p)
    output_options(p, ("json", "terminal"))
    p.add_argument("--suites", type=Path, required=True, help="可信测试组 TOML")
    p.add_argument("--jobs", type=positive)
    p.add_argument("--seed", type=int)
    p.add_argument("--only", action="append")
    p.add_argument("--extended", action="store_true")
    p.add_argument("--strategy", choices=STRATEGIES, default="pair")
    p.add_argument("--max-mutants", type=positive)
    p.add_argument("--max-executions", type=positive, help="限制完整计划的命令总数")
    p.add_argument("--baseline-runs", type=positive, default=1)
    p.add_argument("--mutant-runs", type=positive, default=1)
    p.add_argument("--checkpoint", type=Path)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--batch-size", type=positive, default=8)
    p.add_argument("--context", default="", help="环境或依赖版本标识，变化时拒绝复用")
    p.set_defaults(handler=run)
