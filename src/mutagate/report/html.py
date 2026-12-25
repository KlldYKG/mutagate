"""Self-contained offline HTML report renderer (inline CSS + inline SVG, no scripts)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from html import escape
from typing import Any

_VERDICT_CLASS = {
    "KILLED": "killed",
    "SURVIVED": "survived",
    "TIMEOUT": "timeout",
    "ERROR": "error",
}
_VERDICT_LABEL = {
    "KILLED": "KILLED · 已捕获",
    "SURVIVED": "SURVIVED · 存活",
    "TIMEOUT": "TIMEOUT · 超时",
    "ERROR": "ERROR · 工具错误",
}
_CONCLUSION = {
    "PASS": ("全部变异体被杀死", "本次改动上的每个变异体都被测试捕获。"),
    "FAIL": ("发现证据缺口", "有变异体存活：测试通过，但未能发现这处改动。"),
    "INCOMPLETE": ("证据不完整", "没有存活变异体，但存在超时或工具错误，无法形成完整证据。"),
    "NO_MUTANTS": ("未产生可变异位点", "基线通过，但本次变更没有生成变异体，未形成测试有效性证据。"),
}


def _e(value: Any) -> str:
    return escape(str(value), quote=True)


def _donut_svg(summary: Mapping[str, Any]) -> str:
    radius = 52.0
    circumference = 2.0 * math.pi * radius
    total = summary["total"]
    segments: list[str] = []
    if total == 0:
        segments.append(
            f'<circle cx="80" cy="80" r="{radius:.0f}" fill="none" '
            'stroke-width="16" class="donut-empty" />'
        )
    else:
        offset = 0.0
        ordered = (
            ("killed", summary["killed"]),
            ("survived", summary["survived"]),
            ("timeout", summary["timeout"]),
            ("error", summary["error"]),
        )
        for key, count in ordered:
            if count <= 0:
                continue
            length = circumference * count / total
            segments.append(
                f'<circle cx="80" cy="80" r="{radius:.0f}" fill="none" stroke-width="16" '
                f'class="donut-seg seg-{key}" '
                f'stroke-dasharray="{length:.2f} {circumference - length:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 80 80)" />'
            )
            offset += length
    center_value = "—" if total == 0 else f"{summary['score'] * 100:.0f}%"
    center_caption = "无变异体" if total == 0 else f"{summary['killed']}/{total} 杀死"
    return (
        '<svg class="donut" viewBox="0 0 160 160" role="img" '
        'aria-label="变异体判定分布">'
        + "".join(segments)
        + f'<text x="80" y="76" text-anchor="middle" class="donut-value">{_e(center_value)}</text>'
        + f'<text x="80" y="98" text-anchor="middle" class="donut-caption">{_e(center_caption)}</text>'
        + "</svg>"
    )


def _verdict_badge(verdict: str) -> str:
    css = _VERDICT_CLASS.get(verdict, "error")
    label = _VERDICT_LABEL.get(verdict, verdict)
    return f'<span class="badge badge-{css}">{_e(label)}</span>'


def _mutant_rows(mutants: list[Mapping[str, Any]]) -> str:
    if not mutants:
        return '<tr><td colspan="7" class="empty">未选中任何变异体。</td></tr>'
    rows: list[str] = []
    for mutant in mutants:
        rows.append(
            "<tr>"
            f"<td>{_verdict_badge(str(mutant['verdict']))}</td>"
            f'<td class="mono id">{_e(mutant["id"])}</td>'
            f'<td class="mono">{_e(mutant["file"])}:{_e(mutant["line"])}:{_e(mutant["col"])}</td>'
            f'<td class="mono">{_e(mutant["operator_id"])}</td>'
            f'<td class="mono change">{_e(mutant["original"])} <span class="arrow">→</span> '
            f'{_e(mutant["mutated"])}</td>'
            f'<td class="num">{_e(mutant["duration_ms"])} ms</td>'
            f'<td class="reason">{_e(mutant["reason"])}</td>'
            "</tr>"
        )
    return "".join(rows)


def _gap_table(gaps: list[Mapping[str, Any]]) -> str:
    if not gaps:
        return '<p class="empty-note">未发现 SURVIVED 变异体。</p>'
    rows = []
    for mutant in gaps:
        rows.append(
            "<tr>"
            f'<td class="mono id">{_e(mutant["id"])}</td>'
            f'<td class="mono">{_e(mutant["file"])}:{_e(mutant["line"])}:{_e(mutant["col"])}</td>'
            f'<td class="mono">{_e(mutant["operator_id"])}</td>'
            f'<td class="mono change">{_e(mutant["original"])} <span class="arrow">→</span> '
            f'{_e(mutant["mutated"])}</td>'
            f'<td class="reason">{_e(mutant["reason"])}</td>'
            "</tr>"
        )
    return (
        '<div class="table-wrap"><table class="gap-table"><thead><tr>'
        "<th>变异体 ID</th><th>位置</th><th>算子</th><th>变异</th><th>原因</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def _incomplete_table(items: list[Mapping[str, Any]]) -> str:
    if not items:
        return ""
    rows = []
    for mutant in items:
        rows.append(
            "<tr>"
            f"<td>{_verdict_badge(str(mutant['verdict']))}</td>"
            f'<td class="mono id">{_e(mutant["id"])}</td>'
            f'<td class="mono">{_e(mutant["file"])}:{_e(mutant["line"])}:{_e(mutant["col"])}</td>'
            f'<td class="reason">{_e(mutant["reason"])}</td>'
            "</tr>"
        )
    return (
        '<section class="panel">'
        '<h2><span class="section-no">03</span>证据不完整</h2>'
        '<p class="section-lead">TIMEOUT 与 ERROR 意味着测试结果无法作为有效证据，需排查超时设置或工具错误。</p>'
        '<div class="table-wrap"><table><thead><tr>'
        "<th>判定</th><th>变异体 ID</th><th>位置</th><th>原因</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
        "</section>"
    )


def _reproduce_command(report: Mapping[str, Any]) -> str:
    sampling = report["sampling"]
    command = (
        "mutagate check --repo . "
        f"--base {report['base_sha']} --head {report['head_sha']} "
        f'--test-cmd "{report["test_cmd"]}" '
        f"--seed {sampling['seed']} --max-mutants {sampling['max_mutants']}"
    )
    if report.get("advisory"):
        command += " --advisory"
    return command


_CSS = """
:root {
  --bg: #f4f1ea;
  --card: #fffdf8;
  --card-strong: #ffffff;
  --ink: #17222d;
  --muted: #617181;
  --line: #e3dccf;
  --soft: #f7f3eb;
  --accent: #0f6b63;
  --accent-soft: #dff2ee;
  --killed: #0f766e;
  --survived: #c2410c;
  --survived-soft: #fff0e6;
  --timeout: #b45309;
  --timeout-soft: #fef3c7;
  --error: #6b7280;
  --error-soft: #eef0f3;
  --shadow: 0 18px 44px rgba(34, 45, 58, 0.08);
  --radius: 18px;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0e141a;
    --card: #151e27;
    --card-strong: #19242f;
    --ink: #edf2f7;
    --muted: #9aaabc;
    --line: #2a3947;
    --soft: #111a22;
    --accent: #38b2a3;
    --accent-soft: #14312f;
    --killed: #2dd4bf;
    --survived: #fb923c;
    --survived-soft: #35231a;
    --timeout: #fbbf24;
    --timeout-soft: #352c16;
    --error: #9ca3af;
    --error-soft: #232d38;
    --shadow: 0 18px 44px rgba(0, 0, 0, 0.32);
  }
}
* { box-sizing: border-box; }
html { color-scheme: light dark; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: ui-sans-serif, -apple-system, "Segoe UI", "Microsoft YaHei",
    "PingFang SC", "Noto Sans CJK SC", sans-serif;
  line-height: 1.6; -webkit-font-smoothing: antialiased;
}
.page { max-width: 1180px; margin: 0 auto; padding: 28px 20px 56px; }
.hero {
  background: var(--card-strong); border: 1px solid var(--line);
  border-radius: 26px; padding: 30px 34px; box-shadow: var(--shadow);
  position: relative; overflow: hidden;
}
.hero::before {
  content: ""; position: absolute; inset: 0 0 auto 0; height: 5px;
  background: linear-gradient(90deg, var(--accent), #d9a441 55%, var(--survived));
}
.brand-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 14px; }
.brand {
  font-size: 12px; font-weight: 800; letter-spacing: .16em; text-transform: uppercase;
  color: var(--accent); background: var(--accent-soft); padding: 5px 10px; border-radius: 999px;
}
.chip {
  font-size: 12px; color: var(--muted); border: 1px solid var(--line);
  padding: 4px 9px; border-radius: 999px; background: var(--soft);
}
.chip.advisory { color: var(--timeout); border-color: var(--timeout); background: var(--timeout-soft); }
.hero h1 { margin: 0 0 6px; font-size: clamp(28px, 4.4vw, 44px); line-height: 1.18; letter-spacing: -.02em; }
.hero .lead { margin: 0 0 22px; color: var(--muted); font-size: 16px; max-width: 760px; }
.hero-grid { display: grid; grid-template-columns: minmax(0, 1fr) 230px; gap: 24px; align-items: center; }
.meta-list { display: grid; gap: 9px; margin: 0; }
.meta-row { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 10px; align-items: baseline; }
.meta-row dt { color: var(--muted); font-size: 12px; letter-spacing: .06em; text-transform: uppercase; }
.meta-row dd { margin: 0; overflow-wrap: anywhere; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
.hero .meta-row dd { font-size: 13px; }
.donut-wrap { display: flex; justify-content: center; }
.donut { width: 190px; height: 190px; }
.donut-seg { stroke-linecap: butt; }
.seg-killed { stroke: var(--killed); }
.seg-survived { stroke: var(--survived); }
.seg-timeout { stroke: var(--timeout); }
.seg-error { stroke: var(--error); }
.donut-empty { stroke: var(--line); }
.donut-value { fill: var(--ink); font-size: 28px; font-weight: 800; font-family: inherit; }
.donut-caption { fill: var(--muted); font-size: 11px; font-family: inherit; }
.stats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin: 18px 0 0; }
.stat {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 14px 16px;
}
.stat .label { color: var(--muted); font-size: 12px; letter-spacing: .05em; }
.stat .value { font-size: 26px; font-weight: 800; line-height: 1.2; margin-top: 2px; font-variant-numeric: tabular-nums; }
.stat.killed .value { color: var(--killed); }
.stat.survived .value { color: var(--survived); }
.stat.timeout .value { color: var(--timeout); }
.stat.error .value { color: var(--error); }
.panel {
  background: var(--card); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 24px 26px; margin-top: 18px; box-shadow: 0 8px 22px rgba(34, 45, 58, 0.04);
}
.panel h2 { margin: 0 0 8px; font-size: 21px; display: flex; align-items: center; gap: 10px; letter-spacing: -.01em; }
.section-no {
  font-size: 11px; letter-spacing: .08em; color: var(--accent); background: var(--accent-soft);
  padding: 3px 7px; border-radius: 7px; font-weight: 800;
}
.section-lead { margin: 0 0 16px; color: var(--muted); font-size: 14px; }
.gaps-panel { border-color: color-mix(in srgb, var(--survived) 35%, var(--line)); }
.table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; background: var(--card-strong); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th {
  text-align: left; font-size: 11px; letter-spacing: .07em; text-transform: uppercase;
  color: var(--muted); background: var(--soft); padding: 10px 12px; border-bottom: 1px solid var(--line);
  white-space: nowrap;
}
td { padding: 11px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
tr:last-child td { border-bottom: 0; }
td.id { font-size: 12px; overflow-wrap: anywhere; min-width: 220px; }
td.change { white-space: normal; min-width: 120px; overflow-wrap: anywhere; }
td.reason { color: var(--muted); min-width: 180px; overflow-wrap: anywhere; }
td.num { white-space: nowrap; font-variant-numeric: tabular-nums; }
td.empty, .empty-note { color: var(--muted); padding: 16px 12px; text-align: center; }
.empty-note { margin: 0; padding: 14px; border: 1px dashed var(--line); border-radius: 12px; background: var(--soft); text-align: left; }
.arrow { color: var(--accent); font-weight: 700; }
.badge {
  display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 11px;
  font-weight: 800; letter-spacing: .04em; white-space: nowrap;
}
.badge-killed { background: var(--accent-soft); color: var(--killed); }
.badge-survived { background: var(--survived-soft); color: var(--survived); }
.badge-timeout { background: var(--timeout-soft); color: var(--timeout); }
.badge-error { background: var(--error-soft); color: var(--error); }
.legend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 12px; color: var(--muted); font-size: 12px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.dot.killed { background: var(--killed); }
.dot.survived { background: var(--survived); }
.dot.timeout { background: var(--timeout); }
.dot.error { background: var(--error); }
.code-block {
  margin: 0; padding: 14px 16px; border-radius: 12px; background: #101a22; color: #dce8f2;
  border: 1px solid #243544; overflow-x: auto; font-size: 12.5px; line-height: 1.55;
}
.code-block code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
.reproduce-note { color: var(--muted); font-size: 13px; margin: 10px 0 0; }
.notes { margin: 0; padding-left: 18px; color: var(--muted); font-size: 13px; }
.notes li + li { margin-top: 6px; }
.kv-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px 20px; margin: 0; }
.kv-grid div { min-width: 0; }
.kv-grid dt { color: var(--muted); font-size: 11px; letter-spacing: .06em; text-transform: uppercase; }
.kv-grid dd { margin: 2px 0 0; font-size: 13px; overflow-wrap: anywhere; }
footer { text-align: center; color: var(--muted); font-size: 12px; padding-top: 26px; }
@media (max-width: 880px) {
  .hero { padding: 24px 20px; }
  .hero-grid { grid-template-columns: 1fr; }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .kv-grid { grid-template-columns: 1fr 1fr; }
  .panel { padding: 18px 16px; }
}
"""


def render_html(report: Mapping[str, Any]) -> str:
    """Render a single-file offline HTML report with inline CSS and SVG."""
    summary = report["summary"]
    baseline = report["baseline"]
    sampling = report["sampling"]
    mutants = list(report["mutants"])
    gaps = [m for m in mutants if m["verdict"] == "SURVIVED"]
    incomplete = [m for m in mutants if m["verdict"] in ("TIMEOUT", "ERROR")]
    headline, lead = _CONCLUSION.get(str(report["conclusion"]), ("未知结论", ""))
    if report["conclusion"] == "FAIL":
        headline = f"{headline}：{summary['survived']} 个"
    elif report["conclusion"] == "INCOMPLETE":
        headline = f"{headline}：{summary['timeout'] + summary['error']} 个"

    advisory_chip = (
        '<span class="chip advisory">advisory 模式 · 退出码按 0 处理</span>'
        if report.get("advisory")
        else ""
    )
    sampled_text = "是" if sampling["sampled"] else "否"
    score_text = f"{summary['score'] * 100:.1f}%"

    html_parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Mutagate 补丁证验报告 · {_e(report['conclusion'])}</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        '<main class="page">',
        '<header class="hero">',
        '<div class="brand-row">',
        '<span class="brand">Mutagate · 补丁证验</span>',
        f'<span class="chip">schema {_e(report["schema_version"])}</span>',
        f'<span class="chip">catalog v{_e(report["operator_catalog_version"])}</span>',
        f'<span class="chip">tool {_e(report["tool_version"])}</span>',
        advisory_chip,
        "</div>",
        f"<h1>{_e(headline)}</h1>",
        f'<p class="lead">{_e(lead)}</p>',
        '<div class="hero-grid">',
        "<div>",
        '<dl class="meta-list">',
        f'<div class="meta-row"><dt>结论</dt><dd><strong>{_e(report["conclusion"])}</strong></dd></div>',
        f'<div class="meta-row"><dt>Base</dt><dd class="mono" title="{_e(report["base_sha"])}">{_e(report["base_sha"])}</dd></div>',
        f'<div class="meta-row"><dt>Head</dt><dd class="mono" title="{_e(report["head_sha"])}">{_e(report["head_sha"])}</dd></div>',
        f'<div class="meta-row"><dt>测试命令</dt><dd class="mono">{_e(report["test_cmd"])}</dd></div>',
        f'<div class="meta-row"><dt>Stable hash</dt><dd class="mono">{_e(report["stable_hash"])}</dd></div>',
        "</dl>",
        "</div>",
        '<div class="donut-wrap">',
        _donut_svg(summary),
        "</div>",
        "</div>",
        '<div class="stats">',
        f'<div class="stat"><div class="label">变异体总数</div><div class="value">{_e(summary["total"])}</div></div>',
        f'<div class="stat killed"><div class="label">KILLED 已捕获</div><div class="value">{_e(summary["killed"])}</div></div>',
        f'<div class="stat survived"><div class="label">SURVIVED 缺口</div><div class="value">{_e(summary["survived"])}</div></div>',
        f'<div class="stat timeout"><div class="label">TIMEOUT 超时</div><div class="value">{_e(summary["timeout"])}</div></div>',
        f'<div class="stat error"><div class="label">ERROR 错误</div><div class="value">{_e(summary["error"])}</div></div>',
        "</div>",
        '<div class="legend">',
        '<span><i class="dot killed"></i>KILLED</span>',
        '<span><i class="dot survived"></i>SURVIVED</span>',
        '<span><i class="dot timeout"></i>TIMEOUT</span>',
        '<span><i class="dot error"></i>ERROR</span>',
        f"<span>score = {_e(score_text)}（killed / total）</span>",
        "</div>",
        "</header>",
        # Section 01 gaps
        '<section class="panel gaps-panel">',
        '<h2><span class="section-no">01</span>证据缺口</h2>',
        '<p class="section-lead">以下变异体存活：代码被改坏了，但测试命令仍以 0 退出。'
        "SURVIVED 不必然等于缺陷（可能是等价变异体），但都是需要人工复核的证据缺口。</p>",
        _gap_table(gaps),
        "</section>",
        # Section 02 all mutants
        '<section class="panel">',
        '<h2><span class="section-no">02</span>全部变异体</h2>',
        f'<p class="section-lead">共 {_e(summary["total"])} 个变异体，按位置稳定排序；'
        "每个变异体只在隔离副本中改动一处。</p>",
        '<div class="table-wrap"><table><thead><tr>'
        "<th>判定</th><th>变异体 ID</th><th>位置</th><th>算子</th><th>变异</th><th>耗时</th><th>原因</th>"
        "</tr></thead><tbody>",
        _mutant_rows(mutants),
        "</tbody></table></div>",
        "</section>",
        _incomplete_table(incomplete),
        # Section 04 reproduce & context
        '<section class="panel">',
        '<h2><span class="section-no">04</span>复现命令与运行上下文</h2>',
        '<pre class="code-block"><code>' + _e(_reproduce_command(report)) + "</code></pre>",
        '<p class="reproduce-note">在仓库根目录执行（若存在 mutagate.toml 请保留同一配置）；'
        "复现时请确保 base/head 提交对象可解析。stable_hash 不包含耗时与时间戳，可用于确定性比对。</p>",
        '<dl class="kv-grid" style="margin-top:16px">',
        f'<div><dt>基线</dt><dd>{"通过" if baseline["passed"] else "未通过"} · 退出码 {_e(baseline["exit_code"])} · {_e(baseline["duration_ms"])} ms</dd></div>',
        f'<div><dt>抽样</dt><dd>sampled={_e(str(sampling["sampled"]).lower())}（{_e(sampled_text)}） · {_e(sampling["selected"])}/{_e(sampling["total_candidates"])} · seed {_e(sampling["seed"])} · 上限 {_e(sampling["max_mutants"])}</dd></div>',
        f'<div><dt>算子目录</dt><dd>v{_e(report["operator_catalog_version"])}（7 个算子）</dd></div>',
        "</dl>",
        "</section>",
        # Notes
        '<section class="panel">',
        '<h2><span class="section-no">05</span>判读说明</h2>',
        '<ul class="notes">',
        "<li><strong>KILLED</strong> 表示变异后测试命令以非 0 退出，包含断言失败与运行期异常；它证明测试能察觉改动，不保证断言精确。</li>",
        "<li><strong>SURVIVED</strong> 表示测试仍通过，是证据缺口；可能是等价变异体、死代码或测试盲区，必须人工复核。</li>",
        "<li><strong>TIMEOUT / ERROR</strong> 表示证据不完整：前者是测试命令超过单变异体超时并被强杀，后者是快照/应用变异/启动失败。</li>",
        "<li>本报告为单文件离线 HTML，内联 CSS 与 SVG，不包含脚本、外部资源或网络请求；不输出大段源码与完整测试日志。</li>",
        "</ul>",
        "</section>",
        "</main>",
        f"<footer>Mutagate {_e(report['tool_version'])} · 补丁级定向变异证据 · stable_hash {_e(report['stable_hash'][:16])}…</footer>",
        "</body>",
        "</html>",
    ]
    return "\n".join(html_parts) + "\n"
