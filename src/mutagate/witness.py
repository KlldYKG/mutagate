"""Bounded differential search for simple scalar functions. No eval or imports."""

import ast
import math
import operator
import random
import tempfile
from itertools import combinations
from pathlib import Path

from .diffscope import export_snapshot
from .engine import _collect_candidates
from .mutators.budget import restrict

BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
COMPARE = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Not: operator.not_}
ALLOWED = (
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Assign,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Return,
    ast.If,
    ast.IfExp,
    ast.Compare,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Expr,
    *BINARY,
    *COMPARE,
    *UNARY,
)


def checked(value):
    if value is None or type(value) is bool:
        return value
    if type(value) not in (float, int) or abs(value) > 10**60 or not math.isfinite(value):
        raise ValueError("non-scalar or out-of-bounds value")
    return value


def expression(node, env):
    if isinstance(node, ast.Constant):
        return checked(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError("external or undefined name: " + node.id)
        return env[node.id]
    if isinstance(node, ast.BinOp):
        return checked(
            BINARY[type(node.op)](expression(node.left, env), expression(node.right, env))
        )
    if isinstance(node, ast.UnaryOp):
        return checked(UNARY[type(node.op)](expression(node.operand, env)))
    if isinstance(node, ast.Compare):
        left = expression(node.left, env)
        for op, right in zip(node.ops, node.comparators, strict=True):
            value = expression(right, env)
            if not COMPARE[type(op)](left, value):
                return False
            left = value
        return True
    if isinstance(node, ast.BoolOp):
        for term in node.values:
            result = expression(term, env)
            if bool(result) == isinstance(node.op, ast.Or):
                return result
        return result
    if isinstance(node, ast.IfExp):
        return expression(node.body if expression(node.test, env) else node.orelse, env)
    raise ValueError("unsupported expression")


def block(body, env):
    for stmt in body:
        if isinstance(stmt, ast.Assign):
            value = expression(stmt.value, env)
            for target in stmt.targets:
                env[target.id] = value
        elif isinstance(stmt, ast.Return):
            return True, expression(stmt.value, env) if stmt.value else None
        elif isinstance(stmt, ast.If):
            taken = stmt.body if expression(stmt.test, env) else stmt.orelse
            done, result = block(taken, env)
            if done:
                return True, result
        elif (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        else:
            raise ValueError("unsupported statement")
    return False, None


def function(source, name):
    tree = ast.parse(source)
    matches = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if len(matches) != 1:
        raise ValueError("expected one top-level function")
    node = matches[0]
    args = node.args
    if (
        node.decorator_list
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
        or len(args.args + args.posonlyargs) != 1
    ):
        raise ValueError("expected undecorated function with one positional argument")
    for child in ast.walk(node):
        if not isinstance(child, ALLOWED) or (
            child is not node and isinstance(child, ast.FunctionDef)
        ):
            raise ValueError("unsupported syntax: " + type(child).__name__)
        if isinstance(child, ast.Assign) and not all(
            isinstance(t, ast.Name) for t in child.targets
        ):
            raise ValueError("only local assignments supported")
    return node


def evaluate(fn, x):
    arg = (fn.args.posonlyargs + fn.args.args)[0].arg
    try:
        value = block(fn.body, {arg: x})[1]
        return dict(kind=type(value).__name__, value=value)
    except (ArithmeticError, TypeError) as exc:
        return dict(kind="exception", value=type(exc).__name__)


def grid(lo, hi, domain):
    if domain == "bool":
        return [False, True]
    step = 2 if domain == "half" else 1
    if lo > hi or max(abs(lo), abs(hi)) > 10**9 or (hi - lo) * step > 10000:
        raise ValueError("invalid or too large domain")
    return [i if step == 1 else i / step for i in range(lo * step, hi * step + 1)]


def prioritize(fn, values, method, seed):
    candidates = sorted(values, key=lambda v: (abs(v), v))
    if method == "random":
        random.Random(seed).shuffle(candidates)
        return candidates
    if method == "linear":
        return candidates
    constants = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            constants.add(checked(node.value))
        if (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) in (int, float)
        ):
            constants.add(checked(expression(node, {})))
    if not constants:
        return candidates
    return sorted(candidates, key=lambda x: min(abs(x - c) for c in constants))


def draft(name, x, output):
    if output["kind"] == "exception":
        return None
    return f"assert {name}({x!r}) == {output['value']!r} and type({name}({x!r})).__name__ == {output['kind']!r}"


def compare(values, left, right):
    differing = [i for i, (a, b) in enumerate(zip(left, right, strict=True)) if a != b]
    if not differing:
        return None
    best = min(differing, key=lambda i: (abs(values[i]), values[i]))
    return dict(
        input=values[best],
        left=left[best],
        right=right[best],
        first_probe=differing[0] + 1,
        first_input=values[differing[0]],
        count=len(differing),
    )


def search(original, variants, name, values, budget, method="boundary", seed=0):
    fn = function(original, name)
    if budget < 1:
        raise ValueError("budget must be positive")
    ordered = prioritize(fn, values, method, seed)[:budget]
    baseline = [evaluate(fn, x) for x in ordered]
    outputs = {}
    results = []
    for key, source in sorted(variants.items()):
        try:
            changed = function(source, name)
            outcomes = [evaluate(changed, x) for x in ordered]
        except (SyntaxError, ValueError) as exc:
            results.append(dict(id=key, status="unsupported", reason=str(exc)))
            continue
        outputs[key] = outcomes
        difference = compare(ordered, baseline, outcomes)
        if difference:
            difference["draft"] = draft(name, difference["input"], difference["left"])
        results.append(
            dict(id=key, status="different" if difference else "not_observed", witness=difference)
        )
    pairs = []
    for a, b in combinations(outputs, 2):
        witness = compare(ordered, outputs[a], outputs[b])
        pairs.append(dict(a=a, b=b, witness=witness))
    return dict(
        schema="witness/1",
        function=name,
        method=method,
        seed=seed,
        domain_size=len(values),
        probes=len(ordered),
        exhausted=len(values) == len(ordered),
        results=results,
        pairs=pairs,
    )


def run(args):
    from .commands import revisions

    cfg, start, end = revisions(args)
    cfg = restrict(cfg, args.only, args.extended)
    values = grid(args.low, args.high, args.domain)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "head"
        export_snapshot(args.repo, end, root)
        candidates = _collect_candidates(args.repo, root, start, end, cfg)
        hits = [c for c in candidates if c.file == args.file]
        if not hits:
            raise ValueError("no changed candidates in the requested file")
        original = (root / hits[0].file).read_text(encoding="utf8")
        fn = function(original, args.function)
        variants = {
            c.mutant_id: c.mutated_source for c in hits if fn.lineno <= c.line <= fn.end_lineno
        }
        if not variants:
            raise ValueError("no changed candidates in the requested function")
        if len(variants) > 64 or len(variants) ** 2 * min(len(values), args.budget) > 4000000:
            raise ValueError("narrow --only or --budget for pair comparison")
        result = search(
            original, variants, args.function, values, args.budget, args.method, args.seed
        )
    result.update(
        file=args.file, base=start, head=end, domain=args.domain, low=args.low, high=args.high
    )
    if args.format == "json":
        return result, 0
    lines = [f"{args.function}: {result['probes']}/{len(values)} inputs"]
    for row in result["results"]:
        lines.append(f"{row['id']} {row['status']}")
        if row.get("witness"):
            lines.append("  " + str(row["witness"]))
    for pair in result["pairs"]:
        if pair["witness"]:
            lines.append(f"{pair['a']} != {pair['b']} at {pair['witness']['input']}")
    return "\n".join(lines) + "\n", 0


def register(sub):
    from .commands import output_options, positive, repository_options

    p = sub.add_parser("witness", help="对单参数纯函数做有界差分搜索")
    repository_options(p)
    output_options(p, ("json", "terminal"))
    p.add_argument("--file", required=True)
    p.add_argument("--function", required=True)
    p.add_argument("--only", action="append")
    p.add_argument("--extended", action="store_true")
    p.add_argument("--domain", choices=("int", "half", "bool"), default="int")
    p.add_argument("--low", type=int, default=-100)
    p.add_argument("--high", type=int, default=100)
    p.add_argument("--method", choices=("boundary", "random", "linear"), default="boundary")
    p.add_argument("--budget", type=positive, default=501)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(handler=run)
