# 验证日志（实测记录）

- 记录日期：2026-12-19（v1.1.0 最终验证）；2026-12-21 追加合并后验证与 GitHub Actions 实跑记录；v1.0.0 记录于 2026-12-18，历史 tag `v1.0.0` 保留
- 环境：Windows（Git Bash / PowerShell 可用），`Python 3.13.14`，`pip 26.1.2`，`git version 2.55.0.windows.3`
- 软件版本：Mutagate `1.1.0`（开发起点 `0.1.0` → 首个发布 `1.0.0` → 扩展发布 `1.1.0`，见 ADR-003）
- 原则：本日志只记录**实际执行过**的命令与输出；未实际运行的项明确标注 `UNTESTED` 或 `【待填：…】`。耗时数字随机器负载变化，`stable_hash` 与判定不随耗时变化。

## 1. 环境、依赖与名称查重（v1.0.0 开工记录，继续有效）

| 步骤 | 命令/操作 | 实际结果 |
|---|---|---|
| 课程要求 | 只读解析 `C:\Users\xzcac\Downloads\2026开源软件基础大作业要求.docx` | 提取全文（无表格）：平时 30 + 纸质 70；每组 ≤5 人；电子版与纸质版各一份；鼓励 `libcst`/`ast`/`pysnooper`/`z3-solver` 做静态/动态分析工具；GitHub 提交；元旦前截止；未写明答辩/模板/页数/命名/助教邮箱/纸质地点 |
| Python / pip / Git | `python --version`、`python -m pip --version`、`git --version` | `Python 3.13.14`、`pip 26.1.2`、`git version 2.55.0.windows.3` |
| 安装依赖 | `python -m pip install libcst pytest ruff` | 成功：`libcst 1.9.0`、`pytest 9.2.0`、`ruff 0.17.8`（传递依赖：`pyyaml-ft 8.0.0`、`colorama 0.4.6`、`iniconfig 2.3.1`、`packaging 26.4`、`pluggy 1.7.0`、`pygments 2.21.0`） |
| PyPI 查重 `patchproof` | `curl https://pypi.org/pypi/patchproof/json`、`pip index versions patchproof` | HTTP 200；**已存在 `patchproof 0.1.0`**（作者 BlueArt333，MIT，Python 3.11+，变异测试相关） |
| PyPI 查重备选名 | 同法查询 `testgate`、`mutagate` | 两者均 HTTP 404，`pip index versions` 无匹配发行版 |
| GitHub 查重 | GitHub 连接器 `search_repositories`（`in:name`） | `patchproof` 136 个结果；`testgate` 69 个结果（含 `peterbax117/testgate` Python 测试质量门禁，功能高度重叠）；`mutagate` 6 个结果（`keyboardsamurai/mutagate` JavaScript、`kamil-urbanowski/mutagate` Java，非 Python 包） |
| 名称决策 | 按 ADR-000 预设规则启用备用名 | 启用 **Mutagate**（`mutagate`）；详见 `docs/decisions/001-name-fallback.md`；本地容器目录保留 `patchproof/` |
| v1.1 扩展决策 | ADR-003（2026-12-19） | 新增 `INPLACE_SWAP`（算子目录 `1.1`，7 算子 / 14 对夹具）；`--jobs` 并行调度；`--format markdown`；`history`/`compare` 证据历史对比；包版本升至 `1.1.0` |

## 2. v1.1.0 最终质量门禁汇总

| 命令 | 退出码 | 关键输出 |
|---|---:|---|
| `python -m pip install -e . --no-deps`（版本升至 1.1.0 后刷新元数据） | 0 | `mutagate.exe` 安装到 `C:\Users\xzcac\.workbuddy\binaries\python\versions\3.13.12\Scripts`（该目录不在 `PATH`，本地用 `python -m mutagate`）；`python -m mutagate --version` → `mutagate 1.1.0` |
| `python -m mutagate --help` | 0 | 展示 `check`、`list-operators`、`history`、`compare` 及全部 `check` 选项（含 `--jobs`、`--format ...markdown`） |
| `python -m mutagate --version` | 0 | `mutagate 1.1.0` |
| `python -m mutagate list-operators` | 0 | `Operator catalog v1.1 (7 operators)`；7 个算子 ID 按冻结顺序列出（新增 `INPLACE_SWAP`） |
| `python -m ruff check .` | 0 | `All checks passed!` |
| `python scripts/build_fixtures.py --check` | 0 | `fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files` |
| `python -m pytest -q` | 0 | `163 passed in 224.79s (0:03:44)`（v1.1.0 独立完整门禁）；验收脚本内 `163 passed in 219.87s (0:03:39)` |
| `python scripts/generate_examples.py --check` | 0 | `examples in sync: 2 runs (4 files)` |
| `python verify/acceptance.py` | 0 | 见下方原始输出（`ACCEPTANCE: PASS (7/7)`） |

**`python verify/acceptance.py` 最终原始输出（2026-12-19）**：

```text
[PASS] help: shows check and list-operators
[PASS] version: mutagate 1.1.0
[PASS] operators: 7 operators listed
[PASS] fixtures: fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files
[PASS] examples: examples in sync: 2 runs (4 files)
[PASS] ruff: All checks passed!
[PASS] pytest: 163 passed in 219.87s (0:03:39)
ACCEPTANCE: PASS (7/7)
acceptance_exit=0
```

## 3. 14 对夹具实测矩阵（v1.1.0）

命令形态（对每对夹具，由 `verify/fixture_repo.py` 在系统临时目录构建确定性仓库后运行）：

```bash
python -m mutagate check --repo <tmp_repo> --base <base_sha> --head <head_sha> --format json
```

实测结果（2026-12-19，Mutagate 1.1.0，算子目录 1.1；ID、判定、退出码与 `stable_hash` 确定；`duration_ms` 每次不同，未列入本表）。v1.0.0 的旧哈希因 `tool_version`/`operator_catalog_version` 进入哈希材质而被本表取代；旧 12 对夹具内容与 `expected.yaml` 未改动，仅新增 `INPLACE_SWAP` 两对：

| 夹具 | 退出码 | 结论 | 变异体 ID | 判定 | `stable_hash` |
|---|---:|---|---|---|---|
| `weak/CMP_SWAP` | 1 | FAIL | `CMP_SWAP@app.py:2:19#f8683f9a` | SURVIVED | `d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5` |
| `weak/BOOL_FLIP` | 1 | FAIL | `BOOL_FLIP@app.py:2:15#cdcfe8f8` | SURVIVED | `c174932fb97da7819e6cabb6844d108d556573318bb4521d3622981219d5bbf0` |
| `weak/BOOLOP_SWAP` | 1 | FAIL | `BOOLOP_SWAP@app.py:2:26#e7a74091` | SURVIVED | `d37f5cd62fc51d113bfa90f7280ca6d396f416d470eb0c074036abcf3078503f` |
| `weak/ARITH_SWAP` | 1 | FAIL | `ARITH_SWAP@app.py:2:20#0c9cd386` | SURVIVED | `bc6e795f8d85f5ade43986198f1842df76e793729bba800989fb36a32cb7ad63` |
| `weak/COND_NEGATE` | 1 | FAIL | `COND_NEGATE@app.py:3:8#e2613cae` | SURVIVED | `bd1ac20431c7ea072a4aaca9e20e0794c3c0a3579534c24000db0cc0cc5ac9d7` |
| `weak/RETURN_NONE` | 1 | FAIL | `RETURN_NONE@app.py:2:5#fc4aeb8f` | SURVIVED | `ac00834431dce64048f149949b93aced08a505815ad2beb953fab25a4770556e` |
| `weak/INPLACE_SWAP` | 1 | FAIL | `INPLACE_SWAP@app.py:3:12#a42d7ea7` | SURVIVED | `2828e4f17a3830a797baafd27069f9235a3ec282ef3f33b03dcdb524d79ed35c` |
| `strong/CMP_SWAP` | 0 | PASS | `CMP_SWAP@app.py:2:19#f8683f9a` | KILLED | `47093110ed51e581de5749928b7277a98115a6d6b9b8a40670039e90b1b0beb2` |
| `strong/BOOL_FLIP` | 0 | PASS | `BOOL_FLIP@app.py:2:15#cdcfe8f8` | KILLED | `7df8e1189c84139e2da5ff6ef4a5cc2b034e92189eb4cd7fc7f536cb58482060` |
| `strong/BOOLOP_SWAP` | 0 | PASS | `BOOLOP_SWAP@app.py:2:26#e7a74091` | KILLED | `445abaf80c3527098ce8a85f9e10f4f6bed9b0fdc0796be75da880dd01d2fd06` |
| `strong/ARITH_SWAP` | 0 | PASS | `ARITH_SWAP@app.py:2:20#0c9cd386` | KILLED | `6635c23e5ccc994a0bcb808f6e23a2b5cfe21a8534b7cc1c5361dda730885749` |
| `strong/COND_NEGATE` | 0 | PASS | `COND_NEGATE@app.py:3:8#e2613cae` | KILLED | `76506d5ac8ed5ab18b25603c83a0fd0acb1677d5efd9eba1e53a7ff0e3822f83` |
| `strong/RETURN_NONE` | 0 | PASS | `RETURN_NONE@app.py:2:5#fc4aeb8f` | KILLED | `24ceeb0145d220b47bba8dce4e92ed68ac229b44b7c5a5b1577afaabc89ab29e` |
| `strong/INPLACE_SWAP` | 0 | PASS | `INPLACE_SWAP@app.py:3:12#a42d7ea7` | KILLED | `3900b90d2a508ce697710aaf11e5ac0b146c03b80cfb3dbfdf32800c48ec1ecd` |

- 以上 14 行均与 `fixtures/<strength>/<OP>/expected.yaml` 的 `expected_exit_code`、`expected_mutants`（operator_id/file/line/col/original/mutated/verdict）一致；`tests/test_fixtures_e2e.py` 对每一对夹具做了同样的精确断言（14 个端到端参数化用例 + 夹具矩阵与 helper 确定性测试，共 16 项）。
- `INPLACE_SWAP` 夹具设计：head 把 `result -= fee` 改成 `result += fee`（line 3 col 12）；弱夹具测试只用 `fee=0`（`+=` 与 `-=` 等价，变异存活）；强夹具用 `fee=3` 断言余额为 13（`-=` 变异被捕获）。
- 确定性仓库的 base/head 与 expected 文件未在运行后改动；`python scripts/build_fixtures.py --check` 输出同步。

**真实终端输出（weak/CMP_SWAP，v1.1.0）**：

```text
Mutagate 1.1.0 — 补丁测试证据报告
Base: a813ca7c197e  Head: 13c874da93f1
Test: {python} -m pytest -q
Baseline: PASS (exit 0, 1072 ms)
抽样: 未抽样（候选 1，上限 50，seed 0）

变异体（1）:
  [SURVIVED] CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  (1022 ms)
      reason: test command exited with code 0

证据缺口（1）:
  - CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  [SURVIVED]

汇总: total=1 killed=0 survived=1 timeout=0 error=0 score=0.0%
结论: FAIL — 存在 1 个存活变异体（证据缺口）；SURVIVED 不必然等于缺陷，但必须人工复核。
Stable hash: d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5
```

## 4. 示例报告实测记录（v1.1.0）

生成命令：`python scripts/generate_examples.py`，退出码 `0`，原始输出：

```text
weak_cmp_swap: exit=1 conclusion=FAIL mutants=1 score=0.0 stable_hash=d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5 base=a813ca7c197eb41a08b3b5e79e782eaf12b9e57e head=13c874da93f1c43014c58aa4b389485c3d240736
strong_boolop_swap: exit=0 conclusion=PASS mutants=1 score=1.0 stable_hash=445abaf80c3527098ce8a85f9e10f4f6bed9b0fdc0796be75da880dd01d2fd06 base=934f7e2ac5c2e64750882107556631c97b42e838 head=94bc59e2a338ddfe1ccbd01652ae13a69b7c11ed
```

校验命令：`python scripts/generate_examples.py --check`，退出码 `0`，原始输出：

```text
example in sync: weak_cmp_swap (conclusion=FAIL, stable_hash=d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5)
example in sync: strong_boolop_swap (conclusion=PASS, stable_hash=445abaf80c3527098ce8a85f9e10f4f6bed9b0fdc0796be75da880dd01d2fd06)
examples in sync: 2 runs (4 files)
```

生成文件（`examples/`）：`weak_cmp_swap.json`、`weak_cmp_swap.html`、`strong_boolop_swap.json`、`strong_boolop_swap.html`；由真实 CLI 生成，`--check` 断言 HTML 含 `stable_hash` 与全部变异体 ID、无 `http://`/`https://`/`<script`/`<link` 标记；测试断言 HTML 节点配对一致且无脚本/外链。v1.1 新增的 Markdown 报告由 `tests/test_report.py` 与 `tests/test_quality_gates.py::test_cli_writes_offline_html_and_json_files` 覆盖（`--format markdown --output report.md`）。

## 5. 证据库（`mutant_evidence`）、历史与对比实测覆盖

- 数据库列顺序与 `mutagate.models.MUTANT_EVIDENCE_COLUMNS` 完全一致（13 列，含契约要求的 10 个必备列）；`tests/test_store.py` 覆盖建表、字段往返、追加、空记录建表、缺失目录/库、不兼容旧表 `incompatible schema`。
- `tests/test_quality_gates.py::test_mutant_evidence_sqlite_roundtrip_through_cli_and_append` 用真实 CLI 写入 `evidence.db`，核对表行值、`run_id`/`created_at` 格式、`stable_hash`、二次运行追加与旧行保留。
- `tests/test_history.py` 覆盖：
  - 合成证据库：`RunSummary` 汇总、混合 `run_id`/空运行报错、按 `run_id` / `stable_hash` 全量或 ≥4 位前缀解析（重复哈希取最新）、无匹配/过短前缀/缺失库报错；
  - 对比分类：`new_mutants`、`removed_mutants`、`new_gaps`、`resolved_gaps`、`new_incomplete`、`resolved_incomplete`、`verdict_changes` 及 `improved/regressed/mixed/unchanged` 四种趋势；
  - CLI 端到端：同一 `evidence.db` 先跑弱夹具 `CMP_SWAP`（SURVIVED，退出 1）、再跑强夹具 `CMP_SWAP`（KILLED，退出 0）；`history --format json` 返回 2 次运行且统计正确，`--limit 1` 只返回最新运行；`compare --before <hash 前缀> --after <run_id> --format json` 输出 `trend=improved`、`resolved_gaps=[CMP_SWAP@app.py:2:19#f8683f9a]`、`new_gaps=[]`；终端输出含“趋势: 改善”；坏选择器/缺失库/`--limit 0` 退出 2。

## 6. 质量门禁测试实测结果（v1.1.0）

`python -m pytest -q` 最终结果：**`163 passed`**（独立运行 224.79 s；验收脚本内 219.87 s）。对应门禁覆盖（测试文件与用例名）：

| 门禁 | 测试 | 结果 |
|---|---|---|
| 14 对夹具弱/强断言 | `tests/test_fixtures_e2e.py`（16 项：14 个端到端参数化 + 矩阵 + helper 确定性） | PASS |
| 基线失败→2 且不生成变异体/报告/DB（`--advisory` 不掩盖） | `test_baseline_failure_exits_two_without_report_db_or_mutants` | PASS |
| 源仓库隔离（`git status` 干净、文件 SHA-256 映射不变、`HEAD`/refs 不变） | `test_source_repo_is_never_modified` | PASS |
| 超时强杀判 `TIMEOUT`（含孙进程标记、`INCOMPLETE`） | `test_timeout_kills_process_tree_and_reports_timeout`、`test_timeout_kills_shell_parent_and_grandchild`、`test_executor_timeout_verdict_and_baseline_failure` | PASS |
| 确定性（两次运行 `stable_hash` 一致；哈希排除项/敏感项） | `test_deterministic_stable_hash_across_runs`、`test_sampling_via_cli_matches_contract_and_is_deterministic`、`tests/test_report.py` | PASS |
| 并行 `--jobs`（哈希/顺序/错误隔离/非法值） | `test_parallel_jobs_preserve_evidence_and_stable_hash`、`tests/test_runner.py::test_run_mutants_*`、`tests/test_config.py` | PASS |
| Markdown 报告（内容/表格转义/CLI 输出） | `tests/test_report.py::test_markdown_*`、`test_cli_writes_offline_html_and_json_files` | PASS |
| 证据历史与对比（单元 + CLI 端到端） | `tests/test_history.py`（5 项） | PASS |
| `--advisory`（1→0，证据/哈希不变；2 不被掩盖） | `test_advisory_maps_one_to_zero_without_changing_evidence`、基线失败与配置非法用例 | PASS |
| 配置非法→2（TOML、未知键、类型、越界、未知算子、`jobs=0`、缺失显式配置） | `test_invalid_config_always_exits_two`（8 类非法）、`tests/test_config.py` | PASS |
| 配置发现、`ignore_operators`、CLI 覆盖、`--config` 替代发现 | `test_config_is_discovered_and_cli_overrides_apply` | PASS |
| 抽样规则与 CLI 输出一致 | `test_sampling_via_cli_matches_contract_and_is_deterministic` | PASS |
| `mutant_evidence` 入库、字段往返、追加 | `test_mutant_evidence_sqlite_roundtrip_through_cli_and_append`、`tests/test_store.py` | PASS |
| 算子库 7 个算子与 `INPLACE_SWAP`（含紧凑空白与作用域） | `tests/test_mutators.py`（20 项） | PASS |
| 无变异体 `NO_MUTANTS`、输出/DB 失败→2 | `test_no_mutant_repo_cli_and_output_failures` | PASS |
| HTML 离线、转义、无绝对路径 | `tests/test_report.py`、`test_cli_writes_offline_html_and_json_files` | PASS |
| 用法/版本/算子列表/坏仓库与坏 ref→2 | `tests/test_cli_basic.py`、`test_invalid_repo_and_refs_exit_two` | PASS |
| 贡献统计脚本（真实成员归属） | `tests/test_contribution_stats.py`（3 项） | PASS |

## 7. 调试记录（如实披露）

### 7.1 v1.1 首次验收 6/7：本机批量删除保护（非测试断言失败）

- v1.1.0 首次运行 `python verify/acceptance.py` 时前 6 项 PASS，`pytest` 退出 1，汇总 `ACCEPTANCE: FAIL (6/7)`；但进度显示 163 个点全部通过，stderr 输出 `[safe-delete][SAFE_DELETE_BULK_CONFIRM_REQUIRED] {"count":1242,...,"targets":["...\\pytest-of-xzcac\\garbage-..."]}`：本机环境对单次批量删除 >50 个文件有保护，pytest 在会话清理旧临时目录（累计 1242 个文件）时被拦截并返回 1，并非测试断言失败。
- 修复：在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 增加 `tmp_path_retention_policy = "all"` 与 `tmp_path_retention_count = 10000`，保留 pytest 会话临时目录、不触发旧目录批量清理；该设置不改变任何断言与产品逻辑。
- 复测：`python -m pytest -q tests/test_models.py -o tmp_path_retention_count=10000` → `5 passed`，退出 0；完整 `python -m pytest -q` → `163 passed in 224.79s`；最终 `python verify/acceptance.py` → `ACCEPTANCE: PASS (7/7)`（`163 passed in 219.87s`）。

### 7.2 v1.0.0 历史调试：超时门禁测试的基线窗口竞态（已修复并保留）

- v1.0.0 首次验收曾出现 `ACCEPTANCE: FAIL (6/7)`：失败用例 `test_timeout_kills_process_tree_and_reports_timeout` 把嵌套启动 `pytest` 的 `run_tests.py` 放进 `--timeout 1` 窗口，负载下基线可能超时退出 2 而测试期望 1。
- 修复提交 `0d1f7b5`、`d227ead`：门禁测试改为直接 `import app` 检查 `app.add(2, 1) != 3` 的脚本（基线毫秒级），失败分支睡眠 2 秒并尝试写标记；耗时断言只保留下界；树杀由等待后标记文件不存在验证。v1.1 扩展后 163 项测试继续通过，既有夹具期望未修改。
- 另一条环境备注：采集 v1.0.0 证据库样例时，临时脚本自身未及时关闭 SQLite 连接导致 Windows 临时目录清理报 `WinError 32`（脚本问题，不是 `store.py` 问题；产品内连接均在 `finally` 关闭）。

## 8. 偏差、未验证项与待填项

**与原始任务书的偏差（均已在 ADR/文档中记录）**

1. **名称回退**：原计划名 `patchproof` 在 PyPI/GitHub 已冲突，按规则启用备用名 `Mutagate`（`mutagate`）；所有路径、包名、CLI、配置名（`mutagate.toml`）、示例与论文题名相应调整；工作区容器目录保留 `patchproof/`（ADR-001）。
2. **`RETURN_NONE` 跳过 `return None`**：避免生成恒等变异体；契约 §4、`docs/operators.md` 与测试同步澄清。
3. **`NO_MUTANTS` 退出 0**：按空集语义返回 0，但报告用独立 `conclusion`、`score=0.0` 与提示避免误解。
4. **`mutant_evidence` 13 列**：在契约要求的 10 个必备列外增加 `original`、`mutated`、`reason`，数据类与表列一一对应。
5. **报告辅助字段与格式**：JSON 顶层增加 `operator_catalog_version`、`sampling`、`conclusion`、`advisory`；HTML 单文件零脚本；v1.1 新增 Markdown 格式（ADR-003）。
6. **v1.1 向后兼容扩展**：算子目录由 1.0 升至 1.1（新增 `INPLACE_SWAP`，7 算子 / 14 对夹具）；包版本 1.1.0；JSON `schema_version` 保持 `"1.0"`；`stable_hash` 因版本/目录版本变化而与 v1.0.0 不同（预期）；历史 tag `v1.0.0` 保留，新增 tag `v1.1.0`。
7. **控制台脚本 PATH**：本机 pip 的 `Scripts` 目录不在 `PATH`；`python -m mutagate` 与完整路径 `mutagate.exe` 均验证可用，文档统一使用 `python -m mutagate`。
8. **五人上传包**：为满足“每人都有充足核心代码”，上传包把 `store.py`、`report/core.py`、`history.py` 归入成员 E 的核心代码，并把 6 个算子的夹具按 2 个/人分给 B/C/D；原仓库 `CODEOWNERS` 评审归属未改（总说明已注明差异）。

**当前仍未完成 / 待填项（2026-12-21 更新）**

- 演示录屏备份：`【待填：录屏文件路径/链接】`（演示脚本已在 `demo/DEMO_SCRIPT.md` 完成，已更新至 v1.1.0）。
- 助教确认的 2 个问题（选题/重叠、答辩/模板/提交细节）：`docs/ta-questions.md`，答复未获得；助教邮箱 `【待填：助教邮箱】`。
- 论文模板、页数、电子版命名、纸质提交地点、实际提交日期、指导教师、学院/专业/班级等：`【待填：…】`。
- 贡献表各成员的贡献占比与本人确认：`【待填：本人确认】`。
- GitHub `v1.1.0` tag 与 Release：待最终收尾提交后创建（本地 `patchproof/` 保留历史 tag `v1.1.0`）。
- 真实开源仓库上的外部有效性评估：未实施（论文第 7 章列为未来工作）；当前仅验证 14 对教学夹具与工具自身质量门禁。

**已解决（2026-12-20 至 2026-12-21）**

- GitHub 仓库已创建：<https://github.com/KlldYKG/mutagate>；成员 B–E 已邀请并以本人账号提交，PR #1–#4 全部合并，合并提交 `dec91df`、`41faf00`、`4d9e7f3`、`eb978aa`；成员 A–E 姓名/学号/GitHub 账号已回填到 `docs/contributors.md`、`CODEOWNERS`、README 与论文。
- GitHub Actions 已实际运行并通过：PR #4 CI 1m 0s（<https://github.com/KlldYKG/mutagate/actions/runs/50711628637>）；`main` push #2 59s（<https://github.com/KlldYKG/mutagate/actions/runs/50711847543>）与 #3 52s（<https://github.com/KlldYKG/mutagate/actions/runs/50712692471>）；仅有 Node.js 20 弃用 warning。

## 9. 2026-12-21 合并后最终验证（实测）

| 项目 | 命令 / 来源 | 实际结果 |
|---|---|---|
| 远程仓库 | `git ls-remote origin refs/heads/main`、`git ls-tree -r --name-only origin/main` | `main` 含 148 个受跟踪文件（A 31 + B 35 + C 25 + D 34 + E 23）；PR #1–#4 全部合并 |
| 本地复验 | LF 临时克隆（`git -c core.autocrlf=false clone`），`PYTHONPATH=src python verify/acceptance.py` | `ACCEPTANCE: PASS (7/7)`；`163 passed in 125.69s`；fixtures `14 pairs (7 weak, 7 strong), 70 files`；examples `2 runs (4 files)`；ruff `All checks passed!` |
| PR #4 CI | <https://github.com/KlldYKG/mutagate/actions/runs/50711628637> | completed successfully，1m 0s（Python 3.11/3.12） |
| main push CI #2 | <https://github.com/KlldYKG/mutagate/actions/runs/50711847543> | completed successfully，59s（Python 3.11/3.12） |
| main push CI #3 | <https://github.com/KlldYKG/mutagate/actions/runs/50712692471> | completed successfully，52s（Python 3.11/3.12） |

**合并后检查发现并修复的两个问题（如实记录）**

1. **Windows 行尾导致示例哈希漂移**：本机 `core.autocrlf=true` 使夹具文件在工作区被检出为 CRLF；`verify/fixture_repo.py` 以 `core.autocrlf=false` 提交工作区文件时生成了不同的 commit SHA，导致 `generate_examples.py --check` 报 `stable_hash drifted`（GitHub Actions 的 Linux 检出为 LF，因此云端 CI 一直通过）。修复：新增 `.gitattributes`（`* text=auto eol=lf`，提交 `6c7a2c3`），并在 LF 检出的克隆中复验 `examples in sync` 通过。
2. **示例 HTML 文案滞后**：D 在 PR #3 将 `report/html.py` 的算子目录显示由“6 个算子”修正为“7 个算子”，但 `examples/` 中 4 个文件仍是修复前生成的。修复：在 LF 工作区运行 `PYTHONPATH=src python scripts/generate_examples.py` 重新生成（提交 `c04a46b`）；重新生成后 HTML 显示 `v1.1（7 个算子）`，`stable_hash` 保持 `d39234b2…`（weak_cmp_swap）与 `445abaf8…`（strong_boolop_swap）不变；`generate_examples.py --check` 通过。

> 说明：本机 `pip install -e ".[dev]"` 因网络代理返回 502 无法创建隔离构建环境（缺 `setuptools`），故本地复验通过 `PYTHONPATH=src` 指向合并后的源码；GitHub Actions 中的 `python -m pip install -e ".[dev]"` 已成功执行并通过 163 项测试。

## 10. 2026-12-25 证据模型命名调整与复测（实测）

- 调整内容：证据记录数据类更名为 `MutantEvidence`，SQLite 表更名为 `mutant_evidence`（索引 `idx_mutant_evidence_stable_hash`）；字段、DDL 列顺序、判定语义与退出码不变，`mutagate --version` 仍为 `1.1.0`。
- 同步范围：`src/mutagate/{models,store,engine,history,cli}.py`、`scripts/contribution_stats.py`、`CODEOWNERS`、4 个测试文件、`README.md`、`CHANGELOG.md`、`CONTRIBUTING.md`、`docs/`（`contracts.md`、`REPRODUCE.md`、`verification-log.md`、`plan.md`、`ta-questions.md`、`operators.md` 与 3 份 ADR）、`demo/DEMO_SCRIPT.md`、`.github/pull_request_template.md`、论文 Markdown 与重新生成的实验报告 DOCX。
- 本地复测（Windows、Python 3.13.14，可编辑安装指向 `mutagate/src`）：
  - `python -m pytest -q tests/test_models.py tests/test_store.py tests/test_history.py tests/test_contribution_stats.py tests/test_cli_basic.py` → `29 passed in 18.82s`。
  - `python -m pytest -q tests/test_quality_gates.py` → `13 passed in 54.80s`（含 `test_mutant_evidence_sqlite_roundtrip_through_cli_and_append`）。
  - `python verify/acceptance.py` → `ACCEPTANCE: PASS (7/7)`：`163 passed in 138.07s`；fixtures `14 pairs (7 weak, 7 strong), 70 files`；examples `2 runs (4 files)`；ruff `All checks passed!`。
  - 实验报告 DOCX 重新生成并用 Word 更新目录域：47 页、51 条目录项、17 张表；全文检索不再包含旧命名。
