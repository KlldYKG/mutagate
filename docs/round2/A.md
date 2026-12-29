# A · 提交前预览

在有两个提交的 Python 仓库中执行 `mutagate check --repo . --base HEAD~1 --head HEAD --plan --patches --format json --output plan.json`。
逐项检查 files 中的 excluded（路径过滤）、no_sites（无可用位点）、eligible（可抽样），对照 selected 中的行列和单点差异。仅统计变更定位器返回的 Python 文件。省略 --patches 可避免输出上下文源码。差异供阅读，不保留行尾格式。

预览读取工作区配置，分析已提交的 head，跳过测试和 SQLite。返回 0 只说明规划完成。真实检查需去掉 --plan 和 --patches。输出文件请使用新路径。
