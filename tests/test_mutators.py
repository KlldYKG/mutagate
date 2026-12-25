"""Tests for operator catalog, candidate generation, scoping and sampling."""

from __future__ import annotations

import hashlib
import textwrap

import libcst as cst
import pytest

from mutagate.models import MutantCandidate
from mutagate.mutators import (
    OPERATOR_IDS,
    MutationGenerationError,
    canonical_sort_key,
    format_operator_catalog,
    generate_candidates,
    get_operator,
    make_mutant_id,
    sample_candidates,
)

ALL_IDS = set(OPERATOR_IDS)


def only(op: str) -> list[str]:
    return sorted(ALL_IDS - {op})


def test_catalog_has_exactly_seven_frozen_operators() -> None:
    assert OPERATOR_IDS == (
        "CMP_SWAP",
        "BOOL_FLIP",
        "BOOLOP_SWAP",
        "ARITH_SWAP",
        "COND_NEGATE",
        "RETURN_NONE",
        "INPLACE_SWAP",
    )
    rendered = format_operator_catalog()
    assert rendered.splitlines()[0] == "Operator catalog v1.1 (7 operators)"
    for operator_id in OPERATOR_IDS:
        assert operator_id in rendered
        assert get_operator(operator_id).id == operator_id
    with pytest.raises(KeyError):
        get_operator("NO_SUCH_OPERATOR")


def test_cmp_swap_all_directions_and_chained_comparisons() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b, c):
            x = a == b
            y = a != b
            z = a < b <= c
            w = a > b
            v = a >= b
            return x or y
        """
    )
    candidates = generate_candidates("pkg/app.py", source, range(1, 8), ignore_operators=only("CMP_SWAP"))
    assert [(c.line, c.col) for c in candidates] == [
        (2, 11),
        (3, 11),
        (4, 11),
        (4, 15),
        (5, 11),
        (6, 11),
    ]
    assert [c.original for c in candidates] == ["==", "!=", "<", "<=", ">", ">="]
    assert [c.mutated for c in candidates] == ["!=", "==", "<=", "<", ">=", ">"]
    mutated_lines = [c.mutated_source.splitlines()[c.line - 1] for c in candidates]
    assert mutated_lines == [
        "    x = a != b",
        "    y = a == b",
        "    z = a <= b <= c",
        "    z = a < b < c",
        "    w = a >= b",
        "    v = a > b",
    ]
    for candidate in candidates:
        assert candidate.file == "pkg/app.py"
        assert candidate.operator_id == "CMP_SWAP"
        assert candidate.occurrence_index == 0
        assert candidate.mutant_id == make_mutant_id("CMP_SWAP", "pkg/app.py", candidate.line, candidate.col, 0)
        assert candidate.mutated_source != source
        cst.parse_module(candidate.mutated_source)
        compile(candidate.mutated_source, candidate.file, "exec")


def test_cmp_swap_ignores_identity_and_membership_operators() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b, items):
            return a is b or a is not b or a in items or a not in items
        """
    )
    result = generate_candidates("m.py", source, range(1, 4), ignore_operators=only("CMP_SWAP"))
    assert result == []


def test_cmp_swap_preserves_compact_operator_spacing() -> None:
    source = "def f(a, b):\n    x=a<b\n    return x\n"
    candidates = generate_candidates("m.py", source, {2}, ignore_operators=only("CMP_SWAP"))
    assert len(candidates) == 1
    assert candidates[0].col == 8
    assert candidates[0].mutated_source.splitlines()[1] == "    x=a<=b"


def test_bool_flip_only_flips_scoped_boolean_literals() -> None:
    source = textwrap.dedent(
        """\
        TOP = True
        def f(flag=True):
            a = True
            b = False
            c = "True"
            # True
            return a and b
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 8), ignore_operators=only("BOOL_FLIP")
    )
    assert [(c.line, c.col, c.original, c.mutated) for c in candidates] == [
        (3, 9, "True", "False"),
        (4, 9, "False", "True"),
    ]
    assert candidates[0].mutated_source.splitlines()[2] == "    a = False"
    assert candidates[1].mutated_source.splitlines()[3] == "    b = True"


def test_boolop_swap_including_chained_boolean_operations() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b, c):
            x = a and b
            y = a or b
            z = a and b and c
            return x or y or z
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 6), ignore_operators=only("BOOLOP_SWAP")
    )
    assert [(c.line, c.col, c.original, c.mutated) for c in candidates] == [
        (2, 11, "and", "or"),
        (3, 11, "or", "and"),
        (4, 11, "and", "or"),
        (4, 17, "and", "or"),
        (5, 14, "or", "and"),
        (5, 19, "or", "and"),
    ]
    by_pos = {(c.line, c.col): c for c in candidates}
    assert by_pos[(4, 11)].mutated_source.splitlines()[3] == "    z = a or b and c"
    assert by_pos[(4, 17)].mutated_source.splitlines()[3] == "    z = a and b or c"
    for candidate in candidates:
        compile(candidate.mutated_source, "m.py", "exec")


def test_arith_swap_only_binary_arithmetic() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b):
            w = a + b
            x = a - b
            y = a * b
            z = a / b
            u = -a
            v = a // b
            p = a ** b
            q = a % b
            a += 1
            return w
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 12), ignore_operators=only("ARITH_SWAP")
    )
    assert [(c.line, c.original, c.mutated) for c in candidates] == [
        (2, "+", "-"),
        (3, "-", "+"),
        (4, "*", "/"),
        (5, "/", "*"),
    ]
    for candidate in candidates:
        cst.parse_module(candidate.mutated_source)
        compile(candidate.mutated_source, "m.py", "exec")


def test_inplace_swap_all_directions_scope_and_compact_spacing() -> None:
    source = textwrap.dedent(
        """\
        TOTAL = 0
        TOTAL += 1

        def f(a, b):
            a += b
            a -= b
            a *= b
            a /= b
            return a
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 10), ignore_operators=only("INPLACE_SWAP")
    )
    assert [(c.line, c.col, c.original, c.mutated) for c in candidates] == [
        (5, 7, "+=", "-="),
        (6, 7, "-=", "+="),
        (7, 7, "*=", "/="),
        (8, 7, "/=", "*="),
    ]
    mutated_lines = [c.mutated_source.splitlines()[c.line - 1] for c in candidates]
    assert mutated_lines == [
        "    a -= b",
        "    a += b",
        "    a /= b",
        "    a *= b",
    ]
    for candidate in candidates:
        compile(candidate.mutated_source, "m.py", "exec")

    compact = "def f(a,b):\n    a+=b\n    return a\n"
    compact_candidates = generate_candidates(
        "m.py", compact, {2}, ignore_operators=only("INPLACE_SWAP")
    )
    assert len(compact_candidates) == 1
    assert compact_candidates[0].col == 6
    assert compact_candidates[0].mutated_source.splitlines()[1] == "    a-=b"


def test_cond_negate_if_elif_while_assert_but_not_ternary_or_comprehension() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b, items):
            if a:
                x = 1
            elif b:
                x = 2
            while a:
                break
            assert a, "msg"
            y = 1 if a else 2
            z = [i for i in items if i]
            return x
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 12), ignore_operators=only("COND_NEGATE")
    )
    assert [(c.line, c.col, c.original, c.mutated) for c in candidates] == [
        (2, 8, "a", "not (a)"),
        (4, 10, "b", "not (b)"),
        (6, 11, "a", "not (a)"),
        (8, 12, "a", "not (a)"),
    ]
    mutated_lines = [
        (c.line, c.mutated_source.splitlines()[c.line - 1]) for c in candidates
    ]
    assert mutated_lines == [
        (2, "    if not (a):"),
        (4, "    elif not (b):"),
        (6, "    while not (a):"),
        (8, '    assert not (a), "msg"'),
    ]
    for candidate in candidates:
        cst.parse_module(candidate.mutated_source)


def test_cond_negate_wraps_compound_and_multiline_conditions() -> None:
    compound = "def f(a, b):\n    if a and b:\n        return 1\n"
    found = {
        c.operator_id: c
        for c in generate_candidates("m.py", compound, {2}, ignore_operators=only("COND_NEGATE"))
    }
    assert found["COND_NEGATE"].mutated_source.splitlines()[1] == "    if not (a and b):"

    multiline = textwrap.dedent(
        """\
        def f(a, b):
            if (
                a
                and b
            ):
                return 1
        """
    )
    candidates = generate_candidates(
        "m.py", multiline, {4}, ignore_operators=["RETURN_NONE"]
    )
    assert [c.operator_id for c in candidates] == ["COND_NEGATE", "BOOLOP_SWAP"]
    for candidate in candidates:
        cst.parse_module(candidate.mutated_source)
        compile(candidate.mutated_source, "m.py", "exec")


def test_cond_negate_only_when_condition_lines_intersect_change() -> None:
    source = textwrap.dedent(
        """\
        def f(a, b):
            if a and b:
                return 1
        """
    )
    # Line 2 is unchanged: nothing in the condition should be mutated.
    assert generate_candidates("m.py", source, {1}) == []
    # Line 3 (the return) is changed: only RETURN_NONE, no condition/site on line 2.
    only_return = generate_candidates("m.py", source, {3})
    assert [c.operator_id for c in only_return] == ["RETURN_NONE"]


def test_return_none_skips_bare_and_none_literals() -> None:
    source = textwrap.dedent(
        """\
        def f(x):
            if x:
                return
            if not x:
                return None
            if x:
                return (None)
            return x
        """
    )
    candidates = generate_candidates(
        "m.py", source, range(1, 9), ignore_operators=only("RETURN_NONE")
    )
    assert [(c.line, c.original, c.mutated) for c in candidates] == [(8, "return x", "return None")]
    assert candidates[0].mutated_source.splitlines()[7] == "    return None"


def test_return_none_reports_short_expression_snippet() -> None:
    source = "def f(x):\n    return x + 1\n"
    candidates = generate_candidates("m.py", source, {2}, ignore_operators=only("RETURN_NONE"))
    assert len(candidates) == 1
    assert candidates[0].original == "return x + 1"
    assert candidates[0].mutated == "return None"
    assert candidates[0].line == 2
    assert candidates[0].col == 5


def test_scope_excludes_top_level_signatures_and_decorators_but_includes_class_body() -> None:
    source = textwrap.dedent(
        """\
        TOP = True
        def f(flag=True, n=1 + 2):
            if flag and n > 0:
                return n + 1
        """
    )
    candidates = generate_candidates("m.py", source, range(1, 5))
    assert {c.line for c in candidates} == {3, 4}
    assert {c.operator_id for c in candidates} == {
        "BOOLOP_SWAP",
        "CMP_SWAP",
        "COND_NEGATE",
        "ARITH_SWAP",
        "RETURN_NONE",
    }
    assert generate_candidates("m.py", source, {1}) == []
    assert generate_candidates("m.py", source, {2}) == []

    decorated = textwrap.dedent(
        """\
        @register(enabled=True)
        def f():
            x = 1 + 2

        class C(Base, flag=True):
            value = 1 + 2
        """
    )
    decorated_candidates = generate_candidates("m.py", decorated, range(1, 7))
    assert [(c.line, c.operator_id, c.original, c.mutated) for c in decorated_candidates] == [
        (3, "ARITH_SWAP", "+", "-"),
        (6, "ARITH_SWAP", "+", "-"),
    ]


def test_generate_candidates_ignores_selected_operators_and_handles_empty_sets() -> None:
    source = "def f(x):\n    if x < 3:\n        return x + 1\n"
    candidates = generate_candidates("m.py", source, {2, 3}, ignore_operators=only("ARITH_SWAP"))
    assert [(c.line, c.operator_id) for c in candidates] == [(3, "ARITH_SWAP")]
    assert generate_candidates("m.py", source, {2, 3}, ignore_operators=sorted(ALL_IDS)) == []
    assert generate_candidates("m.py", source, set()) == []
    with pytest.raises(MutationGenerationError, match="unknown operator"):
        generate_candidates("m.py", source, {2}, ignore_operators=["NOPE"])


def test_generate_candidates_rejects_unparseable_source() -> None:
    with pytest.raises(MutationGenerationError, match="cannot parse broken.py"):
        generate_candidates("broken.py", "def f(:\n    pass\n", {1})


def test_long_snippets_are_collapsed_and_clipped_to_80_chars() -> None:
    expression = " or ".join(f"condition_value_{i} > {i}" for i in range(10))
    source = f"def f(a):\n    if   {expression}:\n        return a\n"
    candidates = generate_candidates(
        "m.py", source, {2}, ignore_operators=only("COND_NEGATE")
    )
    assert len(candidates) == 1
    original = candidates[0].original
    mutated = candidates[0].mutated
    assert len(original) == 80 and original.endswith("...")
    assert len(mutated) == 80 and mutated.endswith("...") and mutated.startswith("not (")
    assert "  " not in original and "\n" not in original
    compile(candidates[0].mutated_source, "m.py", "exec")


def test_mutant_id_material_and_occurrence_sensitivity() -> None:
    material = "CMP_SWAP|pkg/app.py|2|19|0"
    expected = hashlib.sha256(material.encode("utf-8")).hexdigest()[:8]
    assert make_mutant_id("CMP_SWAP", "pkg/app.py", 2, 19, 0) == f"CMP_SWAP@pkg/app.py:2:19#{expected}"
    assert make_mutant_id("CMP_SWAP", "pkg/app.py", 2, 19, 1) != make_mutant_id(
        "CMP_SWAP", "pkg/app.py", 2, 19, 0
    )


def _fake_candidates(count: int) -> list[MutantCandidate]:
    return [
        MutantCandidate(
            mutant_id=make_mutant_id("CMP_SWAP", "f.py", index + 1, 10, 0),
            operator_id="CMP_SWAP",
            file="f.py",
            line=index + 1,
            col=10,
            occurrence_index=0,
            original="<",
            mutated="<=",
            mutated_source="",
        )
        for index in range(count)
    ]


def test_sampling_is_seed_bound_deterministic_and_keeps_canonical_order() -> None:
    candidates = _fake_candidates(25)
    selected, info = sample_candidates(candidates, 7, 42)
    assert info.total_candidates == 25
    assert info.selected == 7
    assert info.max_mutants == 7
    assert info.seed == 42
    assert info.sampled is True
    assert info.to_dict() == {
        "total_candidates": 25,
        "selected": 7,
        "max_mutants": 7,
        "seed": 42,
        "sampled": True,
    }

    def rank(candidate: MutantCandidate) -> tuple[str, str]:
        digest = hashlib.sha256(f"42|{candidate.mutant_id}".encode()).hexdigest()
        return (digest, candidate.mutant_id)

    expected_ids = {c.mutant_id for c in sorted(candidates, key=rank)[:7]}
    assert {c.mutant_id for c in selected} == expected_ids
    assert selected == sorted(selected, key=canonical_sort_key)

    selected_again, info_again = sample_candidates(candidates, 7, 42)
    assert [c.mutant_id for c in selected_again] == [c.mutant_id for c in selected]
    assert info_again == info

    differing = [
        seed
        for seed in range(1, 50)
        if [c.mutant_id for c in sample_candidates(candidates, 7, seed)[0]]
        != [c.mutant_id for c in selected]
    ]
    assert differing, "expected at least one seed to select a different subset"


def test_sampling_without_overflow_selects_everything() -> None:
    candidates = _fake_candidates(3)
    selected, info = sample_candidates(candidates, 50, 0)
    assert selected == candidates
    assert info.sampled is False
    assert info.selected == 3
    assert info.max_mutants == 50
    with pytest.raises(ValueError, match="max_mutants"):
        sample_candidates(candidates, 0, 0)
