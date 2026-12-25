"""Generate single-site, loss-less CST mutants for changed Python lines."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import libcst as cst
from libcst.metadata import MetadataWrapper, ParentNodeProvider, PositionProvider

from ..diffscope import normalize_relpath
from ..models import MutantCandidate
from .catalog import OPERATOR_IDS

MAX_SNIPPET_LENGTH = 80

_CMP_SWAPS: dict[type[cst.BaseCompOp], tuple[str, str, type[cst.BaseCompOp]]] = {
    cst.Equal: ("==", "!=", cst.NotEqual),
    cst.NotEqual: ("!=", "==", cst.Equal),
    cst.LessThan: ("<", "<=", cst.LessThanEqual),
    cst.LessThanEqual: ("<=", "<", cst.LessThan),
    cst.GreaterThan: (">", ">=", cst.GreaterThanEqual),
    cst.GreaterThanEqual: (">=", ">", cst.GreaterThan),
}
_BOOLOP_SWAPS: dict[type[cst.BaseBooleanOp], tuple[str, str, type[cst.BaseBooleanOp]]] = {
    cst.And: ("and", "or", cst.Or),
    cst.Or: ("or", "and", cst.And),
}
_ARITH_SWAPS: dict[type[cst.BaseBinaryOp], tuple[str, str, type[cst.BaseBinaryOp]]] = {
    cst.Add: ("+", "-", cst.Subtract),
    cst.Subtract: ("-", "+", cst.Add),
    cst.Multiply: ("*", "/", cst.Divide),
    cst.Divide: ("/", "*", cst.Multiply),
}
_INPLACE_SWAPS: dict[type, tuple[str, str, type]] = {
    cst.AddAssign: ("+=", "-=", cst.SubtractAssign),
    cst.SubtractAssign: ("-=", "+=", cst.AddAssign),
    cst.MultiplyAssign: ("*=", "/=", cst.DivideAssign),
    cst.DivideAssign: ("/=", "*=", cst.MultiplyAssign),
}


class MutationGenerationError(ValueError):
    """Raised when source cannot be parsed or a generated mutant is invalid."""


@dataclass(frozen=True, slots=True)
class SamplingInfo:
    """Deterministic sampling metadata recorded in reports."""

    total_candidates: int
    selected: int
    max_mutants: int
    seed: int
    sampled: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_candidates": self.total_candidates,
            "selected": self.selected,
            "max_mutants": self.max_mutants,
            "seed": self.seed,
            "sampled": self.sampled,
        }


def canonical_sort_key(candidate: MutantCandidate) -> tuple[str, int, int, str, int]:
    """Canonical ordering key from contract §5.2."""
    return (
        candidate.file,
        candidate.line,
        candidate.col,
        candidate.operator_id,
        candidate.occurrence_index,
    )


def make_mutant_id(
    operator_id: str,
    relpath: str,
    line: int,
    col: int,
    occurrence_index: int,
) -> str:
    """Build ``<OP>@<relpath>:<line>:<col>#<8 hex>`` from the contract material."""
    material = f"{operator_id}|{relpath}|{line}|{col}|{occurrence_index}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:8]
    return f"{operator_id}@{relpath}:{line}:{col}#{digest}"


def _clip(text: str) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= MAX_SNIPPET_LENGTH:
        return collapsed
    return collapsed[: MAX_SNIPPET_LENGTH - 3] + "..."


def _node_code(node: cst.CSTNode) -> str:
    return cst.Module([]).code_for_node(node)


def _replace_operator(new_cls: type[cst.CSTNode], old_operator: cst.CSTNode) -> cst.CSTNode:
    new_operator = new_cls()
    changes: dict[str, Any] = {}
    for attr in ("whitespace_before", "whitespace_after"):
        value = getattr(old_operator, attr, None)
        if value is not None:
            changes[attr] = value
    return new_operator.with_changes(**changes)


def _negate_condition(expression: cst.BaseExpression) -> cst.UnaryOperation:
    parenthesized = expression.with_changes(
        lpar=(cst.LeftParen(),),
        rpar=(cst.RightParen(),),
    )
    return cst.UnaryOperation(operator=cst.Not(), expression=parenthesized)


def _is_none_literal(expression: cst.BaseExpression) -> bool:
    return isinstance(expression, cst.Name) and expression.value == "None"


@dataclass(slots=True)
class _Site:
    operator_id: str
    line: int
    col: int
    original: str
    mutated: str
    target: cst.CSTNode
    index: int = 0
    seq: int = 0


class _SiteCollector(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (PositionProvider, ParentNodeProvider)

    def __init__(self, enabled: frozenset[str], changed_lines: frozenset[int]) -> None:
        self.enabled = enabled
        self.changed_lines = changed_lines
        self.sites: list[_Site] = []

    def _in_scope(self, node: cst.CSTNode) -> bool:
        child: cst.CSTNode = node
        parent = self.get_metadata(ParentNodeProvider, node, None)
        while parent is not None:
            if (
                isinstance(parent, (cst.FunctionDef, cst.ClassDef))
                and getattr(parent, "body", None) is child
            ):
                return True
            child = parent
            parent = self.get_metadata(ParentNodeProvider, parent, None)
        return False

    def _intersects_changed(self, node: cst.CSTNode) -> bool:
        position = self.get_metadata(PositionProvider, node)
        return any(
            line in self.changed_lines for line in range(position.start.line, position.end.line + 1)
        )

    def _record(
        self,
        operator_id: str,
        target: cst.CSTNode,
        position_node: cst.CSTNode,
        original: str,
        mutated: str,
        index: int = 0,
    ) -> None:
        position = self.get_metadata(PositionProvider, position_node)
        self.sites.append(
            _Site(
                operator_id=operator_id,
                line=position.start.line,
                col=position.start.column + 1,
                original=original,
                mutated=mutated,
                target=target,
                index=index,
                seq=len(self.sites),
            )
        )

    def visit_Comparison(self, node: cst.Comparison) -> None:
        if "CMP_SWAP" not in self.enabled or not self._in_scope(node):
            return
        for index, target in enumerate(node.comparisons):
            swap = _CMP_SWAPS.get(type(target.operator))
            if swap is None or not self._intersects_changed(target.operator):
                continue
            original, mutated, _ = swap
            self._record("CMP_SWAP", node, target.operator, original, mutated, index=index)

    def visit_BooleanOperation(self, node: cst.BooleanOperation) -> None:
        if "BOOLOP_SWAP" not in self.enabled or not self._in_scope(node):
            return
        swap = _BOOLOP_SWAPS.get(type(node.operator))
        if swap is None or not self._intersects_changed(node.operator):
            return
        original, mutated, _ = swap
        self._record("BOOLOP_SWAP", node, node.operator, original, mutated)

    def visit_BinaryOperation(self, node: cst.BinaryOperation) -> None:
        if "ARITH_SWAP" not in self.enabled or not self._in_scope(node):
            return
        swap = _ARITH_SWAPS.get(type(node.operator))
        if swap is None or not self._intersects_changed(node.operator):
            return
        original, mutated, _ = swap
        self._record("ARITH_SWAP", node, node.operator, original, mutated)

    def visit_Name(self, node: cst.Name) -> None:
        if "BOOL_FLIP" not in self.enabled or node.value not in ("True", "False"):
            return
        if not self._in_scope(node) or not self._intersects_changed(node):
            return
        mutated = "False" if node.value == "True" else "True"
        self._record("BOOL_FLIP", node, node, node.value, mutated)

    def _visit_condition_statement(self, node: cst.If | cst.While | cst.Assert) -> None:
        if "COND_NEGATE" not in self.enabled or not self._in_scope(node):
            return
        test = node.test
        if not self._intersects_changed(test):
            return
        original = _clip(_node_code(test))
        mutated = _clip(f"not ({_node_code(test)})")
        self._record("COND_NEGATE", node, test, original, mutated)

    def visit_If(self, node: cst.If) -> None:
        self._visit_condition_statement(node)

    def visit_While(self, node: cst.While) -> None:
        self._visit_condition_statement(node)

    def visit_Assert(self, node: cst.Assert) -> None:
        self._visit_condition_statement(node)

    def visit_Return(self, node: cst.Return) -> None:
        if "RETURN_NONE" not in self.enabled or not self._in_scope(node):
            return
        if node.value is None or _is_none_literal(node.value):
            return
        if not self._intersects_changed(node):
            return
        original = _clip(_node_code(node))
        self._record("RETURN_NONE", node, node, original, "return None")

    def visit_AugAssign(self, node: cst.AugAssign) -> None:
        if "INPLACE_SWAP" not in self.enabled or not self._in_scope(node):
            return
        swap = _INPLACE_SWAPS.get(type(node.operator))
        if swap is None or not self._intersects_changed(node.operator):
            return
        original, mutated, _ = swap
        self._record("INPLACE_SWAP", node, node.operator, original, mutated)


class _SingleSiteTransformer(cst.CSTTransformer):
    """Apply exactly one site mutation, identified by node identity."""

    def __init__(self, site: _Site) -> None:
        self.site = site

    def leave_Comparison(
        self, original_node: cst.Comparison, updated_node: cst.Comparison
    ) -> cst.Comparison:
        if original_node is not self.site.target:
            return updated_node
        targets = list(updated_node.comparisons)
        target = targets[self.site.index]
        swap = _CMP_SWAPS.get(type(target.operator))
        if swap is None:
            return updated_node
        _, _, new_cls = swap
        targets[self.site.index] = target.with_changes(
            operator=_replace_operator(new_cls, target.operator)
        )
        return updated_node.with_changes(comparisons=tuple(targets))

    def leave_BooleanOperation(
        self, original_node: cst.BooleanOperation, updated_node: cst.BooleanOperation
    ) -> cst.BooleanOperation:
        if original_node is not self.site.target:
            return updated_node
        swap = _BOOLOP_SWAPS.get(type(updated_node.operator))
        if swap is None:
            return updated_node
        _, _, new_cls = swap
        return updated_node.with_changes(
            operator=_replace_operator(new_cls, updated_node.operator)
        )

    def leave_BinaryOperation(
        self, original_node: cst.BinaryOperation, updated_node: cst.BinaryOperation
    ) -> cst.BinaryOperation:
        if original_node is not self.site.target:
            return updated_node
        swap = _ARITH_SWAPS.get(type(updated_node.operator))
        if swap is None:
            return updated_node
        _, _, new_cls = swap
        return updated_node.with_changes(
            operator=_replace_operator(new_cls, updated_node.operator)
        )

    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name) -> cst.Name:
        if original_node is not self.site.target:
            return updated_node
        mutated = "False" if updated_node.value == "True" else "True"
        return updated_node.with_changes(value=mutated)

    def leave_If(self, original_node: cst.If, updated_node: cst.If) -> cst.If:
        if original_node is not self.site.target:
            return updated_node
        return updated_node.with_changes(test=_negate_condition(updated_node.test))

    def leave_While(self, original_node: cst.While, updated_node: cst.While) -> cst.While:
        if original_node is not self.site.target:
            return updated_node
        return updated_node.with_changes(test=_negate_condition(updated_node.test))

    def leave_Assert(self, original_node: cst.Assert, updated_node: cst.Assert) -> cst.Assert:
        if original_node is not self.site.target:
            return updated_node
        return updated_node.with_changes(test=_negate_condition(updated_node.test))

    def leave_Return(self, original_node: cst.Return, updated_node: cst.Return) -> cst.Return:
        if original_node is not self.site.target:
            return updated_node
        return updated_node.with_changes(value=cst.Name("None"))

    def leave_AugAssign(
        self, original_node: cst.AugAssign, updated_node: cst.AugAssign
    ) -> cst.AugAssign:
        if original_node is not self.site.target:
            return updated_node
        swap = _INPLACE_SWAPS.get(type(updated_node.operator))
        if swap is None:
            return updated_node
        _, _, new_cls = swap
        return updated_node.with_changes(
            operator=_replace_operator(new_cls, updated_node.operator)
        )


def generate_candidates(
    relpath: str,
    source: str,
    changed_lines: Iterable[int],
    *,
    ignore_operators: Iterable[str] = (),
) -> list[MutantCandidate]:
    """Generate canonical, parse-validated single-site mutants for one file."""
    normalized = normalize_relpath(relpath)
    ignored = set(ignore_operators)
    unknown = sorted(ignored - set(OPERATOR_IDS))
    if unknown:
        raise MutationGenerationError(f"unknown operator id(s): {', '.join(unknown)}")
    enabled = frozenset(operator_id for operator_id in OPERATOR_IDS if operator_id not in ignored)
    if not enabled:
        return []
    changed = frozenset(int(line) for line in changed_lines)
    if not changed:
        return []

    try:
        wrapper = MetadataWrapper(cst.parse_module(source))
    except cst.ParserSyntaxError as exc:
        raise MutationGenerationError(f"cannot parse {normalized}: {exc}") from exc

    collector = _SiteCollector(enabled, changed)
    wrapper.visit(collector)
    ordered_sites = sorted(collector.sites, key=lambda s: (s.line, s.col, s.operator_id, s.seq))

    occurrence_counts: dict[tuple[str, int, int], int] = {}
    candidates: list[MutantCandidate] = []
    for site in ordered_sites:
        occurrence_key = (site.operator_id, site.line, site.col)
        occurrence_index = occurrence_counts.get(occurrence_key, 0)
        occurrence_counts[occurrence_key] = occurrence_index + 1
        mutant_id = make_mutant_id(
            site.operator_id,
            normalized,
            site.line,
            site.col,
            occurrence_index,
        )
        try:
            mutated_module = wrapper.module.visit(_SingleSiteTransformer(site))
            mutated_source = mutated_module.code
            cst.parse_module(mutated_source)
        except Exception as exc:  # pragma: no cover - defensive invariant check
            raise MutationGenerationError(
                f"generated invalid mutant {mutant_id}: {type(exc).__name__}"
            ) from exc
        candidates.append(
            MutantCandidate(
                mutant_id=mutant_id,
                operator_id=site.operator_id,
                file=normalized,
                line=site.line,
                col=site.col,
                occurrence_index=occurrence_index,
                original=site.original,
                mutated=site.mutated,
                mutated_source=mutated_source,
            )
        )

    candidates.sort(key=canonical_sort_key)
    return candidates


def sample_candidates(
    candidates: Sequence[MutantCandidate],
    max_mutants: int,
    seed: int,
) -> tuple[list[MutantCandidate], SamplingInfo]:
    """Deterministically sample candidates using seed-bound SHA-256 ranks."""
    if max_mutants < 1:
        raise ValueError("max_mutants must be >= 1")
    total = len(candidates)
    if total <= max_mutants:
        return list(candidates), SamplingInfo(
            total_candidates=total,
            selected=total,
            max_mutants=max_mutants,
            seed=seed,
            sampled=False,
        )

    def rank(candidate: MutantCandidate) -> tuple[str, str]:
        digest = hashlib.sha256(f"{seed}|{candidate.mutant_id}".encode()).hexdigest()
        return (digest, candidate.mutant_id)

    ranked = sorted(candidates, key=rank)
    chosen_ids = {candidate.mutant_id for candidate in ranked[:max_mutants]}
    selected = sorted(
        (candidate for candidate in candidates if candidate.mutant_id in chosen_ids),
        key=canonical_sort_key,
    )
    return selected, SamplingInfo(
        total_candidates=total,
        selected=len(selected),
        max_mutants=max_mutants,
        seed=seed,
        sampled=True,
    )
