"""Frozen operator catalog v1 for Mutagate."""

from __future__ import annotations

from dataclasses import dataclass

from ..models import OPERATOR_CATALOG_VERSION


@dataclass(frozen=True, slots=True)
class OperatorInfo:
    """Human-readable metadata for one mutation operator."""

    id: str
    summary: str
    example: str


OPERATORS: tuple[OperatorInfo, ...] = (
    OperatorInfo(
        id="CMP_SWAP",
        summary="比较运算符互换：== ↔ !=，< ↔ <=，> ↔ >=",
        example="a < b -> a <= b",
    ),
    OperatorInfo(
        id="BOOL_FLIP",
        summary="布尔字面量取反：True ↔ False",
        example="flag = True -> flag = False",
    ),
    OperatorInfo(
        id="BOOLOP_SWAP",
        summary="布尔运算符互换：and ↔ or",
        example="a and b -> a or b",
    ),
    OperatorInfo(
        id="ARITH_SWAP",
        summary="二元算术运算符互换：+ ↔ -，* ↔ /",
        example="a + b -> a - b",
    ),
    OperatorInfo(
        id="COND_NEGATE",
        summary="条件取反：if/elif/while/assert 的 cond → not (cond)",
        example="if ok: -> if not (ok):",
    ),
    OperatorInfo(
        id="RETURN_NONE",
        summary="带返回值的 return <expr> → return None（跳过 None 字面量）",
        example="return total -> return None",
    ),
    OperatorInfo(
        id="INPLACE_SWAP",
        summary="增强赋值运算符互换：+= ↔ -=，*= ↔ /=",
        example="total += fee -> total -= fee",
    ),
)

OPERATOR_IDS: tuple[str, ...] = tuple(operator.id for operator in OPERATORS)
_BY_ID: dict[str, OperatorInfo] = {operator.id: operator for operator in OPERATORS}


def get_operator(operator_id: str) -> OperatorInfo:
    """Return catalog metadata for ``operator_id`` or raise ``KeyError``."""
    return _BY_ID[operator_id]


def format_operator_catalog() -> str:
    """Render the frozen catalog for ``mutagate list-operators``."""
    lines = [f"Operator catalog v{OPERATOR_CATALOG_VERSION} ({len(OPERATORS)} operators)"]
    width = max(len(operator.id) for operator in OPERATORS)
    for operator in OPERATORS:
        lines.append(f"{operator.id:<{width}}  {operator.summary}  [{operator.example}]")
    return "\n".join(lines)
