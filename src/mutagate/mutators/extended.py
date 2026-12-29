"""Opt-in mutation operators with exact source spans and compiler validation."""

import ast
import bisect
import io
import tokenize
from collections import Counter
from dataclasses import asdict, dataclass

from ..diffscope import normalize_relpath
from ..models import MutantCandidate
from .generator import MutationGenerationError, canonical_sort_key, make_mutant_id


@dataclass(frozen=True)
class Rule:
    family: str
    before: str
    after: str
    description: str


CATALOG = {
    "LIMIT_UP": Rule("boundary", "x < 3", "x < 4", "比较中的整数界限加一"),
    "LIMIT_DOWN": Rule("boundary", "x < 3", "x < 2", "比较中的整数界限减一"),
    "RANGE_STOP": Rule("boundary", "range(n)", "range((n) - 1)", "缩小正向 range 的停止值"),
    "SLICE_START": Rule("boundary", "a[i:j]", "a[(i) + 1:j]", "切片左端右移一位"),
    "SLICE_STOP": Rule("boundary", "a[i:j]", "a[i:(j) - 1]", "切片右端左移一位"),
    "INDEX_NEXT": Rule("boundary", "a[0]", "a[1]", "整数下标后移一位"),
    "MEMBER_SWAP": Rule("predicate", "x in xs", "x not in xs", "成员关系反转"),
    "IDENTITY_SWAP": Rule("predicate", "x is None", "x is not None", "对象身份判断反转"),
    "DROP_NOT": Rule("predicate", "not ok", "ok", "去除逻辑取反"),
    "QUANTIFIER_SWAP": Rule("predicate", "all(xs)", "any(xs)", "全称和存在量词互换"),
    "EXTREME_SWAP": Rule("call", "min(x,y)", "max(x,y)", "最小值和最大值互换"),
    "ROUND_SWAP": Rule("call", "math.floor(v)", "math.ceil(v)", "上下取整互换"),
    "SORT_ORDER": Rule("call", "sorted(xs)", "sorted(xs, reverse=True)", "改变默认排序方向"),
    "ABS_DROP": Rule("call", "abs(x)", "(x)", "保留参数但去掉绝对值运算"),
    "SIGN_SWAP": Rule("numeric", "-x", "+x", "正负一元运算互换"),
    "SHIFT_SWAP": Rule("numeric", "x << n", "x >> n", "左右移位互换"),
    "BIT_SWAP": Rule("numeric", "x & y", "x | y", "按位与和按位或互换"),
}
VERSION = "1.1+extended.1"


@dataclass(frozen=True)
class Edit:
    operator: str
    start: int
    end: int
    replacement: str


class Source:
    """AST columns are UTF-8 byte offsets, token columns are Unicode code points."""

    def __init__(self, text):
        self.text = text
        self.lines = text.split("\n")
        self.offsets = [0]
        for line in self.lines:
            self.offsets.append(self.offsets[-1] + len(line) + 1)
        self.tokens = []
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in (tokenize.NAME, tokenize.OP):
                line, col = tok.start
                self.tokens.append((self.offsets[line - 1] + col, tok.string))
        self.positions = [p for p, _ in self.tokens]

    def absolute(self, line, col):
        prefix = self.lines[line - 1].encode("utf8")[:col].decode("utf8")
        return self.offsets[line - 1] + len(prefix)

    def span(self, node):
        return self.absolute(node.lineno, node.col_offset), self.absolute(
            node.end_lineno, node.end_col_offset
        )

    def location(self, pos):
        line = bisect.bisect_right(self.offsets, pos)
        return line, pos - self.offsets[line - 1] + 1

    def between(self, left, right):
        start = self.span(left)[1]
        end = self.span(right)[0]
        return self.tokens[
            bisect.bisect_left(self.positions, start) : bisect.bisect_left(self.positions, end)
        ]


def integer(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.USub, ast.UAdd))
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) is int
    ):
        return (-1 if isinstance(node.op, ast.USub) else 1) * node.operand.value
    return None


class Visitor(ast.NodeVisitor):
    def __init__(self, source, enabled, changed):
        self.src = source
        self.enabled = enabled
        self.changed = set(changed)
        self.edits = []

    def add(self, rule, start, end, value):
        if rule not in self.enabled:
            return
        line, _ = self.src.location(start)
        if line not in self.changed:
            return
        old = self.src.text[start:end]
        if old == value or "\n" in old or "#" in old:
            return
        self.edits.append(Edit(rule, start, end, value))

    def replace(self, rule, node, value):
        self.add(rule, *self.src.span(node), value)

    def offset(self, rule, node, suffix):
        if node is None:
            return
        a, b = self.src.span(node)
        self.add(rule, a, b, f"({self.src.text[a:b]}) {suffix}")

    def visit_FunctionDef(self, node):
        for stmt in node.body:
            self.visit(stmt)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.visit(node.body)

    def visit_AnnAssign(self, node):
        if node.value:
            self.visit(node.value)

    def visit_Compare(self, node):
        operands = [node.left, *node.comparators]
        for i, op in enumerate(node.ops):
            left, right = operands[i : i + 2]
            if isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)):
                for side in (left, right):
                    n = integer(side)
                    if n is not None and n.bit_length() < 1024:
                        self.replace("LIMIT_UP", side, str(n + 1))
                        self.replace("LIMIT_DOWN", side, str(n - 1))
            elif isinstance(op, (ast.In, ast.NotIn, ast.Is, ast.IsNot)):
                membership = isinstance(op, (ast.In, ast.NotIn))
                rule = "MEMBER_SWAP" if membership else "IDENTITY_SWAP"
                words = [
                    (pos, t) for pos, t in self.src.between(left, right) if t in ("in", "not", "is")
                ]
                if not words:
                    continue
                start = words[0][0]
                end = words[-1][0] + len(words[-1][1])
                value = {ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is"}[
                    type(op)
                ]
                self.add(rule, start, end, value)
        self.generic_visit(node)

    def visit_UnaryOp(self, node):
        start, _ = self.src.span(node)
        if isinstance(node.op, ast.Not):
            self.add("DROP_NOT", start, start + 3, "")
        elif isinstance(node.op, (ast.UAdd, ast.USub)):
            self.add("SIGN_SWAP", start, start + 1, "+" if isinstance(node.op, ast.USub) else "-")
        self.generic_visit(node)

    def visit_BinOp(self, node):
        swaps = {
            "<<": ("SHIFT_SWAP", ">>"),
            ">>": ("SHIFT_SWAP", "<<"),
            "&": ("BIT_SWAP", "|"),
            "|": ("BIT_SWAP", "&"),
        }
        if isinstance(node.op, (ast.LShift, ast.RShift, ast.BitAnd, ast.BitOr)):
            for pos, token in self.src.between(node.left, node.right):
                if token in swaps:
                    rule, replacement = swaps[token]
                    self.add(rule, pos, pos + len(token), replacement)
                    break
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Load):
            part = node.slice
            if isinstance(part, ast.Slice):
                if part.step is None or integer(part.step) == 1:
                    self.offset("SLICE_START", part.lower, "+ 1")
                    self.offset("SLICE_STOP", part.upper, "- 1")
            else:
                n = integer(part)
                if n is not None and n.bit_length() < 1024:
                    self.replace("INDEX_NEXT", part, str(n + 1))
        self.generic_visit(node)

    def visit_Call(self, node):
        self.generic_visit(node)
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "math"
            and func.attr in ("floor", "ceil")
        ):
            _, end = self.src.span(func)
            self.add(
                "ROUND_SWAP", end - len(func.attr), end, "ceil" if func.attr == "floor" else "floor"
            )
        if (
            not isinstance(func, ast.Name)
            or not node.args
            or any(isinstance(x, ast.Starred) for x in node.args)
        ):
            return
        name = func.id
        args = node.args
        if name in ("all", "any") and len(args) == 1:
            self.replace("QUANTIFIER_SWAP", func, "any" if name == "all" else "all")
        if name in ("min", "max"):
            self.replace("EXTREME_SWAP", func, "min" if name == "max" else "max")
        if (
            name == "range"
            and not node.keywords
            and (len(args) in (1, 2) or (len(args) == 3 and integer(args[2]) == 1))
        ):
            self.offset("RANGE_STOP", args[0 if len(args) == 1 else 1], "- 1")
        if name == "abs" and len(args) == 1 and not node.keywords:
            a, b = self.src.span(args[0])
            self.replace("ABS_DROP", node, "(" + self.src.text[a:b] + ")")
        if (
            name == "sorted"
            and len(args) == 1
            and not isinstance(args[0], ast.GeneratorExp)
            and all(k.arg == "key" for k in node.keywords)
        ):
            a, b = self.src.span(node)
            call = self.src.text[a:b]
            sep = " " if call[:-1].rstrip().endswith(",") else ", "
            self.add("SORT_ORDER", a, b, call[:-1] + sep + "reverse=True)")


def generate_extended(path, text, lines, enabled):
    path = normalize_relpath(path)
    enabled = set(enabled)
    if enabled - set(CATALOG):
        raise MutationGenerationError("unknown extended operator")
    if not enabled:
        return []
    try:
        tree = ast.parse(text, filename=path)
        source = Source(text)
    except (ValueError, SyntaxError, tokenize.TokenError) as exc:
        raise MutationGenerationError(f"cannot parse {path}: {exc}") from exc
    visitor = Visitor(source, enabled, lines)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            visitor.visit(node)
    counts = Counter()
    result = []
    for edit in sorted(
        set(visitor.edits), key=lambda e: (e.start, e.operator, e.end, e.replacement)
    ):
        mutated = text[: edit.start] + edit.replacement + text[edit.end :]
        try:
            compile(mutated, path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError, OverflowError):
            continue
        line, col = source.location(edit.start)
        key = edit.operator, line, col
        index = counts[key]
        counts[key] += 1
        result.append(
            MutantCandidate(
                mutant_id=make_mutant_id(edit.operator, path, line, col, index),
                operator_id=edit.operator,
                file=path,
                line=line,
                col=col,
                occurrence_index=index,
                original=text[edit.start : edit.end],
                mutated=edit.replacement,
                mutated_source=mutated,
            )
        )
    return sorted(result, key=canonical_sort_key)


def describe(args):
    rules = {
        name: asdict(rule)
        for name, rule in CATALOG.items()
        if not args.family or rule.family == args.family
    }
    if args.format == "json":
        return {"version": VERSION, "rules": rules}, 0
    return "\n".join(
        f"{name} [{rule['family']}]  {rule['before']} → {rule['after']}  {rule['description']}"
        for name, rule in rules.items()
    ) + "\n", 0


def register(sub):
    from ..commands import output_options

    parser = sub.add_parser("extensions", help="查看扩展变异规则和示例")
    parser.add_argument("--family", choices=sorted({r.family for r in CATALOG.values()}))
    output_options(parser)
    parser.set_defaults(handler=describe)
