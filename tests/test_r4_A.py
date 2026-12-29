import pytest

from mutagate import behavior as b


def make(*patterns):
    names = "abc"
    rows = [
        dict(
            id=str(i),
            cells={
                name: {"verdict": {"0": "SURVIVED", "1": "KILLED", "?": "ERROR"}[x]}
                for name, x in zip(names, p, strict=True)
            },
        )
        for i, p in enumerate(patterns)
    ]
    return dict(rows=rows, suites=[dict(name=n) for n in names], signature="case")


def test_fixed_reference():
    result = b.analyze(make("100", "100", "010"), ["a"])
    assert result["score"]["raw"] == 0.666667
    assert result["score"]["normalized"] == 0.5
    assert result["score"]["duplicate_fraction"] == 0.333333
    assert b.weights(result["clusters"]) == {"0": 0.5, "1": 0.5, "2": 1}


def test_refinement():
    result = b.analyze(make("100", "110", "110", "111"), ["a"])
    assert result["refinements"][0]["witnesses"] == [
        dict(suite="b", pairs=3),
        dict(suite="c", pairs=3),
    ]
    assert result["subsumption"] == [dict(harder="C1", easier="C2"), dict(harder="C2", easier="C3")]


def test_incomplete():
    result = b.analyze(make("0?1", "000", "111", "?00"))
    assert result["excluded"] == ["0", "3"]
    assert not result["subsumption"]
    assert result["score"]["normalized"] == 0.5


def test_empty():
    assert b.analyze(make())["score"]["normalized"] is None


def test_unknown():
    with pytest.raises(ValueError):
        b.analyze(make(), ["d"])


def test_limit():
    result = b.analyze(make("100", "010", "001"), max_pairs=1)
    assert result["pair_analysis_omitted"]
    assert result["score"]["clusters"] == 3


def test_distinguishers():
    result = b.analyze(make("110", "101"))
    assert result["similarity"][0]["distinguishers"] == ["b", "c"]
    assert "Raw 2/2" in b.render(result)
