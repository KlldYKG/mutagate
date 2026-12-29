"""Seeded, balanced allocation over non-empty candidate strata."""

from collections import defaultdict
from dataclasses import replace
from hashlib import sha256

from ..config import ConfigError
from .catalog import OPERATOR_IDS
from .extended import CATALOG
from .generator import SamplingInfo, canonical_sort_key, sample_candidates

STRATEGIES = ("random", "file", "operator", "pair")


def restrict(config, operators, extended=False):
    if not operators:
        return replace(config, extended=tuple(CATALOG)) if extended else config
    requested = set(operators)
    invalid = requested - set(OPERATOR_IDS) - set(CATALOG)
    conflicts = requested.intersection(config.ignore_operators)
    if invalid:
        raise ConfigError("Unknown operators: " + ", ".join(sorted(invalid)))
    if conflicts:
        raise ConfigError("Ignored by config: " + ", ".join(sorted(conflicts)))
    return replace(
        config,
        extended=tuple(sorted(requested.intersection(CATALOG))),
        ignore_operators=tuple(sorted(set(OPERATOR_IDS) - requested)),
    )


def group_key(item, strategy):
    if strategy == "file":
        return (item.file,)
    if strategy == "operator":
        return (item.operator_id,)
    if strategy == "pair":
        return (item.file, item.operator_id)
    raise ValueError("unknown sampling strategy")


def allocate(pool, limit, seed, strategy="random"):
    """Give each stratum one seat before considering second seats."""
    if strategy not in STRATEGIES or limit < 1:
        raise ValueError("invalid budget or strategy")
    if strategy == "random":
        return sample_candidates(pool, limit, seed)
    groups = defaultdict(list)
    for item in pool:
        groups[group_key(item, strategy)].append(item)

    def rank(value):
        return sha256(f"{seed}|{value}".encode()).digest(), value

    order = sorted(groups, key=rank)
    for group in groups.values():
        group.sort(key=lambda item: rank(item.mutant_id), reverse=True)
    chosen = []
    while order and len(chosen) < limit:
        following = []
        for key in order:
            chosen.append(groups[key].pop())
            if len(chosen) == limit:
                break
            if groups[key]:
                following.append(key)
        order = following
    return sorted(chosen, key=canonical_sort_key), SamplingInfo(
        total_candidates=len(pool),
        selected=len(chosen),
        max_mutants=limit,
        seed=seed,
        sampled=len(pool) > limit,
    )
