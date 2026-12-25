---
name: 功能或任务
about: 对应 docs/plan.md 中的计划任务（请先确认归属成员与里程碑）
title: "[M?] "
labels: []
assignees: []
---

## 目标

<!-- 一句话说明要完成什么、为什么。 -->

## 归属

- 成员：`【待填：成员A–E】`
- 里程碑：`M?`
- 负责目录（CODEOWNERS）：`【待填：diffscope/mutators/runner/report/verify/docs/ci】`

## 验收标准

- [ ] 行为符合 `docs/contracts.md`（若需变更契约，先写 ADR）
- [ ] 新增/更新测试，`python -m ruff check .`、`python -m pytest -q` 全绿
- [ ] 不修改冻结夹具期望；如涉及真实运行结果，追加到 `docs/verification-log.md`

## 备注

- 未定信息统一写 `【待填：…】`，不得编造。
