# 第三轮实验手册

先安装 `python -m pip install -e ".[dev]"`。在仓库根目录操作。下列路径必须尚未存在，重复演示请换新目录。使用可信的 CMP_SWAP 教学样例，不更改自己仓库的源码。

```text
python verify/fixture_repo.py fixtures/weak/CMP_SWAP ../age-demo
mutagate impact --repo ../age-demo --base HEAD~1 --strict
mutagate extensions --family boundary
mutagate check --repo ../age-demo --base HEAD~1 --head HEAD --only CMP_SWAP --only LIMIT_UP --only LIMIT_DOWN --plan --patches
mutagate matrix --repo ../age-demo --base HEAD~1 --suites examples/round3/suites.toml --only CMP_SWAP --only LIMIT_UP --only LIMIT_DOWN --checkpoint ../progress.json --output ../matrix.json
mutagate matrix --repo ../age-demo --base HEAD~1 --suites examples/round3/weak.toml --only CMP_SWAP --only LIMIT_UP --only LIMIT_DOWN --output ../weak.json
mutagate portfolio --matrix ../matrix.json --budget 3 --format html --output ../portfolio.html
mutagate archive add --db ../lab.db --matrix ../matrix.json --name full
mutagate archive add --db ../lab.db --matrix ../weak.json --name weak
mutagate archive list --db ../lab.db
mutagate archive audit --db ../lab.db
mutagate archive gate --db ../lab.db --before full --after weak --policy examples/round3/gate.toml
mutagate archive gate --db ../lab.db --before weak --after full --policy examples/round3/gate.toml
```

弱组 matrix 和 full → weak 门禁应返回 1，后者演示移除边界测试造成三处退步。反向比较返回 0。检查 17、18、19 三个年龄可解释原因。成本是权重，样本中的 >= 19 与 > 18 对整数相同，三个变异体不代表三种独立缺陷。

详细说明见 [A 依赖](A.md)、[B 算子](B.md)、[C 执行](C.md)、[D 组合](D.md)、[E 门禁](E.md)。本轮新增命令使用新文件输出。已有 check、history、compare、trend 继续兼容。版本变更见[发布记录](../../CHANGELOG.md)。
