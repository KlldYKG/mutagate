# 默认与扩展算子

默认目录保持 1.1。用 `mutagate extensions` 查看以下 17 条扩展规则，用 `check --extended` 一起启用，或用 `--only LIMIT_UP` 指定单条。详见[规则约束](round3/B.md)。

| ID | 类别 | 改写示意 | 用途 |
|---|---|---|---|
| LIMIT_UP | boundary | `x < 3` → `x < 4` | 比较中的整数界限加一 |
| LIMIT_DOWN | boundary | `x < 3` → `x < 2` | 比较中的整数界限减一 |
| RANGE_STOP | boundary | `range(n)` → `range((n) - 1)` | 缩小正向 range 的停止值 |
| SLICE_START | boundary | `a[i:j]` → `a[(i) + 1:j]` | 切片左端右移一位 |
| SLICE_STOP | boundary | `a[i:j]` → `a[i:(j) - 1]` | 切片右端左移一位 |
| INDEX_NEXT | boundary | `a[0]` → `a[1]` | 整数下标后移一位 |
| MEMBER_SWAP | predicate | `x in xs` → `x not in xs` | 成员关系反转 |
| IDENTITY_SWAP | predicate | `x is None` → `x is not None` | 对象身份判断反转 |
| DROP_NOT | predicate | `not ok` → `ok` | 去除逻辑取反 |
| QUANTIFIER_SWAP | predicate | `all(xs)` → `any(xs)` | 全称和存在量词互换 |
| EXTREME_SWAP | call | `min(x,y)` → `max(x,y)` | 最小值和最大值互换 |
| ROUND_SWAP | call | `math.floor(v)` → `math.ceil(v)` | 上下取整互换 |
| SORT_ORDER | call | `sorted(xs)` → `sorted(xs, reverse=True)` | 改变默认排序方向 |
| ABS_DROP | call | `abs(x)` → `(x)` | 保留参数但去掉绝对值运算 |
| SIGN_SWAP | numeric | `-x` → `+x` | 正负一元运算互换 |
| SHIFT_SWAP | numeric | `x << n` → `x >> n` | 左右移位互换 |
| BIT_SWAP | numeric | `x & y` → `x | y` | 按位与和按位或互换 |

## 默认目录 v1.1

- 目录版本：`1.1`（v1.0 冻结于 2026-12-18，见 ADR-002；v1.1 按 ADR-003 追加 `INPLACE_SWAP`）
- 实现位置：`src/mutagate/mutators/`
- 契约来源：`docs/contracts.md` §4、§5
- 更新日期：2026-12-19（共 7 个算子）

Mutagate 只对 `base..head` 改动行相交、且位于函数/类主体内的可变异节点生成变异体。**每个变异体只做一处变换**；改写使用 `libcst` 的无损 CST，保持其余代码格式，并在生成后重新解析校验。

## 总览

| 顺序 | 算子 ID | 变换 | 示例（原文 → 变异） |
|---|---|---|---|
| 1 | `CMP_SWAP` | 比较运算符互换 | `a < b` → `a <= b`；`a == b` → `a != b` |
| 2 | `BOOL_FLIP` | 布尔字面量取反 | `flag = True` → `flag = False` |
| 3 | `BOOLOP_SWAP` | 布尔运算符互换 | `a and b` → `a or b` |
| 4 | `ARITH_SWAP` | 二元算术互换 | `a + b` → `a - b`；`a * b` → `a / b` |
| 5 | `COND_NEGATE` | 条件取反 | `if ok:` → `if not (ok):` |
| 6 | `RETURN_NONE` | 返回值替换为 `None` | `return total` → `return None` |
| 7 | `INPLACE_SWAP` | 增强赋值运算符互换 | `total += fee` → `total -= fee`；`x *= 2` → `x /= 2` |

运行 `mutagate list-operators` 可在终端查看同一目录。

## 1. `CMP_SWAP`

- **变换**：逐个替换比较运算符：`==` ↔ `!=`，`<` ↔ `<=`，`>` ↔ `>=`。
- **适用节点**：`libcst.Comparison` 的每个 `ComparisonTarget.operator`，仅限上述 6 种运算符。
- **不改**：`is`、`is not`、`in`、`not in`；不一次替换链式比较中的多个运算符。
- **位置**：被替换的运算符 token 的起始行/列（1 起）。
- **短表达式**：`original` 与 `mutated` 为运算符符号本身。
- **边界**：`a < b < c` 产生两个候选（分别改 `<` 为 `<=`，以及第二个 `<` 为 `<=`），互不影响。

## 2. `BOOL_FLIP`

- **变换**：`True` ↔ `False`。
- **适用节点**：`libcst.Name`，且值为 `"True"` 或 `"False"`。
- **不改**：字符串中的 `"True"`、注释、属性名、变量名。
- **位置**：布尔字面量的起始行/列。
- **短表达式**：`original` / `mutated` 为 `"True"` / `"False"`。

## 3. `BOOLOP_SWAP`

- **变换**：`and` ↔ `or`。
- **适用节点**：`libcst.BooleanOperation.operator` 为 `And` 或 `Or`。
- **不改**：按位 `&` / `|` / `^`；不短路合并；链式 `a and b and c` 有两个 `and`，各生成一个候选。
- **位置**：被替换的 `and`/`or` token 的起始行/列。
- **短表达式**：`and` ↔ `or`。
- **语义提示**：`and` 与 `or` 的短路行为不同，某些输入下变异可能导致运行期异常；测试命令退出码非 0 时按 `KILLED` 记录（见契约 §6）。

## 4. `ARITH_SWAP`

- **变换**：二元算术 `+` ↔ `-`，`*` ↔ `/`。
- **适用节点**：`libcst.BinaryOperation.operator` 为 `Add`、`Subtract`、`Multiply`、`Divide`。
- **不改**：一元 `+x`/`-x`；增强赋值 `+=` 等；整除 `//`、取模 `%`、幂 `**`、矩阵乘 `@`；字符串拼接（语法上仍是 `+`，但本算子不区分类型，若改动行出现会被生成，由测试判定）。
- **位置**：被替换的运算符 token 的起始行/列。
- **短表达式**：`+` ↔ `-`，`*` ↔ `/`。
- **语义提示**：`*` 改 `/` 会改变返回类型（如整数变浮点数）；`/` 改 `*` 可能改变数值。由测试是否杀死决定证据是否成立。

## 5. `COND_NEGATE`

- **变换**：条件 `cond` → `not (cond)`。
- **适用节点**：`if`、`elif`（`libcst` 中为 `orelse` 里的 `If`）、`while`、`assert` 的条件表达式 `test`。
- **不改**：三元表达式 `a if cond else b` 的 `cond`；列表/字典/集合推导式与生成器表达式中的 `if` 子句；函数默认值等不在主体内的条件。
- **位置**：条件表达式 `test` 的起始行/列（不是 `if` 关键字的位置）。
- **短表达式**：`original` 为条件表达式片段（压缩空白、最长 80 字符），`mutated` 为 `not (<片段>)`（同样压缩与截断）。
- **改写细节**：在条件表达式两侧加括号并前置 `not`，保留条件内部原有格式；对多行条件同样适用且可重新解析。

## 6. `RETURN_NONE`

- **变换**：`return <expr>` → `return None`。
- **适用节点**：带返回值（`value is not None`）的 `libcst.Return`。
- **不改**：裸 `return`、`yield`、异常抛出。
- **不变式**：跳过没有语法变化的恒等变异——`return None` / `return (None)` 也不生成候选，避免必然 SURVIVED 的噪声。
- **位置**：`return` 语句的起始行/列（`return` 关键字位置）。
- **短表达式**：`original` 为 `return <expr>` 片段（压缩空白、最长 80 字符），`mutated` 为 `return None`。
- **语义提示**：若原函数返回 `None`（如仅副作用函数），该变异可能是等价变异体，SURVIVED 需人工复核。

## 7. `INPLACE_SWAP`（v1.1 新增）

- **变换**：`+=` ↔ `-=`，`*=` ↔ `/=`。
- **适用节点**：`libcst.AugAssign.operator` 为 `AddAssign`、`SubtractAssign`、`MultiplyAssign`、`DivideAssign`。
- **不改**：普通二元 `BinaryOperation`（那是 `ARITH_SWAP` 的职责）；其他增强赋值（`//=`、`%=`、`**=`、`&=`、`|=`、`^=`、`>>=`、`<<=`、`@=`）；赋值语句 `=`。
- **位置**：被替换的增强赋值运算符 token（如 `+=`）的起始行/列。
- **短表达式**：`original` / `mutated` 为 `+=`/`-=`、`*=`/`/=`。
- **语义提示**：与 `ARITH_SWAP` 类似，`*=` 改 `/=` 会改变数值与可能的类型（整数变浮点）；`/=` 改 `*=` 可能放大或缩小结果；是否被测试捕获由测试命令退出码决定。
- **夹具**：`fixtures/weak/INPLACE_SWAP`（`fee=0` 的弱测试，`+=` 变异为 `-=` 后仍通过）与 `fixtures/strong/INPLACE_SWAP`（`fee=3` 的边界测试，捕获 `-=`）。

## 共同规则

### 作用域

- 仅函数/类主体内：从节点沿父链能找到 `FunctionDef`/`ClassDef`，且进入该定义节点的路径直接子节点为其 `body`。
- 因此以下位置不会生成候选：模块顶层语句；装饰器；函数参数默认值、注解、返回注解；类基类与关键字参数。
- 嵌套函数、类方法、类体内的语句属于作用域；`lambda` 表达式位于函数/类主体内时也按所在主体计。

### 改动行相交

- 位点位置的行范围（起始行..结束行）与 `git diff --unified=0` 新文件侧改动行集合有交集即命中。
- 多行表达式只要任意一行被改动即命中；`RETURN_NONE` 用整条 `return` 语句的行范围。
- 仅删除行（新侧行数为 0 的 hunk）不产生命中；重命名按 `--no-renames` 视为整文件新增。

### 稳定 ID 与顺序

```text
<OPERATOR_ID>@<relpath>:<line>:<col>#<sha256(operator_id|relpath|line|col|occurrence_index)[:8]>
```

- `line`、`col` 从 1 起；`col` 按 Python 字符串字符计（非字节）。
- 文件内 `occurrence_index` 对相同 `(operator_id, line, col)` 从 0 递增；正常情况为 0。
- 全局稳定顺序：`(file, line, col, operator_id, occurrence_index)` 升序。
- 抽样规则见契约 §5.3（种子哈希取前 `max_mutants` 个，再恢复稳定顺序）。

### 报告短表达式

- 压缩连续空白为单个空格并去首尾空白。
- 超过 80 字符：保留前 77 字符并追加 `...`。
- 报告不输出完整源码；`mutant_evidence` 表也只保存短表达式。

### 已知边界与等价变异

- 语法层算子无法判断语义等价（如把未使用的布尔变量取反、把已返回 `None` 的 `return None` 改写、`fee=0` 时 `+=` 与 `-=` 等价）。
- `KILLED` 可能由运行期异常引起，不保证测试断言精确。
- 算子只覆盖改动行上的语法位点；未改动行的弱测试不在本次证据范围内。

## 如何新增或修改算子（必须走 ADR）

1. 新增 ADR（`docs/decisions/`），说明动机、变换、边界、是否改变算子目录版本与 `stable_hash`。
2. 更新 `docs/contracts.md` §4–§5 与本文档。
3. 在 `src/mutagate/mutators/` 实现收集与单点改写，保证改写后可被 `libcst` 重新解析；补充正反例单元测试。
4. 新增对应弱/强夹具（`fixtures/`）与端到端断言，追加真实运行记录到 `docs/verification-log.md`；如改变既有夹具期望，按冻结纪律单独评审并记录原因。
5. 运行 `python -m ruff check .`、`python -m pytest -q`、`python scripts/build_fixtures.py --check` 全绿后合并。
