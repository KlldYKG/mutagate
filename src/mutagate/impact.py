"""Static, repository-local impact analysis. Never import project code."""

import ast
import json
import tempfile
import tokenize
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from .diffscope import changed_python_files, export_snapshot, is_mutable_python_path
from .diffscope.path_filter import HARD_EXCLUDED_PARTS


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    start: int
    end: int
    branches: int
    lines: tuple[int, ...]


def qualified_module(path):
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[0] == "src" and len(parts) > 1:
        parts.pop(0)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def aliases(paths):
    names = defaultdict(list)
    for path in paths:
        name = qualified_module(path)
        if name:
            names[name].append(path)
    return {name: items[0] for name, items in names.items() if len(items) == 1}, sorted(
        name for name, items in names.items() if len(items) > 1
    )


def import_names(tree, path):
    package = qualified_module(path).split(".")
    if PurePosixPath(path).name != "__init__.py":
        package = package[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom):
            if node.level > len(package):
                continue
            prefix = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join(prefix + ([node.module] if node.module else []))
            if module:
                yield module, node.lineno
            for alias in node.names:
                if alias.name != "*":
                    yield ".".join(filter(None, (module, alias.name))), node.lineno


def resolve_edges(tree, path, index):
    """Include package initializers because importing a child executes its parents."""
    edges = defaultdict(set)
    for name, line in import_names(tree, path):
        parts = name.split(".")
        for length in range(1, len(parts) + 1):
            key = ".".join(parts[:length])
            target = index.get(key)
            if target and target != path:
                edges[target].add(line)
    return {k: sorted(v) for k, v in sorted(edges.items())}


DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
BRANCHES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.IfExp,
    ast.ExceptHandler,
    ast.comprehension,
    ast.match_case,
)


def branch_count(node):
    """Count decision points without charging nested definitions to their parent."""
    stack = list(node.body)
    count = 0
    while stack:
        child = stack.pop()
        if isinstance(child, DEFINITIONS):
            continue
        if isinstance(child, BRANCHES):
            count += 1
        elif isinstance(child, ast.BoolOp):
            count += len(child.values) - 1
        stack.extend(ast.iter_child_nodes(child))
    return count


def affected_symbols(tree, lines):
    """Assign each changed line to its innermost definition, including decorators."""
    remaining = set(lines)
    found = []

    def walk(node, prefix):
        scope = prefix
        if isinstance(node, DEFINITIONS):
            scope = (*prefix, node.name)
        for child in ast.iter_child_nodes(node):
            walk(child, scope)
        if isinstance(node, DEFINITIONS):
            start = min([node.lineno] + [item.lineno for item in node.decorator_list])
            end = node.end_lineno
            touched = tuple(sorted(n for n in remaining if start <= n <= end))
            if touched:
                remaining.difference_update(touched)
                found.append(
                    Symbol(
                        ".".join(scope),
                        type(node).__name__,
                        start,
                        end,
                        branch_count(node),
                        touched,
                    )
                )

    walk(tree, ())
    if remaining:
        found.append(
            Symbol(
                "<module>", "Module", min(remaining), max(remaining), 0, tuple(sorted(remaining))
            )
        )
    return sorted(found, key=lambda s: (s.start, s.name))


def discover(root):
    paths = []
    for file in root.rglob("*.py"):
        relative = file.relative_to(root)
        if any(part != "tests" and part in HARD_EXCLUDED_PARTS for part in relative.parts):
            continue
        if file.is_file() and not file.is_symlink():
            paths.append(relative.as_posix())
    return sorted(paths)


def dynamic_imports(tree):
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "__import__":
            lines.append(node.lineno)
        if isinstance(func, ast.Attribute) and func.attr == "import_module":
            lines.append(node.lineno)
    return sorted(set(lines))


def is_suite(path):
    name = PurePosixPath(path).name
    return name.startswith("test_") or name.endswith("_test.py")


def graph(root, changes):
    paths = discover(root)
    names, ambiguous = aliases(paths)
    warnings = [f"ambiguous module: {name}" for name in ambiguous]
    outgoing = {}
    symbols = {}
    for path in paths:
        try:
            with tokenize.open(root / path) as stream:
                tree = ast.parse(stream.read(), filename=path)
        except (SyntaxError, UnicodeError, ValueError, LookupError) as exc:
            warnings.append(f"{path}: {type(exc).__name__}")
            continue
        dynamic = dynamic_imports(tree)
        if dynamic:
            warnings.append(f"{path}: dynamic imports on {dynamic}")
        outgoing[path] = resolve_edges(tree, path, names)
        if path in changes:
            symbols[path] = affected_symbols(tree, changes[path])
    return outgoing, symbols, warnings


def reverse_graph(edges):
    reverse = defaultdict(set)
    for source, targets in edges.items():
        for target in targets:
            reverse[target].add(source)
    return reverse


def paths_to_tests(reverse, origin, depth):
    """Breadth first search returns a stable shortest witness per reachable file."""
    seen = {origin: None}
    queue = deque([(origin, 0)])
    tests = []
    limited = False
    while queue:
        current, distance = queue.popleft()
        if is_suite(current):
            chain = []
            cursor = current
            while cursor is not None:
                chain.append(cursor)
                cursor = seen[cursor]
            tests.append(dict(test=current, hops=distance, chain=chain))
        for importer in sorted(reverse.get(current, ())):
            if importer in seen:
                continue
            if depth is not None and distance >= depth:
                limited = True
                continue
            seen[importer] = current
            queue.append((importer, distance + 1))
    return tests, sorted(set(seen) - {origin}), limited


def prioritize(rows):
    """Deterministic greedy shortlist, with directness as a tie breaker."""
    coverage = defaultdict(dict)
    for row in rows:
        for test in row["tests"]:
            coverage[test["test"]][row["file"]] = test["hops"]
    remaining = {r["file"] for r in rows}
    order = []
    while remaining:

        def rank(name, remaining=remaining):
            fresh = remaining.intersection(coverage[name])
            return -len(fresh), sum(coverage[name][p] for p in fresh), name

        if not coverage:
            break
        best = min(coverage, key=rank)
        fresh = remaining.intersection(coverage[best])
        if not fresh:
            break
        order.append(dict(test=best, adds=sorted(fresh)))
        remaining -= fresh
        del coverage[best]
    return order, sorted(remaining)


def analyze(root, changes, depth=None):
    edges, symbols, warnings = graph(root, changes)
    reverse = reverse_graph(edges)
    rows = []
    for path, lines in sorted(changes.items()):
        tests, dependents, truncated = paths_to_tests(reverse, path, depth)
        if truncated:
            warnings.append(f"{path}: depth limit reached")
        if path not in edges:
            warnings.append(f"{path}: source unavailable for analysis")
        for test in tests:
            chain = test["chain"]
            test["import_lines"] = [edges[a][b] for a, b in zip(chain, chain[1:], strict=False)]
        rows.append(
            dict(
                file=path,
                changed_lines=sorted(lines),
                symbols=[asdict(s) for s in symbols.get(path, [])],
                dependents=dependents,
                tests=tests,
            )
        )
    shortlist, unmapped = prioritize(rows)
    return dict(
        schema="impact/1",
        modules=len(edges),
        edges=sum(map(len, edges.values())),
        files=rows,
        shortlist=shortlist,
        unmapped=unmapped,
        warnings=warnings,
    )


def dot(data):
    """Only include edges used as evidence. Quote arbitrary Git file names."""
    lines = ["digraph impact {", "  rankdir=LR;"]
    pairs = set()
    for row in data["files"]:
        lines.append("  " + json.dumps(row["file"], ensure_ascii=False) + " [shape=box];")
        for test in row["tests"]:
            chain = test["chain"]
            pairs.update(zip(chain, chain[1:], strict=False))
    for a, b in sorted(pairs):
        lines.append(
            f"  {json.dumps(a, ensure_ascii=False)} -> {json.dumps(b, ensure_ascii=False)};"
        )
    return "\n".join([*lines, "}", ""])


def terminal(data):
    lines = [f"IMPACT  {data['modules']} modules / {data['edges']} edges"]
    for row in data["files"]:
        lines.append(f"{row['file']}  {len(row['tests'])} related tests")
        for symbol in row["symbols"]:
            lines.append(
                f"  {symbol['name']} L{symbol['start']}-{symbol['end']} decisions={symbol['branches']}"
            )
        for test in row["tests"]:
            lines.append("  " + " -> ".join(test["chain"]))
    lines.append("Shortlist: " + ", ".join(t["test"] for t in data["shortlist"]))
    lines.append("Unmapped: " + ", ".join(data["unmapped"]))
    lines.extend("! " + message for message in data["warnings"])
    return "\n".join(lines) + "\n"


def run(args):
    from .commands import revisions

    cfg, start, end = revisions(args)
    changes = {
        f.path: f.changed_lines
        for f in changed_python_files(args.repo, start, end)
        if is_mutable_python_path(f.path, cfg.include, cfg.exclude)
    }
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "snapshot"
        export_snapshot(args.repo, end, root)
        data = analyze(root, changes, args.depth)
    data.update(base=start, head=end)
    status = int(args.strict and bool(data["unmapped"] or data["warnings"]))
    if args.format == "json":
        return data, status
    if args.format == "dot":
        return dot(data), status
    return terminal(data), status


def register(sub):
    from .commands import output_options, positive, repository_options

    parser = sub.add_parser("impact", help="静态分析改动符号和受影响测试")
    repository_options(parser)
    output_options(parser, ("terminal", "json", "dot"))
    parser.add_argument("--depth", type=positive, help="最大反向依赖深度")
    parser.add_argument("--strict", action="store_true", help="存在未映射文件或警告时返回 1")
    parser.set_defaults(handler=run)
