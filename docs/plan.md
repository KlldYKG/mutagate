> 本文保留初期计划。当前交付范围见[路线图](../ROADMAP.md)，实际合并记录见[贡献表](contributors.md)。

# 项目计划：成员 A–E 与里程碑 M0–M6

> 编号说明：`#1–#17` 为本计划内的 Issue 编号，已用于本地提交信息（例如 `(#8)`、`(#15)`、`(#16)`）；`#18` 起为外部/团队事项。本仓库未在 GitHub 创建 Issues，实际提交与合并记录为 PR #1–#4（B/C/D/E）与成员 A 的初始/回填提交。
> 状态截至 2026-12-21：v1.0.0 与 v1.1.0 扩展均已落盘；GitHub 仓库已建，成员 A–E 以真实账号完成提交，PR #1–#4 全部合并，`main` 与 PR CI 两个 Python 版本通过；合并后本地验收 `ACCEPTANCE: PASS (7/7)`、163 passed；成员信息与 Actions 链接已回填。仍待办：演示录屏、助教答复、论文模板与纸质提交、GitHub `v1.1.0` tag/Release。

## 1. 里程碑总览

| 里程碑 | 目标 | 计划时间 | 出口标准 | 状态 |
|---|---|---|---|---|
| M0 立项与查重 | 核对课程要求、环境、名称查重、项目章程 | 2026-12-18 | ADR-000/001、依赖安装成功、Git 仓库初始化 | 已完成 |
| M1 契约冻结 | 冻结 CLI、算子目录 v1、判定、退出码、报告与 `mutant_evidence` schema、夹具红线 | 2026-12-18 | `docs/contracts.md` v1.0、`docs/operators.md`、ADR-002 | 已完成 |
| M2 核心实现 | `diffscope` → `mutators` → `runner` → `report`/`store` → `cli`/`engine`，逐模块单测与提交 | 2026-12-18 | 各模块单测绿；证据记录数据类与 SQLite 表落地 | 已完成 |
| M3 夹具与验证 | 12 对夹具、端到端测试、质量门禁、示例生成与验证记录 | 2026-12-18 | 12 对夹具通过红线；质量门禁全绿；`examples/` 真实生成 | 已完成（本地） |
| M4 文档与发布 | README/REPRODUCE/演示脚本/论文草稿/CI/贡献统计；版本 1.0.0 与本地 tag `v1.0.0` | 2026-12-18 起，提交前定稿 | 文档齐全；`pytest`/`ruff`/验收脚本全绿；tag 打好 | 已完成（本地发布与 annotated tag `v1.0.0`） |
| M5 团队提交与答辩准备 | GitHub 建仓邀请、真实成员提交、录屏备份、助教答复回填、论文转 DOCX/PDF、电子版与纸质版提交 | 2026-12-30 提交，2026-12-31 缓冲 | 每组电子版 + 纸质版各一份；组员信息完整；助教确认 | 进行中（建仓、邀请、PR #1–#4、CI、成员信息与论文信息回填已完成；录屏、助教答复、论文模板与提交待办） |
| M6 v1.1 扩展与五人核心代码均衡 | 新增 `INPLACE_SWAP`（7 算子/14 对夹具）、`--jobs` 并行、`--format markdown`、`history`/`compare` 证据历史对比；重建五人上传包使每人有充足核心代码 | 2026-12-19 | 163 项测试、ruff、示例与验收全绿；v1.1.0 发布；五份包合并可还原且核心代码均衡 | 已完成（本地 tag `v1.1.0`；GitHub 端 `v1.1.0` tag/Release 待最终收尾提交后创建） |

## 2. 任务 / Issue 清单

标签建议（GitHub Labels）：`area:diffscope`、`area:mutators`、`area:runner`、`area:report`、`area:verify`、`area:docs`、`area:ci`；`type:feat`、`type:test`、`type:docs`；`milestone:M0` … `milestone:M5`；`status:done` / `status:todo`。

### M0 立项与查重

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #1 | 成员 A | 初始化仓库骨架、章程、协作规范；记录课程要求、环境检查与名称查重（ADR-000/001） | `pyproject.toml` 0.1.0 起步；`docs/decisions/000`、`001` 含查重证据；README/CONTRIBUTING/CODEOWNERS/LICENSE/CHANGELOG/ROADMAP 初版 | 完成 |

### M1 契约冻结

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #2 | 成员 A + B + E | 编写并冻结 `docs/contracts.md` v1.0、`docs/operators.md`、ADR-002（6 个算子、判定、退出码、JSON/DB schema、确定性、夹具红线） | 文档覆盖契约 §1–12；`RETURN_NONE` 跳过 `None` 字面量；冻结节写入 ADR-002 | 完成 |

### M2 核心实现

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #3 | 成员 A | 实现 `models.MutantEvidence`、`diffscope`（只读 Git、`git archive` 快照、`--unified=0` 改动行、路径过滤）与单测 | 快照只读、改动行新侧映射、测试/配置/硬排除规则；`MutantEvidence` 字段与契约一致 | 完成 |
| #4 | 成员 B | 实现 `mutators`：6 个 libcst 算子、作用域/改动行判定、稳定 ID、确定性抽样与单测 | 6 个 ID 全部实现；改写可重新解析；正反例、链式结构、多行条件、ID/抽样单测绿 | 完成 |
| #5 | 成员 C | 实现 `runner`：隔离副本、基线门、超时强杀进程树、判定与原因文案、单测 | 基线/各判定映射正确；Windows `taskkill /T` 与 POSIX 进程组路径；树杀与清理测试通过 | 完成 |
| #6 | 成员 D | 实现 `config`、`report`：配置校验与覆盖、summary/conclusion、`stable_hash`、terminal/JSON/HTML 渲染与单测 | 配置非法→`ConfigError`；哈希排除项正确；HTML 离线、无外部资源、转义 XSS | 完成 |
| #7 | 成员 D + A | 实现 `store`（`mutant_evidence` 表）、`engine` 流水线、`cli`/`__main__` 与基础 CLI 测试 | `--version` 读元数据；`list-operators` 列 6 个；CLI 选项与退出码按契约；入库/读库可用 | 完成 |

### M3 夹具与验证

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #8 | 成员 E | 编写 `scripts/build_fixtures.py` 与 12 对夹具；`verify/fixture_repo.py` 确定性临时仓库；端到端测试 | 6 算子 × 弱/强；弱退出 1 且精确命中预期 SURVIVED；强退出 0 且全 KILLED；无嵌套 `.git` | 完成 |
| #9 | 成员 E | 质量门禁测试：基线失败→2 且无产物、源仓库隔离、超时强杀、确定性、`--advisory`、配置非法→2、`mutant_evidence` 往返、无变异体/错误写路径 | 全部通过；不修改夹具期望；验证失败后修复测试代码问题 | 完成 |
| #10 | 成员 E | 编写 `scripts/contribution_stats.py`、`scripts/generate_examples.py`、`verify/acceptance.py` 与统计脚本测试 | 统计按 `git log --numstat` 汇总（2026-12-21 起使用真实成员归属）；示例由真实 CLI 生成并可 `--check`；验收脚本汇总 7 项 | 完成 |
| #11 | 成员 E | 配置 `.github/workflows/ci.yml`（ubuntu-latest × Python 3.11/3.12：ruff + pytest）与 PR/Issue 模板 | 工作流与模板落地；本地等价命令全绿 | 完成；GitHub Actions 已实跑成功（见 <https://github.com/KlldYKG/mutagate/actions>） |

### M4 文档与发布

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #12 | 成员 E + A | 完成 README、REPRODUCE、contributors、plan、demo/DEMO_SCRIPT、examples/README、verify/README、verification-log | 文档覆盖课程要求与契约；所有未定信息保留 `【待填：…】`；实际运行结果如实记录 | 完成（文档已定稿并提交） |
| #13 | 成员 A–E | 撰写 `paper/Mutagate_大作业论文草稿.md`（摘要、第 1–7 章、参考文献、附录） | 毕业设计结构；含需求/设计/实现/测试；含变异体证据数据模型；测试数字与示例哈希为真实值；成员信息已回填 | 完成（Markdown 草稿；成员信息与 CI 状态已回填；模板/排版/录屏/助教信息待办） |
| #14 | 成员 E | 版本 1.0.0、CHANGELOG、重新安装、生成 `examples/` 真实 JSON/HTML、记录验证日志 | `examples/` 的 JSON/HTML 与验证日志哈希一致；`generate_examples.py --check` 通过 | 完成（`1.0.0`；`examples/` 真实生成并通过 `--check`） |
| #15 | 成员 E + A | 最终验收 v1.0.0：`pip install -e ".[dev]"`、`--help`、`pytest -q`、`ruff check .`、验收脚本；发布提交并打 annotated tag `v1.0.0` | 全部门禁绿；`git tag` 含 `v1.0.0`；工作区干净 | 完成（验收脚本 `PASS (7/7)`；annotated tag `v1.0.0`） |

### M6 v1.1 扩展与五人核心代码均衡

| Issue | 归属 | 任务 | 验收标准 | 状态 / 提交 |
|---|---|---|---|---|
| #15（v1.1） | 成员 B + E | 算子目录 v1.1 新增 `INPLACE_SWAP`；新增该算子弱/强两对夹具；夹具矩阵扩为 14 对 / 70 文件；更新验收算子列表 | 7 个算子 ID；14 对夹具全符合红线；旧 12 对夹具逐字节不变 | 完成 |
| #16 | 成员 A + C + D + E | 并行 `--jobs`/配置 `jobs`（`scheduler.py`）、Markdown 报告（`markdown.py`）、`history`/`compare` 与 `history.py`、`store.fetch_runs`、版本 1.1.0 与目录 1.1 | `--jobs` 不改变稳定哈希；Markdown 表格转义；history/compare 单测与端到端；163 项测试全绿 | 完成 |
| #17 | 成员 A–E | 同步 ADR-003、契约 v1.1、README/REPRODUCE/演示/示例/论文/验证日志；生成 v1.1 示例并打 tag `v1.1.0`；重建五份上传包并校验每人核心代码充足、合并可还原 | 文档与实测一致；`acceptance` 7/7；五份包无交集且逐字节还原；每位成员核心生产代码 ≥397 行（A 858、B 556、C 397、D 1051、E 586） | 完成（`acceptance PASS (7/7)`；annotated tag `v1.1.0`；五份上传包校验见 `mutagate_五人上传包/README_上传总说明.md`） |

### M5 团队提交与答辩准备（待办）

| Issue | 归属 | 任务 | 验收标准 | 状态 |
|---|---|---|---|---|
| #18 | 成员 A（组长） | GitHub 建仓、邀请 B–E、按本清单创建 Issues、推送 `main` 与 tag、记录仓库 URL 与 CI 链接 | 仓库可访问；成员有真实提交；GitHub 仓库 URL 已回填（<https://github.com/KlldYKG/mutagate>） | 已完成重建仓库、邀请与 PR #1–#4 合并（合并提交 `6d91606`、`5999668`、`d14911a`、`b960526`）；文档修复 `cbf0b07`；仓库 URL 与 CI 链接已回填；未在 GitHub 创建 Issues（以 PR #1–#4 记录）；`v1.1.0` tag/Release 随最终提交创建 |
| #19 | 成员 A–E | 填写真实姓名/学号/GitHub 账号与贡献表；替换 CODEOWNERS/README/论文/计划中的成员占位；核对 `contribution_stats.py` 输出 | 全部成员占位替换；贡献表与真实提交一致 | 完成（A–E 姓名/学号/GitHub 账号已登记到 `docs/contributors.md`、README、`CODEOWNERS`、论文封面/附录 A/B；`scripts/contribution_stats.py` 与其测试已改为真实成员归属；贡献表提交/PR 链接已填，贡献占比与本人确认待各成员确认） |
| #20 | 成员 E | 按 `demo/DEMO_SCRIPT.md` 排练并录制 5–8 分钟演示备份 | 录屏文件可播放；链接回填 `【待填：录屏文件路径/链接】`；现场若失败可切换 `examples/` | 待办 |
| #21 | 成员 A | 向助教确认 `docs/ta-questions.md` 的 2 个问题并回填答复（选题、答辩/模板/提交细节） | `【待填：助教邮箱】` 等回填；ADR/论文相应更新 | 待办 |
| #22 | 成员 A–E | 按助教要求导出论文 DOCX/PDF（可用 pandoc 从 Markdown 转换），完成电子版发送与纸质版提交 | 电子版与纸质版每组各一份；截止 2026-12-30（12-31 缓冲） | 待办（`【待填：提交邮箱/地点/模板】`） |

## 3. 依赖关系与风险

- #2 冻结契约是 #3–#9 的前置；#8 夹具红线冻结后不得为变绿修改期望。
- #12–#15 依赖 #1–#11；#15（v1.1）–#17 依赖 v1.0.0 与 ADR-003；#18–#22 依赖真实团队与助教答复，不阻塞本地开发。
- 主要风险与应对：
  1. **时间紧**：本地可交付物已一次性完成；M5 团队事项按 12-30 提交、12-31 缓冲执行，录屏提前到 12-28 前完成。
  2. **环境差异**：本地验证为 Windows + Python 3.13.14，CI 为 Ubuntu + 3.11/3.12；GitHub Actions 已实跑通过（PR #4 1m0s、main push #2 59s、#3 52s，仅有 Node.js 20 弃用 warning）；后续提交仍须观察 CI，若平台差异导致失败，按 `fix(verify)` 修复并在验证日志记录。
  3. **名称混淆**：原名与 GitHub 同名项目冲突，已在 ADR-001 记录启用 Mutagate；论文与 README 必须保留该说明，避免评审误解。
  4. **贡献真实性**：初始落盘由单一本地 Git 身份完成，成员 B–E 已以真实 GitHub 账号提交并通过 PR #1–#4 合并；`docs/contributors.md` 与论文附录 B 如实区分初始落盘与成员提交，贡献占比与本人确认待各成员完成，不得把脚本统计直接等同于个人工作量。
