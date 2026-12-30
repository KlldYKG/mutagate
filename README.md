# Mutagate · 补丁证验

[![CI](https://github.com/KlldYKG/mutagate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/KlldYKG/mutagate/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/KlldYKG/mutagate)](https://github.com/KlldYKG/mutagate/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**如果有人把 `age >= 18` 改成 `age > 18`，你的测试能发现吗？**

Mutagate 是面向 Python 项目的本地命令行工具。它读取两次 Git 提交之间的改动，在独立副本中每次改动一处，运行已有测试，并把存活的变异体定位到具体代码行。你可以据此决定该补哪条断言，也可以比较多个测试组在有限预算下各自发现了什么。

**[v2.0.0](docs/releases/v2.0.0.md)** 标志着第二代产品交付。这个主版本号按产品里程碑命名，沿用原有 `check` 调用、默认七算子和 JSON 1.0。新增分析命令按需运行。

## 两分钟看到第一个测试缺口

需要 Git 和 Python 3.11 以上版本。建议先激活独立虚拟环境，在有写权限的目录执行。

```bash
git clone --branch v2.0.0 https://github.com/KlldYKG/mutagate.git
cd mutagate
python -m pip install -e ".[dev]"
python -m mutagate --version
python verify/fixture_repo.py fixtures/weak/CMP_SWAP ../age-demo
python -m mutagate check --repo ../age-demo --base HEAD~1 --head HEAD --plan --patches
```

预览应显示 `app.py` 第 2 行的 `>=` 被换成 `>`。这一步不执行测试。接下来生成一份可离线打开的报告。

```bash
python -m mutagate check --repo ../age-demo --base HEAD~1 --head HEAD --format dashboard --output ../review.html
```

**预期退出码为 1。** 打开上级目录的 review.html，找到 SURVIVED。原测试没有识别边界变化。加入 `assert can_access(18)` 就能让错误版本失败。重新演示时请为 age-demo 换一个新目录。

仅使用工具时，可从 [GitHub Release](https://github.com/KlldYKG/mutagate/releases/tag/v2.0.0) 下载 wheel，在装有目标项目依赖的环境运行 `python -m pip install mutagate-2.0.0-py3-none-any.whl pytest`。上面的教学夹具和脚本随源码提供。

## 根据问题选择命令

| 我想知道 | 从这里开始 |
|---|---|
| 哪些改动值得优先检查？ | `impact` 追踪导入关系，`check --plan` 预览候选。[范围与预算](docs/round2/B.md) |
| 能模拟哪些错误？ | `list-operators` 查看默认 7 条，`extensions` 查看可选 17 条。[算子示例](docs/operators.md) |
| 结果稳定吗，有没有退步？ | `check` 复测并写入证据库，`history`、`compare`、`trend` 跟踪变化。[命令与退出码](docs/CLI.md) |
| 测试时间有限，保留哪几组？ | `matrix` 记录逐项结果，`portfolio` 选组合，`archive` 归档和判断回归。[完整流程](docs/round3/README.md) |
| 不同变异真的表现不同吗？ | `behavior` 按观察分簇，`witness` 搜索区分输入。[反例边界](docs/round4/B.md) |
| 下一个测试跑什么，谁贡献最大？ | `adaptive` 在线选择，`contribution` 分析移除损失，`study` 比较策略。[实验手册](docs/round4/README.md) |

## 从一次检查到一组可复核的实验

```bash
python scripts/research_cases.py ../lab-run --history
python -m mutagate behavior --matrix ../lab-run/age.json --select at_limit
python -m mutagate contribution --matrix ../lab-run/age.json --remove both --remove below
```

打开 ../lab-run/review.html，逐个取消勾选测试组。历史实验需要完整 Git 克隆。使用源码压缩包时去掉 `--history`。

- **计数方式会影响判断。** 边界测试捕获了 3 个变异体中的 2 个，却只覆盖 2 个行为簇中的 1 个。对整数而言，`> 18` 和 `>= 19` 表现相同。允许半整数后，18.5 就能区分它们。
- **报告可以指导补测。** 在本项目历史报告模块的指定测试组中，加入中文和乱序键的序列化测试后，捕获数由 9/12 提升到 12/12。统计对象是人为注入的变异。
- **调度结果依赖场景。** 半预算回放中，自适应策略在历史模块上优于随机策略，在年龄样例上落后。[实验数据与局限](docs/round4/RESULTS.md)

## 验收与协作

在源码根目录运行 `python verify/acceptance.py`。详细步骤见[复现指南](docs/REPRODUCE.md)和[验收记录](docs/verification-log.md)。

| 使用场景 | 资料 |
|---|---|
| 看报告、做演示 | [强弱对照](examples/README.md) · [五分钟演示](demo/DEMO_SCRIPT.md) |
| 集成与升级 | [核心契约](docs/contracts.md) · [更新日志](CHANGELOG.md) · [路线图](ROADMAP.md) |
| 参与开发 | [贡献指南](CONTRIBUTING.md) · [五人分工与 PR](docs/contributors.md) · [MIT 许可](LICENSE) |

仅在可信仓库中运行。快照副本不能隔离测试命令的系统权限。对外分享前请检查报告中的源码、路径与环境信息。
