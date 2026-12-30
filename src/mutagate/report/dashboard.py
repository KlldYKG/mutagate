"""Self-contained, printable evidence explorer. No external assets."""

from collections import defaultdict
from html import escape

from .core import build_summary

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#142e40;font:16px/1.55 system-ui,sans-serif}
main{width:min(1100px,93%);margin:3rem auto}header,nav,.stats,.groups{display:flex;gap:1rem;flex-wrap:wrap;align-items:center}
header{justify-content:space-between}h1{font-size:2rem;margin:.4rem 0}small,footer{color:#486178}
article,section{padding:1.2rem;background:white;border:1px solid #dae3ea;border-radius:12px;flex:1;min-width:0}
.stats{margin:2rem 0}.stats article{min-width:120px}b{display:block;font-size:1.55rem}
.groups{align-items:start}.groups section{min-width:min(320px,100%);overflow:auto;max-height:340px}
h2{font-size:1rem;margin:0 0 1rem}table{width:100%;font-size:.9rem;border-collapse:collapse}
td,th{padding:.5rem;text-align:right;border-bottom:1px solid #e3e8ed}td:first-child,th:first-child{text-align:left;overflow-wrap:anywhere}
nav{margin:2rem 0 1rem}input,select,button{border:1px solid #abc0cc;padding:.65rem;background:white;border-radius:6px;color:inherit;font:inherit;max-width:100%}
details{background:white;border-left:5px solid #b27918;padding:1rem;margin:.6rem 0;overflow-wrap:anywhere}
summary,button{cursor:pointer}.KILLED{border-color:#158066}.SURVIVED{border-color:#be4553}
strong{padding:.35rem .6rem;border-radius:5px;background:#203e52;color:white;font-size:.82rem}
code{white-space:pre-wrap}footer{margin-top:2rem;overflow-wrap:anywhere}
@media print{nav{display:none}details{break-inside:avoid}.groups section{max-height:none;overflow:visible}main{margin:0;width:100%}}
"""
SCRIPT = """
const rows=Array.from(document.querySelectorAll('details'));
const q=document.querySelector('input'),v=document.querySelector('select');
function filter(){
 let count=0;
 for(const row of rows){
 row.hidden=!!((v.value && row.className!==v.value)||!row.textContent.toLowerCase().includes(q.value.trim().toLowerCase()));
 if(!row.hidden)count++;
 }
 document.querySelector('output').textContent=count+' / '+rows.length;
}
q.oninput=v.onchange=filter;
document.querySelector('button').onclick=()=>{q.value=v.value='';filter()};
document.querySelector('#expand').onclick=()=>{for(const row of rows)row.open=!row.hidden};
filter();
"""


def safe(x):
    return escape(str(x), quote=True)


def breakdown(items, field, title):
    groups = defaultdict(list)
    for item in items:
        groups[item[field]].append(item["verdict"])
    rows = []
    for name, labels in sorted(groups.items()):
        s = build_summary(labels)
        rows.append(
            f"""<tr><td>{safe(name)}</td><td>{s["total"]}</td><td>{s["survived"]}</td><td>{s["error"] + s["timeout"]}</td><td>{s["score"]:.1%}</td></tr>"""
        )
    return f"""<section><h2>{title}</h2><table><thead><tr><th>分组</th><th>总数</th><th>存活</th><th>异常</th><th>杀死率</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>"""


def card(m):
    verdict = safe(m["verdict"])
    return f"""<details class="{verdict}"><summary><strong>{verdict}</strong>　{safe(m["file"])} · {safe(m["line"])}:{safe(m["col"])}　{safe(m["operator_id"])}　{safe(m["duration_ms"])} ms</summary>
 <p><code>{safe(m["original"])}</code> → <code>{safe(m["mutated"])}</code></p>
 <p>{safe(m["reason"])}</p><small>{safe(m["id"])}</small></details>"""


def render_dashboard(report):
    items = report["mutants"]
    summary = build_summary(m["verdict"] for m in items)
    values = {
        "已检测": len(items),
        "杀死率": format(summary["score"], ".1%") if items else "—",
        "存活": summary["survived"],
        "超时": summary["timeout"],
        "错误": summary["error"],
    }
    stats = "".join(f"<article>{key}<b>{value}</b></article>" for key, value in values.items())
    groups = breakdown(items, "file", "文件") + breakdown(items, "operator_id", "算子")
    labels = ("SURVIVED", "ERROR", "TIMEOUT", "KILLED")
    options = "".join(f"<option>{label}</option>" for label in labels)
    cards = "".join(card(m) for m in sorted(items, key=lambda m: labels.index(m["verdict"])))
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
 <title>Mutagate · 证据审查</title><style>{STYLE}</style><main>
 <header><div><small>MUTAGATE　/　PATCH REVIEW</small><h1>补丁证据审查</h1>
 {safe(report["base_sha"][:10])} → {safe(report["head_sha"][:10])}</div><strong>{safe(report["conclusion"])}</strong></header>
 <div class="stats">{stats}</div><div class="groups">{groups}</div>
 <nav><input aria-label="搜索证据" placeholder="文件、算子或原因"><select aria-label="判定"><option value="">全部判定</option>{options}</select>
 <button>重置</button><button id="expand">展开匹配项</button><output aria-live="polite"></output></nav>
 <small>筛选只影响下方证据。异常含超时和错误。候选总数 {safe(report["sampling"]["total_candidates"])}</small>
 {cards or "<p>本次没有可执行的变异体。</p>"}
 <footer>Stable hash · {safe(report["stable_hash"])}</footer></main><script>{SCRIPT}</script></html>"""
