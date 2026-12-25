# 贡献指南（CONTRIBUTING）

Mutagate（补丁证验）是一个五人课程项目。本文件约定分支、提交信息、评审与质量门禁，确保团队协作与工作量可被提交历史真实反映。

## 1. 角色与模块边界

| 成员 | 负责目录/模块（v1.1 核心代码均衡版） | 论文章节 |
|---|---|---|
| 成员 A（默认组长） | `src/mutagate/diffscope/`、`engine.py`、`models.py`、`config.py`，项目协调 | 第 1–2 章（引言、需求分析） |
| 成员 B | `src/mutagate/mutators/` + `CMP_SWAP`/`BOOL_FLIP`/`INPLACE_SWAP` 夹具 | 第 3 章（设计：算子与契约） |
| 成员 C | `src/mutagate/runner/`（含 `scheduler.py`）+ `BOOLOP_SWAP`/`ARITH_SWAP` 夹具 | 第 4 章（实现：执行与判定） |
| 成员 D | `src/mutagate/report/`（HTML/JSON/终端/Markdown 渲染）、`cli.py`、`examples/` + `COND_NEGATE`/`RETURN_NONE` 夹具 | 第 5 章（实现：报告与可视化） |
| 成员 E | `store.py`、`report/core.py`、`history.py`、`verify/`、`tests/`、`scripts/`、CI、`docs/`、`paper/`、发布 | 第 6–7 章（测试验证、局限与未来工作） |

成员真实姓名、学号、GitHub 账号统一见 `docs/contributors.md` 的占位表，在正式提交前由组长填写。跨模块改动须由对应 CODEOWNERS 评审。

## 2. 分支命名

从 `main` 切出短生命周期分支，合入后删除：

- `feat/<scope>-<short-slug>`：新功能，例如 `feat/mutators-cond-negate`
- `fix/<scope>-<short-slug>`：缺陷修复，例如 `fix/runner-timeout-tree`
- `test/<scope>-<short-slug>`：测试与夹具，例如 `test/verify-weak-fixtures`
- `docs/<short-slug>`：文档，例如 `docs/contract-freeze`
- `ci/<short-slug>`：CI 配置
- `chore/<short-slug>`：构建、依赖、发布杂务

禁止直接向 `main` 推送功能提交；组长合并前必须确认评审与 CI 状态。

## 3. 提交信息规范（Conventional Commits）

格式：

```text
type(scope): summary (#issue)
```

- `type`：`feat`、`fix`、`test`、`docs`、`refactor`、`chore`、`ci`、`build`。
- `scope`：只能是 `diffscope`、`mutators`、`runner`、`report`、`verify`、`docs`、`ci`。
  - `cli.py`、`store.py`、报告相关提交使用 `report`。
  - 仓库初始化、契约、ADR 使用 `docs`。
- `summary`：祈使式、不超过 72 个字符，说明“做了什么”。
- `(#issue)`：对应 `docs/plan.md` 中的计划 Issue 编号；若团队在 GitHub 上另建 Issue，则以 GitHub 编号为准并同步更新计划表。

示例：

```text
feat(mutators): add COND_NEGATE operator (#9)
test(verify): cover baseline failure and mutant_evidence roundtrip (#18)
```

工作量和协作情况通过 `git log` 的提交者、提交信息与 `--numstat` 统计衡量，因此：

1. 一个提交只做一件逻辑上完整的事，不把整月工作压成一次“大提交”。
2. 不冒用他人身份提交；配对编程在提交正文用 `Co-authored-by:` 注明。
3. 提交信息必须真实描述改动，不夸大、不补写未做的工作。

## 4. 代码与测试要求

- Python ≥ 3.11；主依赖只允许 `libcst` 与标准库，测试期允许 `pytest`，静态检查用 `ruff`。
- 不引入 LLM、网络调用或云服务；工具自身零网络。
- 新算子、契约字段、退出码、配置文件键的变更必须先写 ADR（`docs/decisions/`），同步更新 `docs/contracts.md`、`docs/operators.md` 与测试。
- 夹具的 `expected.yaml` 是验收红线：不得为了让测试变绿而修改期望或删除夹具。若发现夹具设计确有错误，须单独提交 `fix(verify): ...` 并在 PR 与 `docs/verification-log.md` 说明原因。
- 每个 PR 必须附带或更新测试；本地至少运行：

```bash
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest -q
python scripts/build_fixtures.py --check
```

## 5. Pull Request 规则

1. PR 标题沿用提交信息格式；正文说明动机、改动、验证命令与结果、风险。
2. **至少 1 名非作者评审者**批准（`Approve`）后才能合并；作者不能审批自己的 PR。
3. **CI 必须为绿**（`ubuntu-latest` × Python 3.11/3.12：`ruff check .` + `pytest -q`）。CI 红灯不得合并；不得通过跳过测试、删除断言或放宽契约来“变绿”。
4. 涉及契约、算子、`mutant_evidence` 结构或退出码的 PR，必须邀请组长（成员 A）与对应模块负责人评审，并附 ADR 链接。
5. 涉及 `fixtures/` 或 `expected.yaml` 的 PR，必须由成员 E 评审，并在 `docs/verification-log.md` 追加实际运行记录。

## 6. 贡献统计

发布前运行：

```bash
python scripts/contribution_stats.py --repo .
```

脚本按 `git log --numstat` 汇总各模块区域的提交数与增删行数，并输出 Git 原始作者；成员归属与 `CODEOWNERS`、`docs/contributors.md` 一致。论文附录与贡献表由组长结合真实提交记录核对，不得编造数字。

## 7. 发布流程

1. 更新 `pyproject.toml` 版本、`CHANGELOG.md`、`docs/verification-log.md`。
2. 全量运行质量门禁（见 README“质量门禁”与 `verify/acceptance.py`）。
3. 组长提交发布提交并打 annotated tag `v1.1.0`（保留历史 tag `v1.0.0`）；推送 `main` 与 tag 到 GitHub。
4. 按课程要求导出论文电子版、打印纸质版并提交给助教；时间、邮箱、地点等未定信息见 `docs/ta-questions.md` 的 `【待填：…】`。
