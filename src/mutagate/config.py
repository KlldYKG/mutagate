"""Configuration discovery, parsing, validation and CLI overrides."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .mutators import OPERATOR_IDS

CONFIG_FILENAME = "mutagate.toml"
DEFAULT_TEST_CMD = "{python} -m pytest -q"
DEFAULT_TIMEOUT_SEC = 120
DEFAULT_MAX_MUTANTS = 50
DEFAULT_SEED = 0
DEFAULT_JOBS = 1

_ALLOWED_KEYS = frozenset(
    {
        "test_cmd",
        "include",
        "exclude",
        "timeout_sec",
        "max_mutants",
        "seed",
        "jobs",
        "ignore_operators",
    }
)


class ConfigError(ValueError):
    """Raised when configuration is unreadable or violates the contract."""


@dataclass(frozen=True, slots=True)
class Config:
    """Resolved runtime configuration (CLI overrides already applied)."""

    test_cmd: str = DEFAULT_TEST_CMD
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    timeout_sec: int = DEFAULT_TIMEOUT_SEC
    max_mutants: int = DEFAULT_MAX_MUTANTS
    seed: int = DEFAULT_SEED
    jobs: int = DEFAULT_JOBS
    ignore_operators: tuple[str, ...] = ()
    extended: tuple[str, ...] = ()


def _require_non_empty_str(value: Any, name: str, source: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{source}: '{name}' must be a non-empty string")
    return value.strip()


def _require_int(value: Any, name: str, source: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{source}: '{name}' must be an integer")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{source}: '{name}' must be >= {minimum}")
    return value


def _require_str_list(value: Any, name: str, source: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ConfigError(f"{source}: '{name}' must be an array of strings")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"{source}: '{name}' entries must be non-empty strings")
        result.append(item.strip())
    return tuple(result)


def _require_operator_list(value: Any, name: str, source: str) -> tuple[str, ...]:
    entries = _require_str_list(value, name, source)
    seen: set[str] = set()
    result: list[str] = []
    for entry in entries:
        if entry not in OPERATOR_IDS:
            raise ConfigError(f"{source}: unknown operator id in '{name}': {entry}")
        if entry not in seen:
            seen.add(entry)
            result.append(entry)
    return tuple(result)


def parse_config_text(text: str, source: str = CONFIG_FILENAME) -> Config:
    """Parse TOML text, rejecting unknown keys, wrong types and invalid ranges."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{source}: invalid TOML: {exc}") from exc
    unknown = sorted(set(data) - _ALLOWED_KEYS)
    if unknown:
        raise ConfigError(f"{source}: unknown key(s): {', '.join(unknown)}")

    kwargs: dict[str, Any] = {}
    if "test_cmd" in data:
        kwargs["test_cmd"] = _require_non_empty_str(data["test_cmd"], "test_cmd", source)
    if "include" in data:
        kwargs["include"] = _require_str_list(data["include"], "include", source)
    if "exclude" in data:
        kwargs["exclude"] = _require_str_list(data["exclude"], "exclude", source)
    if "timeout_sec" in data:
        kwargs["timeout_sec"] = _require_int(
            data["timeout_sec"], "timeout_sec", source, minimum=1
        )
    if "max_mutants" in data:
        kwargs["max_mutants"] = _require_int(
            data["max_mutants"], "max_mutants", source, minimum=1
        )
    if "seed" in data:
        kwargs["seed"] = _require_int(data["seed"], "seed", source)
    if "jobs" in data:
        kwargs["jobs"] = _require_int(data["jobs"], "jobs", source, minimum=1)
    if "ignore_operators" in data:
        kwargs["ignore_operators"] = _require_operator_list(
            data["ignore_operators"], "ignore_operators", source
        )
    return Config(**kwargs)


def load_config(
    repo_root: Path,
    explicit_path: Path | None = None,
) -> tuple[Config, Path | None]:
    """Load explicit config or ``<repo_root>/mutagate.toml`` when present."""
    if explicit_path is not None:
        path = Path(explicit_path)
        if not path.is_file():
            raise ConfigError(f"config file not found: {path}")
        source = str(explicit_path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"cannot read config file {source}: {type(exc).__name__}") from exc
        return parse_config_text(text, source=source), path

    candidate = Path(repo_root) / CONFIG_FILENAME
    if candidate.is_file():
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(
                f"cannot read config file {CONFIG_FILENAME}: {type(exc).__name__}"
            ) from exc
        return parse_config_text(text, source=CONFIG_FILENAME), candidate
    if candidate.exists():
        raise ConfigError(f"config path is not a file: {CONFIG_FILENAME}")
    return Config(), None


def resolve_config(
    config: Config,
    *,
    test_cmd: str | None = None,
    timeout_sec: int | None = None,
    max_mutants: int | None = None,
    seed: int | None = None,
    jobs: int | None = None,
) -> Config:
    """Apply CLI overrides on top of loaded config, validating like file values."""
    changes: dict[str, Any] = {}
    if test_cmd is not None:
        changes["test_cmd"] = _require_non_empty_str(test_cmd, "--test-cmd", "cli")
    if timeout_sec is not None:
        changes["timeout_sec"] = _require_int(timeout_sec, "--timeout", "cli", minimum=1)
    if max_mutants is not None:
        changes["max_mutants"] = _require_int(
            max_mutants, "--max-mutants", "cli", minimum=1
        )
    if seed is not None:
        changes["seed"] = _require_int(seed, "--seed", "cli")
    if jobs is not None:
        changes["jobs"] = _require_int(jobs, "--jobs", "cli", minimum=1)
    return replace(config, **changes) if changes else config
