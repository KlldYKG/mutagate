"""Tests for mutagate.toml parsing, validation and CLI overrides."""

from __future__ import annotations

import pytest

from mutagate.config import (
    DEFAULT_MAX_MUTANTS,
    DEFAULT_SEED,
    DEFAULT_TEST_CMD,
    DEFAULT_TIMEOUT_SEC,
    Config,
    ConfigError,
    load_config,
    parse_config_text,
    resolve_config,
)


def test_defaults_match_contract() -> None:
    config = Config()
    assert config.test_cmd == DEFAULT_TEST_CMD == "{python} -m pytest -q"
    assert config.timeout_sec == DEFAULT_TIMEOUT_SEC == 120
    assert config.max_mutants == DEFAULT_MAX_MUTANTS == 50
    assert config.seed == DEFAULT_SEED == 0
    assert config.jobs == 1
    assert config.include == ()
    assert config.exclude == ()
    assert config.ignore_operators == ()


def test_full_valid_config_is_parsed() -> None:
    config = parse_config_text(
        """
test_cmd = "pytest -x"
include = ["src", "lib/*.py"]
exclude = ["src/gen/**"]
timeout_sec = 30
max_mutants = 5
seed = -7
jobs = 4
ignore_operators = ["BOOL_FLIP", "CMP_SWAP", "BOOL_FLIP"]
""",
        source="mutagate.toml",
    )
    assert config.test_cmd == "pytest -x"
    assert config.include == ("src", "lib/*.py")
    assert config.exclude == ("src/gen/**",)
    assert config.timeout_sec == 30
    assert config.max_mutants == 5
    assert config.seed == -7
    assert config.jobs == 4
    assert config.ignore_operators == ("BOOL_FLIP", "CMP_SWAP")


def test_empty_arrays_and_trimmed_test_cmd() -> None:
    config = parse_config_text('test_cmd = "  pytest -q  "\ninclude = []\nexclude = []\n')
    assert config.test_cmd == "pytest -q"
    assert config.include == ()
    assert config.exclude == ()


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("not = [valid", "invalid TOML"),
        ("unknown_key = 1", "unknown key"),
        ('test_cmd = ""', "non-empty string"),
        ("test_cmd = 123", "non-empty string"),
        ('include = "src"', "array of strings"),
        ('include = [""]', "non-empty strings"),
        ('exclude = [1]', "non-empty strings"),
        ("timeout_sec = 0", ">= 1"),
        ("timeout_sec = -3", ">= 1"),
        ("timeout_sec = true", "must be an integer"),
        ("timeout_sec = 1.5", "must be an integer"),
        ("max_mutants = 0", ">= 1"),
        ("max_mutants = false", "must be an integer"),
        ("seed = true", "must be an integer"),
        ("seed = 1.5", "must be an integer"),
        ("jobs = 0", ">= 1"),
        ("jobs = -2", ">= 1"),
        ("jobs = true", "must be an integer"),
        ("jobs = 1.5", "must be an integer"),
        ('ignore_operators = ["NOT_REAL"]', "unknown operator"),
        ('ignore_operators = "CMP_SWAP"', "array of strings"),
    ],
)
def test_invalid_config_text_raises(text: str, match: str) -> None:
    with pytest.raises(ConfigError, match=match):
        parse_config_text(text, source="mutagate.toml")


def test_load_config_discovers_repo_file_and_explicit_file(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config, path = load_config(repo)
    assert config == Config()
    assert path is None

    repo_config = repo / "mutagate.toml"
    repo_config.write_text("max_mutants = 3\n", encoding="utf-8")
    config, path = load_config(repo)
    assert config.max_mutants == 3
    assert path == repo_config

    explicit = tmp_path / "custom.toml"
    explicit.write_text("seed = 99\n", encoding="utf-8")
    config, path = load_config(repo, explicit)
    assert config.seed == 99
    assert config.max_mutants == 50  # explicit config replaces repo discovery
    assert path == explicit

    with pytest.raises(ConfigError, match="config file not found"):
        load_config(repo, tmp_path / "missing.toml")


def test_config_path_that_is_directory_is_rejected(tmp_path) -> None:
    repo = tmp_path / "repo"
    (repo / "mutagate.toml").mkdir(parents=True)
    with pytest.raises(ConfigError, match="not a file"):
        load_config(repo)


def test_resolve_config_cli_overrides_and_validation() -> None:
    base = Config()
    resolved = resolve_config(
        base,
        test_cmd="pytest -q -x",
        timeout_sec=9,
        max_mutants=2,
        seed=11,
        jobs=3,
    )
    assert resolved.test_cmd == "pytest -q -x"
    assert resolved.timeout_sec == 9
    assert resolved.max_mutants == 2
    assert resolved.seed == 11
    assert resolved.jobs == 3
    assert resolve_config(base) is base
    with pytest.raises(ConfigError, match="--timeout"):
        resolve_config(base, timeout_sec=0)
    with pytest.raises(ConfigError, match="--max-mutants"):
        resolve_config(base, max_mutants=0)
    with pytest.raises(ConfigError, match="--test-cmd"):
        resolve_config(base, test_cmd="   ")
    with pytest.raises(ConfigError, match="--seed"):
        resolve_config(base, seed=True)  # type: ignore[arg-type]
    with pytest.raises(ConfigError, match="--jobs"):
        resolve_config(base, jobs=0)
