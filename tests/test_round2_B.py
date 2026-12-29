from collections import Counter

import pytest

from mutagate.config import Config, ConfigError
from mutagate.mutators import canonical_sort_key, generate_candidates, sample_candidates
from mutagate.mutators.budget import allocate, restrict


@pytest.fixture(scope="module")
def pool():
    return [
        c
        for f in "abc"
        for c in generate_candidates(f + ".py", "def f(x):\n return x+1+2+3>0\n", [2])
    ]


@pytest.mark.parametrize("mode", ["file", "operator", "pair"])
@pytest.mark.parametrize("limit", [1, 4, 9, 100])
def test_invariants(pool, mode, limit):
    items, info = allocate(pool, limit, 3, mode)
    assert items == allocate(pool[::-1], limit, 3, mode)[0]
    assert items == sorted(items, key=canonical_sort_key)
    assert info.selected == len({c.mutant_id for c in items}) == min(len(pool), limit)
    assert info.sampled == (len(pool) > limit)


def test_rounds(pool):
    counts = Counter(c.file for c in allocate(pool, 7, 0, "file")[0])
    assert sorted(counts.values()) == [2, 2, 3]
    assert len({c.operator_id for c in allocate(pool, 3, 0, "operator")[0]}) == 3
    assert len({(c.file, c.operator_id) for c in allocate(pool, 9, 0, "pair")[0]}) == 9


def test_default(pool):
    assert allocate(pool, 4, 5) == sample_candidates(pool, 4, 5)
    assert allocate([], 1, 2, "pair")[0] == []


def test_restrict():
    cfg = Config(ignore_operators=("ARITH_SWAP",))
    assert "RETURN_NONE" in restrict(cfg, ["CMP_SWAP"]).ignore_operators
    assert "CMP_SWAP" not in restrict(cfg, ["CMP_SWAP"]).ignore_operators
    for op in ["ARITH_SWAP", "unknown"]:
        with pytest.raises(ConfigError):
            restrict(cfg, [op])


@pytest.mark.parametrize("mode,n", [("invalid", 2), ("file", 0)])
def test_invalid(mode, n):
    with pytest.raises(ValueError):
        allocate([], n, 0, mode)
