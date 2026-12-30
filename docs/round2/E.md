# E · 证据窗口

执行 `mutagate trend --db evidence.db --limit 5 --group operator --format json --fail-on-regression`。按首次写入顺序截取最近五次有记录的运行。默认按文件分组。窗口首轮 changes 为 null。后续给出匹配数量、退步、恢复、持续存活、未匹配存活及缺失数量。异常不算恢复。

门禁只检查最后相邻两轮。存在 KILLED → SURVIVED 返回 1，数据不足或无公共 ID 返回 2，否则 0。不开门禁时只展示。变异 ID 不能证明语义相同，行移动可能失配。请为同一项目、相同补丁和抽样设置单独建库。本版沿用 fetch_runs，窗口限制输出，不限制数据库读取量。
