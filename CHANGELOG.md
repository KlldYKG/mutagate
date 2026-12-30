# Changelog

本文件遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，早期版本按[语义化版本](https://semver.org/lang/zh-CN/)编号。2.0.0 采用产品里程碑编号，兼容范围见下文。

## [Unreleased]

（无）

## [2.0.0] - 2026-12-30

### 新增

- 预览与分层抽样、重复运行、离线仪表板和证据趋势。
- 静态影响分析、17 个可选算子、多组矩阵、预算组合与归档门禁。
- 行为分簇、有界反例、在线调度、测试贡献和多策略回放。

### 修正与兼容性

- CLI 帮助展示全部 15 个命令，端到端测试从项目元数据核对版本。同步刷新强弱报告与演示步骤。
- 本次主版本号代表第二代产品。保留默认算子目录 1.1 与 check JSON 1.0。工具版本参与 stable_hash，升级后需重新建立哈希基准。

[发布与安装](docs/releases/v2.0.0.md) · [完整差异](https://github.com/KlldYKG/mutagate/compare/v1.1.0...v2.0.0)

## [1.1.0] - 2026-12-19

面向五人团队“每人拥有充足核心代码”的向后兼容扩展发布（ADR-003）。

### Added

- **新算子 `INPLACE_SWAP`**：`+=` ↔ `-=`、`*=` ↔ `/=`，仅作用于 `AugAssign.operator`；算子目录升至 `v1.1`（7 个算子），`list-operators` 输出 `Operator catalog v1.1 (7 operators)`；新增 `fixtures/weak/INPLACE_SWAP` 与 `fixtures/strong/INPLACE_SWAP` 两对夹具，夹具矩阵扩为 **14 对（7 弱 + 7 强，70 个文件）**，既有 12 对夹具逐字节不变。
- **并行执行**：`runner/scheduler.py` 的 `run_mutants(executor, candidates, jobs=N)` 使用线程池并行执行独立副本中的变异体；结果顺序与 `stable_hash` 对任意 `jobs` 保持一致；worker 未预期异常转为该变异体 `ERROR`。新增配置键 `jobs`（默认 1）与 CLI `--jobs N`。
- **Markdown 报告**：`report/markdown.py` 渲染 GitHub 风格 Markdown（结论、汇总表、证据缺口/不完整表、全部变异体表、复现命令、判读说明），表格单元格转义 `|` 与换行；`check --format markdown` 可用。
- **证据历史与对比**：新增 `history.py`（`RunSummary`、`VerdictChange`、`Comparison`、汇总/解析/对比/终端与 JSON 渲染）与 `store.fetch_runs()`；新增子命令：
  - `mutagate history --db PATH [--format terminal|json] [--limit N]`
  - `mutagate compare --db PATH --before SELECTOR --after SELECTOR [--format terminal|json]`
  支持完整 `run_id` 或 `stable_hash` 前缀（≥4 位，匹配多次取最新）；输出 `new_gaps`、`resolved_gaps`、`new_incomplete`、`resolved_incomplete`、`verdict_changes`、趋势（`improved/regressed/mixed/unchanged`）。
- **ADR-003**：记录 v1.1 扩展决策、兼容性与五人核心代码均衡分工。
- **测试**：新增 `tests/test_history.py`，扩展 mutators/config/runner/report/cli/quality-gates/fixtures 测试；测试总数达到 **163**，覆盖 14 对夹具、并行 `--jobs` 哈希不变、Markdown 输出与转义、历史/对比端到端。

### Changed

- 包版本由 `1.0.0` 升至 `1.1.0`；`OPERATOR_CATALOG_VERSION` 由 `1.0` 升至 `1.1`；JSON 报告 `schema_version` 保持 `"1.0"` 不变。
- `stable_hash` 因 `tool_version` 与 `operator_catalog_version` 变化而与 v1.0.0 不同（预期行为）；示例报告与验证日志已按 v1.1.0 重新生成/实测。
- 文档同步至 v1.1：`README.md`、`docs/contracts.md`、`docs/operators.md`、`docs/REPRODUCE.md`、`docs/verification-log.md`、`examples/README.md`、`demo/DEMO_SCRIPT.md`、论文草稿与验证日志。
- 五人上传包重新划分为核心代码均衡版本：A 承担共享核心+diffscope；B 算子库（含 `INPLACE_SWAP`）；C 隔离执行+并行调度；D 报告渲染（含 Markdown）+ CLI；E 证据库（`mutant_evidence`）、报告确定性核心、证据历史对比 + 验证发布。
- 2026-12-21 合并后收尾：`report/html.py` 算子目录文案修正为“7 个算子”并重新生成 `examples/`（`stable_hash` 不变）；新增 `.gitattributes` 强制 LF 行尾以保证 Windows 下夹具 SHA 与示例哈希可复现；`scripts/contribution_stats.py` 与测试改为真实成员归属；成员信息与 GitHub Actions 链接同步到 README、论文、贡献统计与验证日志。

### Notes

- 本地实测（2026-12-19，Windows，Python 3.13.14）：`pytest` **163 passed**，`ruff check .` 通过，14 对夹具全部符合红线，示例 `--check` 同步，`verify/acceptance.py` 见 `docs/verification-log.md`。
- GitHub 仓库已创建（<https://github.com/KlldYKG/mutagate>）；成员 A–E 以各自账号提交，PR #1–#4 已合并，GitHub Actions 在 PR #4 与 `main` push 上均成功（PR #4 1m 0s、`main` #2 59s、#3 52s，仅有 Node.js 20 弃用 warning）；成员信息、仓库 URL 与 CI 链接已回填；录屏、助教答复与论文提交格式仍保留 `【待填：…】`。

## [1.0.0] - 2026-12-18

首个正式发布（课程大作业提交版本，tag `v1.0.0`）。项目原定名 PatchProof，因 PyPI/GitHub 重名按 ADR-001 启用备用名 **Mutagate**。

### Added

- **契约与设计**：冻结 `docs/contracts.md` v1.0、`docs/operators.md`、ADR-000（项目章程）、ADR-001（名称回退）、ADR-002（契约与算子目录冻结）。
- **CLI**：`mutagate check`（`--repo`、`--base`、`--head`、`--test-cmd`、`--timeout`、`--max-mutants`、`--seed`、`--format terminal|json|html`、`--output`、`--db`、`--advisory`、`--config`）、`mutagate list-operators`、`mutagate --version`（版本读自已安装包元数据）；`python -m mutagate` 等价入口。
- **变更定位（`diffscope/`）**：只读 Git 校验、`git archive` 只读快照导出（拒绝绝对路径与 `..`，跳过符号链接）、`--unified=0 --no-renames` 新侧改动行映射、测试/配置/硬排除路径过滤。
- **算子目录 v1（`mutators/`）**：6 个 `libcst` 无损单点算子 `CMP_SWAP`、`BOOL_FLIP`、`BOOLOP_SWAP`、`ARITH_SWAP`、`COND_NEGATE`、`RETURN_NONE`；函数/类主体作用域与改动行判定；稳定 ID `<OP>@<relpath>:<line>:<col>#<8 hex>`；稳定排序与种子绑定 SHA-256 确定性抽样；改写后可重新解析校验。
- **隔离执行（`runner/`）**：未变异副本基线门（失败退出 `2` 且不生成任何变异体/报告/DB）；每个变异体独立临时副本、单文件单点改写；超时强杀进程树（POSIX 进程组 / Windows `taskkill /F /T`）；`PYTHONDONTWRITEBYTECODE=1`；判定 `SURVIVED`/`KILLED`/`TIMEOUT`/`ERROR`。
- **报告与确定性（`report/`）**：`summary`/`conclusion`、`stable_hash`（排除耗时/时间戳/基线/`reason`/`advisory` 等）、terminal 报告、JSON 报告（`schema_version: "1.0"`）、单文件离线 HTML 报告（内联 CSS 与 SVG，零脚本、零外部资源，HTML 转义）。
- **变异体证据模型**：`src/mutagate/models.py` 的数据类 `MutantEvidence` 与 SQLite `evidence.db` 的 `mutant_evidence` 表字段一一对应（13 列，含契约要求的 10 列）；`--db` 时追加写入，同一运行共享 `run_id`、`created_at`、`stable_hash`。
- **配置**：`mutagate.toml` 根表 7 个键（`test_cmd`、`include`、`exclude`、`timeout_sec`、`max_mutants`、`seed`、`ignore_operators`）；非法 TOML/未知键/类型错误/越界/未知算子一律退出 `2`；CLI 显式参数优先，`--config` 替代自动发现。
- **夹具与验证**：12 对夹具（6 算子 × 弱/强）位于 `fixtures/{weak,strong}/<OPERATOR_ID>/`；`scripts/build_fixtures.py`（含 `--check`）；`verify/fixture_repo.py` 确定性两提交仓库；端到端测试精确断言弱夹具 `SURVIVED` 与强夹具全 `KILLED`。
- **质量门禁测试**：基线失败→`2` 无产物、源仓库隔离、超时强杀（含孙进程标记检查）、两次运行 `stable_hash` 一致、`--advisory` 不改变证据且不掩盖 `2`、配置非法→`2`、配置优先级与 `ignore_operators`、抽样规则、`mutant_evidence` 入库/读取/追加往返、无变异体 `NO_MUTANTS`、输出/DB 失败→`2`、HTML 离线与转义。
- **真实示例**：`examples/weak_cmp_swap.{json,html}`（弱夹具 `SURVIVED`，退出 `1`）与 `examples/strong_boolop_swap.{json,html}`（强夹具 `KILLED`，退出 `0`），由 `scripts/generate_examples.py` 真实调用 CLI 生成并可 `--check`。
- **协作与文档**：`README.md`、`CONTRIBUTING.md`、`CODEOWNERS`（成员 A–E 账号占位）、`LICENSE`（MIT）、`ROADMAP.md`、`docs/REPRODUCE.md`、`docs/verification-log.md`、`docs/plan.md`、`docs/contributors.md`、`docs/ta-questions.md`、`demo/DEMO_SCRIPT.md`、`paper/Mutagate_大作业论文草稿.md`（组员信息占位）。
- **脚本与 CI**：`scripts/contribution_stats.py`（`git log --numstat` 按归属区域汇总；2026-12-21 起使用真实成员信息）、`scripts/generate_examples.py`（含 `--check`）、`verify/acceptance.py`；`.github/workflows/ci.yml`（ubuntu-latest × Python 3.11/3.12：夹具校验、`ruff check .`、`pytest -q`）、PR 与 Issue 模板。

### Changed

- 包版本由开发起点 `0.1.0` 升至正式发布 `1.0.0`；版本只在 `pyproject.toml` 与安装元数据中维护，CLI 读取元数据。
- 澄清 `RETURN_NONE` 跳过 `return None`（含括号包裹的 `None`），避免生成恒等变异体；同步更新 `docs/contracts.md`、`docs/operators.md` 与单测。
- 落盘前补充 `scripts/build_fixtures.py --check` 作为夹具漂移门禁，并纳入 CI 与验收。

### Notes

- 本地验证环境：Windows、Python 3.13.14、Git 2.55.0.windows.3；`pytest` 144 项通过，`ruff` 通过，12 对夹具全部符合红线。实际记录见 `docs/verification-log.md`。
- GitHub Actions 云端运行尚未发生（`UNTESTED`，`【待填：GitHub Actions 运行链接】`）；录屏备份、真实成员信息、GitHub 远端 URL、助教邮箱与论文提交格式均保留 `【待填：…】`。
- 已知局限：仅 Python；只变异改动行；不消除等价变异体；`KILLED` 可能由运行期异常导致；重命名按整文件新增处理；变异体顺序执行并复制整棵快照；非恶意代码沙箱。

## [0.1.0] - 2026-12-18

开发起点（未单独发布，仅作为版本历史记录）。

### Added

- 仓库初始化：`pyproject.toml`（`mutagate 0.1.0`，依赖 `libcst`、开发依赖 `pytest`/`ruff`）、包骨架、`README` 占位、`CONTRIBUTING.md`、`CODEOWNERS`（占位）、`LICENSE`、`CHANGELOG.md`、`ROADMAP.md`、`.gitignore`。
- ADR-000 项目章程（默认决定、环境检查、假设与待确认项）与 ADR-001 名称回退（`patchproof` 冲突，启用 `mutagate`）。
