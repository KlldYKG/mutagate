# 复现 Mutagate 2.0.0

使用 Git、Python 3.11 或 3.12，建议在新虚拟环境中执行。Windows 可用 `py -3.12 -m venv .venv` 创建环境并执行 `.\.venv\Scripts\Activate.ps1`。Linux 可用 `python3 -m venv .venv` 和 `source .venv/bin/activate`。

## 1. 固定版本

```bash
git clone --branch v2.0.0 https://github.com/KlldYKG/mutagate.git
cd mutagate
python -m pip install -e ".[dev]"
python -m mutagate --version
python -m pip check
```

应显示 mutagate 2.0.0。切换版本后请重新安装，避免解释器读到上一次安装的元数据。

## 2. 运行验收

```bash
python verify/acceptance.py
```

验收脚本依次核对帮助、版本、默认 7 个算子、14 对夹具共 70 个文件、两组示例共 4 个文件、Ruff 和全量 pytest。以脚本返回 0 为通过标准。定位失败时单独运行相关检查。

```bash
python scripts/generate_examples.py --check
python -m ruff check .
python -m pytest -q
```

示例校验关注稳定字段，耗时和时间戳允许变化。升级工具后 stable_hash 可能变化。仅在更新基准时运行不带 --check 的生成命令并审阅差异。

## 3. 复现实验

先走一遍[快速开始](../README.md)，核对弱测试返回 1。再按[矩阵手册](round3/README.md)比较强弱测试组。每次运行使用新目录。

```bash
python scripts/research_cases.py ../lab-run --history
python -m mutagate study --matrix ../lab-run/combined.json --seeds 30
```

历史路径需要 d14911a 和 522dddd 两个 Git 对象。若使用源码包，去掉 --history，仍可复现年龄与夹具实验。部分子命令故意生成存活或未判定结果，脚本会检查其退出码。对照[实验记录](round4/RESULTS.md)查看统计口径和限制。

## 4. 验证发行文件

下载同一 Release 的 wheel、tar.gz 和 SHA256SUMS.txt。Linux 使用 `sha256sum -c SHA256SUMS.txt`，PowerShell 使用 `Get-FileHash -Algorithm SHA256 -Path *.whl,*.tar.gz` 对照清单。安装包用法见[发布说明](releases/v2.0.0.md)。
