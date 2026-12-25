# Mutagate（补丁证验）：面向 Git 补丁的定向变异测试证据工具

> **2026 年开源软件基础课程大作业**

| 项目 | 内容 |
|---|---|
| 课程名称 | 2026 年开源软件基础 |
| 题目 | Mutagate（补丁证验）：面向 Git 补丁的定向变异测试证据工具 |
| 学院 / 专业 / 班级 | 大连理工大学 软件学院 软2405 |
| 成员 A（组长） | 于凯歌 / 20242081467 / KlldYKG |
| 成员 B | 边傲然 / 20242081646 / KLLDzs |
| 成员 C | 曾彦瑾 / 20242081483 / Holy-Vivian |
| 成员 D | 黄天恩 / 20232241039 / tteok11 |
| 成员 E | 梁贺铭 / 20242081280 / klldlhm |
| 提交日期 | `【待填：实际提交日期】` |

---

## 摘要

“测试全部通过”只能说明测试在某次运行中没有失败，不能说明测试能够发现这次代码改动被改坏。针对这一问题，本文设计并实现了一个本地离线命令行工具 **Mutagate（补丁证验）**：给定 Git 仓库的 `base..head` 变更，Mutagate 先导出 `head` 的只读快照并在未变异副本上执行基线测试，仅当基线以退出码 0 通过后，才利用 `git diff --unified=0` 与 `libcst` 定位位于函数/类主体内、与改动行相交的可变异位点，按算子目录 v1.1 的 7 个算子（`CMP_SWAP`、`BOOL_FLIP`、`BOOLOP_SWAP`、`ARITH_SWAP`、`COND_NEGATE`、`RETURN_NONE`、`INPLACE_SWAP`）生成单点变异体，并在独立临时副本中运行既有测试（支持 `--jobs` 并行且不改变报告顺序与哈希）。测试仍以 0 退出判定为 `SURVIVED`（证据缺口），非 0 退出判定为 `KILLED`（测试捕获，包含运行期异常），超时强杀进程树判定为 `TIMEOUT`，工具自身失败判定为 `ERROR`。工具输出终端、JSON、单文件离线 HTML 与 Markdown 报告，支持基于规范化结果的 `stable_hash` 确定性门禁与 `--advisory` 提示模式，把每条变异体证据建模为数据类 `MutantEvidence` 并同时落到 SQLite 表 `mutant_evidence`，并提供 `history` / `compare` 子命令查看历史运行与对比两次运行的证据缺口变化。

本文的主要工作包括：（1）以契约先行的方式冻结 CLI、配置、执行流程、算子目录、判定语义、退出码、报告与数据库 schema，并明确“错误绝不等同于安全”；（2）实现只读 Git 快照、无损 `libcst` 单点改写、隔离执行与进程树超时清理、并行调度、四种报告格式、证据库（`mutant_evidence`）与历史对比；（3）建立 14 对冻结夹具（7 个算子 × 弱/强测试各 1 例）与端到端验收红线，v1.1 在不改动既有 12 对夹具的前提下新增 `INPLACE_SWAP` 两对夹具；（4）完成基线门、源仓库隔离、超时强杀、确定性（含 `--jobs` 与串行哈希一致）、配置非法、`mutant_evidence` 往返、历史/对比等质量门禁测试。实测结果表明：本地 163 项测试全部通过，`ruff` 静态检查通过；14 对夹具全部符合预期——7 个弱夹具均以退出码 1 结束并精确命中预期 `SURVIVED`，7 个强夹具均以退出码 0 结束且全部 `KILLED`；重复运行与不同 `--jobs` 下的 `stable_hash` 保持一致；示例报告由真实 CLI 生成并可校验未漂移。Mutagate 与 mutmut、cosmic-ray 等全仓变异测试工具互补，不宣称“首创”或“唯一”；它只提供补丁级的测试有效性证据，不消除等价变异体，`SURVIVED` 仍需人工复核。

**关键词**：变异测试；补丁级测试；测试有效性；`libcst`；Git diff；证据缺口；确定性；开源软件

---

## 第 1 章 引言与背景

### 1.1 问题提出

在现代软件开发中，持续集成与代码评审高度依赖自动化测试的“绿色”状态。然而，“测试通过”回答的是“既有测试在这一次运行中没有失败”，它并不回答一个更接近评审关切的问题：

> **给定一次 Git 变更，如果这次改动被改坏了，现有的测试真的会失败吗？**

一个简单的例子可以说明两者的差别。某函数原本判断 `age > 18`，一次提交把它改为 `age >= 18`，并附带了一个测试：

```python
def test_allows_typical_adult():
    assert can_access(20)
```

测试在改动前后都通过。但若有人把 `>=` 误改回 `>`，`age = 18` 的用户会被错误拒绝，而这个测试仍然通过。覆盖率工具可能显示该行已被执行，测试报告也显示“全绿”，但这份测试并没有提供能够**守住这个边界**的证据。

团队软件知识周报第 012 期《从测试通过到证据成立》（2026-11-16）指出：测试全绿不等于代码没坏，需要追问“证据凭什么可信”；第 015 期《从改对一处到守住全部》（2026-12-07）进一步强调：改对一处之后，必须确保证据链条在改动中不丢失，要明确“哪些东西是不许变的”。本期参考文件《软件知识周报·2026-12-14（第 016 期）》延续了这条方法论主线。Mutagate 正是把这一方法论落到一个可执行工具上：不再停留在“测试通过”，而是通过**故意把改动行改坏一处**来检验测试是否真的能给出证据。

### 1.2 研究现状与工具定位

变异测试（mutation testing）是评估测试集有效性的经典技术。DeMillo 等人在 1978 年提出通过注入微小的人工故障（变异体）来评估测试数据的思想[1]；Jia 与 Harman 对三十余年的变异测试研究进行了系统综述，指出该领域在变异算子、成本优化与工业应用方面已逐步成熟[2]；Just 等人的实证研究表明，测试集杀死变异体的能力与其发现真实故障的能力存在统计显著的相关性[3]。

在 Python 生态中，已有成熟的变异测试工具：

- **mutmut** 与 **cosmic-ray** 面向整个代码库生成大量变异体，覆盖范围广，但需要为每个变异体运行测试，时间成本较高，在 PR 门禁场景中往往难以做到快速反馈。
- 既有工具普遍以“全仓变异得分”为中心，而代码评审者更关心的是：**这一次补丁改动的几行代码，是否有对应的测试证据？**

基于这一观察，Mutagate 把自己定位为**补丁级、证据卡式、快速的本地门禁**：它不试图替代全仓变异工具，而是只对 `base..head` 改动涉及的 Python 代码生成定向变异体，输出“哪些改动被测试杀死、哪些存活”的短报告。它与 mutmut、cosmic-ray 等工具是**互补关系**，并不宣称“首创”或“唯一”。

需要如实说明两点名称问题：

1. 项目原定名 **PatchProof**（补丁证验）。开工查重时发现 PyPI 已存在 `patchproof 0.1.0`，GitHub 上也有多个同名/近名仓库（详见 ADR-001）；按项目章程预设规则，启用备用名 **Mutagate**，发行包、导入包与 CLI 均为 `mutagate`。本文统一使用 Mutagate 名称。
2. GitHub 上存在同名项目（如面向 AI 编码代理的 JavaScript 变异门 `keyboardsamurai/mutagate`）。本项目是独立的 Python 课程项目，新仓库、新代码，未复用任何既有项目（尤其是旧项目 AgentSentry）的代码、规则、语料或仓库；原计划中的“扫描开源仓库做统计/配置安全审计”方向已被彻底放弃。

### 1.3 本文主要工作与贡献

本文从零构建并交付了 Mutagate v1.1.0（v1.0.0 为历史发布；v1.1.0 按 ADR-003 做向后兼容扩展，并为五人团队提供均衡的核心代码分工），主要工作包括：

1. **契约先行的工具设计**：冻结 `docs/contracts.md`（v1.1）与 `docs/operators.md`，明确 CLI、配置、执行流程、算子目录 v1.1（7 个算子）、判定语义、退出码、JSON/HTML/Markdown 报告、`stable_hash`、SQLite `mutant_evidence` 表与历史对比；任何语义变更必须先走 ADR。
2. **只读快照与改动行定向**：使用 `git archive` 导出 `head` 只读快照，避免 `git worktree` 等对源仓库元数据的写入；用 `git diff --unified=0` 获取新侧改动行，用 `libcst` 的位置与父节点元数据定位函数/类主体内的可变异节点。
3. **无损 CST 单点变异、并行调度与确定性**：7 个算子均以 `libcst` 做单点结构改写，保持文件其余格式并对改写结果重新解析校验；变异体 ID、排序与抽样规则均由确定性哈希定义；新增 `--jobs` 并行调度，结果顺序与 `stable_hash` 对任意 `jobs` 保持一致。
4. **严格隔离与诚实判定**：基线与每个变异体都在独立临时副本中运行；基线未通过直接退出 2 且不生成任何变异体；超时强杀整个进程树并判 `TIMEOUT`；报告明确说明 `KILLED` 包含运行期异常、`SURVIVED` 不必然等于缺陷。
5. **可复现的验收体系**：14 对冻结夹具（7 个算子 × 弱/强测试）构成验收红线；v1.1 仅新增 `INPLACE_SWAP` 两对夹具，既有 12 对夹具与 `expected.yaml` 逐字节不变；确定性构建的两提交临时仓库使夹具的提交 SHA 与 `stable_hash` 可复现；示例报告全部由真实 CLI 生成，验证日志只记录实跑结果。
6. **变异体证据模型、多格式报告与证据历史**：数据类 `mutagate.models.MutantEvidence` 与 SQLite `evidence.db` 的 `mutant_evidence` 表字段一一对应；HTML 报告单文件自包含（内联 CSS 与 SVG，无脚本、无外部资源），新增 Markdown 报告；`history`/`compare` 子命令读取 `mutant_evidence` 表展示运行历史与缺口变化；全流程零网络、零 LLM、零云服务。

### 1.4 论文组织结构

本文共 7 章。第 1 章介绍问题背景、研究现状与贡献；第 2 章进行需求分析，明确功能、非功能需求、非目标与验收标准；第 3 章给出系统设计，包括总体架构、契约、算子目录、变异体证据数据模型与确定性设计；第 4 章介绍执行与判定的实现（变更定位、变异生成、隔离执行与流程编排）；第 5 章介绍报告、证据库、配置与 CLI 的实现；第 6 章给出测试策略与真实运行结果；第 7 章讨论局限与未来工作。附录给出组员信息、贡献统计说明与提交清单。

---

## 第 2 章 需求分析

### 2.1 课程约束与项目边界

根据《2026 年开源软件基础课程考核要求》：

- 课程成绩由平时成绩（30 分）与纸质大作业成绩（70 分）组成，平时成绩参考到课表现与 GitHub 仓库提交情况；每组人数不超过 5 人，电子版与纸质版每组各提交一份，文档中须注明组员信息；截止时间在元旦前。
- 题目不限，但须使用课程讲授的开源软件工具/类库；推荐做开源软件仓库分析、对知名 Python 项目进行模糊测试（加分项），并鼓励使用 `libcst`、`ast`、`pysnooper`、`z3-solver` 等库实现程序静态/动态分析工具。
- 禁止拿过去的大作业提交，禁止复制已有项目代码；源程序提交到 GitHub，由组长建仓并邀请组员，共同提交；团队协作与工作量通过提交信息衡量。
- 文档章节结构类似毕业设计，应涵盖需求分析、设计、实现、测试等环节。

课程文档未写明的信息本文不作编造，仅依据课程要求文档与已确认信息撰写。Mutagate 使用 `libcst` 完成静态 CST 分析、使用 `pytest` 作为被运行的默认测试框架，属于课程明确鼓励的“静态/动态分析工具”方向；它与既有变异测试工具在概念上相关，但场景、粒度和交付形态不同（见 §1.2 的诚实声明）。

### 2.2 用户与使用场景

| 用户/角色 | 场景 | 期望结果 |
|---|---|---|
| 提交 PR 的开发者 | 提 PR 前自查“我的测试守得住这次改动吗” | 一条命令得到退出码与证据缺口列表，快速补测试 |
| 代码评审者 | 判断测试补丁是否真的覆盖了行为变化 | 看到每个 `SURVIVED` 的具体位置、算子与前后短表达式，针对性要求补测 |
| CI 流水线 | 提示性门禁，不阻断但生成证据 | `--advisory` 下退出码恒 0（除配置/基线错误），报告与哈希仍完整保留 |
| 课程学习者 | 理解“测试通过 ≠ 能发现缺陷” | 小夹具与清晰的 `KILLED`/`SURVIVED` 对照，理解变异测试与等价变异体 |

### 2.3 功能需求

| 编号 | 需求 | 说明 |
|---|---|---|
| FR-1 | `check` 子命令 | 接收仓库、`base`、`head`、测试命令、超时、最大变异体数、种子、并行工作数 `--jobs`、报告格式（terminal/json/html/markdown）、输出路径、数据库路径、`--advisory`、配置文件等参数 |
| FR-2 | `list-operators` 与 `--version` | 列出 7 个算子 ID 与说明（v1.1 含 `INPLACE_SWAP`）；版本从已安装包元数据读取，单一口径 |
| FR-3 | 配置加载与校验 | 自动发现 `<repo>/mutagate.toml` 或 `--config` 指定；支持 8 个键（含 `jobs`）；非法配置退出 2 |
| FR-4 | 只读校验与快照 | 校验 Git 仓库与 ref；用 `git archive` 导出 head 快照；绝不修改源仓库工作区、索引、引用或 HEAD |
| FR-5 | 基线门 | 在未变异副本运行测试；退出码 0 才继续；否则退出 2 并说明“基线测试未通过，不进行测试有效性评估”，不生成任何变异体/报告/DB |
| FR-6 | 改动定位与过滤 | 只取 head 侧改动行；排除测试文件、非 `.py`、硬排除目录、配置 `exclude`，按 `include` 限定；用 `libcst` 定位函数/类主体内、与改动行相交的可变异节点 |
| FR-7 | 定向变异 | 每个位点每算子至多 1 个变异体，单文件单处改写；改写后可重新解析；稳定 ID、稳定排序；超过上限时确定性抽样并记录 |
| FR-8 | 隔离执行与判定 | 每个变异体独立临时副本；测试退出 0→`SURVIVED`、非 0→`KILLED`、超时强杀→`TIMEOUT`、工具失败→`ERROR` |
| FR-9 | 报告 | 终端摘要与缺口列表、JSON（`schema_version: "1.0"`）、单文件离线 HTML、GitHub 风格 Markdown；路径一律相对路径；不输出大段源码 |
| FR-10 | 确定性 | `stable_hash` 不含耗时/时间戳/并行度等不稳定字段；同输入重复运行及 `--jobs 1` 与 `--jobs N` 哈希一致 |
| FR-11 | 证据库 | `--db` 时把每个变异体写入 SQLite 的 `mutant_evidence` 表，字段与数据类 `MutantEvidence` 一致；追加式保留历史 |
| FR-12 | 退出码 | 0/1/2 严格区分；`--advisory` 仅将 0/1 映射为 0，绝不掩盖 2 |
| FR-13 | 并行执行 | `--jobs N` / 配置 `jobs` 并行运行独立副本中的变异体；结果顺序与 `stable_hash` 不变；worker 异常转为 `ERROR` |
| FR-14 | 证据历史与对比 | `history --db` 列出运行摘要；`compare --db --before --after` 对比两次运行，输出新增/解决缺口、不完整变化、判定变化与趋势 |

### 2.4 非功能需求

| 编号 | 类别 | 需求 |
|---|---|---|
| NFR-1 | 确定性 | 相同仓库/提交/配置/工具版本下，候选集、顺序、判定与 `stable_hash` 可复现；抽样不依赖 `random` 实现细节 |
| NFR-2 | 安全性（仓库保护） | 对源仓库只执行只读 Git 命令；单变异体只改临时副本中的一个文件的一处；测试运行不污染后续变异体（独立副本 + `PYTHONDONTWRITEBYTECODE=1`） |
| NFR-3 | 隐私与离线 | 工具自身零网络调用、零遥测、零上传；报告不输出大段源码或完整日志；HTML 无外部资源 |
| NFR-4 | 诚实性 | 错误绝不等于安全：基线失败、配置非法、环境错误一律退出 2；`KILLED` 说明包含运行期异常；`SURVIVED` 提示人工复核；不把 0 个变异体显示为 100% |
| NFR-5 | 可维护性 | 模块边界清晰（`diffscope`/`mutators`/`runner`/`report`）；契约冻结；算子变更须走 ADR；代码风格由 `ruff` 检查 |
| NFR-6 | 可测试性 | 每个模块有单元测试；14 对夹具端到端；关键质量门禁可重复执行；验收脚本一键汇总 |
| NFR-7 | 兼容性 | Python ≥ 3.11；依赖仅 `libcst` 与标准库；开发依赖 `pytest`、`ruff`；目标 CI 为 Ubuntu × Python 3.11/3.12 |
| NFR-8 | 性能（合理边界） | 小/中型仓库补丁级检查可在秒级到分钟级完成；默认 120 秒单变异体超时、最多 50 个变异体；支持抽样避免大补丁爆炸 |

### 2.5 非目标

- 不做全仓/全量变异测试；不自动生成或修复测试；不接入 LLM；不联网、不上传。
- 不支持 Python 以外语言；不承诺消除等价变异体。
- 不做恶意代码沙箱：测试命令由用户提供并在本地以 shell 执行，被检代码也会执行。
- 不提供云端历史趋势 UI、PR 自动评论或云端服务（离线 `history`/`compare` 与 Markdown 报告见 FR-14/FR-9；云服务仅作为未来候选方向）。

### 2.6 验收标准

1. **夹具红线**：14 对夹具（7 算子 × 弱/强各 1 例，共 70 个文件）；弱夹具 `check` 必须退出 1，且报告中精确出现预期 `SURVIVED`（精确到 `operator_id + file + line`，并核对 `col`、`original`、`mutated` 与总数）；强夹具必须退出 0 且全部 `KILLED`；v1.1 仅新增 `INPLACE_SWAP` 两对，旧 12 对夹具逐字节不变。
2. **质量门禁**：弱/强断言；基线失败返回 2 且不生成变异体；源仓库运行前后 `git status` 干净且文件哈希不变；超时强杀判 `TIMEOUT`；两次运行及不同 `--jobs` 下 `stable_hash` 一致；`--advisory` 语义正确；配置非法（含 `jobs` 非法）→2；`mutant_evidence` 入库与字段往返；`history`/`compare` 历史与对比；Markdown 报告表格转义；`list-operators` 列出 7 个算子。
3. **离线与隐私**：工具零网络；HTML 单文件无外部资源；报告无绝对路径、无大段源码。
4. **交付物**：README、契约、算子文档、复现指南、验证日志、论文、示例报告、CI 配置、协作文档与组员信息。

### 2.7 可行性分析

- **技术可行性**：`libcst` 提供无损 CST、精确位置元数据（`PositionProvider`）与父节点元数据（`ParentNodeProvider`），能够在保留格式的前提下做单点改写；Python 标准库 `subprocess`、`tarfile`、`sqlite3`、`tomllib`、`hashlib` 足以支撑快照、隔离执行、配置、证据库与确定性哈希；`pytest` 是被测项目默认测试命令，夹具仅需标准库与 pytest。
- **经济可行性**：全部依赖开源免费；不需要服务器或外部 API；本地运行零成本。
- **操作可行性**：单条 `pip install -e ".[dev]"` 安装；CLI 参数直观；失败信息明确；离线 HTML 便于评审与演示。
- **进度可行性**：课程周期内可完成；本项目以一次性执行方式落盘代码、夹具、测试与文档，团队后续按 `docs/plan.md` 完成 GitHub 协作与提交。

---

## 第 3 章 系统设计

> 本章对应成员 B 的论文分工（设计：算子与契约），由成员 A、C、D 提供架构与数据模型输入。

### 3.1 总体架构

Mutagate 采用“薄 CLI + 明确流水线 + 可独立测试模块”的分层结构：

```text
+-------------------+      +-------------------+
|  CLI (cli.py)     |----->| config.py         |
|  check / list /   |      | mutagate.toml     |
|  --version        |      | 校验/覆盖/优先级  |
+---------+---------+      +-------------------+
          |
          v
+-------------------+      +-------------------+
| engine.py         |----->| diffscope/        |
| 流程编排/错误处理 |      | git 校验/ref 解析 |
| 汇总/记录生成     |      | archive 只读快照  |
+----+---------+----+      | diff 改动行/过滤  |
     |         |           +-------------------+
     |         v
     |  +-------------------+      +-------------------+
     |  | mutators/         |----->| models.py         |
     |  | 7 个 libcst 算子  |      | 证据记录 / 候选 / |
     |  | 位点收集/单点改写 |      | 基线结果          |
     |  | 稳定 ID/抽样      |      +-------------------+
     |  +---------+---------+
     |            |
     v            v
+-------------------+      +-------------------+
| runner/           |----->| report/           |
| 基线门/独立副本   |      | summary/conclusion |
| 超时强杀/并行调度 |      | stable_hash       |
| 判定              |      | terminal/JSON/HTML|
+---------+---------+      | Markdown          |
          |                +-------------------+
          v
+-------------------+      +-------------------+
| store.py          |----->| evidence.db       |
| 证据表读写        |      | mutant_evidence   |
+---------+---------+      +-------------------+
          |
          v
+-------------------+      +-------------------+
| history.py        |----->| history / compare |
| 历史摘要/运行对比 |      | 终端 / JSON 输出  |
+-------------------+      +-------------------+
```

| 目录/文件 | 职责 | 负责人 | 论文分工 |
|---|---|---|---|
| `src/mutagate/cli.py`、`__main__.py` | 参数解析、子命令分发、输出与退出码 | 成员 D | 第 5 章 |
| `src/mutagate/config.py` | `mutagate.toml` 解析、校验、CLI 覆盖、路径模式 | 成员 A | 第 1–2、4 章 |
| `src/mutagate/engine.py` | 校验→快照→基线→定位→变异→抽样→执行→报告/记录 | 成员 A | 第 4 章 |
| `src/mutagate/models.py` | 数据类 `MutantEvidence`、`MutantCandidate`、`BaselineResult`、版本常量 | 成员 A | 第 3 章 |
| `src/mutagate/diffscope/` | 只读 Git、ref 解析、`git archive` 快照、改动行、路径过滤 | 成员 A | 第 4 章 |
| `src/mutagate/mutators/` | 算子目录 v1.1、位点收集、单点 CST 改写、稳定 ID、抽样 | 成员 B | 第 3 章 |
| `src/mutagate/runner/` | 隔离副本、基线门、shell 执行、超时强杀、并行调度（`scheduler.py`）、判定 | 成员 C | 第 4 章 |
| `src/mutagate/report/` | 汇总、结论、`stable_hash`、终端/JSON/HTML/Markdown 渲染 | 成员 D | 第 5 章 |
| `src/mutagate/store.py` | `mutant_evidence` 表建表、校验、写入、读取与按运行分组 | 成员 E | 第 5 章 |
| `src/mutagate/history.py` | 证据历史摘要、运行选择、前后对比与终端/JSON 渲染 | 成员 E | 第 5 章 |
| `src/mutagate/cli.py` | 除 `check`/`list-operators` 外新增 `history`/`compare` 入口 | 成员 D | 第 5 章 |
| `fixtures/`、`verify/`、`tests/`、`scripts/`、`.github/`、`docs/`、`paper/` | 夹具、验证、测试、CI、文档、论文 | 成员 E | 第 6–7 章 |

### 3.2 契约设计

项目在写代码前先冻结 `docs/contracts.md` v1.0（ADR-002），并在 v1.1.0 按 ADR-003 做向后兼容增量扩展（契约 v1.1）。契约的可观察行为包括：

**CLI 与配置**

- `check` 的必填项：`--repo`、`--base`、`--head`；可选项：`--test-cmd`、`--timeout`、`--max-mutants`、`--seed`、`--jobs`、`--format`（`terminal|json|html|markdown`）、`--output`、`--db`、`--advisory`、`--config`；另有 `history --db [--limit N] [--format terminal|json]` 与 `compare --db --before --after [--format terminal|json]` 子命令。
- 默认值：Python ≥ 3.11；单变异体超时 120 秒；最多 50 个变异体；种子 0；`jobs=1`；测试命令 `{python} -m pytest -q`。`{python}` 在执行时替换为当前解释器，在报告中保留规范模板，避免绝对路径进入报告与哈希。
- 配置优先级：CLI 显式参数 > 配置文件 > 默认值；`--config` 显式指定时不再自动发现仓库根 `mutagate.toml`；配置非法一律退出 2（v1.1 新增 `jobs`，整数 ≥ 1）。
- 路径过滤：按“`.py` → 非硬排除 → 用户 `exclude` → 用户 `include`（若设置）”的顺序；`tests/`、`test_*.py`、`*_test.py`、`conftest.py` 及常见构建/虚拟环境目录始终排除，`include` 不能重新包含它们。

**执行流程与错误语义**

1. 校验并解析 ref；2. `git archive` 导出只读快照并安全解包；3. 基线门（退出 0 才继续，否则退出 2 且不生成任何产物）；4. diff 定位与 `libcst` 位点收集；5. 生成候选、稳定排序、必要时确定性抽样；6. 每个变异体在独立副本中运行测试（`jobs > 1` 时按固定线程池并行，结果按候选顺序返回）并判定；7. 生成报告，写入 `stable_hash`，可选写入 `mutant_evidence` 表；8. 按退出码返回。`history`/`compare` 只读 `mutant_evidence` 表，正常退出 0，错误退出 2。

**退出码设计**（表 3-1）

| 退出码 | 条件 | 设计理由 |
|---|---|---|
| `0` | 基线通过且所有选中变异体为 `KILLED`；或基线通过且选中变异体为 0 个（`NO_MUTANTS`） | 所有存在的证据都支持“测试能察觉改动”；`NO_MUTANTS` 按“空集全称量词真”处理，但报告与结论明确提示“未形成测试有效性证据”，`score=0.0`，不显示 100% |
| `1` | 基线通过，但至少 1 个 `SURVIVED`，或至少 1 个 `TIMEOUT`/`ERROR` | 证据存在缺口或不完整，需要人工复核 |
| `2` | 用法/配置/环境错误、仓库或 ref 无效、分析失败、**基线测试未通过**、报告/DB 写入失败 | 错误绝不等同于安全；`--advisory` 也不能掩盖 2 |

`--advisory` 仅把结果 0/1 映射为 0，不改变报告内容、`conclusion` 与 `stable_hash`。

### 3.3 算子目录 v1.1

算子目录 v1.1 共 7 个算子（目录版本 `1.1`，按 ADR-003 在 v1.0 的 6 个算子上追加 `INPLACE_SWAP`；既有 6 个算子语义不变），每个变异体只做一处变换：

| 算子 ID | 变换 | 适用节点与边界 |
|---|---|---|
| `CMP_SWAP` | `==` ↔ `!=`，`<` ↔ `<=`，`>` ↔ `>=` | 每个比较运算符单独替换；链式比较一次只改一个；不含 `is`/`in` 及其否定形式 |
| `BOOL_FLIP` | `True` ↔ `False` | 仅布尔字面量 `Name`；不碰字符串与注释 |
| `BOOLOP_SWAP` | `and` ↔ `or` | 仅 `BooleanOperation` 运算符；链式布尔运算一次改一个 |
| `ARITH_SWAP` | `+` ↔ `-`，`*` ↔ `/` | 仅二元 `BinaryOperation`；不含一元正负、增强赋值、`//`、`%`、`**`、`@` |
| `COND_NEGATE` | 条件 `cond` → `not (cond)` | 适用于 `if`、`elif`、`while`、`assert` 的条件表达式；不含三元表达式与推导式条件 |
| `RETURN_NONE` | `return <expr>` → `return None` | 仅带返回值的 `return`；跳过裸 `return` 与 `return None`（含括号包裹的 `None`），避免无变化的恒等变异体 |
| `INPLACE_SWAP`（v1.1） | `+=` ↔ `-=`，`*=` ↔ `/=` | 仅 `AugAssign.operator`（`AddAssign/SubtractAssign/MultiplyAssign/DivideAssign`）；不含其他增强赋值与普通二元运算 |

**作用域规则**：可变异节点必须位于某个 `FunctionDef` 或 `ClassDef` 的**主体（body）**内（允许嵌套）。从节点沿父链能找到定义节点，且进入该定义节点的直接子节点为其 `body` 才算在作用域内；因此模块顶层、装饰器、参数默认值/注解、类基类/关键字参数都被排除。

**改动行相交**：取位点变异目标的 `libcst` 位置范围（行、列均从 1 起，列按 Python 字符串字符计，制表符算 1 字符）；其行范围与 `git diff --unified=0` 新文件侧改动行集合有交集才命中。位置取法：运算符类算子取被替换的运算符 token，`BOOL_FLIP` 取字面量，`COND_NEGATE` 取条件表达式，`RETURN_NONE` 取 `return` 语句起点。

**稳定 ID 与排序**：

```text
<OPERATOR_ID>@<relpath>:<line>:<col>#<sha256(operator_id|relpath|line|col|occurrence_index)[:8]>
```

- `relpath` 为仓库相对 POSIX 路径；`occurrence_index` 对同一文件内 `(operator_id, line, col)` 相同的位点从 0 起编号（正常为 0）。
- 报告中变异体按 `(file, line, col, operator_id, occurrence_index)` 升序排列。

**确定性抽样**：当候选总数超过 `max_mutants` 时，对每个候选计算 `digest = sha256(f"{seed}|{mutant_id}")`，按 `(digest, mutant_id)` 升序取前 `max_mutants` 个，再恢复稳定顺序；`sampling` 块记录 `total_candidates`、`selected`、`max_mutants`、`seed`、`sampled`。该设计不依赖 `random` 模块实现，跨运行/平台确定。

**短表达式**：报告只输出变异前后的短表达式；条件/返回片段先压缩连续空白并去首尾空白，超过 80 字符时截为前 77 字符加 `...`。

### 3.4 变异体证据数据模型（数据类 `MutantEvidence` + SQLite 表 `mutant_evidence`）

Mutagate 将每条变异体证据建模为**证据记录**这一核心领域对象：Python 数据模型中的不可变数据类 `MutantEvidence` 与 SQLite 证据库中的 `mutant_evidence` 表同时存在，字段一一对应、顺序一致。

**（1）Python 数据类** `src/mutagate/models.py`：

```python
@dataclass(frozen=True, slots=True)
class MutantEvidence:
    """One mutant evidence record."""
    run_id: str
    mutant_id: str
    file: str
    line: int
    col: int
    operator_id: str
    original: str
    mutated: str
    verdict: str
    duration_ms: int
    reason: str
    created_at: str
    stable_hash: str
```

**（2）SQLite 表**（`--db <PATH>` 指定的 `evidence.db`）：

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

| 字段 | 类型 | 含义 | 是否参与 `stable_hash` |
|---|---|---|---|
| `run_id` | TEXT | 一次 `check` 运行的 UUID4 十六进制串（32 位），用于区分同库中的不同运行 | 否 |
| `mutant_id` | TEXT | 稳定变异体 ID（`<OP>@<path>:<line>:<col>#<8hex>`） | 是（作为 `id`） |
| `file` / `line` / `col` | TEXT / INT / INT | 仓库相对路径与 1 起始位置 | 是 |
| `operator_id` | TEXT | 算子 ID | 是 |
| `original` / `mutated` | TEXT | 变异前后的短表达式 | 是 |
| `verdict` | TEXT | `KILLED` / `SURVIVED` / `TIMEOUT` / `ERROR` | 是 |
| `duration_ms` | INTEGER | 单变异体执行耗时（毫秒），仅诊断 | 否 |
| `reason` | TEXT | 规范原因文案（不泄露绝对路径与日志） | 否 |
| `created_at` | TEXT | UTC 时间 `YYYY-MM-DDTHH:MM:SSZ`，仅审计 | 否 |
| `stable_hash` | TEXT | 本次报告的 64 位十六进制确定性哈希 | 否（哈希本身） |

**设计约束**：

- 同一运行写入的每行共享 `run_id`、`created_at`、`stable_hash`；`PRIMARY KEY (run_id, mutant_id)` 防止同次运行重复。
- 证据库为追加式：新的运行使用新的 `run_id`，历史行保留；写入前用 `PRAGMA table_info(mutant_evidence)` 校验列顺序与名称，结构与契约不符时报告 `StoreError` 并让 CLI 退出 2。
- `total = 0` 且指定 `--db` 时仍创建库与 `mutant_evidence` 表，但写入 0 行。
- 类 `MutantEvidence` 的 `to_row()`/`from_row()` 与表列顺序一一对应，测试用真实 SQLite 往返验证。

**设计理由**：变异体证据记录是 Mutagate 的核心领域对象。将其建模为不可变数据类并同步写入 SQLite 事实表，既便于在测试中以值对象方式断言，也便于跨运行做历史对比；数据类字段顺序即表列顺序（`MUTANT_EVIDENCE_COLUMNS` 由 `dataclasses.fields(MutantEvidence)` 生成），并记录了报告所需的全部证据字段，使报告与证据库可相互核对（`stable_hash` 与 `mutant_id` 为连接键）。

### 3.5 判定语义设计

| 测试命令结果 | 判定 | 规范 `reason` | 证据含义 |
|---|---|---|---|
| 退出码 `0` | `SURVIVED` | `test command exited with code 0` | 证据缺口：改动被改坏而测试仍通过；不必然等于缺陷（可能等价变异体），必须人工复核 |
| 退出码非 `0` | `KILLED` | `test command failed with exit code <code>` | 测试至少能察觉该改动；包含断言失败与运行期异常，不保证断言精确 |
| 超过单变异体超时 | `TIMEOUT` | `test command exceeded timeout of <sec>s` | 强杀整个进程树；证据不完整，需检查超时设置或变异导致的死循环 |
| 快照/应用/启动失败 | `ERROR` | `failed to prepare isolated snapshot` / `failed to apply mutation` / `failed to start test command` | 工具自身失败；证据不完整 |

**汇总与结论**：`summary.total = killed + survived + timeout + error`；`score = round(killed / total, 4)`，`total = 0` 时为 `0.0`。顶层 `conclusion`：

- `PASS`：`total > 0` 且全部 `KILLED`；
- `NO_MUTANTS`：`total = 0`（基线通过但没有可变异位点，未形成证据）；
- `FAIL`：至少 1 个 `SURVIVED`；
- `INCOMPLETE`：没有 `SURVIVED`，但至少 1 个 `TIMEOUT`/`ERROR`。

### 3.6 报告与确定性设计

**JSON 报告**（`schema_version: "1.0"`）顶层字段：`schema_version`、`tool_version`、`operator_catalog_version`、`base_sha`、`head_sha`、`test_cmd`、`baseline`、`sampling`、`mutants[]`、`summary`、`conclusion`、`advisory`、`stable_hash`。`mutants[]` 每条固定为 `id, file, line, col, operator_id, original, mutated, verdict, duration_ms, reason`。`file` 一律为仓库相对 POSIX 路径，报告不包含临时目录或源仓库绝对路径。

**`stable_hash`** 对以下规范化对象求 SHA-256（`json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`）：

```json
{
  "tool_version": "1.1.0",
  "base_sha": "<full sha>",
  "head_sha": "<full sha>",
  "test_cmd": "{python} -m pytest -q",
  "operator_catalog_version": "1.1",
  "mutants": [
    {"id": "...", "file": "...", "line": 2, "col": 19, "operator_id": "CMP_SWAP",
     "original": ">=", "mutated": ">", "verdict": "SURVIVED"}
  ],
  "summary": {"total": 1, "killed": 0, "survived": 1, "timeout": 0, "error": 0, "score": 0.0}
}
```

其中 `mutants` **按 `id` 字典序升序**排列（与报告展示顺序不同）。不包含：`duration_ms`、`baseline`、`sampling`、`jobs`、`reason`、`conclusion`、`advisory`、时间戳、`run_id`、`created_at`。这样：同一证据重复运行哈希一致；`--advisory` 与 `--jobs` 不改变哈希；耗时抖动不影响确定性门禁；修改配置/种子/上限/测试命令/工具版本/算子目录版本会改变证据，也应改变哈希（v1.1.0 因版本与目录版本变化，哈希相对 v1.0.0 变化属预期）。

**HTML 报告**：单文件自包含 UTF-8 HTML，内联 CSS 与内联 SVG；无 `<script>`、无外部 CSS/JS/字体/图片/CDN/链接；展示结论、统计卡片、判定分布环图、证据缺口表、全部变异体表、运行上下文（基线/抽样/算子目录）、复现命令（`--repo .`）与判读说明；所有动态文本经 HTML 转义，防止源码片段或路径注入。终端报告包含摘要、每个变异体、证据缺口/不完整列表、结论行与 `stable_hash`。

**Markdown 报告（v1.1）**：`markdown.py` 渲染 GitHub 风格 Markdown，包含结论、汇总表、证据缺口/不完整表、全部变异体表、`stable_hash`、复现命令与判读说明；表格单元格转义 `|` 与换行，输出确定且可离线阅读，适合直接贴入 PR 评论。`--jobs N` 的并行度不进入报告与哈希，因此串行与并行运行的 `stable_hash` 相同。

**`history` / `compare`（v1.1）**：`history` 将 `mutant_evidence` 表按 `run_id` 首次出现顺序分组为 `RunSummary`（含 `gap_ids`），`compare` 按稳定 `mutant_id` 计算 `new_mutants`、`removed_mutants`、`new_gaps`、`resolved_gaps`、`new_incomplete`、`resolved_incomplete`、`verdict_changes`，并给出 `same_stable_hash`、`regressed`、`improved` 与 `trend`（`improved/regressed/mixed/unchanged`）。`SELECTOR` 可为完整 `run_id` 或 `stable_hash` 前缀（至少 4 位，匹配多次取最新）。

### 3.7 关键设计权衡

1. **`libcst` vs `ast`/字符串替换**：`ast` 不保留注释与格式且改写需要重新生成代码；字符串替换难以保证语法结构精确。`libcst` 提供无损 CST 与精确位置元数据，改写后保留其余格式并可重新解析校验，适合“只改一处”的变异测试。代价是第三方依赖（课程鼓励使用）与对复杂语法节点结构的理解成本。
2. **`git archive` 快照 vs `git worktree`/`git checkout`**：后者会写入源仓库的 `.git` 元数据（worktree 注册、索引等），违背“绝不修改源仓库”的要求；`git archive` 只读对象库并导出纯文件树，隔离性更好。
3. **确定性哈希抽样 vs `random.sample`**：`random.sample` 的算法在不同 Python 版本间不保证完全一致；种子绑定 SHA-256 排序规则简单、可审计、跨平台确定，且容易在测试中复算。
4. **`--no-renames`**：重命名检测在不同 Git 版本/阈值下可能变化；关闭重命名检测后重命名按“删除旧文件 + 新增新文件”处理，新文件全部行视为改动行，偏保守但不会漏掉证据，且行为确定。
5. **`NO_MUTANTS` 退出 0 但不算 100%**：按退出码契约的字面定义，不存在 SURVIVED/TIMEOUT/ERROR 时返回 0；但报告用独立结论 `NO_MUTANTS`、`score=0.0`、提示“未形成测试有效性证据”，避免让人误以为测试很强。
6. **单变异体 `ERROR` 退出 1 而非 2**：契约规定已进入评估阶段后，单个变异体的工具失败记为 `ERROR` 并使整体证据不完整（退出 1），报告仍输出其余结果；而基线失败、配置/用法/环境错误属于门禁前置失败，退出 2。两者都遵循“错误绝不等于安全”。

---

## 第 4 章 系统实现（一）：执行与判定

> 本章对应成员 C 的论文分工（实现：执行与判定），并综合成员 A（`diffscope`/`engine`）与成员 B（`mutators`）的模块实现说明。

### 4.1 开发环境与依赖

| 项目 | 本地实测（2026-12-19） | 说明 |
|---|---|---|
| 操作系统 | Windows（Git Bash 与 PowerShell 可用） | CI 目标为 `ubuntu-latest` |
| Python | 3.13.14 | 要求 ≥ 3.11；CI 矩阵 3.11/3.12 |
| pip | 26.1.2 | 可编辑安装 `pip install -e ".[dev]"` |
| Git | 2.55.0.windows.3 | 只读命令：`rev-parse`、`archive`、`diff` |
| 运行时依赖 | `libcst 1.9.0` | 另有传递依赖 `pyyaml-ft 8.0.0`（由 libcst 引入） |
| 开发依赖 | `pytest 9.2.0`、`ruff 0.17.8` | 测试与静态检查 |

`pyproject.toml` 使用 `setuptools` 构建后端，声明 `requires-python = ">=3.11"`、依赖 `libcst>=1.4,<2`、可选开发依赖 `pytest>=8`、`ruff>=0.6`，并注册控制台脚本 `mutagate = "mutagate.cli:main"`。安装后 `mutagate --version` 与 `python -m mutagate --version` 输出一致，版本从 `importlib.metadata.version("mutagate")` 读取。

### 4.2 变更定位（`diffscope/`）

**（1）只读 Git 封装（`git.py`）**

- `run_git(repo, args)` 以参数列表调用 `git -C <repo> -c core.quotepath=false ...`，不经过 shell；`FileNotFoundError` 转为 `DiffScopeError("git executable not found on PATH")`。
- `validate_repository(repo)` 检查目录存在且 `git rev-parse --git-dir` 成功，支持普通仓库与裸仓库。
- `resolve_commit(repo, ref)` 拒绝空串、以 `-` 开头、含 NUL/换行的 ref，使用 `git rev-parse --verify --end-of-options "<ref>^{commit}"` 解析为完整 SHA（40/64 位十六进制）并转小写。拒绝 `-` 开头防止选项注入。

**（2）只读快照（`snapshot.py`）**

`export_snapshot(repo, commit, dest)` 调用 `git archive --format=tar <commit>`（捕获二进制 stdout），在内存中打开 tar 并逐成员安全解包：

- 若成员路径为绝对路径或包含 `..`，抛出 `DiffScopeError` 并清理目标目录；
- 仅创建目录与普通文件；符号链接、设备等特殊条目被跳过（不在快照中物化）；
- 普通文件复制字节并尽量保留权限位（`os.chmod`）；目标目录必须不存在，避免污染已有目录。

该实现不调用 `git checkout`/`git worktree`/`git add`，因此源仓库的工作区、索引、引用与 HEAD 均不被修改；也没有 `.git` 目录进入快照，后续测试在独立临时副本中运行。

**（3）新侧改动行（`changes.py`）**

- `changed_python_files(repo, base_sha, head_sha)` 先执行：

```text
git diff --name-only -z --diff-filter=ACMR --no-renames <base> <head> -- *.py
```

再按文件执行：

```text
git diff --unified=0 --no-color --no-ext-diff --no-renames <base> <head> -- <path>
```

- 用正则 `^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@` 解析 hunk 头：新侧起始行 `c`、计数 `d`（缺省 1）；`d > 0` 时把 `[c, c+d-1]` 加入改动行集合；纯删除 hunk（`d = 0`）忽略；文件删除不参与；`--no-renames` 下重命名文件按新增文件处理，全部行视为改动行。
- 结果按 POSIX 路径排序，返回 `ChangedFile(path, changed_lines)`；`tests/` 等过滤在后续路径规则中完成，保证 diffscope 本身只负责“改动行事实”。

**（4）路径过滤（`path_filter.py`）**

`is_mutable_python_path(relpath, include, exclude)` 按契约顺序判断：后缀必须为 `.py`；任一路径分量不得属于 `.git`、`.hg`、`.svn`、`.venv`、`venv`、`env`、`.tox`、`.nox`、`__pycache__`、`.pytest_cache`、`.mypy_cache`、`.ruff_cache`、`build`、`dist`、`node_modules`、`site-packages`、`tests`；文件名不得匹配 `test_*.py`、`*_test.py` 或等于 `conftest.py`；再应用用户 `exclude`，最后若 `include` 非空则必须命中至少一条。模式匹配支持 `fnmatchcase` 通配符与无通配符时的路径/目录前缀。

### 4.3 变异生成（`mutators/`）

**（1）位点收集**

`generate_candidates(relpath, source, changed_lines, ignore_operators=())` 在解析前先校验 `ignore_operators` 均为合法算子 ID；随后用 `MetadataWrapper(cst.parse_module(source))` 包装模块，运行 `_SiteCollector`（依赖 `PositionProvider` 与 `ParentNodeProvider`）。核心作用域判断如下：

```python
def _in_scope(self, node: cst.CSTNode) -> bool:
    child = node
    parent = self.get_metadata(ParentNodeProvider, node, None)
    while parent is not None:
        if (isinstance(parent, (cst.FunctionDef, cst.ClassDef))
                and getattr(parent, "body", None) is child):
            return True
        child = parent
        parent = self.get_metadata(ParentNodeProvider, parent, None)
    return False
```

从节点沿父链上行，只有“进入 `FunctionDef`/`ClassDef` 时经过的直接子节点恰好是其 `body`”才算在作用域内。因此嵌套函数、类方法、类体语句均计入，而模块顶层、装饰器、参数默认值/注解、类基类/关键字参数被自然排除。

各算子收集逻辑：

- `CMP_SWAP`：遍历 `Comparison.comparisons` 的每个 `ComparisonTarget.operator`，仅映射 `Equal/NotEqual/LessThan/LessThanEqual/GreaterThan/GreaterThanEqual` 六种；以运算符 token 的位置判断改动行相交并记录位置；链式比较为每个运算符生成独立位点（`index` 记录目标下标）。
- `BOOL_FLIP`：匹配 `Name("True")` / `Name("False")`。
- `BOOLOP_SWAP`：匹配 `BooleanOperation.operator` 为 `And`/`Or`；`libcst` 将 `a and b and c` 解析为嵌套二元结构，因此两个 `and` 各生成一个候选（分别改内层/外层，互不影响）。
- `ARITH_SWAP`：匹配 `BinaryOperation.operator` 为 `Add/Subtract/Multiply/Divide`；一元运算、`//`、`%`、`**`、`@` 与增强赋值不在映射表中。
- `COND_NEGATE`：在 `visit_If`/`visit_While`/`visit_Assert` 中以 `test` 表达式为位置与相交判断对象（`elif` 在 libcst 中是嵌套在 `orelse` 的 `If`，同样被访问）；不访问 `IfExp` 或推导式条件。
- `RETURN_NONE`：匹配 `Return` 且 `value is not None`；若 `value` 是 `Name("None")`（包括带括号的 `(None)`）则跳过，避免生成与原文相同的恒等变异体；以 `Return` 节点起点为位置。
- `INPLACE_SWAP`（v1.1）：在 `visit_AugAssign` 中匹配 `AugAssign.operator` 为 `AddAssign/SubtractAssign/MultiplyAssign/DivideAssign`，分别映射到 `-=`/`+=`/`/=`/`*=`；以增强赋值运算符 token 的位置判断改动行相交；不改普通二元运算与其他增强赋值。

**（2）单点改写**

每个位点保存目标节点对象引用与下标。对每个位点新建 `_SingleSiteTransformer(site)`，用 `original_node is self.site.target` 精确匹配目标，只改写这一处：

- 比较/布尔/算术运算符：构造对应新运算符类，沿用旧运算符的 `whitespace_before` 与 `whitespace_after`，从而保留 `x=a<b` 这类紧凑写法为 `x=a<=b`，不破坏文件其余格式。
- `BOOL_FLIP`：`Name.value` 在 `True`/`False` 间切换。
- `COND_NEGATE`：`libcst` 没有独立的括号表达式节点，括号存储为表达式节点的 `lpar`/`rpar` 字段；因此实现为 `UnaryOperation(operator=Not(), expression=test.with_changes(lpar=(LeftParen(),), rpar=(RightParen(),)))`，代码生成即 `not (cond)`，并保留条件内部原有格式（含多行条件）。对 `if`/`elif`/`while`/`assert` 分别实现 `leave_If`/`leave_While`/`leave_Assert`。
- `RETURN_NONE`：`value` 替换为 `cst.Name("None")`。
- `INPLACE_SWAP`（v1.1）：在 `leave_AugAssign` 中匹配目标节点，构造对应的 `SubtractAssign/AddAssign/DivideAssign/MultiplyAssign`，同样沿用旧运算符前后空白（例如 `a+=b` → `a-=b`）。

改写后用 `cst.parse_module(mutated_source)` 重新解析校验；若内部校验失败则抛出 `MutationGenerationError`，不静默产出不可解析的变异体。测试中对所有算子生成的变异源码还额外执行 `compile()` 校验。

**（3）稳定 ID、排序与抽样**

位点按 `(line, col, operator_id, seq)` 排序后，对相同 `(operator_id, line, col)` 计数得到 `occurrence_index`，调用 `make_mutant_id` 生成 ID；候选最后按 `(file, line, col, operator_id, occurrence_index)` 排序。`sample_candidates` 实现契约 §5.3：未超限时全部选中（`sampled=False`）；超限时按 `sha256(f"{seed}|{mutant_id}")` 升序取前 `max_mutants` 个，再恢复稳定顺序，返回 `SamplingInfo`。跨文件汇总时由 `engine` 先合并再按同一排序键排序后抽样。

### 4.4 隔离执行与判定（`runner/`）

**（1）测试命令解析与执行（`process.py`）**

- `resolve_test_command(template)` 仅替换 `{python}` 占位符：Windows 使用 `subprocess.list2cmdline([sys.executable])`，POSIX 使用 `shlex.quote(sys.executable)`；未含占位符时原样返回。
- `run_test_command(template, cwd, timeout_sec, env=None)` 经 `shell=True` 在副本根目录运行命令，标准输出/错误重定向到 `subprocess.DEVNULL`（报告不需要完整测试日志，同时避免大输出占用内存或管道阻塞）；子进程环境继承当前进程并强制 `PYTHONDONTWRITEBYTECODE=1`，避免字节码缓存污染。
- 进程组/进程树：POSIX 使用 `start_new_session=True` 创建新会话，超时时 `os.killpg(os.getpgid(pid), SIGKILL)`；Windows 使用 `CREATE_NEW_PROCESS_GROUP`，超时时调用 `taskkill /F /T /PID <pid>`（超时 10 秒）并兜底 `proc.kill()`，随后 `communicate(timeout=5)` 回收，仍超时再 `kill`/`wait`。
- 耗时用 `time.perf_counter()` 计算并四舍五入为整数毫秒；启动失败（`OSError`）返回 `start_error="failed to start test command"`，不泄露路径。

**（2）隔离副本与判定（`executor.py`）**

`IsolatedExecutor(snapshot_dir, test_cmd, timeout_sec, temp_root=None, env=None)`：

- `_make_workdir()` 在 `temp_root`（系统临时目录或 `engine` 提供的子目录）下创建 `mutagate-run-*` 临时目录，用 `shutil.copytree(..., dirs_exist_ok=True, ignore=...)` 复制不可变快照，忽略 `__pycache__`、`.pytest_cache`、`.mypy_cache`、`.ruff_cache`、`*.pyc`、`*.pyo`。若复制失败则清理并抛出，由调用方转为 `ERROR`（变异体）或 `BaselineResult(passed=False, reason="failed to prepare isolated snapshot")`（基线）。
- `_apply_mutation(workdir, candidate)`：将候选的 POSIX 相对路径解析到副本内，拒绝绝对路径、空路径与 `..`；校验目标位于副本根内且已存在（防止把缺失文件当成“新建后测试仍通过”的假证据）；以字节写入 `mutated_source`，避免平台换行转换。
- `run_baseline()`：在未变异副本上运行测试命令；仅退出码 0 视为通过；超时、非 0、准备失败都返回 `passed=False` 及规范原因。
- `run_mutant(candidate)`：准备独立副本 → 应用单点变异 → 运行测试命令 → 判定：`timed_out`→`TIMEOUT`；`start_error`→`ERROR`；退出码 0→`SURVIVED`；否则→`KILLED`。无论成功失败，`finally` 都清理临时副本。基线与每个变异体都重新从不可变快照复制，因此前一个变异体产生的缓存/文件不会影响后一个变异体。

**（3）并行调度（`scheduler.py`，v1.1）**

`run_mutants(executor, candidates, jobs=1)` 在 `jobs == 1` 或仅 1 个候选时顺序执行；`jobs > 1` 时使用 `ThreadPoolExecutor(max_workers=min(jobs, len(candidates)))` 并行调用 `executor.run_mutant`。由于每个变异体在独立副本中运行，线程间不共享可变状态；`pool.map` 按输入顺序返回结果，因此报告顺序与 `stable_hash` 与串行一致。`safe_run` 捕获 worker 的未预期异常并转为 `MutantOutcome(verdict="ERROR", reason="unexpected runner error: <ExceptionType>")`，保证单个异常不使整次检查崩溃。`jobs < 1` 抛出 `ValueError`（配置层已先校验并退出 2）。

### 4.5 流程编排与错误处理（`engine.py`）

`run_check(repo, base, head, config, advisory=False)` 的编排如下：

1. 校验仓库并解析 `base`/`head` 为完整 SHA；失败抛 `CheckError`（CLI 退出 2）。
2. 在 `tempfile.TemporaryDirectory(prefix="mutagate-check-")` 内导出 `head` 快照 `snapshot/`。
3. 创建 `IsolatedExecutor`（`temp_root=temp/runs`）并运行基线；若未通过抛出 `BaselineFailed(baseline)`，不继续、不生成任何记录。
4. 调用 `_collect_candidates`：对 `changed_python_files` 过滤路径；从快照读取 UTF-8 源码；调用 `generate_candidates`；无法读取/解析/生成时抛出 `CheckError`（退出 2）。合并后按规范顺序排序。
5. `sample_candidates(candidates, config.max_mutants, config.seed)` 得到选中列表与 `SamplingInfo`。
6. 通过 `runner.scheduler.run_mutants(executor, selected, jobs=config.jobs)` 执行选中的变异体得到 `outcomes`（`jobs=1` 顺序、`jobs>1` 并行，结果顺序固定）。
7. 退出临时目录上下文后，构造 `mutants[]` 字典、`summary`、`conclusion` 与报告字典；先求 `stable_hash`，再写入报告；生成 `run_id`/`created_at` 并构造与报告一一对应的 `MutantEvidence` 记录元组。
8. 原始退出码：`PASS`/`NO_MUTANTS` → 0，其余 → 1；若 `advisory=True` 则把结果强制为 0；`CheckError`/`BaselineFailed`/`ConfigError` 等异常由 CLI 统一转为 2，不受 `advisory` 影响。

**错误分层**：

| 层级 | 异常/处理 | 退出码或判定 |
|---|---|---|
| 用法/配置/环境/仓库/分析/基线/写入失败 | `ConfigError`、`CheckError`、`BaselineFailed`、`StoreError`、`OSError` | CLI 捕获，stderr 输出错误，退出 2 |
| 单个变异体执行失败 | 复制/应用/启动失败 | 该变异体 `ERROR`，整体退出 1（证据不完整） |
| 测试结果分类 | 退出 0/非 0/超时 | `SURVIVED`/`KILLED`/`TIMEOUT` |

### 4.6 关键实现问题与解决

1. **`libcst` 没有 `ParenthesizedExpression` 节点**：最初尝试构造括号节点时发现 `libcst` 仅提供 `lpar`/`rpar` 字段；改用 `expr.with_changes(lpar=(LeftParen(),), rpar=(RightParen(),))` 并验证了对 `if`、`elif`、多行条件与复合条件生成 `not (cond)` 的可解析代码。
2. **替换运算符时丢失空白**：直接构造新运算符会使用默认空白，可能改变 `x=a<b` 的紧凑格式；实现中复制旧运算符的 `whitespace_before`/`whitespace_after`，保证其余格式不变。
3. **`occurrence_index` 的稳定唯一性**：同一行同一列在极少数嵌套结构中可能出现多个同算子位点；先按 `(line, col, operator_id, seq)` 排序再对同键从 0 编号，使 ID 材质与 `occurrence_index` 定义一致。
4. **Windows 进程树清理**：仅 `proc.kill()` 只能杀掉 `shell=True` 启动的 `cmd.exe`，子 Python/pytest 仍可能存活并写出标记文件；实现采用 `taskkill /F /T /PID` 杀整棵树，POSIX 采用新会话 + `killpg`；单元测试用“孙进程睡眠后写标记文件”的方式验证树杀，修复后标记文件不再出现。
5. **测试稳定性与真实超时的区分**：首轮验收中，超时门禁测试把嵌套 pytest 启动放进 1 秒超时窗口，导致基线偶发超时；修复不是放宽产品超时，而是把该门禁测试的测试命令改为直接检查 `app.add(2, 1)` 的脚本，使基线稳定在毫秒级，同时保留“变异分支睡眠超过超时并尝试写标记”的树杀验证；另将耗时断言改为下界校验，避免机器负载导致偶发失败（详见 `docs/verification-log.md` 的调试记录）。
6. **报告不泄露绝对路径**：`run_test_command` 丢弃测试输出，`ERROR` 原因只使用规范文案；`engine` 报告的 `file` 均为仓库相对路径；测试断言临时目录字符串不出现在 JSON/HTML 中。
7. **SQLite 结构校验顺序**：先 `CREATE TABLE IF NOT EXISTS`，再用 `PRAGMA table_info(mutant_evidence)` 校验列，最后才创建索引；否则旧的不兼容表会在建索引时抛出普通 `OperationalError`，掩盖“schema 不兼容”的明确错误。调整后不兼容库能报告 `incompatible schema` 并退出 2。
8. **`git archive` 解包安全**：不直接 `extractall`，而是逐成员检查绝对路径/`..`，仅物化普通文件与目录，跳过符号链接与特殊文件，避免 tar 路径穿越与快照内出现不可控链接。

---

## 第 5 章 系统实现（二）：报告、证据库与 CLI

> 本章对应成员 D 的论文分工（实现：报告与可视化）。

### 5.1 配置实现（`config.py`）

- 使用 Python 3.11 标准库 `tomllib` 解析 TOML；`Config` 为不可变 dataclass，字段默认值与契约一致。
- 允许键集合固定为 8 个（v1.1 新增 `jobs`）；先检查未知键并一次性列出；逐键校验：`test_cmd` 去空白后非空；`include`/`exclude` 必须为字符串数组且每项非空；`timeout_sec`/`max_mutants`/`jobs` 必须为整数且 ≥ 1（显式拒绝 `bool`，因为 Python 中 `bool` 是 `int` 子类）；`seed` 必须为整数（可为负）；`ignore_operators` 逐项核验为 v1.1 算子 ID 并去重保序。
- `load_config(repo_root, explicit_path)`：显式路径必须存在且为文件；否则读取 `<repo>/mutagate.toml`（存在但不是文件也报错）；不存在返回默认 `Config()`。
- `resolve_config` 应用 CLI 覆盖（含 `--jobs`）并复用同样的校验函数（错误信息标注 `cli` 与参数名）。

### 5.2 报告实现（`report/`）

**（1）汇总、结论与 `stable_hash`（`core.py`）**

- `build_summary(verdicts)` 统计四类判定，校验未知判定并抛 `ValueError`；`score = round(killed/total, 4)`，`total=0` 时为 `0.0`。
- `derive_conclusion(summary)` 按 §3.5 返回 `NO_MUTANTS`/`FAIL`/`INCOMPLETE`/`PASS`。
- `canonical_stable_material(report)` 仅抽取契约规定字段；`mutants` 按 `id` 排序；`json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":"))` 后 UTF-8 编码求 SHA-256，得到 64 位小写十六进制。

**（2）终端渲染（`terminal.py`）**

输出标题（版本）、`Base`/`Head` 短 SHA、测试命令、基线（PASS、退出码、耗时）、抽样状态、每个变异体一行（判定、ID、位置、算子、`original -> mutated`、耗时）加 `reason`、证据缺口列表、证据不完整列表（如有）、汇总（各计数与百分比 score）、结论行、`stable_hash`。结论行对 `PASS` 注明“KILLED 可能由断言失败或运行期异常导致”，对 `FAIL` 注明“SURVIVED 不必然等于缺陷，但必须人工复核”，`NO_MUTANTS` 明确“未形成测试有效性证据”，`advisory` 模式附加说明但不改变判定。

**（3）JSON 渲染（`json_report.py`）**

`json.dumps(report, ensure_ascii=False, indent=2) + "\n"`；字段顺序由构造顺序保证，可被测试完整往返解析。

**（4）HTML 渲染（`html.py`）**

- 采用 `html.escape(str(value), quote=True)`（`_e` 辅助函数）转义一切动态文本（路径、ID、短表达式、原因、测试命令、SHA、哈希），从根上防止注入；模板字符串本身只包含受控的 HTML/CSS/SVG 结构。
- **内联 CSS**：使用 CSS 自定义属性定义浅色主题，并通过 `@media (prefers-color-scheme: dark)` 提供深色主题；响应式布局（窄屏单列/两列统计卡片）；打印友好。无外部字体、图片或样式表。
- **内联 SVG 环图**：`_donut_svg(summary)` 用 4 个 `<circle>` 段（KILLED/SURVIVED/TIMEOUT/ERROR）按 `stroke-dasharray` 与累计 `stroke-dashoffset` 绘制；`total=0` 时画灰色空环，中心显示 `—` 与“无变异体”而不是 100%。
- **页面结构**：顶部品牌与 schema/目录/版本/advisory 状态；结论标题与说明；Base/Head 完整 SHA、测试命令、完整 `stable_hash`；统计卡片；证据缺口表（`SURVIVED`，无则提示）；全部变异体表（判定徽章、ID、位置、算子、变异、耗时、原因）；可选的“证据不完整”表（`TIMEOUT`/`ERROR`）；复现命令（固定 `--repo .`，附注保留同一 `mutagate.toml` 配置）与运行上下文（基线、抽样、算子目录）；判读说明；页脚显示版本与哈希前缀。
- **离线与零脚本**：生成的 HTML 不包含 `<script>`、`<link>`、`<img>`、`<a href>`、`http://` 或 `https://`；测试对含恶意片段的报告断言原始 `<script>`/`<img>` 不会出现，且转义文本存在。示例文件 `examples/weak_cmp_swap.html` 与 `examples/strong_boolop_swap.html` 由真实 CLI 生成，节点配对由静态检查验证（section/div 开闭数量一致，无 script/link/img/a 标签）。

**（5）Markdown 渲染（`markdown.py`，v1.1）**

`render_markdown(report)` 生成 GitHub 风格 Markdown：标题与结论块、`Base`/`Head`/`test_cmd`/`stable_hash`/工具版本/基线/抽样列表、汇总表、证据缺口表（`SURVIVED`）、可选“证据不完整”表（`TIMEOUT`/`ERROR`）、全部变异体表、复现命令（`--repo .`）与判读说明。`_cell()` 对表格单元格转义反斜杠与 `|` 并把换行折叠为空格，`_code()` 再用反引号包裹；测试验证含 `|` 与换行的短表达式不会破坏 7 列表格。输出无时间戳、确定性，可直接贴入 PR 评论或文档。

### 5.3 证据库与历史对比实现（`store.py`、`history.py`）

- `MutantEvidence` 数据类字段顺序即表列顺序（`MUTANT_EVIDENCE_COLUMNS` 由 `dataclasses.fields(MutantEvidence)` 生成），`MUTANT_EVIDENCE_REQUIRED_COLUMNS` 记录契约要求的 10 个必备列并作为测试断言。
- `write_records(path, records)`：要求父目录存在；连接 SQLite → 建表（若不存在）→ 校验列 → 建索引 → 用参数化 `executemany` 插入全部记录 → 提交 → 关闭。失败统一转为 `StoreError`（不暴露底层细节）；空记录列表仍完成建表。
- `fetch_records(path, run_id=None)`：数据库文件不存在时报 `StoreError`；按 `rowid` 插入顺序读取并用 `MutantEvidence.from_row` 还原；`table_columns(path)` 返回表列名。
- `fetch_runs(path)`（v1.1）：按 `rowid` 读取全部行并按 `run_id` 首次出现顺序分组，返回 `(run_id, records)` 列表；零变异体运行在 `mutant_evidence` 表中没有行，无法从该表还原（文档如实说明）。
- 表结构不兼容（例如旧库只有两列）时，`_validate_columns` 抛出 `StoreError("existing mutant_evidence table has an incompatible schema")`，CLI 退出 2；测试验证该分支。追加写入保留旧 `run_id` 记录。
- `history.py`（v1.1）定义 `RunSummary`（`run_id, created_at, stable_hash, total, killed, survived, timeout, error, score, gap_ids`）、`VerdictChange` 与 `Comparison`：
  - `collect_history(db)` 按写入顺序返回所有运行的摘要；`resolve_run(db, selector)` 先精确匹配 `run_id`，再按 `stable_hash` 前缀（至少 4 位，匹配多次取最新）解析，空选择器/过短前缀/无匹配均抛出 `HistoryError`。
  - `compare_evidence(before, after)` 按 `mutant_id` 计算新增/移除变异体、新增/已解决证据缺口、新增/已解决不完整项与判定变化；`regressed = bool(new_gaps or new_incomplete)`，`improved = bool(resolved_gaps or resolved_incomplete)`，`trend` 据此取 `mixed/regressed/improved/unchanged`；`same_stable_hash` 标记两次运行哈希是否一致。
  - `render_history`/`render_comparison` 输出终端文本；`history_json`/`comparison_json` 输出带 `schema_version: "1.0"` 的 JSON。

### 5.4 CLI 实现（`cli.py`、`__main__.py`）

- 使用 `argparse`，`prog="mutagate"`，子命令 `check`、`list-operators`、`history`、`compare`（必选）；`--version` 使用 `argparse` 的 `version` action，输出 `mutagate <版本>`。
- `check` 参数默认值设为 `None` 以便区分“未提供”与显式值，再由 `resolve_config` 按“CLI > 配置 > 默认”合并；`--format` 限定 `terminal|json|html|markdown`；`--jobs` 为整数（≥ 1）；整数参数由 `argparse` 做基础类型检查（非法即由 argparse 退出 2），范围检查在 `resolve_config` 中完成。
- `_run_check_command` 流程：加载/合并配置（`ConfigError`→2）→ `run_check`（`BaselineFailed`→stderr 输出“mutagate: 基线测试未通过，不进行测试有效性评估（原因）”，退出 2；`CheckError`→2）→ 如指定 `--db` 则写库（`StoreError`→2）→ 渲染报告（渲染异常→2）→ 写 `--output` 文件（`OSError`→2）或写 stdout → 返回 `outcome.exit_code`。
- `history` 子命令校验 `--limit`（如提供则 ≥ 1），调用 `collect_history` 后按需截取最近 N 次，输出 `render_history` 或 `history_json`；`compare` 子命令调用 `compare_runs` 输出 `render_comparison` 或 `comparison_json`；两者的 `HistoryError` 统一转 stderr 并退出 2，成功退出 0。
- 终端模式且指定 `--db` 时，在终端报告末尾附加“已写入证据库: <路径>（表 mutant_evidence，N 行）”；JSON/HTML/Markdown 报告本身不包含此本地路径。
- `_emit` 在控制台编码不支持输出字符时回退为向 `stdout.buffer`/`stderr.buffer` 写 UTF-8 字节，保证中文与特殊符号（如 `↔`）在非 UTF-8 控制台也能输出。
- `__main__.py` 支持 `python -m mutagate`；`pyproject.toml` 的 `[project.scripts]` 支持安装后的 `mutagate` 命令，两者调用同一 `main()`。

### 5.5 打包与版本

- `pyproject.toml`：`setuptools.build_meta`，`package-dir = {"" = "src"}`，自动发现 `mutagate` 与子包；`[project.optional-dependencies].dev = ["pytest>=8", "ruff>=0.6"]`；`[tool.ruff]` 行宽 100、目标 `py311`、规则集 `E,F,I,UP,B`（忽略 `E501`）；`[tool.pytest.ini_options]` 设置 `testpaths=["tests"]`、`pythonpath=["."]`（使测试可导入 `verify` 与 `tests.helpers`），并设置 `tmp_path_retention_policy="all"`、`tmp_path_retention_count=10000` 以保留 pytest 会话临时目录、避免受限环境中批量删除临时夹具目录的噪声（见 §6.6 环境记录）。
- 版本单一口径：`_version.py` 的 `get_version()` 调用 `importlib.metadata.version("mutagate")`，仅在未安装的源码树（`PackageNotFoundError`）返回 `0.0.0+not-installed` 占位，不维护第二份版本号。开发起点为 `0.1.0`，v1.0.0 发布后按 ADR-003 在 `pyproject.toml` 升至 `1.1.0` 并重新执行可编辑安装；`OPERATOR_CATALOG_VERSION` 同步升至 `1.1`。
- 仓库内使用 Conventional Commits 与计划 Issue 编号（如 `feat(mutators): ... (#4)`、`(#15)`、`(#16)`），按模块拆分逻辑提交，历史 tag `v1.0.0` 保留，最终打 annotated tag `v1.1.0`；贡献统计脚本与 CI 配置见第 6 章与附录 B。

---

## 第 6 章 测试与验证

> 本章对应成员 E 的论文分工（测试验证、局限与未来工作）。所有数字与哈希均来自 2026-12-18（v1.0.0）、2026-12-19（v1.1.0）及 2026-12-21 合并后的本地实际运行，完整命令输出见 `docs/verification-log.md`；GitHub Actions 云端运行结果来自 2026-12-21 的实际运行（PR #4 与 main push）。

### 6.1 测试策略

采用四层验证：

1. **模块单元测试**：`tests/test_models.py`、`test_diffscope.py`、`test_mutators.py`、`test_runner.py`、`test_config.py`、`test_store.py`、`test_report.py`、`test_cli_basic.py`、`test_history.py`、`test_contribution_stats.py`，覆盖字段/ID/作用域/7 个算子改写/抽样、快照只读与路径过滤、超时树杀、并行调度顺序与异常、配置校验（含 `jobs`）、schema、HTML/Markdown 转义、历史摘要、运行解析、前后对比分类与趋势等。
2. **夹具端到端测试**：`tests/test_fixtures_e2e.py` 用 `verify/fixture_repo.py` 为 14 对夹具构建确定性临时 Git 仓库，调用真实 CLI（`python -m mutagate check ... --format json`），精确断言退出码、`mutants[]` 全字段、ID、summary、conclusion 与 `stable_hash`。
3. **质量门禁测试**：`tests/test_quality_gates.py` 覆盖基线失败→2 无产物、源仓库隔离、超时强杀、确定性、`--jobs` 并行与串行哈希一致、`--advisory`、配置非法→2、配置发现与 CLI 覆盖、抽样、`mutant_evidence` 入库/追加往返、无变异体、输出/DB 失败、HTML/JSON/Markdown 文件与坏仓库/坏 ref。
4. **发布验收**：`python verify/acceptance.py` 串联 help、version、operators、fixtures、examples、ruff、pytest 共 7 项，全部通过才输出 `ACCEPTANCE: PASS (7/7)`。

夹具与 `expected.yaml` 在测试运行前已冻结；v1.1 仅按 ADR-003 新增 `INPLACE_SWAP` 两对夹具，既有 12 对夹具与期望逐字节未变。测试过程中的不稳定均来自测试/环境本身（v1.0.0 的超时窗口设置见 §6.6；v1.1 的本机临时目录批量删除保护见 §6.6），通过修改测试代码或 pytest 保留策略修复，未修改夹具期望或产品判定语义。

### 6.2 测试环境与命令

```bash
python -m pip install -e ".[dev]"
python -m ruff check .
python scripts/build_fixtures.py --check
python -m pytest -q
python scripts/generate_examples.py --check
python verify/acceptance.py
```

本地实测环境：Windows、Python 3.13.14、Mutagate 1.1.0、Git 2.55.0.windows.3、`libcst 1.9.0`、`pytest 9.2.0`、`ruff 0.17.8`。GitHub Actions 云端运行（2026-12-21）：PR #4 CI 成功（1m 0s，Python 3.11/3.12，<https://github.com/KlldYKG/mutagate/actions/runs/50711628637>）；合并后 `main` push 运行 #2（59s，<https://github.com/KlldYKG/mutagate/actions/runs/50711847543>）与 #3（52s，<https://github.com/KlldYKG/mutagate/actions/runs/50712692471>）均成功，仅有 `actions/checkout@v4` 与 `actions/setup-python@v5` 的 Node.js 20 弃用 warning；全部运行见 <https://github.com/KlldYKG/mutagate/actions>。合并后在 LF 临时克隆中本地复验 `ACCEPTANCE: PASS (7/7)`、`163 passed in 125.69s`。

### 6.3 夹具矩阵与实测结果

**夹具设计**：每个夹具只含 `app.py` 与 `tests/test_app.py`；`base/`、`head/` 为两个快照，`expected.yaml` 记录预期退出码与变异体清单。弱夹具的 head 改动由不充分测试覆盖，强夹具的 head 在改动生产代码的同时更新测试断言。14 对夹具的“改动行 → 被变异体 → 预期结果”设计如下（表 6-1）：

| 算子 | 弱夹具设计（预期退出 1） | 强夹具设计（预期退出 0） |
|---|---|---|
| `CMP_SWAP` | head 把 `>` 改成 `>=`；测试只验证 `age=20`，`>=` 变异回 `>` 后仍通过 | head 同步加 18/17 边界断言；`>` 变异使 18 岁断言失败 |
| `BOOL_FLIP` | head 把 `False` 改成 `True`；测试只断言返回 `bool`，变异回 `False` 仍通过 | head 测试改为断言开关为真，`False` 变异被捕获 |
| `BOOLOP_SWAP` | head 把 `or` 改成 `and`；测试只覆盖 `(True, True)`，变异回 `or` 仍通过 | head 用真值表断言 `(True, False)` 被拒，`or` 变异被捕获 |
| `ARITH_SWAP` | head 把 `-` 改成 `+`；测试只用 `fee=0`，`+` 与 `-` 结果相同 | head 用 `fee=5` 断言，`-` 变异改变结果被捕获 |
| `COND_NEGATE` | head 把 `if not is_verified` 改为 `if is_verified`；测试只断言结果非 `None`，取反后仍通过 | head 断言已验证可发布、未验证不可发布，取反被捕获 |
| `RETURN_NONE` | head 把 `return "user"` 改为 `return name`；测试只调用不断言返回值 | head 断言返回传入的名字，`return None` 变异被捕获 |
| `INPLACE_SWAP`（v1.1） | head 把 `-=` 改为 `+=`；测试只用 `fee=0`，`+=` 与 `-=` 结果相同 | head 用 `fee=3` 断言余额增加，`-=` 变异被捕获 |

**实测结果**（表 6-2；`base`/`head` 由 `verify/fixture_repo.py` 确定性构建，命令为默认 `python -m mutagate check --repo <repo> --base <base> --head <head> --format json`）：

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

由表 6-2 可见：14 对夹具的退出码、结论、精确 ID、判定、summary 与 `stable_hash` 全部与 `expected.yaml` 一致；`weak/CMP_SWAP` 与 `strong/BOOLOP_SWAP` 的哈希同时被写入 `examples/README.md` 的示例表，说明示例报告与夹具实测同源（哈希与 v1.0.0 不同，原因是 `tool_version` 与 `operator_catalog_version` 进入哈希材质，属预期）。

**真实终端输出摘录（weak/CMP_SWAP，退出码 1）**：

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

### 6.4 质量门禁验证

本地最终完整测试命令 `python -m pytest -q` 的结果为 **163 passed**（独立完整运行 224.79 s，最终验收脚本内 219.87 s，约 3 分 40 秒；耗时随机器负载波动，不影响结果）；`python -m ruff check .` 输出 `All checks passed!`；`python scripts/build_fixtures.py --check` 输出 `fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files`。各质量门禁与对应测试如下（表 6-3）：

| 门禁要求 | 测试用例（节选） | 实测结果 |
|---|---|---|
| 弱/强夹具断言 | `tests/test_fixtures_e2e.py::test_fixture_end_to_end[*]`（14 项）+ 夹具矩阵与 helper 测试 | 全部通过；弱退出 1 且精确 `SURVIVED`，强退出 0 且全 `KILLED` |
| 基线失败→2 且不生成变异体 | `test_baseline_failure_exits_two_without_report_db_or_mutants` | 退出 2；stderr 含“基线未通过，不进行测试有效性评估”；报告与 DB 文件均未创建；仓库未变；`--advisory` 未掩盖 2 |
| 源仓库隔离 | `test_source_repo_is_never_modified` | 运行前后工作树文件 SHA-256 映射一致、`git status --porcelain` 为空、`HEAD` 与 `show-ref` 不变 |
| 超时强杀→`TIMEOUT` | `test_timeout_kills_process_tree_and_reports_timeout`、`test_timeout_kills_shell_parent_and_grandchild`、`test_executor_timeout_verdict_and_baseline_failure` | 判定 `TIMEOUT`、`conclusion=INCOMPLETE`、退出 1；等待超过子进程睡眠时长后标记文件未出现，证明整棵进程树被清理 |
| 确定性 | `test_deterministic_stable_hash_across_runs`、`test_sampling_via_cli_matches_contract_and_is_deterministic`、`tests/test_report.py` 哈希测试 | 两次运行 `stable_hash` 完全一致；耗时/原因/advisory/顺序变化不影响哈希；证据字段变化必改变哈希 |
| 并行 `--jobs` | `test_parallel_jobs_preserve_evidence_and_stable_hash`、`tests/test_runner.py::test_run_mutants_*` | `--jobs 1` 与 `--jobs 3` 的 `stable_hash`、summary、变异体顺序一致；worker 异常转 `ERROR`；`--jobs 0` 退出 2 |
| Markdown 报告 | `tests/test_report.py::test_markdown_*`、`test_cli_writes_offline_html_and_json_files` | `--format markdown` 输出结论、缺口表、全部变异体与复现命令；竖线字符与换行转义不破坏 7 列表格 |
| 证据历史与对比 | `tests/test_history.py`（合成数据 + 真实 CLI 端到端） | `history` 按写入顺序列出运行并支持 `--limit`；`compare` 正确分类新增/解决缺口、不完整项与 `trend=improved`；坏选择器/缺失库退出 2 |
| `--advisory` | `test_advisory_maps_one_to_zero_without_changing_evidence` | 默认退出 1，`--advisory` 退出 0；`advisory=true`、`conclusion=FAIL`、summary 与 `stable_hash` 不变；终端仍显示 FAIL 并注明 advisory |
| 配置非法→2 | `test_invalid_config_always_exits_two`（8 类非法，含 `jobs=0`，+ 缺失显式配置）、`tests/test_config.py` | 全部退出 2，不生成输出文件；`--advisory` 不掩盖；返回码 2 |
| 配置发现与优先级 | `test_config_is_discovered_and_cli_overrides_apply`、`test_resolve_config_cli_overrides_and_validation` | 自动读取 `mutagate.toml`；`ignore_operators` 生效；CLI `--max-mutants/--seed/--jobs` 覆盖；`--config` 替代自动发现 |
| 抽样规则 | `test_sampling_via_cli_matches_contract_and_is_deterministic`、`tests/test_mutators.py` | `total_candidates=3`、`max_mutants=2`、`seed=5` 时选中 ID 与契约公式一一对应；不同种子可得到不同子集 |
| `mutant_evidence` 入库与字段往返 | `test_mutant_evidence_sqlite_roundtrip_through_cli_and_append`、`tests/test_store.py` | 表列与 `MUTANT_EVIDENCE_COLUMNS` 完全一致；行值对应报告变异体字段；`fetch_records` 还原为 `MutantEvidence` 实例；二次运行追加新 `run_id` 且共享同一 `stable_hash` |
| 无变异体与写路径失败 | `test_no_mutant_repo_cli_and_output_failures` | 无 Python 改动：退出 0、`NO_MUTANTS`、`score=0.0`、`total=0`；输出目录不存在/DB 目录不存在均退出 2 |
| 报告离线与转义 | `test_html_renderer_is_offline_single_file_and_escapes_content`、`test_cli_writes_offline_html_and_json_files` | HTML 无脚本/外链/外部资源；注入的 `<script>`、`<img onerror>` 被转义；Markdown/JSON/HTML 均不含临时目录绝对路径 |
| 用法、版本与算子列表 | `tests/test_cli_basic.py`、`test_invalid_repo_and_refs_exit_two`、`tests/test_contribution_stats.py` | `--version` 等于安装元数据（1.1.0）；`--help` 退出 0；`list-operators` 按冻结顺序列出 7 个 ID；非法参数/仓库/ref 退出 2；统计脚本按真实成员归属输出并通过 3 项测试 |

### 6.5 示例报告：真实生成与校验

`python scripts/generate_examples.py` 在临时目录构建确定性夹具仓库并真实调用 CLI，生成四份文件：

| 示例 | 夹具 | 退出码 | 结论 | 变异体 | `stable_hash` |
|---|---|---:|---|---|---|
| `examples/weak_cmp_swap.{json,html}` | `weak/CMP_SWAP` | 1 | FAIL | `CMP_SWAP@app.py:2:19#f8683f9a` / SURVIVED | `d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5` |
| `examples/strong_boolop_swap.{json,html}` | `strong/BOOLOP_SWAP` | 0 | PASS | `BOOLOP_SWAP@app.py:2:26#e7a74091` / KILLED | `445abaf80c3527098ce8a85f9e10f4f6bed9b0fdc0796be75da880dd01d2fd06` |

- 对应确定性提交：弱夹具 `base=a813ca7c197eb41a08b3b5e79e782eaf12b9e57e`、`head=13c874da93f1c43014c58aa4b389485c3d240736`；强夹具 `base=934f7e2ac5c2e64750882107556631c97b42e838`、`head=94bc59e2a338ddfe1ccbd01652ae13a69b7c11ed`。
- `python scripts/generate_examples.py --check` 在临时目录重新生成 JSON 并比对 `schema_version`、`conclusion`、`stable_hash`、`summary` 与每个变异体的 `(id, verdict)`，同时检查 HTML 含 `stable_hash`、全部变异体 ID 且无 `http://`/`https://`/`<script`/`<link>` 标记，实测输出 `examples in sync: 2 runs (4 files)`。
- 示例 HTML 由报告对象直接渲染：内联 CSS 与 SVG 环图、证据缺口表、全部变异体表、复现命令与判读说明；不含脚本与外部资源。详细说明见 `examples/README.md`。

### 6.6 验收结果与调试记录

- **最终验收脚本**：`python verify/acceptance.py` 运行 7 项（help、version、operators、fixtures、examples、ruff、pytest）。最终实测原始输出：

  ```text
  [PASS] help: shows check and list-operators
  [PASS] version: mutagate 1.1.0
  [PASS] operators: 7 operators listed
  [PASS] fixtures: fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files
  [PASS] examples: examples in sync: 2 runs (4 files)
  [PASS] ruff: All checks passed!
  [PASS] pytest: 163 passed in 219.87s (0:03:39)
  ACCEPTANCE: PASS (7/7)
  ```

  退出码 0；完整记录见 `docs/verification-log.md`。
- **v1.1 扩展期调试记录（诚实披露）**：v1.1.0 首次运行 `verify/acceptance.py` 时同样出现过 `ACCEPTANCE: FAIL (6/7)`，但 pytest 进度显示 163 项全部为通过点，stderr 给出本机环境批量删除保护信息 `SAFE_DELETE_BULK_CONFIRM_REQUIRED`（旧 pytest 会话临时目录累计 1242 个文件，pytest 在会话开始清理旧临时目录时被环境拦截，导致进程返回 1，并非测试断言失败）。修复方式为在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 中设置 `tmp_path_retention_policy = "all"` 与 `tmp_path_retention_count = 10000`，保留 pytest 会话临时目录、不做批量删除；随后 `pytest -q` 163 项通过、`verify/acceptance.py` 输出 `ACCEPTANCE: PASS (7/7)`（`163 passed in 219.87s`）。该设置不影响任何测试断言与产品逻辑，完整记录见 `docs/verification-log.md`。
- **调试记录（诚实披露）**：2026-12-18 首次运行 `verify/acceptance.py` 时，前 6 项通过，`pytest` 失败，结果为 `ACCEPTANCE: FAIL (6/7)`。定位到失败用例为 `test_timeout_kills_process_tree_and_reports_timeout`（按测试收集顺序第 103 项，单独复跑可通过）：该测试把 `{python} run_tests.py` 作为测试命令并设置 `--timeout 1`，而 `run_tests.py` 内部又启动一次 `pytest`；在系统负载下基线测试命令可能逼近或超过 1 秒，导致基线超时退出 2，而不是预期的变异体超时退出 1。这是**门禁测试自身的超时窗口设计问题**，不是产品语义缺陷；修复方式为：将门禁测试的 `run_tests.py` 改为直接检查 `app.add(2, 1) != 3` 并仅在失败分支睡眠 2 秒+写标记（不再嵌套 pytest 启动），使基线稳定在毫秒级；同时把耗时断言改为只要求下界（`duration_ms >= 500`），树杀仍由“等待 2.2 秒后标记文件不存在”严格验证。另将 `tests/test_runner.py` 的树杀测试中依赖机器速度的 `elapsed < 1.9` 断言移除，保留 `duration_ms >= 500` 与标记文件检查。修复提交为 `0d1f7b5 fix(verify): widen timeout gate margins to avoid load-induced flake (#9)`，未修改任何夹具、期望或产品契约；v1.0.0 修复后完整 `pytest` 144 项通过，v1.1.0 沿用同一去抖动设计并在扩展后的 163 项测试中保持通过。
- **五人核心代码均衡（v1.1 工程目标）**：按 `src/mutagate/` 核心生产代码（不含测试、脚本与文档）统计：成员 A 10 文件 / 858 行（共享核心 + `diffscope`）、成员 B 3 文件 / 556 行（`mutators` 含 `INPLACE_SWAP`）、成员 C 4 文件 / 397 行（`runner` 含 `scheduler.py`）、成员 D 7 文件 / 1051 行（HTML/JSON/终端/Markdown 报告 + CLI）、成员 E 3 文件 / 586 行（`store.py` + `report/core.py` + `history.py`），合计 27 文件 / 3448 行。五人均直接承担产品核心代码，不再存在“只做文档/测试”的虚浮分工；详细文件清单见五份上传包总说明。
- **CI 状态**：`.github/workflows/ci.yml`（ubuntu-latest × Python 3.11/3.12 的夹具校验、`ruff check .` 与 `pytest -q`）已在 GitHub Actions 实际运行并通过：PR #4 CI 成功（1m 0s，<https://github.com/KlldYKG/mutagate/actions/runs/50711628637>）；`main` 合并后 push #2 成功（59s，<https://github.com/KlldYKG/mutagate/actions/runs/50711847543>）与 #3 成功（52s，<https://github.com/KlldYKG/mutagate/actions/runs/50712692471>）；仅有 Node.js 20 弃用 warning。合并后在 LF 临时克隆中运行 `python verify/acceptance.py`：`ACCEPTANCE: PASS (7/7)`，`163 passed in 125.69s`。
- **工程与协作已完成**：GitHub 建仓、成员提交、成员信息回填与云端 CI 均已完成。

### 6.7 讨论

1. **证据的含义**：Mutagate 的绿色（退出 0）只说明“本次改动行上的所有定向变异体都被测试命令以非 0 退出捕获”，并不证明测试集完整或代码无缺陷；`KILLED` 可能由运行期异常导致，`SURVIVED` 也可能是等价变异体。工具通过报告文案、文档与退出码把这一边界明确传达给用户，符合“错误绝不等同于安全”的设计原则。
2. **确定性的价值**：`stable_hash` 把“证据内容”与“运行环境噪声（耗时、时间戳、并行度）”分离，使得在 CI 中比较两次运行的哈希成为可能；`--jobs 1` 与 `--jobs N` 的哈希一致，而改变 `--seed`、`--max-mutants`、`--test-cmd`、配置、工具版本或算子目录版本会改变证据本身，从而改变哈希，这是预期行为而非不稳定。
3. **夹具的作用与局限**：14 对夹具规模小、每个只有 1 个候选变异体，便于精确断言与教学演示，但并不能代表真实大型仓库的复杂改动；它们验证的是“工具契约与执行链路正确”，而不是“Mutagate 在真实项目上的检出率”。真实项目评估需要后续在开源仓库上做更大规模实验（见第 7 章）。
4. **质量门禁的稳定性**：首次验收失败说明“测试本身的超时设计”同样需要像产品一样审查；修复后保留故障记录与提交，而不是掩盖失败，这也是团队方法论“证据成立”的一部分。

---

## 第 7 章 局限与未来工作

### 7.1 局限

1. **等价变异体与语义盲区**：7 个算子都是语法层的局部变换，无法判断语义等价（如未被断言的布尔变量、只做副作用的函数返回 `None`、`fee=0` 时 `+=`/`-=` 等价）。`SURVIVED` 既可能是真缺口，也可能是等价变异或死代码；工具选择如实报告并要求人工复核，而不是自动过滤。`RETURN_NONE` 已跳过 `return None` 这类恒等变异，但无法覆盖所有等价情形。
2. **`KILLED` 的歧义**：测试命令非 0 退出包含断言失败、导入错误、运行期异常（除零、类型错误、超时以外的崩溃）等；Mutagate 不解析测试日志区分它们，因此 `KILLED` 只表示“测试能察觉改动”，不保证断言精确、更不保证测试在真实故障下会给出清晰诊断。
3. **只覆盖改动行与函数/类主体**：未改动行的弱测试不在本次证据范围；模块顶层代码、装饰器、参数默认值/注解、类基类等不在作用域内，可能漏掉发生在这些位置的语义变化。重命名按 `--no-renames` 处理会把整文件视为改动行，`stable_hash` 与候选集在重命名场景下偏保守且可能变大。
4. **只支持 Python 与 UTF-8 源码**：无法分析其他语言；读取源码使用 UTF-8，遇到非 UTF-8 编码或语法错误会让 `check` 退出 2（不会静默跳过）。
5. **性能与资源开销**：v1.1 已支持 `--jobs N` 并行执行变异体，但基线仍单次顺序运行，且每个变异体仍复制整棵 head 快照；对大型仓库或依赖安装耗时长的项目，单次检查仍可能较慢。`--max-mutants` 与 `--seed` 抽样可限制上限，但会只评估部分候选（报告通过 `sampling` 明示）。
6. **基线与环境假设**：基线只运行一次，未检测 flaky 测试；若测试本身不稳定，`SURVIVED`/`KILLED` 判定会受噪声影响。测试命令通过 shell 执行且继承环境，项目需要正确的 Python 环境与依赖；快照不含 `.git`，依赖 Git 元数据的测试需自行适配。
7. **信任边界**：测试命令与被检代码在本地执行，Mutagate 不是恶意代码沙箱；用户需自行确认被检仓库与自定义命令可信。
8. **工程与协作现状**：GitHub 仓库已创建（<https://github.com/KlldYKG/mutagate>），成员 A–E 以各自账号完成提交（A 初始 3 个提交；B–E 通过 PR #1–#4 合并，保留原始提交作者），`CODEOWNERS`、README、成员文档与论文中的成员信息已回填；`main` 的 GitHub Actions 两个 Python 版本通过；合并后本地验收 7/7、163 passed。

### 7.2 未来工作（候选，不承诺）

以下方向与 `ROADMAP.md` 一致，均为候选，是否实施由团队在课程结束后结合反馈决定；涉及契约变更需先写 ADR：

- **隔离增强**：可选容器/临时虚拟环境执行；对大型依赖项目提供更轻量的写时复制或对象缓存，减少整树复制成本。
- **并行调度增强**（v1.1 已提供基础 `--jobs`）：按测试耗时动态平衡负载、取消与资源上限、更强的异常隔离，同时继续保证报告顺序与 `stable_hash` 确定。
- **测试选择与覆盖感知**：可选记录每个变异体触发了哪些测试，帮助用户定位“应该补哪个测试”；但不自动生成或修复测试。
- **更多算子**：边界常量、条件边界、移除装饰器、交换参数等；每个新算子需证明语法保持、误报可控并补齐弱/强夹具（v1.1 的 `INPLACE_SWAP` 已按 ADR-003 流程示范）。
- **基线稳定性检测**：基线重复运行并比较结果，提示 flaky 测试风险（仍不自动跳过失败测试）。
- **历史趋势增强**（v1.1 已提供 `history`/`compare` 基础）：多次运行趋势图、按文件/算子聚合与 schema 迁移策略；HTML 打印样式与无脚本筛选。
- **CI/编辑器集成**：SARIF 输出、PR 评论或 GitHub Actions 注解（工具自身仍零网络，由外部集成负责上传）；JavaScript/TypeScript 前端作为 v2+ 方向另行评估定位。
- **真实项目实证评估**：在若干开源 Python 仓库的真实 PR 上运行 Mutagate，统计 `SURVIVED` 的人工复核结论（真实缺口 / 等价变异 / 死代码），补充外部有效性证据；这是当前 14 对教学夹具无法替代的。

### 7.3 课程与工程反思

1. **契约先行**：先用 ADR 与契约冻结可观察行为，再写实现与夹具，使测试有明确依据；当需求变更（如 `RETURN_NONE` 跳过 `None`）时通过文档澄清与测试同步，而不是在代码里悄悄特判。
2. **红线与诚实**：夹具期望在运行前写定，不为变绿而修改；验收失败时保留失败记录、定位根因并单独提交修复；云端 CI、成员提交与验证结果已实际发生并如实回填，不编造数字与结果。
3. **工具边界即产品价值**：Mutagate 的竞争力不在于“替用户写测试”或“声称找到很多 bug”，而在于用最小可行的补丁级变异实验，把“测试通过”推进为“证据成立/证据缺口”，并把不确定性（`TIMEOUT`/`ERROR`、等价变异、运行期异常杀死）如实写进报告。这与团队知识周报第 012、015 期的方法论主线一致。

---

## 参考文献

[1] DeMillo R A, Lipton R J, Sayward F G. Hints on test data selection: Help for the practicing programmer[J]. Computer, 1978, 11(4): 34–41.

[2] Jia Y, Harman M. An analysis and survey of the development of mutation testing[J]. IEEE Transactions on Software Engineering, 2011, 37(5): 649–678. DOI: 10.1109/TSE.2010.62.

[3] Just R, Jalali D, Inozemtseva L, Ernst M D, Holmes R, Fraser G. Are mutants a valid substitute for real faults in software testing?[C]// Proceedings of the 22nd ACM SIGSOFT International Symposium on Foundations of Software Engineering (FSE 2014). Hong Kong, 2014: 654–665. DOI: 10.1145/2635868.2635929.

[4] Python Software Foundation. subprocess — Subprocess management[EB/OL]. Python 3 Documentation. https://docs.python.org/3/library/subprocess.html

[5] Python Software Foundation. sqlite3 — DB-API 2.0 interface for SQLite databases[EB/OL]. Python 3 Documentation. https://docs.python.org/3/library/sqlite3.html

[6] Python Software Foundation. tomllib — Parse TOML files[EB/OL]. Python 3 Documentation. https://docs.python.org/3/library/tomllib.html

[7] pytest-dev. pytest: helps you write better programs[EB/OL]. https://docs.pytest.org/en/stable/

[8] Instagram. LibCST: A concrete syntax tree parser and serializer library for Python[EB/OL]. https://github.com/Instagram/LibCST ；文档：https://libcst.readthedocs.io/

[9] mutmut: Mutation testing for Python[EB/OL]. PyPI. https://pypi.org/project/mutmut/

[10] Sixty North. cosmic-ray: Mutation testing for Python[EB/OL]. https://github.com/sixty-north/cosmic-ray ；文档：https://cosmic-ray.readthedocs.io/

[11] 团队软件知识周报（内部资料）. 第 012 期《从测试通过到证据成立》[R]. 2026-11-16. 文件：`软件知识周报_2026-11-16.html`.

[12] 团队软件知识周报（内部资料）. 第 015 期《从改对一处到守住全部》[R]. 2026-12-07. 文件：`软件知识周报_2026-12-07.html`.

[13] 团队软件知识周报（内部资料）. 第 016 期[R]. 2026-12-14. 参考文件：`软件知识周报_2026-12-14.html`.

[14] PyPI. patchproof 0.1.0[EB/OL]. https://pypi.org/project/patchproof/ （2026-12-18 查重发现，项目据此按 ADR-001 启用备用名 Mutagate）

---

## 附录 A 组员信息与分工

| 成员 | 姓名 / 学号 / GitHub 账号 | 负责模块（CODEOWNERS） | 论文分工 | 主要贡献说明 |
|---|---|---|---|---|
| 成员 A（组长） | `于凯歌 / 20242081467 / KlldYKG` | `src/mutagate/diffscope/`、`engine.py`、`models.py`、`config.py`，项目协调 | 第 1–2 章（引言、需求分析） | 契约与 ADR、共享核心（`models`/`config`/`engine`）、`diffscope`、项目协调、论文第 1–2 章、合并 PR #1–#4 |
| 成员 B | `边傲然 / 20242081646 / KLLDzs` | `src/mutagate/mutators/`（含 `INPLACE_SWAP`） | 第 3 章（设计：算子与契约） | `mutators/` 算子库（7 个算子）、算子单测、3 对夹具、`docs/operators.md`、论文第 3 章 |
| 成员 C | `曾彦瑾 / 20242081483 / Holy-Vivian` | `src/mutagate/runner/`（含 `scheduler.py`） | 第 4 章（实现：执行与判定） | `runner/` 隔离执行、进程树超时强杀、并行调度、执行测试、2 对夹具、论文第 4 章 |
| 成员 D | `黄天恩 / 20232241039 / tteok11` | `src/mutagate/report/`（HTML/JSON/终端/Markdown 渲染）、`cli.py` | 第 5 章（实现：报告与可视化） | 四种报告渲染、`cli.py`、报告/CLI 测试、示例报告、2 对夹具、论文第 5 章 |
| 成员 E | `梁贺铭 / 20242081280 / klldlhm` | `store.py`、`report/core.py`、`history.py`、`verify/`、`fixtures/`、`tests/`、`scripts/`、`.github/`、`docs/`、`paper/`、发布 | 第 6–7 章（测试验证、局限与未来工作） | `mutant_evidence` 证据库、报告确定性核心、历史/对比、测试与验证脚本、CI、文档与论文、发布；论文第 6–7 章 |

- GitHub 远端仓库：<https://github.com/KlldYKG/mutagate>（组长建仓并邀请成员 B–E；PR #1–#4 已合并）
- 指导教师评语 / 成绩：`【待填：由教师填写】`

## 附录 B 贡献统计说明

本仓库提供 `scripts/contribution_stats.py`，按 `git log --no-merges --numstat` 汇总各归属区域的去重提交数、新增行、删除行、变更行合计、涉及文件数，并输出 Git 原始作者记录；成员归属与 `CODEOWNERS`、`docs/contributors.md` 一致。使用方式：

```bash
python scripts/contribution_stats.py --repo .
```

统计来源为当前仓库提交历史。**说明**：本仓库的初始实现、夹具、测试与文档骨架由“项目执行负责人”在 2026-12-18 按分工落盘（提交使用本地环境单一身份），v1.1 扩展（ADR-003）于 2026-12-19 落盘；2026-12-20 至 2026-12-21，组长 `KlldYKG` 建仓并邀请成员，成员 A–E 的真实提交与 PR 已进入 `main`：A 的初始/回填提交，B 的 PR #1、C 的 PR #2、D 的 PR #3、E 的 PR #4 均保留原始提交作者与提交信息，合并提交不计入 `--no-merges` 统计。自动统计结果只反映文本行变更，不等于工作量或技术难度评价，禁止编造数字。

| 成员 | 真实提交 / PR 链接 | 负责模块与工作说明 |
|---|---|---|
| 成员 A（组长） | 初始提交 `0e0f812`、`5e7bd91`；回填 `7a54638`、`43808fd`、`c9162e2`；收尾 `6c7a2c3`、`c04a46b`（Commits 见仓库） | 项目协调、契约与 ADR、共享核心（`models`/`config`/`engine`）、`diffscope`、论文第 1–2 章、合并 PR #1–#4 |
| 成员 B | PR #1：<https://github.com/KlldYKG/mutagate/pull/1>（`fbb15a1`、`00d71c7`） | `mutators/` 算子库（含 `INPLACE_SWAP`）、算子单测、3 对夹具、`docs/operators.md`、论文第 3 章 |
| 成员 C | PR #2：<https://github.com/KlldYKG/mutagate/pull/2>（`89d9c50`、`f3b8945`） | `runner/` 隔离执行与进程树超时强杀、并行调度、执行测试、2 对夹具、论文第 4 章 |
| 成员 D | PR #3：<https://github.com/KlldYKG/mutagate/pull/3>（`e053671`、`493e872`） | `report/` 四种渲染、`cli.py`、报告/CLI 测试、示例报告、2 对夹具、论文第 5 章 |
| 成员 E | PR #4：<https://github.com/KlldYKG/mutagate/pull/4>（`c293553`、`2547e50`） | `store.py`/`report/core.py`/`history.py`、测试与验证脚本、CI、文档、论文、发布、论文第 6–7 章 |

自动统计表由 `python scripts/contribution_stats.py --repo .` 在最终提交后生成并附于提交材料（表头包含成员真实姓名/学号/GitHub 账号与统计口径）。

## 附录 C 复现、提交与待填清单

**C.1 复现命令（详见 `docs/REPRODUCE.md`）**

```bash
python -m pip install -e ".[dev]"
python -m mutagate --version
python -m ruff check .
python scripts/build_fixtures.py --check
python -m pytest -q
python scripts/generate_examples.py --check
python verify/acceptance.py
```

**C.2 排版说明**

- 本报告参照大连理工大学本科毕业设计（论文）模板的排版风格编排：A4 页面，页边距上 3.5 cm、下 2.5 cm、左右各 2.5 cm；正文宋体小四、1.25 倍行距、首行缩进 2 字符；章标题黑体小三、每章另起一页，节标题黑体四号，三级标题黑体小四；表格采用三线表，表内文字宋体五号，表题居中位于表上方；正文代码块使用等宽字体与浅灰底框。
- 摘要与目录单独编排罗马数字页码，正文从第 1 页起用阿拉伯数字连续编页；页眉居中显示报告题目，页脚居中显示页码；封面不编页码。
- Markdown 源稿保留在 `paper/Mutagate_大作业论文草稿.md`；提交版本为按上述版式生成的 `paper/Mutagate_大作业实验报告.docx`，目录页码可在 Word 中右键“更新域”刷新。

**C.3 提交前信息核对**

1. ~~成员 A–E 真实姓名、学号、GitHub 账号~~：已在 `docs/contributors.md`、`CODEOWNERS`、README、论文封面与附录 A/B 中回填（A 于凯歌 / 20242081467 / `KlldYKG`；B 边傲然 / 20242081646 / `KLLDzs`；C 曾彦瑾 / 20242081483 / `Holy-Vivian`；D 黄天恩 / 20232241039 / `tteok11`；E 梁贺铭 / 20242081280 / `klldlhm`）。
2. ~~GitHub 远端仓库 URL~~、~~GitHub Actions 运行链接~~：已回填（仓库 <https://github.com/KlldYKG/mutagate>；Actions 运行记录见 README 与 `docs/verification-log.md`）。Issue 实际编号/链接：本仓库未在 GitHub 创建 Issues，计划编号 #1–#17 为本地提交引用，PR #1–#4 为实际提交与合并记录。
3. 论文实际提交日期：`【待填：实际提交日期】`。
