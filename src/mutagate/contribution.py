"""Counterfactual changes in observed coverage for a fixed reference panel."""

import math
import random
from collections import Counter
from html import escape
from itertools import combinations
from pathlib import Path

from .behavior import names_of, panel, partition
from .observations import read_matrix


def units(groups, mode):
    if mode not in ("raw", "behavior"):
        raise ValueError("unknown measure")
    for g in groups:
        yield dict(**g, weight=g["size"] if mode == "raw" else 1)


def value(rows, coalition):
    chosen = set(coalition)
    return sum(r["weight"] for r in rows if chosen.intersection(r["killers"]))


def exact(rows, active):
    """Each covered unit goes to the first contributing suite in random order."""
    scores = dict.fromkeys(active, 0.0)
    for row in rows:
        owners = set(active).intersection(row["killers"])
        for name in owners:
            scores[name] += row["weight"] / len(owners)
    return scores


def simulate(rows, active, count, seed):
    if not 1 <= count <= 100000:
        raise ValueError("samples must be in 1..100000")
    rng = random.Random(seed)
    order = list(active)
    running = Counter()
    squares = Counter()
    for _ in range(count):
        rng.shuffle(order)
        indices = {name: i for i, name in enumerate(order)}
        credit = Counter()
        for r in rows:
            available = [n for n in r["killers"] if n in indices]
            if available:
                owner = min(available, key=indices.__getitem__)
                credit[owner] += r["weight"]
        for n, v in credit.items():
            running[n] += v
            squares[n] += v * v
    result = {}
    for n in active:
        mean = running[n] / count
        error = None
        if count > 1:
            variance = max(0, (squares[n] - count * mean * mean) / (count - 1))
            error = math.sqrt(variance / count)
        result[n] = dict(mean=mean, standard_error=error)
    return result


def counterfactual(rows, active, removed):
    coalition = set(active)
    removed = set(removed)
    if removed - coalition:
        raise ValueError("removal must be part of selection")
    kept = coalition - removed
    lost = []
    for r in rows:
        owners = set(r["killers"])
        if owners & coalition and not owners & kept:
            lost.append(r)
    return dict(
        kept=sorted(kept),
        removed=sorted(removed),
        remaining=value(rows, kept),
        loss=sum(r["weight"] for r in lost),
        lost_clusters=[r["cluster"] for r in lost],
        lost_ids=sorted(i for r in lost for i in r["members"]),
    )


def pair_effects(rows, active):
    """Loss beyond the sum of two single deletions is shared backup coverage."""
    owners = [(set(r["killers"]) & set(active), r) for r in rows]
    pairs = []
    for a, b in combinations(active, 2):
        shared = [r for group, r in owners if {a, b} <= group]
        backups = [r for group, r in owners if group == {a, b}]
        if shared:
            pairs.append(
                dict(
                    left=a,
                    right=b,
                    shared=sum(r["weight"] for r in shared),
                    extra_joint_loss=sum(r["weight"] for r in backups),
                    joint_clusters=[r["cluster"] for r in backups],
                )
            )
    return pairs


def analyze(data, mode="behavior", select=None, remove=(), samples=None, seed=0):
    names = names_of(data)
    active = panel(data, select)
    groups, excluded = partition(data, names)
    rows = list(units(groups, mode))
    total = value(rows, active)
    scores = exact(rows, active)
    costs = {s["name"]: s["cost"] for s in data["suites"]}
    estimates = simulate(rows, active, samples, seed) if samples is not None else {}
    metrics = []
    for name in active:
        deletion = counterfactual(rows, active, [name])
        metrics.append(
            dict(
                name=name,
                standalone=value(rows, [name]),
                shapley=scores[name],
                cost=costs[name],
                per_cost=scores[name] / costs[name],
                exclusive=deletion["loss"],
                lost_ids=deletion["lost_ids"],
                estimate=estimates.get(name),
            )
        )
    metrics.sort(key=lambda x: (-x["shapley"], x["name"]))
    return dict(
        schema="contribution/1",
        signature=data["signature"],
        mode=mode,
        active=active,
        excluded=excluded,
        samples=samples,
        seed=seed,
        units=rows,
        total=sum(r["weight"] for r in rows),
        covered=total,
        allocation=sum(scores.values()),
        metrics=metrics,
        pairs=pair_effects(rows, active),
        scenario=counterfactual(rows, active, remove),
    )


def render(report):
    lines = [
        f"{report['mode']} | covered {report['covered']}/{report['total']} | excluded {len(report['excluded'])}",
        "SUITE | SOLO | EXCLUSIVE | SHAPLEY | SHARE/COST",
    ]
    for row in report["metrics"]:
        lines.append(
            f"{row['name']} | {row['standalone']} | {row['exclusive']} | {row['shapley']:.4f} | {row['per_cost']:.4f}"
        )
    scenario = report["scenario"]
    lines.append(f"Remove {', '.join(scenario['removed']) or 'none'}: loss {scenario['loss']}")
    lines.extend("  " + i for i in scenario["lost_ids"])
    return "\n".join(lines) + "\n"


CSS = """
*{box-sizing:border-box}body{font:16px/1.55 system-ui,sans-serif;color:#172f3d;background:#f7f6f0;margin:0}
main{width:min(1100px,92%);margin:3rem auto}header{border-top:5px solid #145951;padding:1.4rem 0}
h1{font-size:clamp(1.65rem,4vw,2.8rem);margin:.4rem 0;letter-spacing:-.035em}
h2{font-size:1.12rem;margin:2rem 0 .6rem}p,small{color:#425d68}small{letter-spacing:.05em}
article{background:white;padding:1.25rem;border:1px solid #d5dfdc;border-radius:12px;overflow:auto}
label,button{display:inline-block;padding:.6rem .85rem;margin:.2rem;background:#edf2ef;border-radius:8px;cursor:pointer}
button{background:#154e48;color:white;border:0;font:inherit}input{accent-color:#107568}
output{display:block;padding:1rem 0;font-weight:650;font-size:1.2rem}
table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{text-align:right;border-bottom:1px solid #dde4e3;padding:.65rem}
th:first-child,td:first-child{text-align:left}progress{accent-color:#097967;width:8rem;max-width:25vw}
section{border-left:4px solid #147568;margin:.55rem 0;padding:.7rem 1rem;background:white;overflow-wrap:anywhere}
section.lost{border-color:#b74824;background:#fff1e7}section.idle{border-color:#9ba9aa}code{display:block;font-size:.85rem}
@media print{button{display:none}main{margin:0;width:100%}section{break-inside:avoid}}
"""
JS = """
const choices=Array.from(document.querySelectorAll('input'));
const units=Array.from(document.querySelectorAll('section'));
function update(){
 let hits=0,loss=0;
 for(const unit of units){
  const ids=unit.dataset.owners.split(',').filter(Boolean);
  const on=ids.some(i=>choices[Number(i)].checked);
  const size=Number(unit.dataset.weight);
  if(on)hits+=size;
  else if(ids.length)loss+=size;
  unit.className=on?'':ids.length?'lost':'idle';
  unit.querySelector('b').textContent=on?'可捕获':ids.length?'移除后漏检':'原组合未捕获';
 }
 document.querySelector('output').textContent='保留 '+hits+'　损失 '+loss+'　启用 '+choices.filter(c=>c.checked).length+' 组';
}
choices.forEach(c=>c.onchange=update);
document.querySelector('button').onclick=()=>{choices.forEach(c=>c.checked=true);update()};
update();
"""


def html(report):
    active = report["active"]
    controls = []
    for name in active:
        checked = " checked" if name in report["scenario"]["kept"] else ""
        controls.append(f'<label><input type="checkbox"{checked}> {escape(name)}</label>')
    cards = []
    for row in report["units"]:
        ids = ",".join(str(i) for i, n in enumerate(active) if n in row["killers"])
        members = "".join(f"<code>{escape(m)}</code>" for m in row["members"])
        cards.append(
            f"""<section data-owners="{ids}" data-weight="{row["weight"]}"><b></b> · {row["cluster"]} · 参考捕获组 {escape(", ".join(row["killers"])) or "无"}{members}</section>"""
        )
    rows = []
    for m in report["metrics"]:
        rows.append(f"""<tr><td>{escape(m["name"])}</td><td>{m["standalone"]}</td><td>{m["exclusive"]}</td>
  <td><progress max="{max(1, report["covered"])}" value="{m["shapley"]}"></progress> {m["shapley"]:.3f}</td><td>{m["per_cost"]:.3f}</td></tr>""")
    pairs = "".join(
        f"""<li>{escape(p["left"])} + {escape(p["right"])} · 共同捕获 {p["shared"]}，同时移除额外损失 {p["extra_joint_loss"]}</li>"""
        for p in report["pairs"]
    )
    metric = "行为簇" if report["mode"] == "behavior" else "变异体"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Mutagate · 测试贡献</title>
 <meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head><body><main>
 <header><small>MUTAGATE　/　COUNTERFACTUAL REVIEW</small><h1>移除一组测试，会漏掉什么？</h1>
 <p>原组合捕获 {report["covered"]} / {report["total"]} 个{metric}。因异常排除 {len(report["excluded"])} 个变异体。切换测试组查看下方证据变化。</p></header>
 <article>{"".join(controls)}<button>恢复全部</button><output aria-live="polite"></output></article>
 {"".join(cards)}
 <h2>原组合贡献分解 · 固定参照</h2>
 <article><table><thead><tr><th>测试组</th><th>单独捕获</th><th>单独移除损失</th><th>Shapley 分摊</th><th>单位成本分摊</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
 <p>一个{metric}的贡献由能捕获它的组平分。单独移除没有损失，也可能承担共同保障作用。</p></article>
 <h2>原组合的共同保障</h2><article><ul>{pairs or "<li>未观察到共同捕获。</li>"}</ul>
 <p>额外损失为同时移除两组造成的损失减去各自单独移除的损失。结论仅适用于本次样本，不建议据此删除测试。</p></article>
 </main><script>{JS}</script></body></html>"""


def run(args):
    report = analyze(
        read_matrix(args.matrix), args.mode, args.select, args.remove, args.samples, args.seed
    )
    if args.format == "html":
        return html(report), 0
    return (report if args.format == "json" else render(report)), 0


def register(sub):
    from .commands import output_options, positive

    p = sub.add_parser("contribution", help="按行为簇或原始候选解释测试组贡献")
    p.add_argument("--matrix", required=True, type=Path)
    p.add_argument("--mode", choices=("behavior", "raw"), default="behavior")
    p.add_argument("--select", action="append")
    p.add_argument("--remove", action="append", default=[])
    p.add_argument("--samples", type=positive, help="额外执行随机排列交叉验证")
    p.add_argument("--seed", type=int, default=0)
    output_options(p, ("terminal", "json", "html"))
    p.set_defaults(handler=run)
