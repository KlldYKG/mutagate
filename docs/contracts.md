# Mutagate 2.0.0 契约索引

| 版本维度 | 本次取值 | 约束 |
|---|---|---|
| 工具 | 2.0.0 | 由安装元数据读取，参与 stable_hash |
| check JSON | 1.0 | 旧字段与判定继续适用，示例见[新报告](../examples/weak_cmp_swap.json) |
| 默认算子 | 1.1 | 默认 7 条，扩展目录 1.1+extended.1 另含 17 条 |
| 多组实验 | matrix/1 | 使用独立矩阵与归档流程 |

## 新版增量

以[命令速查](CLI.md)和对应模块手册补充下方基础契约。check 另支持 dashboard、计划预览、分层抽样和复测。预览不经过测试基线。历史证据库与实验归档分开管理。对比 stable_hash 前先确认工具版本、算子目录、提交和测试命令一致。

以下保留 1.1 的基础规范与原始 JSON 示意。涉及新增参数、命令列表和实验判定时，以上述增量及各命令 --help 为准。

## 基础契约（v1.1）

- 契约版本：`1.1`
- 更新日期：2026-12-25（v1.0 冻结于 2026-12-18；v1.1 为向后兼容增量扩展）
- 适用版本：`mutagate 1.1.0`（历史版本 `1.0.0`；包版本从 `0.1.0` 起步，首个正式发布为 `1.0.0`）
- 决策记录：ADR-000（项目章程）、ADR-001（名称回退）、ADR-002（v1.0 契约与算子目录冻结）、ADR-003（v1.1 扩展：新算子、并行执行、Markdown 报告、证据历史对比）
- 说明：本文件是 CLI、配置、执行流程、算子、判定、退出码、报告与数据库的基础规范。任何字段、语义或算子变更须先新增 ADR，并同步修改本文件、`docs/operators.md` 与测试。

> 命名说明：项目原定名 PatchProof，因 PyPI/GitHub 重名按 ADR-001 启用备用名 **Mutagate**；发行包、导入包、CLI、配置文件与报告品牌均为 `mutagate`。本文件中的 `mutagate` 即原计划中的 `patchproof` 名称。

## 1. 定位与非目标

**一句话定位**：本地 CLI，给定 Git 仓库的 `base..head` 变更，只对改动涉及的 Python 代码生成定向变异体（每个变异体只改一处），在隔离快照中运行既有测试，输出“哪些改动被测试杀死（KILLED）、哪些存活（SURVIVED，即证据缺口）”的离线证据报告。

**主要场景**：

1. 提 PR 前自查：本次改动是否有测试能在代码出错时失败。
2. 评审者评估测试补丁是否真的守住了改动。
3. CI 提示性门禁（`--advisory` 不阻断构建，但报告完整）。
4. 变异测试教学：用小而确定的证据理解“测试通过 ≠ 测试能发现缺陷”。

**与既有工具的关系（诚实声明）**：全仓变异测试（mutmut、cosmic-ray 等）覆盖更广但成本更高；Mutagate 只做补丁级、证据卡式、快速门禁，与其互补，不宣称“首创”或“唯一”。

**明确不做**：

- 不做全仓/全量变异测试；
- 不自动生成或修复测试；
- 不接 LLM、不调用网络、不上传源码或报告、不接云服务；
- 不支持 Python 以外语言；
- 不承诺消除等价变异体（SURVIVED 必须人工复核）；
- 不提供安全沙箱：隔离是文件级临时副本 + 进程级清理，不是容器或权限隔离。

## 2. CLI 契约

### 2.1 命令

```text
mutagate check --repo <PATH> --base <REF> --head <REF>
               [--test-cmd "<CMD>"]
               [--timeout <SEC>]
               [--max-mutants <N>]
               [--seed <INT>]
               [--jobs <N>]
               [--format terminal|json|html|markdown]
               [--output <FILE>]
               [--db <PATH>]
               [--advisory]
               [--config <PATH>]

mutagate history --db <PATH> [--format terminal|json] [--limit <N>]
mutagate compare --db <PATH> --before <SELECTOR> --after <SELECTOR>
                 [--format terminal|json]
mutagate list-operators
mutagate --version
```

- `check`：
  - `--repo`：本地 Git 仓库路径（必填）。可为普通仓库或裸仓库；只执行只读 Git 命令。
  - `--base`、`--head`：可解析为 commit 的 Git ref（分支名、tag、SHA 等，必填）。解析后的完整 SHA 写入报告。
  - `--test-cmd`：测试命令字符串；默认 `{python} -m pytest -q`。`{python}` 会替换为当前解释器的可执行路径（必要时加 shell 引号）。命令经 shell 在每个隔离副本的根目录执行，环境继承当前进程并额外设置 `PYTHONDONTWRITEBYTECODE=1`。
  - `--timeout`：单次测试命令超时秒数（基线同样适用），整数 ≥ 1；默认 `120`。
  - `--max-mutants`：最多执行的变异体数量，整数 ≥ 1；默认 `50`。
  - `--seed`：抽样种子，整数（可为负）；默认 `0`。
  - `--jobs`：并行执行变异体的工作线程数，整数 ≥ 1；默认 `1`（顺序执行）。`jobs > 1` 时不改变候选顺序、报告顺序与 `stable_hash`；worker 未预期异常转为该变异体 `ERROR`（`unexpected runner error: <ExceptionType>`）。
  - `--format`：报告格式，`terminal`（默认）、`json`、`html`、`markdown`。
  - `--output`：报告写入文件（UTF-8）。省略时写到标准输出。
  - `--db`：SQLite 证据库路径。省略时不写数据库；指定时将本次运行的全部变异体证据写入 `mutant_evidence` 表（见 §8）。
  - `--advisory`：提示性门禁模式，只改变退出码（见 §6），不改变报告内容与判定。
  - `--config`：显式配置文件路径（TOML）。省略时自动发现被检仓库根目录的 `mutagate.toml`；不存在则使用默认配置。
- `history`：读取 `--db` 的 `mutant_evidence` 表，按写入顺序（早→晚）输出每次运行摘要（`run_id`、`created_at`、`stable_hash`、total/killed/survived/timeout/error/score、`SURVIVED` 缺口 ID 列表）；`--limit N`（整数 ≥ 1）只保留最近 N 次；`--format terminal|json`（默认 `terminal`）。零变异体运行在 `mutant_evidence` 表中无行，无法还原。正常退出 `0`，数据库/参数错误退出 `2`。
- `compare`：对比同一 `--db` 中两次运行；`SELECTOR` 为完整 `run_id`，或 `stable_hash` 前缀（至少 4 个字符；匹配多次时取写入顺序最新的一次）。按 `mutant_id` 输出 `new_mutants`、`removed_mutants`、`new_gaps`、`resolved_gaps`、`new_incomplete`、`resolved_incomplete`、`verdict_changes`、`same_stable_hash`、`regressed`、`improved`、`trend`（`improved`/`regressed`/`mixed`/`unchanged`）与前后运行摘要；`--format terminal|json`（默认 `terminal`）。正常退出 `0`，选择器/数据库错误退出 `2`。
- `list-operators`：按算子目录顺序输出每个算子的 ID、简述与示例（v1.1 为 7 个算子），退出码 `0`。
- `mutagate --version`：输出版本，格式 `mutagate <版本>`，版本从已安装包元数据（`importlib.metadata.version("mutagate")`）读取，单一口径。
- 参数解析失败、缺少必填参数、未知子命令等由 argparse 输出用法并以退出码 `2` 结束。

### 2.2 优先级

对于同名配置：**CLI 显式参数 > 配置文件 > 默认值**。`include`、`exclude`、`ignore_operators` 只能通过配置文件设置（无对应 CLI 参数）。

### 2.3 配置文件 `mutagate.toml`

- 查找顺序：`--config <PATH>`（必须存在且可读）→ `<repo>/mutagate.toml`（存在则读取）→ 默认值。
- 文件为 UTF-8 TOML，键位于根表（不放在 `[tool.mutagate]` 子表下）。支持以下键，**未知键视为非法配置**：

| 键 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `test_cmd` | string | `{python} -m pytest -q` | 去除首尾空白后非空 |
| `include` | array[string] | `[]` | 每项为非空字符串；空数组表示不限制（在硬排除之后） |
| `exclude` | array[string] | `[]` | 每项为非空字符串；与硬排除叠加 |
| `timeout_sec` | integer | `120` | ≥ 1；布尔值不算整数 |
| `max_mutants` | integer | `50` | ≥ 1；布尔值不算整数 |
| `seed` | integer | `0` | 任意整数；布尔值不算整数 |
| `jobs` | integer | `1` | ≥ 1；布尔值不算整数；控制变异体并行工作数，不影响顺序与 `stable_hash` |
| `ignore_operators` | array[string] | `[]` | 每项必须是算子目录 v1.1 中的 ID；重复项去重并保留首次出现顺序 |

- 任何非法情况（TOML 语法错误、文件不存在、未知键、类型错误、越界、未知算子 ID）一律输出错误到 stderr 并退出 `2`，不运行测试、不生成报告与数据库。

### 2.4 路径模式（`include` / `exclude`）

- 匹配对象是仓库相对的 POSIX 路径（`/` 分隔，不带前导 `./`）。
- 模式先做规范化：`\` 视为 `/`，去掉前导 `./` 与末尾 `/`。
- 若模式含通配符 `*`、`?` 或 `[`：使用 `fnmatch.fnmatchcase(relpath, pattern)`，其中 `*` 可匹配 `/`（例如 `src/*.py` 可匹配 `src/pkg/a.py`）。
- 若模式不含通配符：视为路径或目录前缀，`relpath == pattern` 或 `relpath.startswith(pattern + "/")` 均算匹配（例如 `include = ["src"]` 包含 `src/pkg/a.py`）。
- 硬排除（始终生效，`include` 不能重新包含）：
  - 非 `.py` 文件（后缀大小写敏感）；
  - 任一路径分量属于：`.git`、`.hg`、`.svn`、`.venv`、`venv`、`env`、`.tox`、`.nox`、`__pycache__`、`.pytest_cache`、`.mypy_cache`、`.ruff_cache`、`build`、`dist`、`node_modules`、`site-packages`、`tests`；
  - 文件名匹配 `test_*.py` 或 `*_test.py`，或文件名等于 `conftest.py`（测试基础设施，不作为变异目标）。
- 通过顺序：`.py` → 非硬排除 → 不在用户 `exclude` → 若 `include` 非空则命中至少一条 `include`。

## 3. 执行流程

1. **校验与解析**
   - 解析配置并与 CLI 覆盖合并；失败退出 `2`。
   - 校验 `--repo` 存在且 `git -C <repo> rev-parse --git-dir` 成功；解析 `base`、`head` 为完整 commit SHA（拒绝以 `-` 开头的 ref）。失败退出 `2`。
2. **导出只读快照**
   - 使用 `git archive --format=tar <head_sha>` 导出 `head` 的完整树到临时目录并安全解包（拒绝绝对路径与 `..`，跳过符号链接/设备等非普通文件）。
   - 快照不含 `.git`；不修改源仓库工作区、索引或引用。
3. **基线门**
   - 将快照复制到新的临时副本（忽略 `__pycache__`、`.pytest_cache`、`*.pyc` 等缓存），在副本根目录运行测试命令，超时为 `timeout_sec`。
   - **仅当测试命令退出码为 `0` 才继续**。否则立即退出 `2`，向 stderr 输出“基线测试未通过，不进行测试有效性评估”及退出码/超时说明；不生成变异体、不写报告文件、不写数据库。
4. **变更定位**
   - 用只读 `git diff` 取得 `base_sha..head_sha` 的新文件侧改动行：
     - 文件列表：`git diff --name-only -z --diff-filter=ACMR --no-renames <base> <head> -- '*.py'`；
     - 每个文件的行区间：`git diff --unified=0 --no-color --no-ext-diff --no-renames <base> <head> -- <path>` 的 hunk 头 `@@ -a,b +c,d @@`，新区间为 `[c, c+d-1]`（`d` 省略时为 1，`d=0` 的纯删除 hunk 忽略）。
   - 重命名不做相似性检测（`--no-renames`）：重命名后的文件按新增文件处理，全部行视为改动行；删除的文件没有新侧行，不参与。
   - 按 §2.4 过滤测试文件、非 `.py`、硬排除与配置模式。
   - 从 `head` 快照读取每个候选文件（UTF-8），用 `libcst` 解析，收集可变异位点（见 §4 与 §5）。若被检变更文件无法解析/解码，视为分析环境错误，退出 `2`（错误绝不等同于安全）。
5. **变异生成**
   - 按 §4 的算子目录为每个位点每算子生成至多 1 个候选；每个候选只对单文件做一处无损 CST 改写；改写结果必须能被 `libcst` 重新解析。
   - 按 §5 的规则生成稳定 ID 与稳定顺序；超过 `--max-mutants` 时按 §5.3 抽样并记录 `sampling`。
6. **隔离执行**
   - 对每个选中的变异体：新建独立临时副本（来自未被修改的 head 快照）→ 只替换该文件为变异后源码 → 在副本根目录运行测试命令（超时 `timeout_sec`）→ 按 §6 判定 → 清理副本。
   - 超时时强杀整个进程树（POSIX 杀进程组；Windows 使用 `taskkill /F /T` 并兜底 `kill`）。
   - 当 `jobs > 1` 时由 `runner/scheduler.py` 用固定大小线程池并行执行选中的变异体；每个变异体仍使用独立临时副本；结果按候选输入顺序返回，报告顺序与 `stable_hash` 与 `jobs = 1` 一致；基线仍只运行一次。
7. **结果输出**
   - 生成报告对象与 `stable_hash`；如指定 `--db`，把本次每个变异体写成一条 `mutant_evidence` 记录（同一 `run_id`、`created_at`、`stable_hash`）。
   - 渲染 `terminal` / `json` / `html` / `markdown`；写入 `--output` 或标准输出（终端输出到 stdout，致命错误到 stderr）。
   - 按 §7 返回退出码（`--advisory` 只影响 0/1）。

## 4. 算子目录 v1.1（7 个算子 ID）

> 目录顺序（`list-operators` 与文档顺序）：`CMP_SWAP`、`BOOL_FLIP`、`BOOLOP_SWAP`、`ARITH_SWAP`、`COND_NEGATE`、`RETURN_NONE`、`INPLACE_SWAP`。
> 算子目录版本：`1.1`（v1.0 的 6 个算子语义不变，v1.1 按 ADR-003 追加 `INPLACE_SWAP`）。

| 算子 ID | 变换（每次只改一处） | 适用节点与边界 |
|---|---|---|
| `CMP_SWAP` | `==` ↔ `!=`；`<` ↔ `<=`；`>` ↔ `>=` | 每个比较运算符单独替换；链式比较中一次只改一个；不含 `is`、`in`、`not in`、`is not` |
| `BOOL_FLIP` | `True` ↔ `False` | 仅布尔字面量 `Name("True")` / `Name("False")`；不碰字符串、注释 |
| `BOOLOP_SWAP` | `and` ↔ `or` | 仅 `BooleanOperation` 的运算符；链式布尔运算每次只改一个 `and`/`or` |
| `ARITH_SWAP` | `+` ↔ `-`；`*` ↔ `/` | 仅二元算术 `BinaryOperation`；不含一元正负、`//`、`%`、`**`、`@` 与增强赋值 |
| `COND_NEGATE` | 条件 `cond` → `not (cond)` | 仅 `if` / `elif` / `while` / `assert` 的条件表达式；不含三元表达式与推导式条件 |
| `RETURN_NONE` | `return <expr>` → `return None` | 仅带返回值的 `return`，且表达式不是 `None` 字面量；裸 `return` 与 `return None`（含括号包裹的 `None`）跳过，避免产生无变化的恒等变异体 |
| `INPLACE_SWAP` | `+=` ↔ `-=`；`*=` ↔ `/=` | 仅 `AugAssign.operator`（`AddAssign/SubtractAssign/MultiplyAssign/DivideAssign`）；不含其他增强赋值运算符，也不含普通 `BinaryOperation` |

**作用域与改动行判定**：

- 可变异节点必须位于某个 `def` / `class` 的**主体（body）**内（允许嵌套），即从节点沿父链能找到 `FunctionDef` 或 `ClassDef`，且路径上进入该定义节点的直接子节点是其 `body`。因此模块顶层代码、装饰器、函数参数默认值与注解、类基类/关键字参数不在作用域内。
- 位点位置（`line`、`col`）与改动行相交：取该位点变异目标的 `libcst` 位置范围（行号 1 起，列号 1 起，按 Python 字符串字符计数，制表符算 1 个字符）；其起始行到结束行中任一行属于改动行集合即命中。
- 位点取位置的对象：
  - `CMP_SWAP` / `BOOLOP_SWAP` / `ARITH_SWAP` / `INPLACE_SWAP`：被替换的运算符 token；
  - `BOOL_FLIP`：布尔字面量；
  - `COND_NEGATE`：条件表达式本身；
  - `RETURN_NONE`：`return` 关键字所在语句的起点。
- 原文/变异短表达式（`original`、`mutated`）：
  - 运算符类算子记录运算符符号（如 `<`、`<=`、`and`、`+`、`+=`）；
  - `COND_NEGATE` 记录条件表达式片段与 `not (<片段>)`；
  - `RETURN_NONE` 记录 `return <片段>` 与 `return None`；
  - 片段先压缩连续空白为单个空格并去首尾空白；超过 80 个字符时截为前 77 个字符加 `...`。报告不输出大段源码。
- 改写保留原文件其余格式（运算符替换沿用原运算符前后空白；条件改写保留条件内部格式）。
- 改写后必须仍可被 `libcst` 解析；若内部校验失败视为工具错误（不静默产出坏变异体）。

## 5. 变异体 ID、排序与抽样

### 5.1 稳定 ID

```text
<OPERATOR_ID>@<相对路径>:<行>:<列>#<8位哈希>
```

- `<相对路径>`：仓库相对 POSIX 路径，无前导 `./`。
- `<行>`、`<列>`：1 起始整数，与位点位置一致。
- 哈希材质（UTF-8）：`operator_id|relpath|line|col|occurrence_index`
- `<8位哈希>`：`sha256(材质).hexdigest()[:8]`。
- `occurrence_index`：同一文件内，按 `(line, col, operator_id, 收集顺序)` 排序后，对相同 `(operator_id, line, col)` 的位点从 0 起编号。正常语法下不同位点位置不同，通常为 `0`；该字段用于消除极端情况下的歧义并保证 ID 唯一。

示例：`CMP_SWAP@app.py:2:19#1a2b3c4d`。

### 5.2 稳定顺序

所有选中变异体按 `(file, line, col, operator_id, occurrence_index)` 升序输出（字符串按 Unicode 码点比较）。报告 `mutants[]` 与终端/HTML 表格均使用此顺序。

### 5.3 确定性抽样

- 候选总数 `total_candidates ≤ max_mutants`：全部选中，`sampled = false`，`sampling.selected = total_candidates`。
- 候选总数超过 `max_mutants`：对每个候选计算 `digest = sha256(f"{seed}|{mutant_id}".encode("utf-8")).hexdigest()`；按 `(digest, mutant_id)` 升序取前 `max_mutants` 个；再按 §5.2 稳定顺序输出；`sampled = true`，`sampling.selected = max_mutants`。
- 该规则不依赖 Python 随机数实现，跨运行/平台确定；`sampling` 块记录 `total_candidates`、`selected`、`max_mutants`、`seed`、`sampled`。

## 6. 判定语义

基线通过后，对每个变异体：

| 测试命令结果 | 判定 | `reason`（规范文案） |
|---|---|---|
| 退出码 `0` | `SURVIVED` | `test command exited with code 0` |
| 退出码非 `0` | `KILLED` | `test command failed with exit code <code>` |
| 超过单变异体超时 | `TIMEOUT` | `test command exceeded timeout of <timeout_sec>s` |
| 工具自身/应用变异/快照/启动失败 | `ERROR` | `failed to prepare isolated snapshot` / `failed to apply mutation` / `failed to start test command` |

**如实说明**：

- `KILLED` 包含断言失败、测试运行期异常（如除零、索引越界）或其他导致退出码非 0 的情况；Mutagate 不区分“断言杀死”与“异常杀死”，因此 KILLED 证明“测试能察觉该改动”，不保证测试断言写得精确。
- `SURVIVED` 不必然等于缺陷：可能是等价变异体、未被断言的死代码或测试盲区，必须人工复核；但它是明确的**证据缺口**。
- `TIMEOUT` 可能是变异导致死循环，也可能是基线测试本就慢于超时设置；与 `ERROR` 同属**证据不完整**。
- 基线超时或非 0 不进入判定表：直接退出 `2`，不评估任何变异体。

**汇总字段**：

- `summary.total = killed + survived + timeout + error`（即选中的变异体数）。
- `summary.score = round(killed / total, 4)`（0–1 的小数）；`total = 0` 时定义为 `0.0`（不把“没有证据”显示成 100%）。
- 顶层 `conclusion`：
  - `PASS`：`total > 0` 且全部 `KILLED`；
  - `NO_MUTANTS`：`total = 0`（基线通过，但本次变更没有产生可变异位点）；
  - `FAIL`：至少 1 个 `SURVIVED`；
  - `INCOMPLETE`：没有 `SURVIVED`，但至少 1 个 `TIMEOUT` 或 `ERROR`。

## 7. 退出码（错误绝不等同于安全）

| 退出码 | 条件 |
|---|---|
| `0` | 基线通过，且所有选中的变异体均为 `KILLED`；或基线通过且选中的变异体为 0 个（`NO_MUTANTS`，报告会明确提示“未形成测试有效性证据”） |
| `1` | 基线通过，但至少 1 个 `SURVIVED`，或至少 1 个 `TIMEOUT` / `ERROR`（证据不完整） |
| `2` | 用法/参数/配置/环境错误，仓库或 ref 无效，分析失败，基线测试未通过，或报告/数据库写入失败 |

- `--advisory`：除 `2` 外一律返回 `0`（即 `0`/`1` 的结果都变为 `0`）；报告仍完整输出、`conclusion` 与 `advisory: true` 如实记录。`2` 不受 `--advisory` 影响。
- 任何内部异常不得被吞掉后返回 `0` 或 `1`；工具级失败一律退出 `2`（或在单个变异体范围内记为 `ERROR` 并退出 `1`）。

## 8. 报告契约

### 8.1 通用

- 报告路径字段一律为仓库相对 POSIX 路径；不得包含源仓库、快照或临时目录的绝对路径。
- 报告不包含运行时间戳；`duration_ms` 仅用于诊断，不参与 `stable_hash`。
- 报告默认不输出大段源码或测试日志，仅展示变异前后的短表达式与规范文案 `reason`。
- 报告不含任何网络请求或远程资源。

### 8.2 JSON（`schema_version = "1.0"`）

顶层对象（UTF-8 JSON）：

```json
{
  "schema_version": "1.0",
  "tool_version": "1.1.0",
  "operator_catalog_version": "1.1",
  "base_sha": "<40/64 位完整 commit SHA>",
  "head_sha": "<40/64 位完整 commit SHA>",
  "test_cmd": "{python} -m pytest -q",
  "baseline": {
    "passed": true,
    "exit_code": 0,
    "duration_ms": 0,
    "timed_out": false
  },
  "sampling": {
    "total_candidates": 1,
    "selected": 1,
    "max_mutants": 50,
    "seed": 0,
    "sampled": false
  },
  "mutants": [
    {
      "id": "CMP_SWAP@app.py:2:19#1a2b3c4d",
      "file": "app.py",
      "line": 2,
      "col": 19,
      "operator_id": "CMP_SWAP",
      "original": ">=",
      "mutated": ">",
      "verdict": "SURVIVED",
      "duration_ms": 0,
      "reason": "test command exited with code 0"
    }
  ],
  "summary": {
    "total": 1,
    "killed": 0,
    "survived": 1,
    "timeout": 0,
    "error": 0,
    "score": 0.0
  },
  "conclusion": "FAIL",
  "advisory": false,
  "stable_hash": "<64 位小写十六进制>"
}
```

- `baseline.passed` 在生成的报告中恒为 `true`（基线失败不生成报告）；`exit_code` 为 `0`；`timed_out` 为 `false`。
- `mutants[]` 字段固定为 `id`、`file`、`line`、`col`、`operator_id`、`original`、`mutated`、`verdict`、`duration_ms`、`reason`；顺序按 §5.2。
- `tool_version` 与 `mutagate --version` 同源（包元数据）。

### 8.3 终端（`terminal`）

文本报告，至少包含：

1. 标题行（工具名与版本）、`base`/`head` 短 SHA、测试命令、基线结果（通过、退出码、耗时）。
2. 抽样信息（如发生抽样，显示候选总数与选中数、seed）。
3. 每个变异体一行/一块：ID、判定、位置（`file:line:col`）、算子、`original -> mutated`、耗时与 `reason`。
4. **证据缺口**列表：列出所有 `SURVIVED` 变异体；若存在 `TIMEOUT`/`ERROR`，另列“证据不完整”条目。
5. 汇总（total/killed/survived/timeout/error/score）。
6. 结论行（PASS / FAIL / INCOMPLETE / NO_MUTANTS 的中文说明；`--advisory` 时注明提示模式）。
7. `stable_hash`。
8. 若指定 `--db` 且写入成功，提示已写入 `mutant_evidence` 表及路径（此处路径为命令行提供的本地路径，不属于报告文件字段）。

### 8.4 HTML（`html`）

- 单个自包含 UTF-8 HTML 文件：CSS 内联在 `<style>` 中，图形使用内联 `<svg>`；**不引用任何外部资源**（无外部 CSS/JS/字体/图片/CDN/远程链接，无 `<script src>`，零脚本或仅内联且无网络；v1 采用零脚本）。
- 展示：结论摘要、统计数字、分布 SVG、基线/抽样信息、证据缺口表、全部变异体表（ID、判定、位置、算子、变异前后、耗时、原因）、复现命令、`stable_hash`、`base`/`head` 完整 SHA、契约说明（KILLED 可能由运行期异常导致；SURVIVED 需人工复核）。
- 复现命令使用相对仓库占位 `--repo .`，形式如：
  `mutagate check --repo . --base <base_sha> --head <head_sha> --test-cmd "{python} -m pytest -q" --seed 0 --max-mutants 50`
- 所有动态文本做 HTML 转义，防止源码片段或路径注入。
- 无时间戳；同一报告对象渲染结果确定。

### 8.5 Markdown（`markdown`，v1.1 新增）

- GitHub 风格 Markdown 文本（UTF-8），不含 HTML 标签、脚本、外部资源、时间戳或临时目录绝对路径。
- 内容：结论标题与说明、`Base`/`Head` 完整 SHA、测试命令、`stable_hash`、工具/目录版本、基线、抽样、汇总表、证据缺口表（`SURVIVED`）、可选“证据不完整”表（`TIMEOUT`/`ERROR`）、全部变异体表、复现命令（`--repo .`）与判读说明。
- 表格单元格转义 `|` 与换行，短表达式不破坏表格列数；同一报告对象渲染结果确定。

### 8.6 `stable_hash` 定义

对以下规范化对象求 SHA-256（UTF-8 编码）：

```json
{
  "tool_version": "<版本>",
  "base_sha": "<完整 SHA>",
  "head_sha": "<完整 SHA>",
  "test_cmd": "<规范测试命令>",
  "operator_catalog_version": "1.1",
  "mutants": [
    {
      "id": "...",
      "file": "...",
      "line": 2,
      "col": 19,
      "operator_id": "CMP_SWAP",
      "original": ">=",
      "mutated": ">",
      "verdict": "SURVIVED"
    }
  ],
  "summary": {
    "total": 1,
    "killed": 0,
    "survived": 1,
    "timeout": 0,
    "error": 0,
    "score": 0.0
  }
}
```

- `mutants` **按 `id` 字典序升序**排列（注意：与报告展示顺序不同）。
- 规范化 JSON：`json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`，不添加额外空白。
- 哈希：`hashlib.sha256(canonical.encode("utf-8")).hexdigest()`，输出 64 位小写十六进制。
- **不包含**：`duration_ms`、`baseline`、`sampling`、`reason`、`conclusion`、`advisory`、时间戳、`run_id`、`created_at`。
- 确定性门禁：同一仓库、同一 `base`/`head`、同一配置与工具版本下重复运行，`stable_hash` 必须一致；若不一致，说明输入、候选集、判定或工具版本发生了变化。
- 注意：修改 `--max-mutants`、`--seed`、`ignore_operators`、`test_cmd` 或工具版本都可能改变 `stable_hash`，这是预期行为（它们改变证据本身）。

## 9. SQLite 证据库契约（`evidence.db` / 表 `mutant_evidence`）

- 仅当显式传入 `--db <PATH>` 时创建/写入；默认不写任何数据库文件。
- 表名固定为 `mutant_evidence`，与 `src/mutagate/models.py` 中的数据类 `MutantEvidence` 字段一一对应、顺序一致：

```sql
CREATE TABLE IF NOT EXISTS mutant_evidence (
    run_id      TEXT    NOT NULL,
    mutant_id   TEXT    NOT NULL,
    file        TEXT    NOT NULL,
    line        INTEGER NOT NULL,
    col         INTEGER NOT NULL,
    operator_id TEXT    NOT NULL,
    original    TEXT    NOT NULL,
    mutated     TEXT    NOT NULL,
    verdict     TEXT    NOT NULL,
    duration_ms INTEGER NOT NULL,
    reason      TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    stable_hash TEXT    NOT NULL,
    PRIMARY KEY (run_id, mutant_id)
);
CREATE INDEX IF NOT EXISTS idx_mutant_evidence_stable_hash ON mutant_evidence(stable_hash);
```

- 本次运行每个选中的变异体写入一行；同一运行的 `run_id`、`created_at`、`stable_hash` 相同。
- `run_id`：每次 `check` 运行生成一个 UUID4 十六进制字符串（32 位小写）；不写入报告、不参与 `stable_hash`。
- `created_at`：UTC ISO-8601，格式 `YYYY-MM-DDTHH:MM:SSZ`；不参与 `stable_hash`。
- 数据库为追加式：已有其他 `run_id` 的记录保留；不得覆盖或删除历史证据。相同 `(run_id, mutant_id)` 不应重复（`run_id` 随机，冲突概率可忽略）。
- 写入失败（目录不存在、权限不足、已有同名表结构不兼容、磁盘错误等）属于环境错误：退出 `2`。
- `total = 0` 且指定 `--db` 时，创建数据库与 `mutant_evidence` 表，但写入 0 行。

### 9.1 证据历史与对比（`history` / `compare`，v1.1 新增）

- `history` 读取 `mutant_evidence` 全部记录，按 `run_id` 首次出现顺序（写入顺序，早→晚）分组为运行摘要：`run_id, created_at, stable_hash, total, killed, survived, timeout, error, score, gap_ids`（`gap_ids` 为该运行中 `SURVIVED` 的 `mutant_id` 列表）。`--limit N` 仅保留最后 N 次运行。零变异体运行在表中无行，无法还原。
- `compare` 按 `mutant_id` 对比两次运行：
  - `SELECTOR`：完整 `run_id`，或 `stable_hash` 前缀（至少 4 个字符；匹配多次时取写入顺序最新的一次）；不匹配/过短报错，退出 `2`。
  - `new_mutants`：仅 after 存在的 ID；`removed_mutants`：仅 before 存在的 ID。
  - `new_gaps`：after 为 `SURVIVED`，且 before 不存在或 before 不是 `SURVIVED`；`resolved_gaps`：before 为 `SURVIVED`，且 after 不存在或 after 不是 `SURVIVED`。
  - `new_incomplete`：after 为 `TIMEOUT`/`ERROR`，且 before 不存在或 before 不是 `TIMEOUT`/`ERROR`；`resolved_incomplete`：before 为 `TIMEOUT`/`ERROR`，且 after 不存在或 after 不是 `TIMEOUT`/`ERROR`。
  - `verdict_changes`：两次都存在且判定不同的 `(mutant_id, before, after)` 列表。
  - `regressed = new_gaps 或 new_incomplete 非空`；`improved = resolved_gaps 或 resolved_incomplete 非空`；`trend` 为 `improved` / `regressed` / `mixed` / `unchanged`；`same_stable_hash` 表示两次运行 `stable_hash` 是否相同。
- 两种命令的 `--format json` 输出带 `schema_version: "1.0"` 的 JSON；`terminal` 输出可读文本。`history`/`compare` 只读证据库，不修改任何文件；正常退出 `0`，错误退出 `2`。

## 10. 确定性、隔离与安全边界

- **源仓库只读**：`check` 只运行 `git rev-parse`、`git archive`、`git diff` 等只读命令，不执行 `git checkout`/`add`/`commit`/`worktree`；运行前后源仓库 `git status` 应干净、文件哈希不变、`HEAD` 不变。
- **快照隔离**：基线与每个变异体都使用独立的临时副本；一个变异体只改一个文件的一处；不把变异写回快照或源仓库。`jobs > 1` 仅并行运行各自独立的副本，不共享可变状态；结果顺序与 `stable_hash` 对任意 `jobs` 一致。
- **字节码隔离**：执行测试命令时设置 `PYTHONDONTWRITEBYTECODE=1`，避免旧 `.pyc` 污染后续运行。
- **超时与清理**：超时强杀进程树并判 `TIMEOUT`；临时目录用后清理（清理失败不影响判定，但不得污染仓库）。
- **零网络**：工具代码不导入也不调用任何网络库；报告复现命令为纯本地 CLI。
- **信任边界**：`--test-cmd` 与配置文件中的命令由用户提供并在本地以 shell 执行，等同于用户运行任意本地脚本；Mutagate 不是恶意代码沙箱。被检仓库本身需要可被本地 `git` 读取。
- **隐私**：报告只含相对路径、短表达式、判定与哈希；不输出完整源码、环境密钥或完整测试日志。`mutant_evidence` 表仅保存在用户指定路径。

## 11. 夹具语料与验收红线（冻结）

- 共 **14 对夹具**：7 个算子（v1.1 目录）× 弱测试/强测试各 1 例，共 70 个文件。v1.0 的 12 对夹具与 `expected.yaml` 逐字节保持不变；v1.1 按 ADR-003 仅新增 `INPLACE_SWAP` 的弱/强两对（10 个文件）。
- 目录：`fixtures/weak/<OPERATOR_ID>/{base/,head/,expected.yaml}` 与 `fixtures/strong/<OPERATOR_ID>/{base/,head/,expected.yaml}`。
- 每例只含少量小型 Python 文件（被测模块 + 测试），无第三方依赖、无真实密钥；`base/` 与 `head/` 内不得包含 `.git`。
- 夹具由 `scripts/build_fixtures.py` 确定性生成，`--check` 模式校验磁盘文件与规格一致。
- 测试 helper（`verify/fixture_repo.py`）在临时目录用 `base/` 与 `head/` 构建 Git 仓库（先提交 `base`，再提交 `head`，固定提交者与时间以保证 SHA 可复现），再调用 CLI。
- **弱夹具红线**：`mutagate check` 退出码必须为 `1`；`mutants[]` 必须精确包含 `expected.yaml` 规定的 `SURVIVED` 记录（按 `operator_id + file + line` 精确断言，并核对 `col`、`original`、`mutated`、`verdict` 与总数）；不得出现未预期的判定偏差。
- **强夹具红线**：退出码必须为 `0`；全部变异体为 `KILLED`，且与 `expected.yaml` 的精确清单一致。
- **冻结纪律**：夹具与 `expected.yaml` 冻结后，不得为让测试通过而修改期望或删除夹具。如确需修正夹具设计错误，须单独提交 `fix(verify): ...`，由成员 E 评审，解释原因并追加到 `docs/verification-log.md`。
- **实测记录**：实际运行的命令、退出码与关键输出必须如实写入 `docs/verification-log.md`；禁止编造数字。未实际运行的项（如 GitHub Actions 云端运行、录屏）必须标注 `UNTESTED` 或 `【待填：…】`。

## 12. 契约版本与变更控制

| 契约版本 | 日期 | 变更 |
|---|---|---|
| 1.0 | 2026-12-18 | 首次冻结：CLI、配置、执行流程、算子目录 v1（6 个 ID）、判定、退出码、报告、`mutant_evidence` 表、确定性、夹具红线 |
| 1.1 | 2026-12-19 | 向后兼容扩展（ADR-003）：算子目录 v1.1 新增 `INPLACE_SWAP`（7 个算子 / 14 对夹具）、`jobs` 配置与 `--jobs` 并行执行、`--format markdown`、`history`/`compare` 证据历史对比；包版本 `1.1.0`，JSON `schema_version` 保持 `1.0` |

- 新增/修改算子、字段、退出码、配置键、哈希材质或判定语义，必须先新增 ADR 并更新本文件与 `docs/operators.md`；实现、夹具与测试同步更新。
- 向后兼容的文档措辞修订可直接提交 `docs(docs): ...`，但不得改变本契约规定的可观察行为。
