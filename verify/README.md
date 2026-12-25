# verify/：验证辅助与发布验收

本目录由成员 E 负责，包含两类可执行验证资产与一个发布验收入口：

| 文件 | 作用 |
|---|---|
| `fixture_repo.py` | 把 `fixtures/<strength>/<OPERATOR_ID>/` 的 `base/` 与 `head/` 构造成一个确定性的临时 Git 仓库（先提交 base，再提交 head），不向夹具目录写入 `.git`。测试、示例生成与演示共用该 helper。 |
| `acceptance.py` | 发布验收门禁：依次运行 help、version、list-operators、夹具漂移校验、示例证据校验、`ruff`、完整 `pytest`，汇总 7 项 PASS/FAIL。 |
| `__init__.py` | 使 `verify` 可作为包被测试导入（`pytest` 配置了 `pythonpath = ["."]`）。 |

## 1. `fixture_repo.py`

```bash
python verify/fixture_repo.py fixtures/weak/CMP_SWAP /path/to/new-repo
# 输出：
# repo=/path/to/new-repo
# base_sha=<40 位 SHA>
# head_sha=<40 位 SHA>
```

固定提交者 `Mutagate Fixture <fixture@example.invalid>`、固定提交日期 `2026-01-01T00:00:00+00:00`、固定提交信息 `base` / `head`，因此同一夹具每次生成的提交 SHA 完全相同。目标目录必须不存在（防止意外覆盖）。`--json` 可输出 JSON 形式。

约束：夹具目录内的 `base/`、`head/` 不允许包含 `.git`（helper 检测到会报错）；目标目录由调用方保证位于仓库之外（测试与脚本使用系统临时目录）。

## 2. `acceptance.py`

```bash
python verify/acceptance.py
```

执行顺序与判定：

1. `python -m mutagate --help`：退出 0，输出包含 `check`、`list-operators`
2. `python -m mutagate --version`：退出 0，输出必须等于 `mutagate <importlib.metadata.version('mutagate')>`
3. `python -m mutagate list-operators`：退出 0，包含冻结的 7 个算子 ID（v1.1：含 `INPLACE_SWAP`）
4. `python scripts/build_fixtures.py --check`：退出 0（夹具与规格逐字节一致）
5. `python scripts/generate_examples.py --check`：退出 0（示例证据与当前 CLI 重新生成结果一致）
6. `python -m ruff check .`：退出 0
7. `python -m pytest -q`：退出 0

全部通过时最后一行输出 `ACCEPTANCE: PASS (7/7)`，退出码 `0`；任一项失败输出 `FAIL` 摘要及失败命令的 stdout/stderr 尾部，退出码 `1`。本地实测记录见 `docs/verification-log.md`。

## 3. 边界

- 本目录不修改源仓库或夹具；`acceptance.py` 只读运行命令。
- 云端 GitHub Actions 已实际运行并通过（Python 3.11/3.12）：PR #4 1m 2s（<https://github.com/KlldYKG/mutagate/actions/runs/51772808175>）、`main` push 55s（<https://github.com/KlldYKG/mutagate/actions/runs/51773333381>）、文档修复提交 51s（<https://github.com/KlldYKG/mutagate/actions/runs/51775072989>），仅有 Node.js 20 弃用 warning；`.github/workflows/ci.yml` 在 CI 上直接运行 `ruff check .` 与 `pytest -q`，不调用 `acceptance.py`（避免递归运行 pytest）。
