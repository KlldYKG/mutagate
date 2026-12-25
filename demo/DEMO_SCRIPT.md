# Mutagate 演示脚本（5–8 分钟）

- 适用版本：`mutagate 1.1.0`
- 目标时长：约 7 分钟（留 1 分钟缓冲，控制在 5–8 分钟内）
- 演示形式：现场终端 + 离线 HTML 报告 + 备份录屏（`【待填：录屏文件路径/链接】`）
- 演示前检查：终端字号足够大；浏览器已打开 `examples/weak_cmp_swap.html` 与 `examples/strong_boolop_swap.html` 作为离线备份；网络不作要求。

> 说明：本脚本的命令以 Bash（Git Bash / WSL / macOS / Linux）书写。Windows 原生终端可先用 Git Bash 执行，或参考 `docs/REPRODUCE.md` §5.2 的 PowerShell 拆分写法。所有临时仓库位于系统临时目录，不污染项目。

## 时间分配

| 时间 | 环节 | 目的 |
|---|---|---|
| 0:00–0:45 | 开场：问题与定位 | 把“测试通过”与“证据成立”区分开 |
| 0:45–1:40 | 展示契约与算子 | 说明不是全仓变异，只变异补丁行；7 个算子、并行 `--jobs` 与退出码 |
| 1:40–3:10 | 现场演示弱夹具 | 基线通过却 `SURVIVED`，退出码 `1`，指出证据缺口 |
| 3:10–4:20 | 现场演示强夹具 | 同一变异体被边界测试杀死，退出码 `0` |
| 4:20–5:20 | 报告、确定性与证据入库 | 展示 JSON/HTML/`stable_hash` 与 SQLite 表 |
| 5:20–6:20 | 质量门禁与诚实边界 | 基线失败→2、超时强杀、隔离、等价变异体局限 |
| 6:20–7:00 | 总结与备份切换 | 回到核心问题；如现场异常切换 `examples/` 或录屏 |

## 0:00–0:45 开场

**讲解词（参考）**：

> 大家好，我们组做的是 Mutagate（补丁证验）。它回答一个很具体的问题：**给定一次 Git 变更，这次改动配套的测试，真的能在代码被改坏时失败吗？**
>
> “测试全绿”只说明这次运行通过了，不说明测试能发现缺陷。我们的方法很直接：只针对这次改动行，把代码故意改坏一处，再跑原有测试；测试仍然通过，就是 `SURVIVED`，也就是一个需要解释的证据缺口。
>
> 项目原定名 PatchProof，开工查重发现 PyPI 和 GitHub 已有同名项目，按章程启用备用名 Mutagate。它是本地离线工具，只依赖 `libcst`、标准库和 `pytest`，不接 LLM、不联网。

**操作**：

```bash
python -m mutagate --version
# 期望输出：mutagate 1.1.0
```

## 0:45–1:40 契约、算子与退出码

**讲解词**：

> 我们先把契约冻结，再写实现。Mutagate 只变异 `base..head` 改动行相交、位于函数或类主体内的节点；v1.1 共 7 个算子，每个变异体只改一处。退出码只有三类：`0` 全部 KILLED 或没有可变异位点，`1` 存在 SURVIVED 或 TIMEOUT/ERROR，`2` 是用法、配置、环境错误，或者基线测试没通过。特别注意：基线失败直接退出 `2`，不会生成任何变异体；错误绝不等同于安全。`--jobs N` 可并行执行变异体，但报告顺序和 `stable_hash` 不变。

**操作**：

```bash
python -m mutagate list-operators
```

**期望输出（7 个 ID）**：

```text
Operator catalog v1.1 (7 operators)
CMP_SWAP     比较运算符互换：== ↔ !=，< ↔ <=，> ↔ >=  [a < b -> a <= b]
BOOL_FLIP    布尔字面量取反：True ↔ False  [flag = True -> flag = False]
BOOLOP_SWAP  布尔运算符互换：and ↔ or  [a and b -> a or b]
ARITH_SWAP   二元算术运算符互换：+ ↔ -，* ↔ /  [a + b -> a - b]
COND_NEGATE  条件取反：if/elif/while/assert 的 cond → not (cond)  [if ok: -> if not (ok):]
RETURN_NONE  带返回值的 return <expr> → return None（跳过 None 字面量）  [return total -> return None]
INPLACE_SWAP 增强赋值运算符互换：+= ↔ -=，*= ↔ /=  [total += fee -> total -= fee]
```

**要点提示**：

- 稳定 ID：`<算子>@<相对路径>:<行>:<列>#<8位哈希>`，例如 `CMP_SWAP@app.py:2:19#f8683f9a`。
- 抽样可用 `--seed` 与 `--max-mutants`，规则是种子绑定的 SHA-256 排序，不依赖随机数实现。
- 变异体证据记录同时落在数据类与 SQLite 表两处：`mutagate.models.MutantEvidence` 与 `evidence.db` 的 `mutant_evidence` 表。

## 1:40–3:10 现场演示：弱夹具（核心亮点）

**准备**：

```bash
DEMO_DIR=$(mktemp -d)
python verify/fixture_repo.py fixtures/weak/CMP_SWAP "$DEMO_DIR/weak"
```

**讲解词**：

> 弱夹具讲的是“边界漏测”。base 里是 `age > 18`，head 改成 `age >= 18`，但测试只断言 20 岁可以通过，没有测 18 岁和 17 岁。先看 helper 构建的临时仓库：它按固定身份与时间提交 base 和 head，所以提交哈希可复现，仓库里没有嵌套 `.git`。

**操作**：

```bash
git -C "$DEMO_DIR/weak" log --oneline
git -C "$DEMO_DIR/weak" show --stat --oneline HEAD
python -m mutagate check \
  --repo "$DEMO_DIR/weak" \
  --base "$(git -C "$DEMO_DIR/weak" rev-parse HEAD~1)" \
  --head "$(git -C "$DEMO_DIR/weak" rev-parse HEAD)"
echo "exit=$?"
```

**期望结果（退出码 `1`，关键输出）**：

```text
Mutagate 1.1.0 — 补丁测试证据报告
Base: a813ca7c197e  Head: 13c874da93f1
Test: {python} -m pytest -q
Baseline: PASS (exit 0, ... ms)
变异体（1）:
  [SURVIVED] CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  (... ms)
      reason: test command exited with code 0
证据缺口（1）:
  - CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  [SURVIVED]
汇总: total=1 killed=0 survived=1 timeout=0 error=0 score=0.0%
结论: FAIL — 存在 1 个存活变异体（证据缺口）；SURVIVED 不必然等于缺陷，但必须人工复核。
Stable hash: d39234b2eca19550f8c9a2265853dc7f2e4b8ef0f5208e4d178c4ef54b62f3b5
exit=1
```

**讲解词**：

> 注意：基线测试是 PASS 的，但把 `>=` 改回 `>` 之后测试仍然通过，所以判定 SURVIVED。它不是说线上一定有 bug，而是说这份测试补丁没有给出能守住这个边界的证据。`KILLED` 也可能由运行期异常导致，我们不会把它说成断言精确。

## 3:10–4:20 现场演示：强夹具（对照）

**操作**：

```bash
python verify/fixture_repo.py fixtures/strong/CMP_SWAP "$DEMO_DIR/strong"
python -m mutagate check \
  --repo "$DEMO_DIR/strong" \
  --base "$(git -C "$DEMO_DIR/strong" rev-parse HEAD~1)" \
  --head "$(git -C "$DEMO_DIR/strong" rev-parse HEAD)"
echo "exit=$?"
```

**期望结果（退出码 `0`，关键输出）**：

```text
Baseline: PASS (exit 0, ... ms)
变异体（1）:
  [KILLED] CMP_SWAP@app.py:2:19#f8683f9a  app.py:2:19  CMP_SWAP  >= -> >  (... ms)
      reason: test command failed with exit code 1
证据缺口（0）:
  （无）
汇总: total=1 killed=1 survived=0 timeout=0 error=0 score=100.0%
结论: PASS — 所有 1 个变异体均被测试杀死（KILLED）。KILLED 可能由断言失败或运行期异常导致。
Stable hash: 47093110ed51e581de5749928b7277a98115a6d6b9b8a40670039e90b1b0beb2
exit=0
```

**讲解词**：

> 强夹具的 head 同步更新了测试，覆盖 18 岁通过和 17 岁拒绝；同一个变异体 `>= -> >` 让 18 岁的断言失败，所以 KILLED，退出码 0。同一处代码改动，测试强弱不同，证据结论就不同——这就是 Mutagate 想暴露的东西。v1.1 的其余 6 个算子也各有弱/强一对夹具，共 14 对（70 个文件）。

## 4:20–5:20 报告、确定性与证据入库

**操作（生成 HTML 并打开；可选现场执行）**：

```bash
python -m mutagate check \
  --repo "$DEMO_DIR/weak" \
  --base "$(git -C "$DEMO_DIR/weak" rev-parse HEAD~1)" \
  --head "$(git -C "$DEMO_DIR/weak" rev-parse HEAD)" \
  --format html --output "$DEMO_DIR/weak_report.html"
echo "exit=$?"
```

打开 `$DEMO_DIR/weak_report.html`（或直接用浏览器打开备份 `examples/weak_cmp_swap.html`）。指出：

- 顶部结论“发现证据缺口：1 个”、环形 SVG 分布、6 个统计数字；
- “01 证据缺口”表、全部变异体表、复现命令（`--repo .`）；
- 单文件离线：无脚本、无外部资源。

**讲解词**：

> JSON 报告里同时记录 `base_sha`、`head_sha`、测试命令、抽样、每个变异体的判定与耗时，以及 `stable_hash`。`stable_hash` 只对工具版本、两个 SHA、测试命令、算子目录版本、按 ID 排序的变异体判定和 summary 求哈希，不包含耗时和时间戳；所以同一输入重复运行哈希一致，可以直接作为确定性门禁。`--advisory` 只把 0/1 的退出码映射成 0，不改变报告和哈希；但退出码 2 永远不会被掩盖。  
> 报告还可以输出 Markdown（`--format markdown`，适合贴 PR 评论）；`--jobs N` 可并行执行变异体但 `stable_hash` 不变。  
> 变异体证据记录有两个落点：Python 里的 `mutagate.models.MutantEvidence` 数据类，和 `--db` 指定的 SQLite 表 `mutant_evidence`，字段一一对应，一次运行每个变异体写一行。`history` 按写入顺序列出历史运行，`compare` 对比两次运行的证据缺口变化（例如补测后 `SURVIVED -> KILLED` 记为已解决缺口、趋势 improved）。

**可选操作（若时间允许）**：

```bash
python -m mutagate check \
  --repo "$DEMO_DIR/weak" \
  --base "$(git -C "$DEMO_DIR/weak" rev-parse HEAD~1)" \
  --head "$(git -C "$DEMO_DIR/weak" rev-parse HEAD)" \
  --db "$DEMO_DIR/evidence.db" --format json --output "$DEMO_DIR/weak.json"
python - "$DEMO_DIR/evidence.db" <<'PY'
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
print(conn.execute("SELECT mutant_id, verdict, operator_id FROM mutant_evidence").fetchall())
PY
```

## 5:20–6:20 质量门禁与诚实边界

**讲解词**：

> 我们用 14 对夹具做了端到端验证：7 个弱夹具都退出 1 并精确命中预期的 `operator_id + file + line` 的 SURVIVED，7 个强夹具都退出 0 且全部 KILLED。此外测试还覆盖：基线失败返回 2 且不产生变异体；运行前后源仓库 `git status` 干净、文件哈希不变；超时会强杀整个进程树并判 TIMEOUT；两次运行 `stable_hash` 一致；`--jobs 1` 与 `--jobs 3` 的 `stable_hash` 一致；配置非法一律退出 2；`mutant_evidence` 入库与字段往返；`history`/`compare` 历史与对比。
> 边界也要说清楚：我们不宣称能消除等价变异体，SURVIVED 必须人工复核；KILLED 可能只是运行期异常；只支持 Python；不做全仓变异，与 mutmut、cosmic-ray 是互补关系；也不接 LLM、不联网。当前本地测试 163 个全部通过，ruff 全绿；CI 工作流已配置，但 GitHub 远端还没实际运行。

**可选操作（快速展示，约 1 秒/条）**：

```bash
python scripts/build_fixtures.py --check
# 期望：fixtures in sync: 14 pairs (7 weak, 7 strong), 70 files
```

> 若要现场跑全套测试，可执行 `python -m pytest -q`；本地约 1 分 45 秒，演示时通常只展示已保存的验证日志或提前录制的结果。

## 6:20–7:00 总结与备份切换

**讲解词**：

> 总结一下：Mutagate 把“测试全绿”推进到“证据成立”——对这次补丁的改动行，逐个改坏一处，看测试能不能发现；存活的变异体就是可复核的证据缺口。它适合提 PR 前自查、测试补丁评审和变异测试教学。我们的代码、契约、14 对夹具、验证日志、论文草稿和 5–8 分钟演示都在仓库里，谢谢大家。

**现场故障预案**：

| 故障 | 切换动作 |
|---|---|
| 终端/`mutagate` 命令不可用 | 用 `python -m mutagate`；或直接打开 `examples/weak_cmp_swap.html` 与 `examples/strong_boolop_swap.html` 讲解 |
| 构建临时仓库失败 | 播放录屏备份 `【待填：录屏文件路径/链接】`，同时打开 `examples/` 下 JSON 说明证据字段 |
| 时间超时 | 跳过 §4 的可选 SQLite 命令与 §5 的可选校验，保留弱/强对比与总结 |
| 被问“和 mutmut 的区别” | 强调补丁级、只变异改动行、证据卡式快速门禁、离线零网络；不宣称替代全仓工具，也不宣称首创 |

## 录屏备份清单

- [ ] 录屏分辨率清晰、终端字号可读；总时长 5–8 分钟
- [ ] 录制内容覆盖：弱夹具 SURVIVED（退出 1）→ 强夹具 KILLED（退出 0）→ HTML 报告 → JSON/`stable_hash`/证据库一笔带过 → 局限声明
- [ ] 视频上传到可访问位置，链接填入 `【待填：录屏文件路径/链接】`
- [ ] 演示前检查浏览器能离线打开 `examples/weak_cmp_swap.html`（无网络依赖）
- [ ] 演示人记熟：`RUN → SURVIVED → 退出 1`；`基线失败 → 退出 2，不评估`；`TIMEOUT/ERROR → 证据不完整`

## 演示前 2 分钟检查命令

```bash
python -m pip install -e ".[dev]" >/dev/null 2>&1 || true
python -m mutagate --version
python scripts/build_fixtures.py --check
python -m mutagate list-operators | wc -l
# 期望：版本 1.1.0；夹具 in sync（14 对 / 70 文件）；list-operators 输出 8 行（表头 + 7 算子）
```
