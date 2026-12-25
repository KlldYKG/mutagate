# ADR-001：名称查重与启用备用名 Mutagate

- 状态：已接受（Accepted）
- 日期：2026-12-18
- 决策依据：ADR-000 第 3 条第 3 款（“开工先查 GitHub/PyPI 是否重名（网络可用时）；若冲突启用备用名 `TestGate` / `Mutagate`，记录到 ADR”）

## 1. 查重方法与证据（2026-12-18）

1. **PyPI JSON API**
   - `https://pypi.org/pypi/patchproof/json` → HTTP 200，存在项目 `patchproof`，版本 `0.1.0`，作者 `BlueArt333`，MIT，Python 3.11+（摘要为变异测试相关工具，与拟定方向高度接近）。
   - `https://pypi.org/pypi/testgate/json` → HTTP 404；`pip index versions testgate` 无匹配发行版。
   - `https://pypi.org/pypi/mutagate/json` → HTTP 404；`pip index versions mutagate` 无匹配发行版。
2. **GitHub 仓库搜索**（GitHub 连接器 `search_repositories`，查询 `in:name`）
   - `patchproof in:name`：`total_count = 136`，其中 `hwfengcs/PatchProof`（Python，约 152 star）、`rainyZhou2/PatchProof`（Go）、`yifan-long/patchproof`（Python，证据式补丁评估）等，名称与定位均高度重叠。
   - `testgate in:name`：`total_count = 69`；`peterbax117/testgate` 为 Python 测试质量门禁（红证据门 + 变异门，退出码契约与 `mutagate` 拟做功能高度重叠）。
   - `mutagate in:name`：`total_count = 6`；主要为 `keyboardsamurai/mutagate`（JavaScript，AI 编码代理的变异门，9 star）与 `kamil-urbanowski/mutagate`（Java）；名称相同，但均为非 Python 技术栈，且 PyPI 尚无同名发行包。
3. **网络说明**：首次直接访问 GitHub REST API 经代理返回 502；随后改用已连接的 GitHub 连接器完成搜索，结果如上。

## 2. 决策

- **`patchproof` 已冲突，不采用**：PyPI 已发布 `0.1.0`，GitHub 有多个同名且高度相关的项目，继续使用会造成安装与署名混淆。
- **`TestGate` 不采用**：GitHub 上已有同名 Python 项目且功能与退出码设计高度重叠，混淆风险不低于原名。
- **启用备用名 `Mutagate`**：
  - 发行名 / 导入包 / CLI：`mutagate`（PyPI 查询时无同名包）；
  - 显示名：**Mutagate（补丁证验）**；
  - 配置文件：`mutagate.toml`；
  - 报告与论文品牌：Mutagate。
- **保留工作区目录名 `patchproof/`**：执行指令明确要求“在当前工作区新建 `patchproof/` 目录”；该目录仅作为本地任务容器，不代表发行名或包名。仓库内所有代码、命令、配置、报告与论文均使用 `mutagate`，不保留 `patchproof` 运行时别名。
- **GitHub 远端名**：在真实账号下创建远端仓库时仍应检查 `mutagate` 是否可用；若被占用，可使用 `mutagate-course` 等仓库名（包名与 CLI 不变），并把最终 URL 填入 `【待填：GitHub 仓库 URL】`。本 ADR 只确认 PyPI 发行名在查询时可用，不保证 GitHub 全站唯一。**后续记录（2026-12-20）**：实际远端已创建为 <https://github.com/KlldYKG/mutagate>，`mutagate` 在账号 `KlldYKG` 下可用。

## 3. 后果

- 所有原计划中以 `patchproof` 命名的路径/命令在交付物中对应替换为 `mutagate`：`src/mutagate/`、`mutagate check ...`、`mutagate.toml`、`paper/Mutagate_大作业论文草稿.md` 等。
- README、论文与 ADR-000 均说明“原名 PatchProof，因查重冲突按章程启用备用名 Mutagate”，避免评审困惑。
- 与既有工具的关系声明保持诚实：`keyboardsamurai/mutagate` 是 JavaScript 的 AI 编码代理变异门；本项目是独立的 Python 课程项目，不复用其代码，定位为本地补丁级 Python 变异证据门禁，与 mutmut、cosmic-ray 等全仓工具互补。
