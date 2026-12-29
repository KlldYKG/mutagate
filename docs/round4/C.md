# C · 在线调度与未知证据

`mutagate adaptive --repo ../age-demo --base HEAD~1 --suites examples/round3/suites.toml --only CMP_SWAP --only LIMIT_UP --only LIMIT_DOWN --budget 6`。只执行可信命令。先跑所有基线，失败退出 2。基线不计入变异命令预算和成本，上报次数和耗时。变异阶段串行，每次拿到新结果后重新决策，--max-cost 限制配置成本。默认杀死即停，--keep-testing 保留后续观察。

对每个测试组与算子的组合，使用 Beta(1,1) 先验，KILLED、SURVIVED 分别更新两参数。预测下一次杀死概率为 a/(a+b)。信息项是下一次二元观察和未知成功率间的互信息 H(E[p])−E[H(p)]，以调和数计算。优先级为（预期新增捕获 + 信息项）乘平滑有效观测率，再除以配置成本。两项等权是启发式设计，组内不同位点不一定满足同分布假设。随机种子用于打破并列。

yield 去掉信息项，information 去掉捕获项，另有 random、round-robin。离线 replay 只向选择器提供 ID、算子、成本和已经请求的判定。单元格未执行与错误均保留，任一已杀死即可确认联合杀死，只有全部成功运行且均存活才确认存活。得分下界为已杀死占比，上界为一减已确认存活占比，非统计置信区间。存在存活、异常、未知或空集合返回 1。输出是 adaptive/1，不允许充当完整矩阵。
