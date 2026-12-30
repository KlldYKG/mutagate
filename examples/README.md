# 示例与实验配置

以下报告由 Mutagate 2.0.0 生成。点击 JSON 可检查机器可读字段，HTML 文件下载后可离线打开。

| 场景 | 预期 | 文件 |
|---|---|---|
| 弱测试遗漏比较边界 | SURVIVED，FAIL，退出 1 | [JSON](weak_cmp_swap.json) · [HTML](weak_cmp_swap.html) |
| 强测试识别布尔运算改写 | KILLED，PASS，退出 0 | [JSON](strong_boolop_swap.json) · [HTML](strong_boolop_swap.html) |

两行使用不同算子。比较同一种改写前后的效果时，请选 fixtures/weak 和 fixtures/strong 下的同名夹具。

从仓库根目录运行 `python scripts/generate_examples.py --check`。JSON 内的 stable_hash 包含工具版本。重新生成请运行 `python scripts/generate_examples.py`。

- [第三轮](../docs/round3/README.md)使用 round3 目录的测试组和门禁策略。
- [第四轮](../docs/round4/README.md)使用 round4 配置生成交互报告和回放数据。
