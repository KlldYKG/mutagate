# B · 分层预算

在 check 或 check --plan 中加入 `--only CMP_SWAP --only RETURN_NONE --strategy pair --max-mutants 8 --seed 17`。白名单与配置忽略项冲突时返回 2，不偷偷恢复禁用项。默认 random 继续使用旧算法。

file 按路径，operator 按算子，pair 按二者组合分组。先以种子确定组和组内次序，再逐轮各取一个，耗尽的组退出，最后恢复标准排序。预算少于组数时无法全覆盖。时间复杂度 O(n log n)，额外空间 O(n)。复现实验请保留命令和配置，旧证据表不记录策略。
