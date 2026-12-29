"""Repeat in fresh copies. Disagreement never counts as a kill."""

from dataclasses import replace

from .executor import MutantOutcome
from .scheduler import run_mutants


def validate_runs(count):
    if type(count) is not int or not 1 <= count <= 10:
        raise ValueError("runs must be between 1 and 10")
    return count


def probe_baseline(executor, count):
    elapsed = 0
    for index in range(validate_runs(count)):
        result = executor.run_baseline()
        elapsed += result.duration_ms
        if not result.passed:
            if count == 1:
                return result
            return replace(
                result, duration_ms=elapsed, reason=f"baseline {index + 1}/{count}: {result.reason}"
            )
    return replace(result, duration_ms=elapsed)


def consensus(attempts):
    if not attempts:
        raise ValueError("empty attempt history")
    first = attempts[0]
    if len(attempts) == 1:
        return first
    elapsed = sum(x.duration_ms for x in attempts)
    labels = [x.verdict for x in attempts]
    if len(set(labels)) != 1:
        return MutantOutcome(
            verdict="ERROR", duration_ms=elapsed, reason="unstable verdicts: " + " / ".join(labels)
        )
    return replace(
        first, duration_ms=elapsed, reason=f"{len(labels)} consistent verdicts: {first.reason}"
    )


def repeat_mutants(executor, selected, *, jobs, count, scope):
    validate_runs(count)
    if scope not in ("all", "survivors"):
        raise ValueError("invalid repeat scope")
    initial = run_mutants(executor, selected, jobs=jobs)
    histories = [[outcome] for outcome in initial]
    indices = [i for i, x in enumerate(initial) if scope == "all" or x.verdict == "SURVIVED"]
    subset = [selected[i] for i in indices]
    if subset:
        for _ in range(count - 1):
            batch = run_mutants(executor, subset, jobs=jobs)
            for i, outcome in zip(indices, batch, strict=True):
                histories[i].append(outcome)
    return [consensus(history) for history in histories]
