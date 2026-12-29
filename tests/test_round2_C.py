import pytest

from mutagate.models import BaselineResult
from mutagate.runner.executor import MutantOutcome
from mutagate.runner.stability import consensus, probe_baseline, repeat_mutants, validate_runs


class Fake:
    def __init__(self):
        self.calls = {"a": 0, "b": 0}
        self.baselines = 0

    def run_baseline(self):
        self.baselines += 1
        ok = self.baselines != 3
        return BaselineResult(ok, int(not ok), 5, False, "test")

    def run_mutant(self, c):
        self.calls[c] += 1
        label = "SURVIVED" if c == "b" and self.calls[c] == 1 else "KILLED"
        return MutantOutcome(label, 2, "ok")


@pytest.mark.parametrize("count", [0, -1, 11, True, None, 1.2])
def test_invalid(count):
    with pytest.raises(ValueError):
        validate_runs(count)


def test_fail_fast():
    f = Fake()
    result = probe_baseline(f, 5)
    assert not result.passed and f.baselines == 3
    assert result.duration_ms == 15 and "3/5" in result.reason


def test_clean():
    assert probe_baseline(Fake(), 2).duration_ms == 10


@pytest.mark.parametrize("scope", ["all", "survivors"])
@pytest.mark.parametrize("jobs", [1, 3])
def test_replays(scope, jobs):
    f = Fake()
    a, b = repeat_mutants(f, ["a", "b"], jobs=jobs, count=3, scope=scope)
    assert f.calls == {"a": 3 if scope == "all" else 1, "b": 3}
    assert a.verdict == "KILLED" and b.verdict == "ERROR"
    assert "SURVIVED / KILLED / KILLED" in b.reason and b.duration_ms == 6


def test_empty():
    assert repeat_mutants(Fake(), [], jobs=1, count=3, scope="all") == []
    with pytest.raises(ValueError):
        consensus([])


def test_preserve_timeout():
    x = MutantOutcome("TIMEOUT", 5, "slow", timed_out=True)
    assert consensus([x]) is x
    assert consensus([x, x]).timed_out
    assert consensus([x, x]).duration_ms == 10
