# Mutagate（补丁证验）

## 第四轮 · 行为证据实验（未发布）

[复现实验](docs/round4/README.md) · [结果与反例](docs/round4/RESULTS.md) · 比较重复证据、边界输入、在线调度与测试组贡献。

## 第三轮扩展（未发布）

[运行实验与按模块阅读文档](docs/round3/README.md) · impact 定位依赖，extensions 列出 17 个扩展算子，matrix 执行多组测试，portfolio 选择预算内组合，archive 归档并检查退步。

## 第二轮扩展（未发布）

在原有 check 命令中按需添加下列参数。默认行为保持兼容。

| 模块 | 入口 | 验证重点 |
|---|---|---|
| [A 预览](docs/round2/A.md) | `--plan --patches` | 不执行测试即可检查差异 |
| [B 分层抽样](docs/round2/B.md) | `--strategy pair --only CMP_SWAP` | 固定种子复现候选 |
| [C 复测](docs/round2/C.md) | `--baseline-runs 2 --mutant-runs 2` | 分歧记录 ERROR |
| [D 离线审查](docs/round2/D.md) | `--format dashboard --output review.html` | 搜索、筛选、打印 |
| [E 历史门禁](docs/round2/E.md) | `mutagate trend --db evidence.db` | 区分退步和新增存活 |

下文及原实验报告记录 v1.1.0，扩展以本节和分模块文档为准。

> 补丁级定向变异证据门禁：给定 Git 仓库的 `base..head` 变更，只对改动涉及的 Python 代码生成定向变异体，在隔离快照中运行既有测试，输出“哪些改动被测试杀死（KILLED）、哪些存活（SURVIVED，即证据缺口）”的离线证据报告。

> **名称说明**：项目原名 PatchProof（补丁证验）。2026-12-18 开工查重发现 PyPI 已存在 `patchproof 0.1.0`，GitHub 也有多个同名/近名项目；按 ADR-000 预设规则启用备用名 **Mutagate**（发行包、导入包与 CLI 均为 `mutagate`）。工作区目录 `patchproof/` 仅为本次任务容器，仓库内代码、配置与命令统一使用 `mutagate`。完整查重证据与决策见 [ADR-001](docs/decisions/001-name-fallback.md)。当前版本 **1.1.0**（v1.0.0 保留为历史 tag；v1.1.0 为按 ADR-003 的向后兼容扩展）。

## 1. 它解决什么问题

“测试全绿”只能证明测试**这次通过了**，不能证明测试**能发现这次改动被改坏**。

Mutagate 把这个问题变成一个可执行的实验：

1. 导出 `head` 的只读快照，在未变异副本上运行测试（基线门；不通过就直接退出 `2`）。
2. 用 `git diff` 找出 `base..head` 在 Python 文件中的改动行，再用 `libcst` 定位位于函数/类主体内、与改动行相交的可变异位点。
3. 每个变异体只改一处（例如把 `>=` 改成 `>`、把 `and` 改成 `or`、把 `return name` 改成 `return None`、把 `+=` 改成 `-=`），在独立临时副本里运行测试命令；可用 `--jobs N` 并行，但报告顺序与 `stable_hash` 不变。
4. 测试仍以 `0` 退出：`SURVIVED`——这是一个**证据缺口**；测试以非 `0` 退出：`KILLED`——测试至少能察觉这处改动；超时：`TIMEOUT`；工具失败：`ERROR`。
5. 输出终端 / JSON / 单文件离线 HTML / GitHub 风格 Markdown 报告，可选写入 SQLite 证据库 `evidence.db` 的 `mutant_evidence` 表，并用 `history` / `compare` 查看历史或对比两次运行的缺口变化。

方法论来自团队软件知识周报第 012 期《从测试通过到证据成立》与第 015 期《从改对一处到守住全部》（参考文件：`软件知识周报_2026-12-14.html`，第 016 期）。本项目是全新仓库、全新代码，与旧项目 AgentSentry 及其“配置安全审计”题材彻底解耦，不复用任何旧代码、规则或语料。

### 与既有工具的关系（诚实声明）

- 全仓变异测试工具（如 **mutmut**、**cosmic-ray**）对整个代码库生成变异体，覆盖更广，但运行成本高。
- Mutagate 只做**补丁级**、**证据卡式**、**快速门禁**：只变异本次改动行相交的位点，回答“这次改动的测试是否守得住这次改动”。它与全仓变异工具**互补**，不宣称“首创”或“唯一”。
- GitHub 上存在同名项目（如 `keyboardsamurai/mutagate`，JavaScript 的 AI 编码代理变异门）以及原名 PatchProof 的多个项目；本项目是独立的 Python 课程项目，不复用其代码。

### 主要使用场景

- 提 PR 前自查：本次改动是否有测试能在代码出错时失败。
- 评审者评估测试补丁是否真的守住了改动；Markdown 报告可直接贴到 PR 评论。
- CI 提示性门禁（`--advisory` 不阻断构建，但报告完整）；并行 `--jobs` 缩短等待。
- 用 `history` / `compare` 结合证据库（`mutant_evidence` 表）对比补测前后的证据缺口。
- 变异测试教学：用小而确定的证据理解“测试通过 ≠ 测试能发现缺陷”。

### 明确不做（非目标）

- 不做全仓/全量变异测试；不自动生成或修复测试。
- 不接 LLM、不调用网络、不上传源码或报告、不接云服务。
- 不支持 Python 以外语言；不承诺消除等价变异体；SURVIVED 永远需要人工复核。
- 不是恶意代码沙箱：隔离是文件级临时副本 + 进程树清理，不是容器或权限隔离。

## 2. 安装

要求：Python ≥ 3.11、pip、Git（命令行可用）。运行依赖只有 `libcst` 与 Python 标准库；开发/测试依赖为 `pytest`、`ruff`。

```bash
python -m pip install -e ".[dev]"
python -m mutagate --version   # 期望：mutagate 1.1.0
```

> `pip` 若提示脚本目录不在 `PATH`，可用 `python -m mutagate ...` 等价调用；或把 Python 的 `Scripts` 目录加入 `PATH` 后直接运行 `mutagate ...`。
> 若 `pip install libcst`（或 `pytest`/`ruff`）失败，请停下排查环境，不要改用其他库静默重写方案（ADR-000 第 3.7 条）。

## 3. 30 秒演示

最省事的方式：一键构建确定性临时仓库、真实调用 CLI 并生成示例报告：

```bash
python scripts/generate_examples.py
```

产物在 [`examples/`](examples/)：

| 示例 | 夹具 | 真实退出码 | 结论 | 关键证据 |
|---|---|---:|---|---|
| [weak_cmp_swap.html](examples/weak_cmp_swap.html) / [.json](examples/weak_cmp_swap.json) | `fixtures/weak/CMP_SWAP` | `1` | `FAIL` | `CMP_SWAP@app.py:2:19#f8683f9a` 为 `SURVIVED` |
| [strong_boolop_swap.html](examples/strong_boolop_swap.html) / [.json](examples/strong_boolop_swap.json) | `fixtures/strong/BOOLOP_SWAP` | `0` | `PASS` | `BOOLOP_SWAP@app.py:2:26#e7a74091` 为 `KILLED` |

也可以直接对弱夹具跑一次 CLI（Bash；PowerShell 可把命令拆成多行分别执行）：

```bash
DEMO_DIR=$(mktemp -d)
python verify/fixture_repo.py fixtures/weak/CMP_SWAP "$DEMO_DIR/weak"
python -m mutagate check \
  --repo "$DEMO_DIR/weak" \
  --base "$(git -C "$DEMO_DIR/weak" rev-parse HEAD~1)" \
  --head "$(git -C "$DEMO_DIR/weak" rev-parse HEAD)"
```

真实输出（关键行，耗时随机器/负载变化）：

```text
Mutagate 1.1.0 — 补丁测试证据报告
Test: {python} -m pytest -q
Baseline: PASS (exit 0, ... ms)
变异体（1）:
  [SURVIVED] CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  (... ms)
证据缺口（1）:
  - CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  [SURVIVED]
结论: FAIL — 存在 1 个存活变异体（证据缺口）；SURVIVED 不必然等于缺陷，但必须人工复核。
Stable hash: d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5
```

弱夹具中，head 把 `age > 18` 改成 `age >= 18`，测试只验证 20 岁可通过；Mutagate 把 `>=` 改回 `>`，测试仍然通过，于是报告退出码 `1` 并指出缺口。对应的强夹具补齐了 18/17 边界断言，同一处变异被杀死，退出码 `0`。

## 4. CLI 参考

```text
mutagate check --repo <PATH> --base <REF> --head <REF>
               [--test-cmd "<CMD>"] [--timeout <SEC>] [--max-mutants <N>]
               [--seed <INT>] [--jobs <N>]
               [--format terminal|json|html|markdown] [--output <FILE>]
               [--db <PATH>] [--advisory] [--config <PATH>]

mutagate history --db <PATH> [--format terminal|json] [--limit <N>]
mutagate compare --db <PATH> --before <SELECTOR> --after <SELECTOR>
                 [--format terminal|json]
mutagate list-operators
mutagate --version
```

- `check` 选项、默认值、优先级与路径过滤规则以 [`docs/contracts.md`](docs/contracts.md) 为单一事实来源。
- 默认：`--timeout 120`、`--max-mutants 50`、`--seed 0`、`--jobs 1`、`--format terminal`、测试命令 `{python} -m pytest -q`（`{python}` 替换为当前解释器）。
- `--jobs N`：并行执行变异体的工作线程数（默认 1）；每个变异体仍用独立临时副本，结果顺序与 `stable_hash` 对任意 `N` 一致；未预期 worker 异常转为该变异体 `ERROR`。
- 报告优先写到 `--output <FILE>`（UTF-8），省略时写到标准输出；`--db PATH` 时写入 SQLite 证据库的 `mutant_evidence` 表。
- `history`：按写入顺序查看 `mutant_evidence` 表中每次运行的摘要与证据缺口（`--limit N` 只看最近 N 次）；`compare`：对比两次运行，列出 `new_gaps`、`resolved_gaps`、`new_incomplete`、`resolved_incomplete`、`verdict_changes` 与趋势（`improved/regressed/mixed/unchanged`）。`SELECTOR` 支持完整 `run_id` 或 `stable_hash` 前缀（≥4 位，匹配多次取最新）。
- `list-operators` 列出 7 个算子；`--version` 从已安装包元数据读取版本（`mutagate 1.1.0`）。

### 4.1 历史与对比示例

```bash
# 两次运行都写入同一个 evidence.db（例如补测试前 / 补测试后）
mutagate history --db evidence.db --format json
mutagate compare --db evidence.db --before <run_id 或 stable_hash 前缀> --after <...>
```

`compare` 的 `trend` 规则：`regressed = new_gaps 或 new_incomplete 非空`，`improved = resolved_gaps 或 resolved_incomplete 非空`；两者兼有为 `mixed`，都为空为 `unchanged`。`history`/`compare` 正常退出 `0`，数据库/选择器错误退出 `2`，不改变 `check` 的 0/1/2 语义。

## 5. 退出码与 `--advisory`

| 退出码 | 条件 |
|---|---|
| `0` | 基线通过，且所有选中的变异体均为 `KILLED`；或基线通过且选中变异体为 0 个（`NO_MUTANTS`，报告明确提示“未形成测试有效性证据”） |
| `1` | 基线通过，但至少 1 个 `SURVIVED`，或至少 1 个 `TIMEOUT` / `ERROR`（证据不完整） |
| `2` | 用法/参数/配置/环境错误，仓库或 ref 无效，分析失败，**基线测试未通过**，或报告/数据库写入失败；`history`/`compare` 的数据库/选择器错误同样为 `2` |

- `--advisory`：除 `2` 外一律返回 `0`（0/1 都映射为 0）；报告仍完整输出，`conclusion` 与 `advisory: true` 如实记录。`2` 永远不会被 `--advisory` 掩盖。
- **错误绝不等同于安全**：基线未通过时直接退出 `2`，输出“基线测试未通过，不进行测试有效性评估”，不生成任何变异体、报告或数据库。

## 6. 判定语义

| 测试命令结果 | 判定 | 说明 |
|---|---|---|
| 退出码 `0` | `SURVIVED` | 证据缺口：代码被改坏，测试仍通过 |
| 退出码非 `0` | `KILLED` | 测试捕获：包括断言失败与运行期异常（如除零、索引越界） |
| 超过单变异体超时 | `TIMEOUT` | 强杀整个进程树，证据不完整 |
| 快照/应用变异/启动失败 | `ERROR` | 工具自身失败，证据不完整 |

- `KILLED` 证明“测试能察觉这处改动”，**不保证断言写得精确**（运行期异常也会让测试命令非 0 退出）。
- `SURVIVED` **不必然等于缺陷**：可能是等价变异体、死代码或测试盲区，但它是明确的证据缺口，必须人工复核。
- `score = killed / total`（四舍五入 4 位小数）；`total = 0` 时定义为 `0.0`，不把“没有证据”显示成 100%。

## 7. 配置 `mutagate.toml`

自动发现 `<repo>/mutagate.toml`；也可用 `--config <PATH>` 显式指定（显式指定时不再读取仓库自动发现文件）。键位于 TOML 根表，**未知键、类型错误、越界、未知算子 ID 一律退出 `2`**：

```toml
test_cmd = "{python} -m pytest -q"
include = ["src"]            # 可选：限定参与变异的路径（glob 或目录前缀）
exclude = ["src/gen"]        # 可选：额外排除路径
timeout_sec = 120            # 整数 >= 1
max_mutants = 50             # 整数 >= 1
seed = 0                     # 整数，可为负
jobs = 1                     # 整数 >= 1；并行工作数，不影响顺序与 stable_hash
ignore_operators = []        # 仅可填 v1.1 的 7 个算子 ID
```

`tests/`、`test_*.py`、`*_test.py`、`conftest.py`、非 `.py` 文件以及 `.venv`、`build` 等目录始终排除，`include` 不能重新包含它们。同名参数优先级：**CLI 显式参数 > 配置文件 > 默认值**。

## 8. 算子目录 v1.1（7 个算子，14 对夹具）

| 算子 ID | 变换（每次只改一处） |
|---|---|
| `CMP_SWAP` | `==` ↔ `!=`，`<` ↔ `<=`，`>` ↔ `>=`（逐个比较运算符替换） |
| `BOOL_FLIP` | `True` ↔ `False` |
| `BOOLOP_SWAP` | `and` ↔ `or` |
| `ARITH_SWAP` | `+` ↔ `-`，`*` ↔ `/`（仅二元算术） |
| `COND_NEGATE` | `if`/`elif`/`while`/`assert` 的条件 `cond` → `not (cond)` |
| `RETURN_NONE` | `return <expr>` → `return None`（跳过裸 `return` 与 `return None`） |
| `INPLACE_SWAP`（v1.1 新增） | `+=` ↔ `-=`，`*=` ↔ `/=`（仅 `AugAssign` 增强赋值） |

只变异位于函数/类**主体**内、与 head 侧改动行相交的位点；模块顶层、装饰器、参数默认值、类基类等不在作用域内。算子细节、边界与示例见 [`docs/operators.md`](docs/operators.md)。新增或修改算子必须先写 ADR（v1.1 新增 `INPLACE_SWAP` 见 ADR-003）。

稳定 ID 格式：`<OPERATOR_ID>@<相对路径>:<行>:<列>#<8位哈希>`，哈希材质为 `operator_id|relpath|line|col|occurrence_index` 的 SHA-256 前 8 位；行、列从 1 起，路径为仓库相对 POSIX 路径。超过 `--max-mutants` 时按 `sha256("<seed>|<mutant_id>")` 排序取前 `max_mutants` 个，再恢复 `(file, line, col, operator_id, occurrence_index)` 稳定顺序（契约 §5.3）。

## 9. 报告与确定性

### 9.1 四种格式

- **terminal**：标题、短 SHA、测试命令、基线、抽样、每个变异体（ID、判定、位置、算子、前后短表达式、耗时、原因）、证据缺口列表、证据不完整列表、汇总、结论行、`stable_hash`。
- **json**：`schema_version: "1.0"`；含 `tool_version`、`operator_catalog_version`（`1.1`）、`base_sha`、`head_sha`、`test_cmd`、`baseline`、`sampling`、`mutants[]`（`id,file,line,col,operator_id,original,mutated,verdict,duration_ms,reason`）、`summary`（`total,killed,survived,timeout,error,score`）、`conclusion`、`advisory`、`stable_hash`。完整 schema 见契约 §8.2 与 [`examples/weak_cmp_swap.json`](examples/weak_cmp_swap.json)。
- **html**：单个自包含 UTF-8 文件，内联 CSS 与 SVG，**无脚本、无外部资源/CDN/远程链接**；展示结论、分布环图、证据缺口表、全部变异体表、运行上下文、复现命令（`--repo .`）与判读说明。见 [`examples/weak_cmp_swap.html`](examples/weak_cmp_swap.html)。
- **markdown**（v1.1 新增）：GitHub 风格 Markdown；含结论、汇总表、证据缺口/不完整表、全部变异体表、复现命令与判读说明；表格单元格转义 `|` 与换行，可直接贴 PR 评论或文档。

报告路径一律为仓库相对 POSIX 路径，不含源仓库/临时目录绝对路径；不输出大段源码与完整测试日志，只展示变异前后的短表达式（压缩空白，最长 80 字符）与规范原因文案。

### 9.2 `stable_hash`

对以下对象做规范化 JSON（`ensure_ascii=False, sort_keys=True, separators=(",", ":")`）后求 SHA-256：

- `tool_version`、`base_sha`、`head_sha`、`test_cmd`、`operator_catalog_version`；
- `mutants`：按 `id` 字典序排序，每条只取 `id, file, line, col, operator_id, original, mutated, verdict`；
- `summary`：`total, killed, survived, timeout, error, score`。

**不包含**耗时、时间戳、基线耗时、抽样信息、`jobs`、`reason`、`conclusion`、`advisory`、`run_id`、`created_at`。同一仓库、同一 `base`/`head`、同一配置与工具版本下重复运行，`stable_hash` 必须一致；`--jobs 1` 与 `--jobs N` 的 `stable_hash` 也一致。`advisory` 只影响退出码，不改变 `stable_hash`；改变 `--seed`、`--max-mutants`、`--test-cmd`、配置、工具版本或算子目录版本会改变证据，也会改变哈希（v1.1.0 因版本与目录版本变化，哈希与 v1.0.0 不同属预期）。

## 10. 变异体证据模型：数据类 `MutantEvidence`、SQLite 表 `mutant_evidence` 与历史对比

Mutagate 将每条变异体证据建模为一个不可变数据类 `MutantEvidence`，并同步写入 SQLite 证据库的 `mutant_evidence` 表；两处字段一一对应、顺序一致：

1. **数据类**：`src/mutagate/models.py` 中的 `MutantEvidence`（不可变 dataclass），表示一条变异体证据记录。字段：`run_id, mutant_id, file, line, col, operator_id, original, mutated, verdict, duration_ms, reason, created_at, stable_hash`。
2. **SQLite 表**：`--db <PATH>` 指定的证据库（约定文件名 `evidence.db`）中的事实表 `mutant_evidence`：13 列与数据类一一对应，含契约要求的 10 个必备列；本次运行每个选中的变异体写一行；同一运行的 `run_id`（UUID4 hex 32 位）、`created_at`（UTC `YYYY-MM-DDTHH:MM:SSZ`）、`stable_hash` 相同；证据库为追加式，保留历史运行记录。`total = 0` 时仍创建库与表但写 0 行。

`mutagate history --db evidence.db` 与 `mutagate compare --db evidence.db ...` 直接读取该表，分别提供历史运行摘要与两次运行的证据缺口变化（见 §4.1、契约 §9.1）。`mutant_evidence` 表由 `src/mutagate/store.py` 读写，历史/对比核心逻辑在 `src/mutagate/history.py`。测试覆盖建表、字段往返、CLI 入库与追加、历史顺序、运行解析、对比分类与趋势。

## 11. 隐私、安全边界与已知局限

**隐私与安全边界**

- 工具代码不导入也不调用任何网络库；零网络请求、零遥测、零上传。
- 只对源仓库执行只读 Git 命令（`rev-parse`、`archive`、`diff`），**不修改源仓库工作区、索引、引用或 HEAD**；测试验证了运行前后 `git status` 干净、文件哈希不变。
- 基线与每个变异体在独立临时副本中运行，单变异体只替换一个文件的一处；`--jobs > 1` 时各 worker 使用各自独立副本，不共享可变状态；设置 `PYTHONDONTWRITEBYTECODE=1` 防止旧 `.pyc` 污染。
- 报告不输出完整源码与环境变量；证据只写到用户显式指定的 `--db` 路径。
- **信任边界**：`--test-cmd` 与配置文件里的命令由用户提供并以 shell 执行，等同于用户本地运行任意脚本；被检测试代码本身也会在本地执行。Mutagate 不是恶意代码沙箱。

**已知局限**

- 只支持 Python（UTF-8 源码）；只变异改动行相交的位点，未改动行的弱测试不在本次证据范围内。
- 语法层算子无法判断等价变异体（例如 `fee=0` 时 `+=` 与 `-=` 等价）；`RETURN_NONE` 已跳过 `return None`，但无法覆盖所有等价情形；SURVIVED 需要人工复核。
- `KILLED` 不区分断言失败与运行期异常；超时/错误属于证据不完整。
- 重命名不做相似性检测（`--no-renames`）：重命名文件按整文件新增处理（全部行视为改动行），是偏保守的过近似。
- 并行 `--jobs` 只并行变异体执行，基线仍单次顺序运行；每个变异体仍复制整棵快照，超大仓库或依赖安装耗时长的项目成本较高。
- `history` / `compare` 依赖 `mutant_evidence` 表；零变异体运行在表中无行，无法从历史还原；`compare` 的哈希前缀在多次匹配时取写入顺序最新的一次。
- GitHub 远端仓库已创建：<https://github.com/KlldYKG/mutagate>（成员 A 的账号 `KlldYKG`；PyPI 查询时 `mutagate` 未被占用，见 ADR-001）。
- CI 工作流（ubuntu-latest × Python 3.11/3.12：夹具校验、`ruff check .`、`pytest -q`）已在 GitHub Actions 实际运行并通过（PR #4 1m 2s：<https://github.com/KlldYKG/mutagate/actions/runs/51772808175>；`main` push 55s：<https://github.com/KlldYKG/mutagate/actions/runs/51773333381>；文档修复提交 51s：<https://github.com/KlldYKG/mutagate/actions/runs/51775072989>；全部运行见 <https://github.com/KlldYKG/mutagate/actions>）。本地验证环境为 Windows + Python 3.13.14（`verify/acceptance.py` 7/7、163 passed）。

## 12. 质量门禁与当前验证状态

```bash
python -m pip install -e ".[dev]"
python -m mutagate --help
python scripts/build_fixtures.py --check
python -m ruff check .
python -m pytest -q
python scripts/generate_examples.py --check
python verify/acceptance.py        # 一键跑完上述门禁并汇总
```

本地实测（2026-12-19，Windows，Python 3.13.14，Mutagate 1.1.0）：

- `python -m ruff check .` → `All checks passed!`
- `python scripts/build_fixtures.py --check` → `fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files`
- `python -m pytest -q` → `163 passed`（约 3 分 45 秒；详见 [`docs/verification-log.md`](docs/verification-log.md)）
- 14 对夹具：7 个弱夹具退出 `1` 且精确命中预期 `SURVIVED`；7 个强夹具退出 `0` 且全部 `KILLED`。
- 质量门禁覆盖：基线失败→`2` 且无变异体/报告/DB、源仓库隔离、超时强杀判 `TIMEOUT`、两次运行 `stable_hash` 一致、`--jobs 1` 与 `--jobs N` 的 `stable_hash` 一致、`--advisory` 不掩盖 `2`、配置非法→`2`、`mutant_evidence` 入库与字段往返、`history`/`compare` 历史与对比、`--format markdown`、Markdown 表格转义、`list-operators` 列出 7 个算子。

## 13. 仓库结构

```text
patchproof/                         # 工作区容器目录（发行名与包名为 mutagate）
├─ pyproject.toml  README.md  CONTRIBUTING.md  CODEOWNERS  LICENSE
├─ CHANGELOG.md  ROADMAP.md  .gitignore
├─ src/mutagate/
│  ├─ __init__.py  __main__.py  _version.py  cli.py  engine.py
│  ├─ models.py  config.py  store.py  history.py
│  ├─ diffscope/   # 只读 Git、快照、diff 改动行、路径过滤
│  ├─ mutators/    # 算子目录 v1.1（7 个算子）、libcst 位点收集与单点改写、确定性抽样
│  ├─ runner/      # 隔离副本、基线门、超时强杀进程树、并行调度、判定
│  └─ report/      # summary/conclusion、stable_hash、terminal/JSON/HTML/Markdown
├─ fixtures/{weak,strong}/<OPERATOR_ID>/{base,head,expected.yaml}  # 14 对 / 70 文件
├─ tests/                         # 单测、14 对夹具端到端、质量门禁、历史对比
├─ verify/                        # fixture_repo.py、acceptance.py
├─ scripts/                       # build_fixtures.py、generate_examples.py、contribution_stats.py
├─ docs/                          # contracts、operators、REPRODUCE、verification-log、plan 等
│  └─ decisions/                  # ADR-000/001/002/003
├─ paper/Mutagate_大作业论文草稿.md
├─ demo/DEMO_SCRIPT.md            # 5–8 分钟演示脚本
├─ examples/                      # 真实 CLI 生成的 JSON/HTML 报告样例
└─ .github/                       # workflows/ci.yml、PR 与 Issue 模板
```

## 14. 文档索引

- [docs/contracts.md](docs/contracts.md)：契约 v1.1（CLI、配置、流程、7 个算子、判定、退出码、JSON/Markdown/HTML、`MutantEvidence`/`mutant_evidence`、历史对比、确定性、夹具红线）
- [docs/operators.md](docs/operators.md)：算子目录 v1.1 细节、边界与新增流程
- [docs/REPRODUCE.md](docs/REPRODUCE.md)：从零安装、复现测试/夹具/示例/演示
- [docs/verification-log.md](docs/verification-log.md)：v1.1.0 实际运行记录（命令、退出码、关键输出、14 对夹具矩阵）
- [docs/plan.md](docs/plan.md)：成员 A–E 与里程碑 M0–M6 的任务/Issue 清单
- [docs/contributors.md](docs/contributors.md)：成员占位、分工与贡献统计说明
- [docs/ta-questions.md](docs/ta-questions.md)：向助教确认的 3 个非阻塞问题
- [docs/decisions/000-project-charter.md](docs/decisions/000-project-charter.md)、[001-name-fallback.md](docs/decisions/001-name-fallback.md)、[002-contract-freeze.md](docs/decisions/002-contract-freeze.md)、[003-v1.1-expansion.md](docs/decisions/003-v1.1-expansion.md)
- [demo/DEMO_SCRIPT.md](demo/DEMO_SCRIPT.md)：5–8 分钟演示脚本与录屏备份清单
- [paper/Mutagate_大作业论文草稿.md](paper/Mutagate_大作业论文草稿.md)：毕业设计结构 Markdown 论文草稿
- [CONTRIBUTING.md](CONTRIBUTING.md)、[CHANGELOG.md](CHANGELOG.md)、[ROADMAP.md](ROADMAP.md)、[examples/README.md](examples/README.md)

## 15. 团队分工与组员信息

每组不超过 5 人；成员 A 默认兼组长。真实姓名、学号、GitHub 账号已登记并与 `docs/contributors.md`、`CODEOWNERS`、论文封面与附录同步（仓库：<https://github.com/KlldYKG/mutagate>）：

| 成员 | 姓名 / 学号 / GitHub 账号 | 负责模块 | 论文分工 |
|---|---|---|---|
| 成员 A（默认组长） | `于凯歌 / 20242081467` / `KlldYKG` | `diffscope/`、`engine.py`、`models.py`、`config.py`、项目协调 | 第 1–2 章 |
| 成员 B | `边傲然 / 20242081646` / `KLLDzs` | `mutators/`（含 `INPLACE_SWAP`） | 第 3 章 |
| 成员 C | `曾彦瑾 / 20242081483` / `Holy-Vivian` | `runner/`（含 `scheduler.py`） | 第 4 章 |
| 成员 D | `黄天恩 / 20232241039` / `tteok11` | `report/`（HTML/JSON/终端/Markdown 渲染）、`cli.py` | 第 5 章 |
| 成员 E | `梁贺铭 / 20242081280` / `klldlhm` | `store.py`、`report/core.py`、`history.py`、`verify/`、`fixtures/`、`tests/`、CI、`docs/`、发布 | 第 6–7 章 |

**其他待填项**：演示录屏备份 `【待填：录屏文件路径/链接】`；助教邮箱 `【待填：助教邮箱】`；论文模板/页数/电子版命名/纸质提交地点 `【待填：…】`。

## 16. License

[MIT](LICENSE) © 2026 Mutagate Course Project Contributors
