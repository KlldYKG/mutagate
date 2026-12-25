# 示例报告（真实 CLI 运行生成）

本目录下的 JSON 与 HTML 报告**全部由 `mutagate 1.1.0` 的真实 CLI 运行生成**，不是手工编写的静态样例。生成脚本：

```bash
python scripts/generate_examples.py
python scripts/generate_examples.py --check
```

脚本在系统临时目录用 `verify/fixture_repo.py` 构建确定性 Git 仓库（固定提交者、固定提交时间与提交信息，因此 base/head SHA 可复现），再调用：

```bash
python -m mutagate check --repo <临时仓库> --base <base_sha> --head <head_sha> \
  --format json|html --output examples/<name>.<ext>
```

## 文件与证据

| 文件 | 夹具 | 真实退出码 | 结论 | 变异体（ID / 判定） | `stable_hash` |
|---|---|---:|---|---|---|
| `weak_cmp_swap.json` / `weak_cmp_swap.html` | `fixtures/weak/CMP_SWAP` | `1` | `FAIL` | `CMP_SWAP@app.py:2:19#f8683f9a` / `SURVIVED` | `d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5` |
| `strong_boolop_swap.json` / `strong_boolop_swap.html` | `fixtures/strong/BOOLOP_SWAP` | `0` | `PASS` | `BOOLOP_SWAP@app.py:2:26#e7a74091` / `KILLED` | `445abaf80c3527098ce8a85f9e10f4f6bed9b0fdc0796be75da880dd01d2fd06` |

对应提交（由 `verify/fixture_repo.py` 确定性构建）：

- 弱夹具 `CMP_SWAP`：`base_sha = a813ca7c197eb41a08b3b5e79e782eaf12b9e57e`，`head_sha = 13c874da93f1c43014c58aa4b389485c3d240736`
- 强夹具 `BOOLOP_SWAP`：`base_sha = 934f7e2ac5c2e64750882107556631c97b42e838`，`head_sha = 94bc59e2a338ddfe1ccbd01652ae13a69b7c11ed`

**关于耗时**：JSON 与 HTML 中的 `duration_ms`（基线、变异体耗时）来自生成时的真实运行，随机器负载变化；`stable_hash`、判定、位置与短表达式不包含耗时，重复运行或 `generate_examples.py --check` 应保持一致。若耗时不同但 `stable_hash` 不同，请按 `docs/REPRODUCE.md` 排查工具版本、测试命令与配置。

## 如何查看

- **HTML**：直接用浏览器离线打开 `weak_cmp_swap.html` 或 `strong_boolop_swap.html`。单文件内联 CSS 与 SVG，无脚本、无外部资源或网络请求；适合作为演示与录屏备份。
- **JSON**：对照 `docs/contracts.md` §8.2 阅读，字段包含 `schema_version`、`tool_version`、`operator_catalog_version`、`base_sha`、`head_sha`、`test_cmd`、`baseline`、`sampling`、`mutants[]`、`summary`、`conclusion`、`advisory`、`stable_hash`。

## 说明

- 报告不包含运行时间戳；HTML 由报告对象确定性渲染（耗时数字除外）。
- 复现命令在 HTML/README 中使用 `--repo .`（相对当前仓库根）；要复现本目录示例，请用 `scripts/generate_examples.py` 或在 §5 的临时仓库中运行。
- 14 对夹具的完整实测结果（含每个算子的 stable_hash 与 ID）见 [`docs/verification-log.md`](../docs/verification-log.md)。
- 版本说明：v1.1.0 的 `tool_version` 与 `operator_catalog_version`（`1.1`）进入 `stable_hash` 材质，因此本目录示例的哈希与 v1.0.0 历史示例不同，这是预期行为。
