# 扩展阶段贡献记录

同一仓库的三轮扩展按模块合并。每行链接可查看提交、差异和评审记录。

| 成员 | GitHub | 负责内容 | PR | 合并提交 |
|---|---|---|---|---|
| A | KlldYKG | 预览、影响分析、行为分簇 | [#5](https://github.com/KlldYKG/mutagate/pull/5) | 7343abe |
| B | KLLDzs | 分层预算、扩展算子、反例搜索 | [#6](https://github.com/KlldYKG/mutagate/pull/6) | 17949cd |
| C | Holy-Vivian | 复测、矩阵执行、在线调度 | [#7](https://github.com/KlldYKG/mutagate/pull/7) | 0d9cff6 |
| D | tteok11 | 离线报告、组合选择、贡献归因 | [#8](https://github.com/KlldYKG/mutagate/pull/8) | 7acd681 |
| E | klldlhm | 趋势、归档门禁、对照实验 | [#9](https://github.com/KlldYKG/mutagate/pull/9) | 1dabfd6 |

## 早期版本原始记录

# 成员信息与分工

> **登记状态（2026-12-21）**：本文件是成员真实信息的统一登记处。成员 A–E 的姓名、学号、GitHub 账号均已按组长提供的名单登记（A：于凯歌 / 20242081467 / `KlldYKG`；B：边傲然 / 20242081646 / `KLLDzs`；C：曾彦瑾 / 20242081483 / `Holy-Vivian`；D：黄天恩 / 20232241039 / `tteok11`；E：梁贺铭 / 20242081280 / `klldlhm`）。仓库已建、成员已邀请、PR #1–#4 均已合并，GitHub Actions 两个 Python 版本通过。仍待填写：演示录屏链接、助教答复与论文模板/提交信息、贡献表本人确认。

## 1. 成员登记表

| 成员 | 姓名 | 学号 | GitHub 账号 | 角色 | 负责目录/模块 | 论文分工 |
|---|---|---|---|---|---|---|
| 成员 A（默认组长） | `于凯歌` | `20242081467` | `KlldYKG` | 项目协调 + 变更定位 | `src/mutagate/diffscope/`、`engine.py`、`models.py`、`config.py` | 第 1–2 章（引言、需求分析） |
| 成员 B | `边傲然` | `20242081646` | `KLLDzs` | 算子库 | `src/mutagate/mutators/` + `CMP_SWAP`/`BOOL_FLIP`/`INPLACE_SWAP` 夹具 | 第 3 章（设计：算子与契约） |
| 成员 C | `曾彦瑾` | `20242081483` | `Holy-Vivian` | 隔离执行与并行调度 | `src/mutagate/runner/`（含 `scheduler.py`）+ `BOOLOP_SWAP`/`ARITH_SWAP` 夹具 | 第 4 章（实现：执行与判定） |
| 成员 D | `黄天恩` | `20232241039` | `tteok11` | 报告渲染与 CLI | `src/mutagate/report/`（HTML/JSON/终端/Markdown 渲染）、`cli.py`、`examples/` + `COND_NEGATE`/`RETURN_NONE` 夹具 | 第 5 章（实现：报告与可视化） |
| 成员 E | `梁贺铭` | `20242081280` | `klldlhm` | 证据库/报告确定性核心/历史对比 + 验证发布 | `store.py`、`report/core.py`、`history.py`、`verify/`、`tests/`、`scripts/`、`docs/`、`.github/`、`paper/`、发布 | 第 6–7 章（测试验证、局限与未来工作） |

其他团队信息：

- GitHub 远端仓库：<https://github.com/KlldYKG/mutagate>（组长 `KlldYKG` 建仓并邀请 B–E；成员账号：`KLLDzs`、`Holy-Vivian`、`tteok11`、`klldlhm`）
- 演示录屏备份：`【待填：录屏文件路径/链接】`
- 论文模板与提交格式：见 `docs/ta-questions.md` 与论文封面 `【待填：…】`

## 2. 初始执行说明（诚实记录）

- 本仓库的初始实现、夹具、测试与文档骨架由“项目执行负责人”在 2026-12-18 按上述分工落盘（提交信息使用 `docs/plan.md` 中的计划 Issue 编号 #1–#11 等）；v1.1 扩展（ADR-003：`INPLACE_SWAP`、`--jobs`、Markdown 报告、`history`/`compare`，以及把 `store.py`、`report/core.py`、`history.py` 与 6 个算子的夹具按 2 个/人分配）于 2026-12-19 落盘，目的是让五个人都拥有充足的产品核心代码，而非只做文档/测试。
- 本地 Git 提交者身份为当前环境配置的 Git 用户，**不代表**成员 A–E 的真实个人贡献。2026-12-25 重建仓库后的 GitHub 协作记录如下：
  1. 组长 `KlldYKG` 创建公开仓库 <https://github.com/KlldYKG/mutagate> 并邀请 B–E（`KLLDzs`、`Holy-Vivian`、`tteok11`、`klldlhm`）；`CODEOWNERS`、`docs/contributors.md`、`README.md` 已替换为真实成员信息。
  2. 成员 A 推送 32 个文件（初始提交 `4070b15`、`3cd5405`）。
  3. 成员 B–E 以各自 GitHub 账号提交并合并（保留原始作者）：PR #1（B：`44ffaa5`、`ebc9742`，合并 `6d91606`）、PR #2（C：`ebdcce4`、`6c28d86`，合并 `5999668`）、PR #3（D：`14a4e1e`、`c150123`，合并 `d14911a`）、PR #4（E：`c906a58`，合并 `b960526`）。
  4. 文档修复提交 `cbf0b07` 恢复 4 个清理版文档与实验报告 DOCX；合并后验收 `ACCEPTANCE: PASS (7/7)`（163 passed）；CI 在新仓库 `main` 上通过（3 次运行均成功）。
  5. 重新运行 `python scripts/contribution_stats.py --repo .` 的统计结果见论文附录 B；贡献表本人确认仍由各成员在提交前确认。

## 3. 贡献表模板（论文附录 / 课程提交用）

| 成员 | 姓名 / 学号 | 主要提交或 PR（链接/哈希） | 贡献说明 | 本人确认 |
|---|---|---|---|---|
| 成员 A（组长） | `于凯歌 / 20242081467` | 初始提交 `4070b15`、`3cd5405`；文档修复 `cbf0b07`（Commits 见仓库） | 项目协调、契约与 ADR、共享核心（`models`/`config`/`engine`）、`diffscope`、论文第 1–2 章、合并 PR #1–#4 | `【待填：本人确认】` |
| 成员 B | `边傲然 / 20242081646` | PR #1：<https://github.com/KlldYKG/mutagate/pull/1>（`44ffaa5`、`ebc9742`） | `mutators/` 算子库（含 `INPLACE_SWAP`）、算子单测、3 对夹具、`docs/operators.md`、论文第 3 章 | `【待填：本人确认】` |
| 成员 C | `曾彦瑾 / 20242081483` | PR #2：<https://github.com/KlldYKG/mutagate/pull/2>（`ebdcce4`、`6c28d86`） | `runner/` 隔离执行、进程树超时强杀、并行调度、执行测试、2 对夹具、论文第 4 章 | `【待填：本人确认】` |
| 成员 D | `黄天恩 / 20232241039` | PR #3：<https://github.com/KlldYKG/mutagate/pull/3>（`14a4e1e`、`c150123`） | `report/` 四种渲染、`cli.py`、报告/CLI 测试、示例报告、2 对夹具、论文第 5 章 | `【待填：本人确认】` |
| 成员 E | `梁贺铭 / 20242081280` | PR #4：<https://github.com/KlldYKG/mutagate/pull/4>（`c906a58`） | `store.py`/`report/core.py`/`history.py`、测试与验证脚本、CI、文档、论文草稿、演示脚本、发布 | `【待填：本人确认】` |

## 4. 自动贡献统计使用方法

```bash
python scripts/contribution_stats.py --repo .
# 或写入文件：
python scripts/contribution_stats.py --repo . --output contribution_stats.md
```

脚本按 `git log --no-merges --numstat` 统计各归属区域的：去重提交数、新增行、删除行、变更行合计、涉及文件数，并列出 Git 原始作者。输出使用成员真实姓名/学号/GitHub 账号；归属映射与 `CODEOWNERS` 一致（见脚本内 `AREAS`）。

**使用纪律**

- 统计数字只反映 Git 历史中的文本行变更，不等于工作量或技术难度评价；论文中的贡献描述应以真实任务、提交与评审记录为依据。
- 不得手工修改统计数字；需要更新时重新运行脚本。
- 若团队重写提交历史或补交真实提交，请以最终仓库的脚本输出为准，并在论文附录注明“统计截至提交 `<短哈希>`”。

## 5. 提交前检查清单

- [x] `docs/contributors.md`、`CODEOWNERS`、`README.md`、论文封面/附录中所有 `【待填：成员…】` 已替换为真实信息
- [x] `CODEOWNERS` 中所有 `@【待填：…】` 已替换为有效 GitHub 账号（B–E：`KLLDzs`、`Holy-Vivian`、`tteok11`、`klldlhm`）
- [x] GitHub 仓库已建，已邀请成员 B–E，组员均有可见提交（PR #1–#4 已合并，CI 双版本通过）
- [ ] 论文中的助教邮箱、模板、页数、电子版命名、纸质提交地点等 `【待填：…】` 已向助教确认并回填
- [ ] 演示录屏已上传并填写链接
- [ ] 贡献表各成员完成本人确认
