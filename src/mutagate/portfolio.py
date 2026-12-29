"""Cost-aware suite selection over observed kills, without running project code."""

import csv
import io
from dataclasses import dataclass
from fractions import Fraction
from html import escape
from pathlib import Path

from .matrix import read_matrix


@dataclass(frozen=True)
class Option:
    name: str
    cost: int
    mask: int


def options(data):
    suites = []
    for suite in sorted(data["suites"], key=lambda s: s["name"]):
        name = suite["name"]
        mask = sum(
            1 << i
            for i, row in enumerate(data["rows"])
            if row["cells"][name]["verdict"] == "KILLED"
        )
        suites.append(Option(name, suite["cost"], mask))
    return suites


def union(items):
    mask = 0
    for item in items:
        mask |= item.mask
    return mask


def exact(items, budget, limit=65536):
    """Sparse DP: for equal coverage only retain the cheapest prefix."""
    states = {0: (0, ())}
    for item in items:
        extended = states.copy()
        for mask, (spent, names) in states.items():
            cost = spent + item.cost
            merged = mask | item.mask
            if cost > budget or merged == mask:
                continue
            choice = names + (item.name,)
            current = extended.get(merged)
            if current is None or (cost, len(choice), choice) < (
                current[0],
                len(current[1]),
                current[1],
            ):
                extended[merged] = (cost, choice)
            if len(extended) > limit:
                return None
        states = extended

    def key(mask):
        cost, names = states[mask]
        return (-mask.bit_count(), cost, len(names), names)

    best = min(states, key=key)
    frontier = []
    record = -1
    for mask in sorted(states, key=lambda m: (states[m][0], key(m))):
        cost, names = states[mask]
        if mask.bit_count() > record:
            record = mask.bit_count()
            frontier.append(dict(cost=cost, killed=record, selected=list(names)))
    return states[best][1], frontier


def greedy(items, budget):
    """Marginal kills per cost, compared with the best affordable singleton."""
    remaining = list(items)
    taken = []
    covered = 0
    balance = budget
    while remaining:
        available = [s for s in remaining if s.cost <= balance and s.mask & ~covered]
        if not available:
            break

        def priority(s, mask=covered):
            gain = (s.mask & ~mask).bit_count()
            return -Fraction(gain, s.cost), -gain, s.cost, s.name

        best = min(available, key=priority)
        taken.append(best)
        remaining.remove(best)
        balance -= best.cost
        covered |= best.mask
    for item in sorted(taken, key=lambda s: (-s.cost, s.name)):
        reduced = [s for s in taken if s != item]
        if union(reduced) == covered:
            taken = reduced
    choices = [taken] + [[s] for s in items if s.cost <= budget]

    def score(group):
        return (
            -union(group).bit_count(),
            sum(s.cost for s in group),
            len(group),
            sorted(s.name for s in group),
        )

    return tuple(sorted(s.name for s in min(choices, key=score)))


def suite_metrics(data, items):
    metrics = []
    counts = [sum(c["verdict"] == "KILLED" for c in r["cells"].values()) for r in data["rows"]]
    for item in items:
        cells = [row["cells"][item.name] for row in data["rows"]]
        unique = [
            row["id"]
            for i, row in enumerate(data["rows"])
            if counts[i] == 1 and item.mask & (1 << i)
        ]
        alternatives = []
        for other in items:
            if item == other or other.cost > item.cost:
                continue
            if item.mask & ~other.mask == 0:
                alternatives.append(other.name)
        metrics.append(
            dict(
                name=item.name,
                cost=item.cost,
                killed=item.mask.bit_count(),
                unique=unique,
                incomplete=sum(c["verdict"] in ("ERROR", "TIMEOUT") for c in cells),
                duration_ms=sum(c["duration_ms"] for c in cells),
                alternatives=alternatives,
            )
        )
    return metrics


def overlap(items):
    result = []
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            common = (a.mask & b.mask).bit_count()
            total = (a.mask | b.mask).bit_count()
            result.append(
                dict(
                    a=a.name,
                    b=b.name,
                    common=common,
                    union=total,
                    jaccard=round(common / total, 4) if total else None,
                )
            )
    return result


def solve(data, budget=None, method="auto", required=()):
    items = options(data)
    names = {s.name for s in items}
    locked = set(required)
    if locked - names:
        raise ValueError("unknown required suite: " + ", ".join(sorted(locked - names)))
    mandatory = [s for s in items if s.name in locked]
    fixed = union(mandatory)
    base_cost = sum(s.cost for s in mandatory)
    total = sum(s.cost for s in items)
    if budget is None:
        budget = total
    if budget < base_cost:
        raise ValueError("required suites exceed budget")
    available = [
        Option(s.name, s.cost, s.mask & ~fixed)
        for s in items
        if s.name not in locked and s.mask & ~fixed
    ]
    balance = budget - base_cost
    result = None if method == "greedy" else exact(available, balance)
    if result is None and method == "exact":
        raise ValueError("exact state limit exceeded; try --method auto")
    if result is None:
        chosen = greedy(available, balance)
        frontier = []
        mode = "greedy"
    else:
        chosen, frontier = result
        mode = "exact"
        for point in frontier:
            point["cost"] += base_cost
            point["killed"] += fixed.bit_count()
            point["selected"] = sorted(locked.union(point["selected"]))
    selected = sorted(locked.union(chosen))
    picks = [s for s in items if s.name in selected]
    covered = union(picks)
    possible = union(items)
    rows = []
    for i, row in enumerate(data["rows"]):
        killing = [s.name for s in items if s.mask & (1 << i)]
        uncertain = any(c["verdict"] in ("ERROR", "TIMEOUT") for c in row["cells"].values())
        if covered & (1 << i):
            state = "covered"
        elif killing:
            state = "omitted"
        elif uncertain:
            state = "unknown"
        else:
            state = "survived"
        rows.append(dict(id=row["id"], state=state, killers=killing))
    return dict(
        schema="portfolio/1",
        signature=data["signature"],
        method=mode,
        budget=budget,
        total_cost=total,
        cost=sum(s.cost for s in picks),
        required=sorted(locked),
        selected=selected,
        killed=covered.bit_count(),
        observable=possible.bit_count(),
        total=len(rows),
        incomplete=data["summary"]["incomplete_cells"],
        metrics=suite_metrics(data, items),
        overlap=overlap(items),
        frontier=frontier,
        rows=rows,
    )


def spreadsheet(value):
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\n", "\r")):
        return "'" + text
    return text


def export_csv(data, report):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    names = [s["name"] for s in report["metrics"]]
    writer.writerow(["id", "file", "line", "operator", "decision", *map(spreadsheet, names)])
    for row, meta in zip(data["rows"], report["rows"], strict=True):
        writer.writerow(
            [
                spreadsheet(row["id"]),
                spreadsheet(row["file"]),
                row["line"],
                spreadsheet(row["operator"]),
                meta["state"],
                *[row["cells"][name]["verdict"] for name in names],
            ]
        )
    return buf.getvalue()


def terminal(report):
    lines = [
        f"{report['method']} | cost {report['cost']}/{report['budget']} | kills {report['killed']}/{report['observable']} observable ({report['total']} candidates)",
        "Selected: " + ", ".join(report["selected"]),
    ]
    for suite in report["metrics"]:
        lines.append(
            f"{suite['name']}  kills={suite['killed']} unique={len(suite['unique'])} incomplete={suite['incomplete']}"
        )
    for row in report["rows"]:
        if row["state"] != "covered":
            lines.append(f"{row['state']}: {row['id']}")
    return "\n".join(lines) + "\n"


CSS = """
:root{font:16px/1.55 system-ui,sans-serif;color:#173146;background:#f2f5f4}
body{max-width:1180px;margin:0 auto;padding:4vw}header{border-top:5px solid #157868;padding-top:1.4rem}
h1{font-size:clamp(1.7rem,4vw,2.7rem);margin:.3rem 0;letter-spacing:-.04em}
h2{font-size:1.15rem;margin:2rem 0 .7rem}small{color:#476171}
section,.controls{background:white;border:1px solid #d4e0df;border-radius:10px;padding:1rem;overflow:auto}
.controls{display:flex;flex-wrap:wrap;gap:1rem;align-items:center}
button,input{font:inherit;accent-color:#116f62}button{background:#194351;color:white;padding:.45rem 1rem;border:none;border-radius:6px;cursor:pointer}
output{font-size:1.1rem;font-weight:650;border-bottom:2px solid #198879}
table{border-collapse:collapse;min-width:100%;text-align:left;font-size:.9rem}td,th{padding:.7rem;border-bottom:1px solid #e0e8e8;white-space:nowrap}
th{color:#456276;font-weight:600}td.KILLED{color:#11624b;background:#e0f5ed}
td.SURVIVED{color:#943920;background:#fff0e8}td.ERROR,td.TIMEOUT{background:#fff3bf}
td[data-v]{text-align:center;border:3px solid white}td.off{opacity:.45}
code{color:#284c60}p{max-width:72ch}tr[data-hit="false"] th:first-child{color:#aa4626}
@media print{button{display:none}section{overflow:visible}body{padding:0}table{font-size:9pt}td,th{white-space:normal;padding:.2rem}}
"""
JS = """
const choices=Array.from(document.querySelectorAll('input[type=checkbox]'));
const rows=Array.from(document.querySelectorAll('tr[data-mutant]'));
function update(){
 let hits=0,cost=0;
 choices.forEach(c=>{if(c.checked)cost+=Number(c.dataset.cost)});
 rows.forEach(r=>{
  let hit=false;
  r.querySelectorAll('td[data-v]').forEach((cell,i)=>{
   const on=choices[i].checked;
   cell.classList.toggle('off',!on);
   if(on && cell.dataset.v==='KILLED')hit=true;
  });
  hits+=Number(hit);
  r.dataset.hit=String(hit);
  r.querySelector('td').textContent=hit?'已捕获':'未捕获';
 });
 const out=document.querySelector('output');
 out.textContent='成本 '+cost+' / '+out.dataset.budget+'　捕获 '+hits+' / '+rows.length+(cost>Number(out.dataset.budget)?'　超预算':'');
}
choices.forEach(c=>c.onchange=update);
document.querySelector('#reset').onclick=()=>{choices.forEach(c=>c.checked=c.defaultChecked);update()};
document.querySelector('#all').onclick=()=>{choices.forEach(c=>c.checked=true);update()};
update();
"""


def safe(value):
    return escape(str(value), quote=True)


def table(headers, rows):
    titles = "".join(f"<th>{safe(x)}</th>" for x in headers)
    return f"<section><table><thead><tr>{titles}</tr></thead><tbody>{''.join(rows)}</tbody></table></section>"


def line(values):
    return "<tr>" + "".join(f"<td>{safe(x)}</td>" for x in values) + "</tr>"


def html(data, report):
    controls = []
    metrics = []
    matrix = []
    names = []
    for s in report["metrics"]:
        name = s["name"]
        names.append(name)
        checked = " checked" if name in report["selected"] else ""
        locked = " disabled" if name in report["required"] else ""
        controls.append(
            f"""<label><input type="checkbox" data-cost="{s["cost"]}"{checked}{locked}> {safe(name)} · {s["cost"]}</label>"""
        )
        metrics.append(
            line(
                [
                    name,
                    s["cost"],
                    s["killed"],
                    len(s["unique"]),
                    s["incomplete"],
                    s["duration_ms"],
                    ", ".join(s["alternatives"]) or "—",
                ]
            )
        )
    for row, meta in zip(data["rows"], report["rows"], strict=True):
        cells = []
        for name in names:
            cell = row["cells"][name]
            verdict = cell["verdict"]
            cells.append(
                f"""<td class="{verdict}" data-v="{verdict}" title="{safe(cell["reason"])}">{verdict}</td>"""
            )
        title = safe(row["id"])
        matrix.append(
            f"""<tr data-mutant><th title="{title}">{safe(row["file"])}:{row["line"]}:{row["col"]}<br>{safe(row["operator"])}</th><td>{meta["state"]}</td><td><code>{safe(row["original"])} → {safe(row["mutated"])}</code></td>{"".join(cells)}</tr>"""
        )
    frontier = [
        line([p["cost"], p["killed"], ", ".join(p["selected"]) or "—"]) for p in report["frontier"]
    ]
    mode = "精确求解" if report["method"] == "exact" else "贪心近似"
    curve = (
        table(["预算", "可捕获数", "组合"], frontier)
        if frontier
        else "<p>近似模式不提供最优边界。</p>"
    )
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
 <meta name="viewport" content="width=device-width,initial-scale=1"><title>测试组合实验 · Mutagate</title><style>{CSS}</style></head>
 <body><header><small>MUTAGATE　/　{safe(data["head"][:10])}　·　{mode}</small>
 <h1>哪些测试能发现改动中的错误？</h1>
 <p>推荐组合 <b>{safe(" + ".join(report["selected"])) or "空集"}</b>，成本 {report["cost"]}，捕获 {report["killed"]} 个。所有组共能捕获 {report["observable"]} 个，异常单元格 {report["incomplete"]} 个。</p></header>
 <h2>切换测试组，比较实际效果</h2>
 <div class="controls">{"".join(controls)}<button id="reset">恢复推荐</button><button id="all">全选</button>
 <output aria-live="polite" data-budget="{report["budget"]}"></output></div>
 <p><small>KILLED 表示捕获，SURVIVED 表示漏检。ERROR 和 TIMEOUT 不能证明通过。下表可横向滚动。</small></p>
 {table(["位置", "当前组合", "变异", *names], matrix)}
 <h2>各组贡献</h2>{table(["组名", "成本", "捕获", "独有", "异常", "耗时 ms", "成本不增的覆盖替代组"], metrics)}
 <h2>给定预算内的取舍</h2>{curve}
 <p>只比较本次样本中的已观察结果。推荐组合供安排执行顺序参考，请保留原测试。成本为配置权重，耗时为变异执行累计值。</p>
 <script>{JS}</script></body></html>"""


def run(args):
    data = read_matrix(args.matrix)
    report = solve(data, args.budget, args.method, args.require)
    if args.format == "json":
        return report, 0
    if args.format == "csv":
        return export_csv(data, report), 0
    if args.format == "html":
        return html(data, report), 0
    return terminal(report), 0


def register(sub):
    from .commands import output_options

    p = sub.add_parser("portfolio", help="在预算内选择测试组合并分析漏检")
    p.add_argument("--matrix", type=Path, required=True)
    p.add_argument("--budget", type=int, help="成本上限，默认不限制")
    p.add_argument("--require", action="append", default=[], help="必须保留的组，可重复")
    p.add_argument("--method", choices=("auto", "exact", "greedy"), default="auto")
    output_options(p, ("terminal", "json", "html", "csv"))
    p.set_defaults(handler=run)
