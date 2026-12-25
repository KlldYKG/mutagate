#!/usr/bin/env python3
"""Deterministically generate the 14 frozen fixture pairs (7 operators x weak/strong).

Usage:
    python scripts/build_fixtures.py          # (re)generate fixtures/weak and fixtures/strong
    python scripts/build_fixtures.py --check  # verify on-disk fixtures match this spec

The fixtures are frozen acceptance redlines (docs/contracts.md §11). Do not edit
generated files by hand; change this spec through a reviewed fix(verify) commit
with an explanation in docs/verification-log.md.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import textwrap
from dataclasses import dataclass, replace
from pathlib import Path

from mutagate.mutators import OPERATOR_IDS

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STRENGTHS = ("weak", "strong")


def _code(text: str) -> str:
    return textwrap.dedent(text).strip("\n") + "\n"


@dataclass(frozen=True)
class ExpectedMutant:
    operator_id: str
    file: str
    line: int
    col: int
    original: str
    mutated: str
    verdict: str


@dataclass(frozen=True)
class FixtureSpec:
    operator_id: str
    strength: str
    description: str
    base_files: dict[str, str]
    head_files: dict[str, str]
    expected_exit_code: int
    expected_mutants: tuple[ExpectedMutant, ...]


def _expect(operator_id: str, col: int, original: str, mutated: str) -> ExpectedMutant:
    return ExpectedMutant(
        operator_id=operator_id,
        file="app.py",
        line=2,
        col=col,
        original=original,
        mutated=mutated,
        verdict="",
    )


def _pair(
    operator_id: str,
    *,
    base_app: str,
    head_app: str,
    weak_test: str,
    strong_base_test: str,
    strong_head_test: str,
    expected: ExpectedMutant,
    weak_description: str,
    strong_description: str,
    line: int | None = None,
) -> tuple[FixtureSpec, FixtureSpec]:
    expected = replace(expected, line=line if line is not None else expected.line)
    weak = FixtureSpec(
        operator_id=operator_id,
        strength="weak",
        description=weak_description,
        base_files={"app.py": base_app, "tests/test_app.py": weak_test},
        head_files={"app.py": head_app, "tests/test_app.py": weak_test},
        expected_exit_code=1,
        expected_mutants=(replace(expected, verdict="SURVIVED"),),
    )
    strong = FixtureSpec(
        operator_id=operator_id,
        strength="strong",
        description=strong_description,
        base_files={"app.py": base_app, "tests/test_app.py": strong_base_test},
        head_files={"app.py": head_app, "tests/test_app.py": strong_head_test},
        expected_exit_code=0,
        expected_mutants=(replace(expected, verdict="KILLED"),),
    )
    return weak, strong


def _build_specs() -> list[FixtureSpec]:
    specs: list[FixtureSpec] = []

    # 1. CMP_SWAP: head changes ">" to ">=".
    specs.extend(
        _pair(
            "CMP_SWAP",
            base_app=_code(
                """
                def can_access(age):
                    allowed = age > 18
                    return allowed
                """
            ),
            head_app=_code(
                """
                def can_access(age):
                    allowed = age >= 18
                    return allowed
                """
            ),
            weak_test=_code(
                """
                from app import can_access


                def test_allows_typical_adult():
                    assert can_access(20)
                """
            ),
            strong_base_test=_code(
                """
                from app import can_access


                def test_allows_adult_above_boundary():
                    assert can_access(19)
                """
            ),
            strong_head_test=_code(
                """
                from app import can_access


                def test_allows_exactly_eighteen():
                    assert can_access(18)


                def test_blocks_below_eighteen():
                    assert not can_access(17)
                """
            ),
            expected=_expect("CMP_SWAP", 19, ">=", ">"),
            weak_description="弱测试只验证 20 岁可通过，未覆盖 18/17 边界；把 >= 改回 > 后测试仍通过",
            strong_description="head 同步更新边界测试，覆盖 18 岁通过、17 岁拒绝；> 变异被断言捕获",
        )
    )

    # 2. BOOL_FLIP: head changes False to True.
    specs.extend(
        _pair(
            "BOOL_FLIP",
            base_app=_code(
                """
                def feature_on():
                    enabled = False
                    return enabled
                """
            ),
            head_app=_code(
                """
                def feature_on():
                    enabled = True
                    return enabled
                """
            ),
            weak_test=_code(
                """
                from app import feature_on


                def test_returns_a_boolean():
                    assert isinstance(feature_on(), bool)
                """
            ),
            strong_base_test=_code(
                """
                from app import feature_on


                def test_feature_flag_is_off():
                    assert not feature_on()
                """
            ),
            strong_head_test=_code(
                """
                from app import feature_on


                def test_feature_flag_is_on():
                    assert feature_on()
                """
            ),
            expected=_expect("BOOL_FLIP", 15, "True", "False"),
            weak_description="弱测试只断言返回 bool，不检查开关值；True 变异为 False 后测试仍通过",
            strong_description="head 同步把测试改为断言开关为真；False 变异被断言捕获",
        )
    )

    # 3. BOOLOP_SWAP: head changes "or" to "and".
    specs.extend(
        _pair(
            "BOOLOP_SWAP",
            base_app=_code(
                """
                def can_checkout(has_ticket, is_member):
                    allowed = has_ticket or is_member
                    return allowed
                """
            ),
            head_app=_code(
                """
                def can_checkout(has_ticket, is_member):
                    allowed = has_ticket and is_member
                    return allowed
                """
            ),
            weak_test=_code(
                """
                from app import can_checkout


                def test_member_with_ticket_can_checkout():
                    assert can_checkout(True, True)
                """
            ),
            strong_base_test=_code(
                """
                from app import can_checkout


                def test_member_without_ticket_can_checkout():
                    assert can_checkout(False, True)
                """
            ),
            strong_head_test=_code(
                """
                from app import can_checkout


                def test_requires_both_ticket_and_membership():
                    assert can_checkout(True, True)
                    assert not can_checkout(True, False)
                    assert not can_checkout(False, True)
                """
            ),
            expected=_expect("BOOLOP_SWAP", 26, "and", "or"),
            weak_description="弱测试只覆盖 (True, True)；and 变异为 or 后在 (True, False) 上错误放行但测试仍通过",
            strong_description="head 更新为与规则匹配的真值表断言；or 变异被 (True, False) 用例捕获",
        )
    )

    # 4. ARITH_SWAP: head changes "-" to "+".
    specs.extend(
        _pair(
            "ARITH_SWAP",
            base_app=_code(
                """
                def total(price, fee):
                    amount = price - fee
                    return amount
                """
            ),
            head_app=_code(
                """
                def total(price, fee):
                    amount = price + fee
                    return amount
                """
            ),
            weak_test=_code(
                """
                from app import total


                def test_zero_fee_keeps_total():
                    assert total(10, 0) == 10
                """
            ),
            strong_base_test=_code(
                """
                from app import total


                def test_zero_fee_keeps_total():
                    assert total(10, 0) == 10
                """
            ),
            strong_head_test=_code(
                """
                from app import total


                def test_adds_fee_to_price():
                    assert total(10, 5) == 15
                """
            ),
            expected=_expect("ARITH_SWAP", 20, "+", "-"),
            weak_description="弱测试只用 fee=0，+ 与 - 结果相同；变异为 - 后测试仍通过",
            strong_description="head 更新为 fee=5 的断言；- 变异改变结果并被断言捕获",
        )
    )

    # 5. COND_NEGATE: head changes "not is_verified" to "is_verified".
    specs.extend(
        _pair(
            "COND_NEGATE",
            base_app=_code(
                """
                def can_publish(is_verified):
                    allowed = False
                    if not is_verified:
                        allowed = True
                    return allowed
                """
            ),
            head_app=_code(
                """
                def can_publish(is_verified):
                    allowed = False
                    if is_verified:
                        allowed = True
                    return allowed
                """
            ),
            weak_test=_code(
                """
                from app import can_publish


                def test_returns_something():
                    assert can_publish(True) is not None
                """
            ),
            strong_base_test=_code(
                """
                from app import can_publish


                def test_unverified_user_gets_legacy_access():
                    assert can_publish(False)
                """
            ),
            strong_head_test=_code(
                """
                from app import can_publish


                def test_only_verified_user_can_publish():
                    assert can_publish(True)
                    assert not can_publish(False)
                """
            ),
            expected=ExpectedMutant(
                operator_id="COND_NEGATE",
                file="app.py",
                line=3,
                col=8,
                original="is_verified",
                mutated="not (is_verified)",
                verdict="",
            ),
            weak_description="弱测试只断言结果非 None；条件取反后返回值反转但测试仍通过",
            strong_description="head 修正为已验证可发布、未验证不可发布并更新断言；条件取反被捕获",
        )
    )

    # 6. RETURN_NONE: head changes return "user" to return name.
    specs.extend(
        _pair(
            "RETURN_NONE",
            base_app=_code(
                """
                def label(name):
                    return "user"
                """
            ),
            head_app=_code(
                """
                def label(name):
                    return name
                """
            ),
            weak_test=_code(
                """
                from app import label


                def test_label_accepts_a_name():
                    label("Ada")
                """
            ),
            strong_base_test=_code(
                """
                from app import label


                def test_default_label():
                    assert label("Ada") == "user"
                """
            ),
            strong_head_test=_code(
                """
                from app import label


                def test_label_returns_the_given_name():
                    assert label("Ada") == "Ada"
                """
            ),
            expected=ExpectedMutant(
                operator_id="RETURN_NONE",
                file="app.py",
                line=2,
                col=5,
                original="return name",
                mutated="return None",
                verdict="",
            ),
            weak_description="弱测试只调用函数、不断言返回值；return name 变异为 return None 后测试仍通过",
            strong_description="head 更新为断言返回传入的名字；return None 变异被断言捕获",
        )
    )

    # 7. INPLACE_SWAP: head changes "-=" to "+=".
    specs.extend(
        _pair(
            "INPLACE_SWAP",
            base_app=_code(
                """
                def apply_fee(balance, fee):
                    result = balance
                    result -= fee
                    return result
                """
            ),
            head_app=_code(
                """
                def apply_fee(balance, fee):
                    result = balance
                    result += fee
                    return result
                """
            ),
            weak_test=_code(
                """
                from app import apply_fee


                def test_zero_fee_keeps_balance():
                    assert apply_fee(10, 0) == 10
                """
            ),
            strong_base_test=_code(
                """
                from app import apply_fee


                def test_zero_fee_keeps_balance():
                    assert apply_fee(10, 0) == 10
                """
            ),
            strong_head_test=_code(
                """
                from app import apply_fee


                def test_adds_fee_to_balance():
                    assert apply_fee(10, 3) == 13
                """
            ),
            expected=ExpectedMutant(
                operator_id="INPLACE_SWAP",
                file="app.py",
                line=3,
                col=12,
                original="+=",
                mutated="-=",
                verdict="",
            ),
            weak_description="弱测试只用 fee=0，+= 与 -= 结果相同；变异为 -= 后测试仍通过",
            strong_description="head 更新为 fee=3 的断言；-= 变异改变结果并被断言捕获",
        )
    )

    return specs


FIXTURES: tuple[FixtureSpec, ...] = tuple(_build_specs())


def _validate_specs(specs: list[FixtureSpec]) -> None:
    expected_keys = [
        (strength, operator_id) for strength in STRENGTHS for operator_id in OPERATOR_IDS
    ]
    actual_keys = [(spec.strength, spec.operator_id) for spec in specs]
    if sorted(actual_keys) != sorted(expected_keys):
        raise ValueError(f"fixture matrix mismatch: {actual_keys!r}")
    if len(set(actual_keys)) != len(expected_keys):
        raise ValueError("expected exactly one weak and one strong fixture per operator")


_validate_specs(list(FIXTURES))


def render_expected_yaml(spec: FixtureSpec) -> str:
    lines = [
        f'fixture: "{spec.strength}/{spec.operator_id}"',
        f'operator_id: "{spec.operator_id}"',
        f'strength: "{spec.strength}"',
        f"description: {json.dumps(spec.description, ensure_ascii=False)}",
        f"expected_exit_code: {spec.expected_exit_code}",
        f"expected_all_killed: {'true' if spec.expected_exit_code == 0 else 'false'}",
        "expected_mutants:",
    ]
    for mutant in spec.expected_mutants:
        lines.extend(
            [
                f'  - operator_id: "{mutant.operator_id}"',
                f'    file: "{mutant.file}"',
                f"    line: {mutant.line}",
                f"    col: {mutant.col}",
                f"    original: {json.dumps(mutant.original, ensure_ascii=False)}",
                f"    mutated: {json.dumps(mutant.mutated, ensure_ascii=False)}",
                f'    verdict: "{mutant.verdict}"',
            ]
        )
    if not spec.expected_mutants:
        lines[-1] = "expected_mutants: []"
    return "\n".join(lines) + "\n"


def render_fixture_files(spec: FixtureSpec) -> dict[str, str]:
    files: dict[str, str] = {}
    for relpath, content in sorted(spec.base_files.items()):
        files[f"base/{relpath}"] = content
    for relpath, content in sorted(spec.head_files.items()):
        files[f"head/{relpath}"] = content
    files["expected.yaml"] = render_expected_yaml(spec)
    return files


def fixture_dir_for(root: Path, spec: FixtureSpec) -> Path:
    return root / "fixtures" / spec.strength / spec.operator_id


def write_all(root: Path) -> None:
    fixtures_root = root / "fixtures"
    for strength in STRENGTHS:
        target = fixtures_root / strength
        if target.exists():
            shutil.rmtree(target)
    for spec in FIXTURES:
        target = fixture_dir_for(root, spec)
        target.mkdir(parents=True, exist_ok=True)
        for relpath, content in render_fixture_files(spec).items():
            path = target / relpath
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")


def check_all(root: Path) -> list[str]:
    problems: list[str] = []
    total_files = 0
    for spec in FIXTURES:
        target = fixture_dir_for(root, spec)
        expected = render_fixture_files(spec)
        total_files += len(expected)
        if not target.is_dir():
            problems.append(f"missing fixture directory: {spec.strength}/{spec.operator_id}")
            continue
        actual_files: dict[str, str] = {}
        for path in sorted(target.rglob("*")):
            rel = path.relative_to(target).as_posix()
            if ".git" in path.relative_to(target).parts:
                problems.append(f"nested .git found in fixture {spec.strength}/{spec.operator_id}")
                continue
            if path.is_file():
                actual_files[rel] = path.read_text(encoding="utf-8")
        for rel in sorted(set(expected) - set(actual_files)):
            problems.append(f"missing file: {spec.strength}/{spec.operator_id}/{rel}")
        for rel in sorted(set(actual_files) - set(expected)):
            problems.append(f"unexpected file: {spec.strength}/{spec.operator_id}/{rel}")
        for rel in sorted(set(expected) & set(actual_files)):
            if expected[rel] != actual_files[rel]:
                problems.append(f"content mismatch: {spec.strength}/{spec.operator_id}/{rel}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--check", action="store_true", help="verify fixtures without writing")
    parser.add_argument(
        "--root",
        type=Path,
        default=PROJECT_ROOT,
        help="project root containing fixtures/ (default: repository root)",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.check:
        problems = check_all(root)
        if problems:
            for problem in problems:
                print(f"FIXTURE PROBLEM: {problem}", file=sys.stderr)
            return 1
        pairs = len(FIXTURES)
        print(
            f"fixtures in sync: {pairs} pairs "
            f"({pairs // 2} weak, {pairs // 2} strong), {pairs * 5} files"
        )
        return 0
    write_all(root)
    print(f"wrote {len(FIXTURES)} fixture pairs ({len(FIXTURES) // 2} weak, {len(FIXTURES) // 2} strong)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
