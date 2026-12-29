# B · 有界差分反例

`mutagate witness --repo ../age-demo --base HEAD~1 --file app.py --function can_access --only CMP_SWAP --only LIMIT_UP --low 0 --high 30 --domain half`。将 half 改为 int 查看差别。--method boundary 优先探查距原函数数字常量最近的点，可选 random 和 linear（从接近零处开始）。--budget 限制每个候选的输入数。first_probe 为首次发现位置，input 为已观察差异中绝对值最小的输入。pairs 比较两个变异体，results 比较原函数和变异体。

使用 AST 子集解释器，无 eval、不导入项目。仅限无装饰器、单位置参数的顶层标量函数，支持局部赋值、if、return、条件表达式、短路逻辑、数值四则运算和比较。异常按类型、正常结果按类型和值区分。调用、循环、外部依赖和复杂类型不支持。整数/半整数网格最多 10001 点，布尔域只有两个值。未找到差异仅表示所探测输入上不可区分。草稿必须核对业务定义，不自动写入仓库。该算法为受限枚举，不是通用符号执行。
