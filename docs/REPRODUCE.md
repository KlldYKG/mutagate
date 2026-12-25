# 复现指南（REPRODUCE）

本文件说明如何从零安装 Mutagate、复现全部测试与验收、生成示例报告、手工运行夹具以及重新生成冻结夹具。所有命令均在仓库根目录（本地工作区容器 `patchproof/`）执行。

## 1. 环境要求

- Python ≥ 3.11（本地实测：`Python 3.13.14`；CI 配置目标：Ubuntu × Python 3.11 / 3.12）
- pip（本地实测 `pip 26.1.2`）
- Git 命令行可用（本地实测 `git version 2.55.0.windows.3`）
- 无需网络即可运行；仅首次 `pip install` 需要能获取 `libcst`、`pytest`、`ruff`（或使用已缓存的 wheel / 镜像）

本地已安装依赖版本：`libcst 1.9.0`、`pytest 9.2.0`、`ruff 0.17.8`。CI 云端实际运行结果：GitHub Actions 全部通过（Python 3.11/3.12）：PR #4 1m 2s（<https://github.com/KlldYKG/mutagate/actions/runs/51772808175>）、`main` push 55s（<https://github.com/KlldYKG/mutagate/actions/runs/51773333381>）、文档修复提交 51s（<https://github.com/KlldYKG/mutagate/actions/runs/51775072989>）；全部运行见 <https://github.com/KlldYKG/mutagate/actions>。

## 2. 安装与基础自检

```bash
python -m pip install -e ".[dev]"
python -m mutagate --version      # 期望：mutagate 1.1.0
python -m mutagate --help
python -m mutagate list-operators # 期望列出 7 个算子 ID（v1.1 含 INPLACE_SWAP）
```

> 如果 `mutagate` 命令不在 `PATH`（pip 提示 Scripts 目录未加入 `PATH`），请统一使用 `python -m mutagate`；两者调用同一入口。把 Python 的 `Scripts` 目录加入 `PATH` 后，也可以直接运行：

```bash
mutagate --version
mutagate check --help
```

> 版本只从已安装包元数据读取（`importlib.metadata.version("mutagate")`）。修改 `pyproject.toml` 版本后需重新执行 `python -m pip install -e .` 使元数据刷新。

## 3. 一键质量门禁

```bash
python -m ruff check .
python scripts/build_fixtures.py --check
python -m pytest -q
python scripts/generate_examples.py --check
python verify/acceptance.py
```

预期（本地 2026-12-18 实测）：

- `ruff`：`All checks passed!`
- 夹具校验：`fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files`
- `pytest`：`163 passed`（完整运行约 3 分 45 秒；含 14 对夹具端到端、并行、历史对比与超时强杀测试）
- 示例校验：`examples in sync: 2 runs (4 files)`
- `verify/acceptance.py`：7 项依次 `PASS`，最后输出 `ACCEPTANCE: PASS (7/7)`，退出码 `0`

完整实测记录（含命令、退出码、夹具矩阵、示例哈希与验收输出）见 [`docs/verification-log.md`](verification-log.md)。

## 4. 30 秒生成示例报告

```bash
python scripts/generate_examples.py
```

脚本会在系统临时目录用 `verify/fixture_repo.py` 构建确定性 Git 仓库，真实调用 `python -m mutagate check`，把结果写入：

- `examples/weak_cmp_swap.json` / `examples/weak_cmp_swap.html`（弱夹具，真实退出码 `1`，`SURVIVED`）
- `examples/strong_boolop_swap.json` / `examples/strong_boolop_swap.html`（强夹具，真实退出码 `0`，`KILLED`）

脚本会打印每个示例的退出码、结论、变异体数、`stable_hash` 与 base/head SHA；`--check` 只重新生成 JSON 到临时目录并比对证据是否漂移，不覆盖仓库文件。HTML 可用任意现代浏览器离线打开；不依赖网络、字体或 CDN。

## 5. 手工对单个夹具运行 CLI（步骤详解）

以弱夹具 `fixtures/weak/CMP_SWAP` 为例：它模拟一次“把 `>` 改成 `>=`”的提交，但 head 的测试只验证 20 岁可通过，没有覆盖 18 岁边界。

### 5.1 Bash（Git Bash / WSL / macOS / Linux）

```bash
TMP_DIR=$(mktemp -d)
python verify/fixture_repo.py fixtures/weak/CMP_SWAP "$TMP_DIR/weak"
BASE=$(git -C "$TMP_DIR/weak" rev-parse HEAD~1)
HEAD=$(git -C "$TMP_DIR/weak" rev-parse HEAD)
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD"
echo "exit=$?"
```

### 5.2 PowerShell（Windows）

```powershell
$tmp = Join-Path $env:TEMP ("mutagate-weak-" + [guid]::NewGuid().ToString("N"))
python verify/fixture_repo.py fixtures/weak/CMP_SWAP "$tmp\weak"
$base = git -C "$tmp\weak" rev-parse HEAD~1
$head = git -C "$tmp\weak" rev-parse HEAD
python -m mutagate check --repo "$tmp\weak" --base $base --head $head
"exit=$LASTEXITCODE"
```

### 5.3 期望结果

- 退出码：`1`
- 终端报告：`Baseline: PASS`；变异体 `CMP_SWAP@app.py:2:19#f8683f9a` 判定 `SURVIVED`；`>= -> >`；`证据缺口（1）`；结论 `FAIL`；`Stable hash: d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5`。
- 换成强夹具 `fixtures/strong/CMP_SWAP`，同样命令应得到退出码 `0`、`KILLED`、结论 `PASS`，`stable_hash` 为 `47093110ed51e581de5749928b7277a98115a6d6b9b8a40670039e90b1b0beb2`（同一变异体 ID `CMP_SWAP@app.py:2:19#f8683f9a`，因为 base/head 文件名与改动行相同）。

- 更新提醒：v1.1.0 的 `stable_hash` 与 v1.0.0 不同（`tool_version` 与 `operator_catalog_version` 参与哈希），这是预期行为。若你看到的时间和耗时不同是正常的：`duration_ms` 只用于诊断，不参与 `stable_hash`。如果同一版本下 `stable_hash` 不同，说明测试命令、配置、候选集或判定发生了变化。

### 5.4 查看 JSON / HTML / SQLite

```bash
# JSON 写文件
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD" \
  --format json --output "$TMP_DIR/report.json"

# 单文件离线 HTML
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD" \
  --format html --output "$TMP_DIR/report.html"

# 写入 SQLite 证据库并查看 mutant_evidence 表
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD" \
  --db "$TMP_DIR/evidence.db"
python - "$TMP_DIR/evidence.db" <<'PY'
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
print([r[1] for r in conn.execute("PRAGMA table_info(mutant_evidence)")])
print(conn.execute("SELECT mutant_id, verdict, operator_id, stable_hash FROM mutant_evidence").fetchall())
PY
```

PowerShell 用户可把 `\` 换行改成单行命令，或用反引号 `` ` `` 续行。HTML 输出里的复现命令统一使用 `--repo .`（相对仓库根），不会写入临时目录绝对路径。

### 5.5 v1.1 新功能快速体验

在同一对夹具仓库上，可以继续体验：

```bash
# 1) Markdown 报告（适合贴 PR 评论）
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD" \
  --format markdown --output "$TMP_DIR/report.md"

# 2) 并行执行（报告顺序与 stable_hash 与 --jobs 1 相同）
python -m mutagate check --repo "$TMP_DIR/weak" --base "$BASE" --head "$HEAD" \
  --jobs 2 --format json --output "$TMP_DIR/parallel.json"

# 3) 查看 mutant_evidence 历史（需要先用 --db 写入至少两次运行）
python -m mutagate history --db "$TMP_DIR/evidence.db" --format json
python -m mutagate compare --db "$TMP_DIR/evidence.db" \
  --before <run_id 或 stable_hash 前缀> --after <run_id 或 stable_hash 前缀>
```

`compare` 的 `trend` 取值：`improved`（缺口减少）、`regressed`（出现新缺口或不完整）、`mixed`（两者兼有）、`unchanged`（无缺口变化）。正常退出 `0`；数据库不存在、选择器不匹配或前缀不足 4 位时退出 `2`。

## 6. 复现各项质量门禁（对应 tests/）

| 门禁 | 对应测试 | 手工验证方式 |
|---|---|---|
| 14 对夹具弱/强红线（7 算子） | `tests/test_fixtures_e2e.py` | 按 §5 对 `fixtures/{weak,strong}/<OP>` 运行；弱 `1`/`SURVIVED`，强 `0`/`KILLED` |
| 基线失败→`2` 且不生成产物 | `tests/test_quality_gates.py::test_baseline_failure_exits_two_without_report_db_or_mutants` | 让 head 测试失败后运行 `check --format json --output ... --db ... --advisory`，观察退出码 `2`、stderr 含“基线测试未通过，不进行测试有效性评估”、输出与 DB 均未创建 |
| 源仓库隔离 | `test_source_repo_is_never_modified` | 运行前后比较 `git status --porcelain`（空）、`git rev-parse HEAD`、工作树文件 SHA-256 |
| 超时强杀→`TIMEOUT` | `test_timeout_kills_process_tree_and_reports_timeout`、`tests/test_runner.py` | 用会 sleep 的测试命令 + `--timeout 1`，观察 `TIMEOUT`、`conclusion=INCOMPLETE`，孙进程未写标记文件 |
| 确定性 | `test_deterministic_stable_hash_across_runs` | 对同一仓库连续运行两次 JSON，比较 `stable_hash` 相同 |
| `--advisory` | `test_advisory_maps_one_to_zero_without_changing_evidence` | 弱夹具默认退出 `1`，加 `--advisory` 退出 `0`，`conclusion` 仍 `FAIL`，`stable_hash` 不变 |
| 配置非法→`2` | `test_invalid_config_always_exits_two`、`tests/test_config.py` | 写入非法 `mutagate.toml`，加 `--advisory` 仍退出 `2`、不产生报告 |
| 配置优先级与 `ignore_operators` | `test_config_is_discovered_and_cli_overrides_apply` | 仓库 `mutagate.toml` 设 `ignore_operators`/`max_mutants`/`seed`；CLI 显式参数覆盖；`--config` 显式文件替代自动发现 |
| 抽样与稳定 ID | `test_sampling_via_cli_matches_contract_and_is_deterministic`、`tests/test_mutators.py` | `--max-mutants 2 --seed 5` 比较选中 ID 与契约公式 |
| `mutant_evidence` 入库与字段往返 | `test_mutant_evidence_sqlite_roundtrip_through_cli_and_append`、`tests/test_store.py` | 见 §5.4；检查 `PRAGMA table_info(mutant_evidence)` 与 `mutagate.models.MutantEvidence` 字段一致 |
| 报告离线与转义 | `tests/test_report.py`、`test_cli_writes_offline_html_and_json_files` | 检查 HTML 无 `http://`/`https://`/`<script`/`<link`；注入 `<script>` 源码片段被转义 |
| 退出码/用法/版本 | `tests/test_cli_basic.py`、`test_invalid_repo_and_refs_exit_two` | 无参数、缺参数、非法 `--format`、非 Git 目录、坏 ref 均退出 `2` |
| 并行 `--jobs` 哈希不变 | `test_parallel_jobs_preserve_evidence_and_stable_hash`、`tests/test_runner.py` | 同一仓库 `--jobs 1` 与 `--jobs 3` 的 `stable_hash`、summary、变异体顺序一致；`--jobs 0` 退出 2 |
| Markdown 报告 | `tests/test_report.py`、`test_cli_writes_offline_html_and_json_files` | `--format markdown` 输出标题、缺口表、全部变异体与复现命令；`|`/换行转义不破坏表格 |
| 证据历史与对比 | `tests/test_history.py` | `history --db --format json/terminal/--limit`；`compare --before/--after` 输出 `new_gaps`/`resolved_gaps`/`trend`；错误选择器/缺失库退出 2 |
| 配置 `jobs` | `tests/test_config.py`、`tests/test_quality_gates.py` | `jobs=0/true/1.5` 非法退出 2；`--jobs` 可覆盖配置；默认 1 |
| `list-operators` | `test_list_operators_prints_all_seven_ids`、验收脚本 | 输出 7 个算子且顺序为冻结顺序（含 `INPLACE_SWAP`） |

## 7. 重新生成夹具（一般不需要）

夹具已冻结（契约 §11）。`scripts/build_fixtures.py` 是夹具的唯一来源，磁盘上的 `fixtures/` 由它生成：

```bash
python scripts/build_fixtures.py --check   # 只校验，不写入；CI 也运行此命令
# 仅在确需重建（例如夹具被误删）时执行；重建结果应与仓库版本逐字节一致：
python scripts/build_fixtures.py
```

**红线提醒**：不得为了让测试通过而修改 `fixtures/**/expected.yaml` 或删除夹具。若确需修正夹具设计错误，须单独提交 `fix(verify): ...`，由成员 E 评审、解释原因并追加到 `docs/verification-log.md`。

## 8. 贡献统计

```bash
python scripts/contribution_stats.py --repo .
```

输出包含成员真实归属的 Markdown 表（按归属区域统计提交数、增删行、文件数，并列出 Git 原始作者）。最终贡献表由组长结合真实提交核对；方法见 [`docs/contributors.md`](contributors.md)。

## 9. 演示与录屏

按 [`demo/DEMO_SCRIPT.md`](../demo/DEMO_SCRIPT.md) 的 5–8 分钟流程排练；现场演示若失败，切换到 `examples/` 下的离线 HTML 或录屏备份 `【待填：录屏文件路径/链接】`。

## 10. 常见问题

| 现象 | 原因与处理 |
|---|---|
| `'mutagate' is not recognized` / `command not found` | 控制台脚本目录不在 `PATH`；改用 `python -m mutagate ...`，或把 Python 的 `Scripts` 目录加入 `PATH` |
| `mutagate --version` 显示旧版本 | 修改 `pyproject.toml` 后未刷新可编辑安装；重新运行 `python -m pip install -e ".[dev]"` |
| 退出码 `2`，stderr 提示“基线测试未通过，不进行测试有效性评估” | head 快照的测试命令未以 0 退出（断言失败、导入错误、超时、测试命令写错）。先在 head 副本确认测试通过，再运行 Mutagate；基线失败不会生成任何变异体 |
| 退出码 `2` 且提示 `invalid TOML` / `unknown key` / `must be ...` | `mutagate.toml` 违反契约 §2.3；按提示修正或删除该文件 |
| 退出码 `1` 但全部是 `TIMEOUT`/`ERROR`，没有 `SURVIVED` | `conclusion=INCOMPLETE`：检查单变异体超时设置（`--timeout`）与提示的失败阶段；这不是“安全” |
| 弱夹具结果与 `docs/verification-log.md` 不同 | 确认 `python scripts/build_fixtures.py --check` 通过、工具版本为 `1.1.0`、未改 `--test-cmd`/配置/`--seed`/`--max-mutants`；`duration_ms` 不同是正常的（v1.1.0 与 v1.0.0 的 `stable_hash` 不同属预期） |
| 测试在超时用例如期变慢 | 超时强杀测试故意等待 1–2 秒验证进程树清理，整套测试在本地约 3 分 45 秒属正常 |
| Windows 上 `taskkill` 不可用 | `runner/process.py` 会回退到 `proc.kill()`；若仍出现残留进程，请确认系统 `taskkill.exe` 在 `PATH` 并在验证日志记录 |
| 想用自定义测试命令 | `--test-cmd "{python} run_tests.py"` 或 `test_cmd = "pytest -q -x"`；命令经 shell 在隔离副本根目录执行，`{python}` 会替换为当前解释器 |
| 无法访问 GitHub / PyPI | 运行 Mutagate 本身不需要网络；仅首次安装依赖与推送 GitHub 需要网络。CI 云端状态：已通过（PR #4 与 main push，见 <https://github.com/KlldYKG/mutagate/actions>） |

## 11. 清理

手工演示创建的临时仓库可用 `rm -rf "$TMP_DIR"`（Bash）或 `Remove-Item -Recurse -Force $tmp`（PowerShell）删除；`verify/fixture_repo.py` 的测试与脚本使用系统临时目录并自动清理。请勿删除仓库内的 `.workbuddy/`（若存在）或项目文件。
