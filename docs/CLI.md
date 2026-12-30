# 命令与证据速查

在已安装的环境中运行 `mutagate <命令> --help` 查看参数。下表按实际工作顺序组织。示例中的 HEAD~1 需要本地存在父提交。

| 任务 | 命令 | 结果与使用边界 |
|---|---|---|
| 选算子 | `list-operators`、`extensions` | 默认 7 个，另有 17 个可选规则。[目录](operators.md) |
| 估计影响 | `impact` | 逆向追踪静态导入。动态加载可能漏报，严格模式对警告或无映射返回 1。[算法](round3/A.md) |
| 生成候选 | `check --plan --patches` | 查看补丁，不跑测试、不写证据库。仅支持 terminal 和 json。[预览](round2/A.md) |
| 验证补丁 | `check` | 必填 `--repo --base --head`。可用 terminal、json、html、markdown、dashboard。[审查界面](round2/D.md) |
| 查证据 | `history`、`compare`、`trend` | 读取 check 的 `--db`，先确认运行条件可比。[趋势](round2/E.md) |
| 生成矩阵 | `matrix` | 用 TOML 指定多套测试，逐组通过基线后运行。默认只有退出码 1 代表杀死，其他异常单独处理。[执行与续跑](round3/C.md) |
| 组合与归档 | `portfolio`、`archive` | 按成本选择组合。用 add、list、export、audit、gate 管理和比较实验。[组合](round3/D.md) · [门禁](round3/E.md) |
| 判断重复 | `behavior` | 按完整参考组的观察分簇。同簇只表示当前测试尚未区分。[方法](round4/A.md) |
| 找反例 | `witness` | 对受支持的单参数纯函数做有界搜索。生成的断言草稿需要人工确认业务输入域。[限制](round4/B.md) |
| 在线执行 | `adaptive` | 逐步选择测试与变异体。预算不含基线，未判定项保留 UNKNOWN，上下界不表示统计置信区间。[调度](round4/C.md) |
| 解释结果 | `contribution` | 分摊捕获贡献，检查移除测试组后的损失。[归因](round4/D.md) |
| 比较策略 | `study` | 在相同矩阵上配对回放，不能据此推断实际加速倍数。[指标](round4/E.md) |

## 配置和判定

- `check` 默认读取目标工作树的 mutagate.toml。复现实验时一并保存配置、测试命令、解释器和依赖版本。
- 默认最多 50 个候选，种子 0，单进程执行。[分层抽样](round2/B.md)支持 random、file、operator、pair。用 `--extended` 启用全部扩展，重复 `--only` 指定子集，与忽略项冲突会报错。
- `--baseline-runs` 和 `--mutant-runs` 可设 1 到 10，默认为 1。复测不一致记 ERROR。[复测范围](round2/C.md)
- check 的 PASS、NO_MUTANTS 返回 0，FAIL、INCOMPLETE 返回 1，参数或基线错误返回 2。`--advisory` 只降低门禁失败。NO_MUTANTS 表示没有候选，不能据此断言测试充分。
- archive gate 返回 1 表示策略未通过，2 表示证据不足或调用出错。矩阵与 check 的数据库用途不同，不能直接互换。
- 为新实验使用独立输出目录。check 可覆盖指定文件，矩阵等实验命令会拒绝已有输出。续跑请保留 checkpoint，依赖变化时更新 `--context`。

快照隔离保护工作树，测试命令仍有当前用户的权限。仅执行可信仓库和配置，发布报告前检查源码片段、路径和环境信息。
