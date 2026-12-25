"""Frozen mutation operator catalog v1 and candidate generation."""

from __future__ import annotations

from ..models import OPERATOR_CATALOG_VERSION
from .catalog import OPERATOR_IDS, OPERATORS, OperatorInfo, format_operator_catalog, get_operator
from .generator import (
    MAX_SNIPPET_LENGTH,
    MutationGenerationError,
    SamplingInfo,
    canonical_sort_key,
    generate_candidates,
    make_mutant_id,
    sample_candidates,
)

__all__ = [
    "MAX_SNIPPET_LENGTH",
    "OPERATORS",
    "OPERATOR_CATALOG_VERSION",
    "OPERATOR_IDS",
    "MutationGenerationError",
    "OperatorInfo",
    "SamplingInfo",
    "canonical_sort_key",
    "format_operator_catalog",
    "generate_candidates",
    "get_operator",
    "make_mutant_id",
    "sample_candidates",
]
