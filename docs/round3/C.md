# C · 多测试组执行与断点续跑

在项目根目录用 Python 3.11+ 安装本项目后运行：

```text
python verify/fixture_repo.py fixtures/weak/CMP_SWAP ../age-demo
mutagate matrix --repo ../age-demo --base HEAD~1 --suites examples/round3/suites.toml --only CMP_SWAP --only LIMIT_UP --only LIMIT_DOWN --jobs 2 --checkpoint ../progress.json --output ../matrix.json
```

先审查 TOML 中的 shell 命令，只执行自己信任的项目和配置。副本隔离文件修改，不限制网络、系统权限或其他目录。默认退出码 0 表示通过，1 表示该组杀死了变异体，其余非零码视为 ERROR。可按测试框架配置 kill_codes。退出码不能区分断言失败和共享退出码的运行异常。

每个 [[suite]] 指定唯一 name、单行 command，可加 timeout（秒）、cost（正整数预算单位）、kill_codes。命令内 {python} 为当前解释器。不同组顺序执行，同组按 --jobs 并行。先检查全部基线，任一失败终止。--max-executions 限制完整计划的命令数，包括基线和复测。缺口或任意异常返回 1，配置、基线及 I/O 问题返回 2。

## 断点语义

每完成 --batch-size 个候选原子替换一次检查点。中断后保留原参数并增加 --resume，使用新的 --output 文件。每次都会重跑基线。代码、命令、种子、并发和上下文变化将拒绝复用。依赖或外部数据变化时主动更换 --context 和检查点。仅复用可信本地文件，不支持多个进程同时写同一检查点。校验摘要检查意外损坏，不提供来源认证。

matrix/1 含 suite 元数据及命令摘要、每个候选的源码摘要和每组的判定、原因、毫秒数。任一组杀死即记联合杀死，异常单元格始终单独计数。空集合只跑基线。示例首次 16 次执行，全量复用仍需 4 次基线。输出含相对路径和变异片段，分享前检查。
