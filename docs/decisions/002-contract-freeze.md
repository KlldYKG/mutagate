# ADR-002：契约 v1.0 与算子目录 v1 冻结

- 状态：已接受（Accepted）
- 日期：2026-12-18
- 相关文档：`docs/contracts.md`、`docs/operators.md`

## 背景

在写实现之前先冻结可观察契约，避免“实现方便就改契约”或“为了让夹具通过而改期望”。课程要求程序静态/动态分析工具使用开源库实现，并要求文档覆盖需求、设计、实现、测试；冻结契约是后续实现、夹具、测试与论文的共同基线。

## 决定

1. 冻结 `docs/contracts.md` v1.0：
   - CLI：`mutagate check`、`mutagate list-operators`、`mutagate --version` 及全部选项；
   - 配置：`mutagate.toml` 根表 7 个键、类型约束与硬排除规则；
   - 执行流程：只读快照 → 基线门（失败退出 2 且不生成变异体）→ 改动行定位 → 定向变异 → 隔离执行 → 报告与可选 `mutant_evidence` 入库；
   - 判定：`SURVIVED`（退出 0）、`KILLED`（非 0，含运行期异常）、`TIMEOUT`（强杀进程树）、`ERROR`（工具/快照/应用/启动失败）；
   - 退出码：`0`（PASS 或 NO_MUTANTS）、`1`（存在 SURVIVED/TIMEOUT/ERROR）、`2`（用法/配置/环境/基线失败）；`--advisory` 只将 0/1 映射为 0，绝不掩盖 2；
   - 报告：terminal / JSON（`schema_version: "1.0"`）/ 单文件离线 HTML；`stable_hash` 的规范化材质与排除项；
   - SQLite：`evidence.db` 的表 `mutant_evidence` 及 13 个字段，与 `models.MutantEvidence` 数据类一一对应。
2. 冻结算子目录 v1（目录版本 `1.0`，共 6 个算子）：`CMP_SWAP`、`BOOL_FLIP`、`BOOLOP_SWAP`、`ARITH_SWAP`、`COND_NEGATE`、`RETURN_NONE`；每位点每算子至多 1 个变异体；稳定 ID 与排序、确定性抽样规则按契约 §5。
3. 冻结 12 对夹具的验收红线：弱夹具退出 `1` 且精确命中预期 `SURVIVED`；强夹具退出 `0` 且全部 `KILLED`；冻结后不得为变绿修改期望或删除夹具。
4. 额外明确的两个边界（写入契约）：
   - 重命名不做相似性检测（`--no-renames`），重命名文件按新增文件处理（全部行视为改动行），避免遗漏证据；
   - 候选总数为 0 且基线通过时 `conclusion = "NO_MUTANTS"`、`score = 0.0`、退出码 `0`，但报告明确提示“未形成测试有效性证据”，不得解读为“测试很强”。

## 后果

- 实现、单元测试、夹具与论文第 3 章均以契约为准；若实现中发现契约不可行，须新增 ADR 说明，而不是静默偏离。
- `stable_hash` 绑定 `tool_version`、`operator_catalog_version` 与 `test_cmd`，后续算子或版本变更会改变哈希，这是确定性的预期结果。
- 后续新增/修改算子、字段、退出码或判定语义必须先新增 ADR，并同步测试、夹具与文档。
