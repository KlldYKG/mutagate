# B · 17 个可选变异算子

运行 `mutagate extensions` 查看每个规则的前后示例，--family 可选 boundary、predicate、numeric、call。默认 check 保持七算子。--extended 启用全部扩展以及配置允许的原算子。--only 可重复指定要使用的 ID，优先于 --extended。TOML 的 ignore_operators 仍仅接受旧目录，扩展用 CLI 选择。

| 类别 | 规则与适用条件 |
|---|---|
| 边界 | LIMIT_UP、LIMIT_DOWN 仅处理比较中的整数，排除 bool。INDEX_NEXT 修改读取下标。RANGE_STOP 限默认或显式步长 1。SLICE_START、SLICE_STOP 跳过逆序和非单位切片。 |
| 条件 | MEMBER_SWAP、IDENTITY_SWAP 支持复合关键字。DROP_NOT 移除逻辑取反。QUANTIFIER_SWAP 互换 all 与 any。 |
| 调用 | EXTREME_SWAP 互换 min/max。ROUND_SWAP 针对 math.floor/ceil。SORT_ORDER 只处理未传 reverse 的常见排序。ABS_DROP 保留参数表达式。 |
| 数值 | SIGN_SWAP、SHIFT_SWAP、BIT_SWAP 修改单个运算符。 |

新增算子用 AST 定位、token 辨认操作符、原字符串单点替换并 compile 校验，不执行目标源码。坐标按 Unicode 字符从 1 起计。仅处理顶层函数或类体内的变更位点；跳过多行替换、含注释的替换和无效语法。同一链式比较共享的数字会去重。名称匹配不做完整类型推断，局部同名函数、等价变异、运算优先级变化或运行时异常均可能影响解释。

实验建议：对同一 age >= 18 运行 --only LIMIT_UP --only LIMIT_DOWN --plan --patches，再分别用 17、18、19 岁的断言验证边界。原算子与扩展算子共用抽样预算。
