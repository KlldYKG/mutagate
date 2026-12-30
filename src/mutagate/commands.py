"""Shared offline command dispatch and safe file creation."""

import argparse
import json
from pathlib import Path

from . import adaptive, archive, behavior, contribution, impact, matrix, portfolio, study, witness
from .config import load_config, resolve_config
from .diffscope import DiffScopeError, resolve_commit, validate_repository
from .engine import CheckError
from .mutators import extended

COMMANDS = (
    impact,
    extended,
    matrix,
    portfolio,
    archive,
    behavior,
    witness,
    adaptive,
    contribution,
    study,
)


def register(subparsers):
    for plugin in COMMANDS:
        plugin.register(subparsers)


def output_options(parser, formats=("terminal", "json")):
    parser.add_argument("--format", choices=formats, default=formats[0])
    parser.add_argument("--output", type=Path, help="写入新文件，拒绝覆盖已有文件")


def repository_options(parser):
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--config", type=Path)


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def revisions(args):
    validate_repository(args.repo)
    config, _ = load_config(args.repo, args.config)
    config = resolve_config(
        config,
        seed=getattr(args, "seed", None),
        max_mutants=getattr(args, "max_mutants", None),
        jobs=getattr(args, "jobs", None),
    )
    return config, resolve_commit(args.repo, args.base), resolve_commit(args.repo, args.head)


def dispatch(args, emit, error):
    try:
        content, status = args.handler(args)
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output is None:
            emit(content)
        else:
            with args.output.open("x", encoding="utf8", newline="") as stream:
                stream.write(content)
        return status
    except (ValueError, OSError, DiffScopeError, CheckError) as exc:
        error(str(exc))
        return 2
