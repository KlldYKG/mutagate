# 第四轮 · 能区分多少种错误行为？

本轮研究同一个问题：当不同改写触发相同的测试失败时，如何评价测试、寻找能区分它们的输入，并在预算内获取证据？实验保留传统得分与完整矩阵，提供可交叉检查的行为视角。所用集合关系、贝叶斯估计、Shapley 分摊等均是已有方法。本项目的课程创新在于把观察分簇、反例验证、在线选择与事后解释连接在同一份补丁证据上。没有主张文献首创。

## 快速复现

从项目根目录运行，安装 Python 3.11+ 与 Git。先审查 examples/round3、examples/round4 和脚本，只运行可信命令。演示只能写入不存在的新目录。

```text
python -m pip install -e ".[dev]"
python scripts/research_cases.py ../lab-run
python -m mutagate behavior --matrix ../lab-run/age.json --select at_limit
python -m mutagate contribution --matrix ../lab-run/age.json --remove both --remove below
python -m mutagate study --matrix ../lab-run/combined.json --seeds 30
```

打开 ../lab-run/review.html 取消勾选测试组。完整 Git 克隆可另用 `python scripts/research_cases.py ../lab-history --history` 复现真实项目历史模块实验，需本地有 d14911a、522dddd 两个提交。普通源码 ZIP 不含历史。实验数据与参考结论见 [RESULTS.md](RESULTS.md)。

| 模块 | 研究问题 | 使用方式 |
|---|---|---|
| [A](A.md) | 重复行为如何影响得分？ | behavior |
| [B](B.md) | 当前观察相同的两个变异能否被新输入拆开？ | witness |
| [C](C.md) | 不读未来结果，先执行哪一格？ | adaptive |
| [D](D.md) | 删掉这组测试，丢掉了什么？ | contribution |
| [E](E.md) | 结论对预算、随机种子和成本有多敏感？ | study |

默认 check 仍用原七算子，扩展通过 --only 或 --extended 开启。版本与复现方法见[发布记录](../../CHANGELOG.md)。矩阵记录中的源码片段、相对路径与环境信息分享前需检查。
