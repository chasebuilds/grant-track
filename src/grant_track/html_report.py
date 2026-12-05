"""Self-contained HTML report: no CDN, no external fonts, no images.

Frosted-glass look: translucent blurred panels over a warm painted backdrop
built from CSS gradients, with a pill nav. Light and dark themes follow the
system setting; ``#theme=dark`` or ``#theme=light`` in the URL overrides it,
and ``#tab=flags`` opens a tab directly. Without JavaScript every section is
shown in one scrolling page.
"""

from __future__ import annotations

from decimal import Decimal
from html import escape

from .engine import GrantResult, Results
from .flags import CATALOG, Flag, counts
from .money import fmt_money, fmt_pct
from .reports import DISCLAIMER, used

CSS = """
:root{--bg1:#f6d7b0;--bg2:#f2a65a;--bg3:#e9c46a;--bg4:#f4e3c1;--ink:#2b1d12;--muted:#6b5443;
--glass:rgba(255,250,242,.55);--glass-strong:rgba(255,250,242,.72);--line:rgba(120,80,40,.18);
--accent:#b4532a;--good:#2f7d4f;--warn:#b7791f;--bad:#b42318;--track:rgba(120,80,40,.15);--shadow:0 8px 30px rgba(90,50,20,.15)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg1:#2a1a12;--bg2:#5a2e17;--bg3:#3b2a14;--bg4:#1c140f;
--ink:#f6ead8;--muted:#c9b59c;--glass:rgba(40,26,18,.55);--glass-strong:rgba(48,32,22,.72);--line:rgba(255,220,180,.14);
--accent:#f0a46b;--good:#6fcf97;--warn:#f2c94c;--bad:#ff7a6b;--track:rgba(255,220,180,.14);--shadow:0 8px 30px rgba(0,0,0,.4)}}
:root[data-theme="dark"]{--bg1:#2a1a12;--bg2:#5a2e17;--bg3:#3b2a14;--bg4:#1c140f;--ink:#f6ead8;--muted:#c9b59c;
--glass:rgba(40,26,18,.55);--glass-strong:rgba(48,32,22,.72);--line:rgba(255,220,180,.14);--accent:#f0a46b;
--good:#6fcf97;--warn:#f2c94c;--bad:#ff7a6b;--track:rgba(255,220,180,.14);--shadow:0 8px 30px rgba(0,0,0,.4)}
*{box-sizing:border-box}
html{background:var(--bg4)}
body{margin:0;min-height:100vh;color:var(--ink);font:15px/1.5 "Segoe UI",system-ui,-apple-system,Roboto,Helvetica,Arial,sans-serif;
background:radial-gradient(1200px 700px at 8% -10%,var(--bg2),transparent 60%),radial-gradient(900px 600px at 105% 10%,var(--bg3),transparent 55%),
radial-gradient(800px 800px at 50% 120%,var(--bg1),transparent 60%),var(--bg4);background-attachment:fixed}
.wrap{max-width:1180px;margin:0 auto;padding:20px 16px 48px}
.glass{background:var(--glass);backdrop-filter:blur(18px) saturate(140%);-webkit-backdrop-filter:blur(18px) saturate(140%);
border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}
header.top{padding:18px 22px;margin-bottom:14px}
h1{margin:0;font-size:22px;letter-spacing:.2px}
h2{margin:0 0 10px;font-size:18px}
h3{margin:0 0 6px;font-size:16px}
.sub{color:var(--muted);font-size:13px;margin-top:4px}
nav.pills{position:sticky;top:10px;z-index:5;display:flex;gap:6px;flex-wrap:wrap;padding:6px;margin-bottom:16px;border-radius:999px;width:fit-content;max-width:100%}
nav.pills a{color:var(--ink);text-decoration:none;padding:7px 16px;border-radius:999px;font-size:14px;white-space:nowrap}
nav.pills a.on{background:var(--glass-strong);box-shadow:0 1px 6px rgba(0,0,0,.12);font-weight:600}
section{margin-bottom:18px}
.js section.tab{display:none}.js section.tab.on{display:block}
.panel{padding:18px 20px;margin-bottom:14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:12px;margin-bottom:14px}
.kpi{padding:14px 16px}.kpi .v{font-size:22px;font-weight:650}.kpi .l{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.6px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:14px}
.cards>*,.kpis>*{min-width:0}
.bar{height:9px;border-radius:999px;background:var(--track);overflow:hidden;margin:3px 0 8px}
.bar>i{display:block;height:100%;border-radius:999px;background:var(--accent)}
.bar.time>i{background:var(--muted)}
.row{display:flex;justify-content:space-between;gap:10px;font-size:13px}
.muted{color:var(--muted)}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:7px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);font-weight:600}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.total td{font-weight:650;border-top:2px solid var(--line)}
.neg{color:var(--bad)}
.chip{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid currentColor;white-space:nowrap}
.chip.high{color:var(--bad)}.chip.medium{color:var(--warn)}.chip.low{color:var(--good)}
td.mono{white-space:nowrap}
code,.mono{font-family:Consolas,"Cascadia Mono",Menlo,monospace;font-size:12.5px}
pre{white-space:pre-wrap;margin:0;font-family:Consolas,"Cascadia Mono",Menlo,monospace;font-size:12.5px}
.filters{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.filters button{font:inherit;font-size:13px;color:var(--ink);background:var(--glass);border:1px solid var(--line);border-radius:999px;padding:4px 12px;cursor:pointer}
.filters button.on{background:var(--glass-strong);font-weight:600}
td.msg{min-width:260px}
footer{color:var(--muted);font-size:12.5px;padding:14px 20px}
@media (max-width:600px){h1{font-size:19px}.panel{padding:14px}nav.pills{border-radius:18px}td.msg{min-width:200px}}
"""

JS = """
(function(){
var d=document.documentElement;d.className+=' js';
function parse(){var o={};location.hash.replace(/^#/,'').split('&').forEach(function(p){var kv=p.split('=');if(kv[0])o[kv[0]]=kv[1]||'';});return o;}
function show(tab){var tabs=document.querySelectorAll('section.tab');var found=false;
for(var i=0;i<tabs.length;i++){var on=tabs[i].id===tab;tabs[i].classList.toggle('on',on);if(on)found=true;}
if(!found&&tabs.length){tabs[0].classList.add('on');tab=tabs[0].id;}
var links=document.querySelectorAll('nav.pills a');for(var j=0;j<links.length;j++){links[j].classList.toggle('on',links[j].getAttribute('data-tab')===tab);}}
function apply(){var o=parse();if(o.theme==='dark'||o.theme==='light'){d.setAttribute('data-theme',o.theme);}show(o.tab||'overview');}
document.addEventListener('DOMContentLoaded',function(){
var links=document.querySelectorAll('nav.pills a');for(var j=0;j<links.length;j++){links[j].addEventListener('click',function(e){e.preventDefault();
var o=parse();o.tab=this.getAttribute('data-tab');var parts=[];for(var k in o){parts.push(k+'='+o[k]);}history.replaceState(null,'','#'+parts.join('&'));show(o.tab);});}
var btns=document.querySelectorAll('.filters button');for(var b=0;b<btns.length;b++){btns[b].addEventListener('click',function(){
var sev=this.getAttribute('data-sev');for(var x=0;x<btns.length;x++){btns[x].classList.toggle('on',btns[x]===this);}
var rows=document.querySelectorAll('tr[data-sev]');for(var r=0;r<rows.length;r++){rows[r].style.display=(sev==='all'||rows[r].getAttribute('data-sev')===sev)?'':'none';}});}
apply();});
window.addEventListener('hashchange',apply);
})();
"""

TABS = (("overview", "Overview"), ("grants", "Grants"), ("flags", "Flags"), ("projection", "Projection"), ("method", "Method"))


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _money_td(value: Decimal) -> str:
    cls = "n neg" if value < 0 else "n"
    return f'<td class="{cls}">{_e(fmt_money(value))}</td>'


def _bar(pct_value: Decimal, cls: str = "") -> str:
    width = max(Decimal("0"), min(Decimal("100"), pct_value))
    return f'<div class="bar {cls}"><i style="width:{width}%"></i></div>'


def _card(r: GrantResult, flag_count: int) -> str:
    g = r.grant
    burn = "n/a" if r.burn_ratio is None else str(r.burn_ratio)
    return (
        f'<div class="glass panel"><h3>{_e(g.id)}: {_e(g.name)}</h3>'
        f'<div class="sub">{_e(g.funder)}</div>'
        f'<div class="row" style="margin-top:10px"><span>Spent {_e(fmt_money(r.expended))} of {_e(fmt_money(g.award))}</span><b>{_e(fmt_pct(r.pct_spent))}</b></div>'
        f'{_bar(r.pct_spent)}'
        f'<div class="row"><span class="muted">Period elapsed ({_e(g.start)} to {_e(g.end)})</span><b>{_e(fmt_pct(r.pct_elapsed))}</b></div>'
        f'{_bar(r.pct_elapsed, "time")}'
        f'<div class="row"><span class="muted">Burn ratio</span><span>{_e(burn)}</span></div>'
        f'<div class="row"><span class="muted">{_e(r.drawdown.label.capitalize())}</span><span>{_e(fmt_money(r.drawdown.amount))}</span></div>'
        f'<div class="row"><span class="muted">Flags</span><span>{flag_count}</span></div>'
        "</div>"
    )


def _bva(r: GrantResult) -> str:
    rows = []
    for row in r.rows:
        rows.append(f"<tr><td>{_e(row.category)}</td>{_money_td(row.budget)}{_money_td(row.actual)}{_money_td(row.variance)}<td class=\"n\">{_e(used(row.pct_used))}</td></tr>")
    rows.append(f'<tr class="total"><td>Total</td>{_money_td(r.grant.award)}{_money_td(r.expended)}{_money_td(r.remaining)}<td class="n">{_e(fmt_pct(r.pct_spent))}</td></tr>')
    return ('<div class="scroll"><table><thead><tr><th>Category</th><th class="n">Budget</th><th class="n">Actual</th>'
            '<th class="n">Variance</th><th class="n">Used</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


def _grant_panel(r: GrantResult) -> str:
    g, i, m, d, p = r.grant, r.indirect, r.match, r.drawdown, r.projection
    excl = [f"less excluded '{k}': -{fmt_money(v)}" for k, v in sorted(i.excluded_by_category.items())]
    excl += [f"less subaward over cap, {k} (total {fmt_money(i.subaward_totals[k])}): -{fmt_money(v)}" for k, v in sorted(i.subaward_excess.items())]
    indirect = "\n".join([f"TDC {fmt_money(i.tdc)}", *excl, f"{i.base_type.upper()} base {fmt_money(i.base)} x {i.rate_pct}% = {fmt_money(i.amount)}"])
    match = (f"{fmt_money(m.recorded)} of {fmt_money(m.required)} ({fmt_pct(m.pct_met)}); expected to date {fmt_money(m.expected_to_date)}"
             if m.required else "none required")
    return (
        f'<div class="glass panel" id="grant-{_e(g.id)}"><h2>{_e(g.id)}: {_e(g.name)}</h2>'
        f'<div class="sub">{_e(g.funder)} | {_e(g.start)} to {_e(g.end)} ({g.total_days} days) | {_e(g.payment)}</div>'
        f'<div style="margin-top:12px">{_bva(r)}</div>'
        '<div class="cards" style="margin-top:12px">'
        f'<div><h3>Indirect</h3><pre>{_e(indirect)}</pre></div>'
        f'<div><h3>Match and drawdowns</h3><pre>{_e("Match: " + match)}\n'
        f'{_e(f"Requested {fmt_money(d.requested)}, received {fmt_money(d.received)}, pending {fmt_money(d.pending)}")}\n'
        f'{_e(f"{d.label.capitalize()}: {fmt_money(d.amount)}")}\n'
        f'{_e(f"Effort-implied salary to date: {fmt_money(r.effort_salary)}")}</pre></div>'
        f'<div><h3>Projection</h3><pre>{_e(p.math)}</pre></div>'
        "</div></div>"
    )


def _flags(flags: list[Flag]) -> str:
    c = counts(flags)
    buttons = [f'<button class="on" data-sev="all">All {len(flags)}</button>']
    buttons += [f'<button data-sev="{s}">{s.capitalize()} {c[s]}</button>' for s in ("high", "medium", "low")]
    rows = "".join(
        f'<tr data-sev="{_e(f.severity)}"><td class="mono">{_e(f.id)}</td><td><span class="chip {_e(f.severity)}">{_e(f.severity)}</span></td>'
        f'<td class="mono">{_e(f.grant_id or "-")}</td><td class="mono">{_e(f.ref)}</td><td class="msg"><b>{_e(f.title)}</b><br>{_e(f.message)}</td></tr>'
        for f in flags
    )
    return (
        f'<div class="glass panel"><h2>Compliance flags</h2><div class="filters">{"".join(buttons)}</div>'
        '<div class="scroll"><table><thead><tr><th>Id</th><th>Severity</th><th>Grant</th><th>Row</th><th>Reason</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div></div>"
    )


def _projection(results: Results) -> str:
    rows = []
    for gid, r in results.grants.items():
        p = r.projection
        proj = "n/a" if p.projected is None else fmt_money(p.projected)
        var = p.projected_variance
        var_td = '<td class="n">n/a</td>' if var is None else _money_td(var)
        rows.append(f'<tr><td class="mono">{_e(gid)}</td>{_money_td(p.award)}{_money_td(p.expended)}<td class="n">{p.elapsed_days}/{p.total_days}</td>'
                    f'<td class="n">{_e(proj)}</td>{var_td}<td class="msg mono">{_e(p.math)}</td></tr>')
    return (
        '<div class="glass panel"><h2>Linear projection</h2>'
        '<p class="sub">projected = spent x total days / elapsed days, rounded half-up to cents. Award minus projected: positive means projected under-spend.</p>'
        '<div class="scroll"><table><thead><tr><th>Grant</th><th class="n">Award</th><th class="n">Spent</th><th class="n">Days</th>'
        '<th class="n">Projected</th><th class="n">Award - projected</th><th>Math</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table></div></div>"
    )


def _method(results: Results) -> str:
    s = results.dataset.settings
    items = [
        "Money is exact decimal arithmetic, rounded half-up to cents at documented steps only.",
        f"MTDC base excludes categories: {', '.join(s.mtdc_excluded_categories) or 'none'}; and each subaward's cumulative charges above {fmt_money(s.subaward_mtdc_cap)}. These are illustrative, configurable defaults; thresholds in funder rules change over time.",
        f"Rebudget tolerance: a category may run over its line by up to {fmt_pct(s.rebudget_tolerance_pct)} of the total award before GT003.",
        f"Pace and match checks start after {fmt_pct(s.pace_min_elapsed_pct)} of the period has elapsed and use a {fmt_pct(s.pace_tolerance_pct)} tolerance.",
        "Period dates are inclusive at both ends. Expenses dated after the as-of date are left out of actuals.",
        "Flags are prompts for review, not findings. " + DISCLAIMER,
    ]
    catalog = "".join(f'<tr><td class="mono">{_e(k)}</td><td>{_e(v)}</td></tr>' for k, v in CATALOG.items())
    return (
        '<div class="glass panel"><h2>Method</h2><ul>' + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"
        '<h3>Flag catalog</h3><div class="scroll"><table><tbody>' + catalog + "</tbody></table></div></div>"
    )


def html_report(results: Results, flags: list[Flag]) -> str:
    ds = results.dataset
    per_grant: dict[str, int] = {}
    for f in flags:
        per_grant[f.grant_id] = per_grant.get(f.grant_id, 0) + 1
    c = counts(flags)
    award = sum((g.award for g in ds.grants.values()), Decimal("0"))
    spent = sum((r.expended for r in results.grants.values()), Decimal("0"))
    kpis = [
        ("Grants", str(len(ds.grants))),
        ("Total awards", fmt_money(award)),
        ("Expended", fmt_money(spent)),
        ("High flags", str(c["high"])),
        ("Unassigned costs", fmt_money(results.unassigned_total)),
    ]
    kpi_html = "".join(f'<div class="glass kpi"><div class="l">{_e(label)}</div><div class="v">{_e(value)}</div></div>' for label, value in kpis)
    cards = "".join(_card(r, per_grant.get(gid, 0)) for gid, r in results.grants.items())
    nav = "".join(f'<a href="#tab={k}" data-tab="{k}">{_e(v)}</a>' for k, v in TABS)
    body = (
        '<div class="wrap">'
        f'<header class="glass top"><h1>{_e(ds.settings.org_name)}: grant tracker</h1>'
        f'<div class="sub">As of {_e(results.as_of)}. {_e(DISCLAIMER)}</div></header>'
        f'<nav class="pills glass">{nav}</nav>'
        f'<section class="tab" id="overview"><div class="kpis">{kpi_html}</div><div class="cards">{cards}</div></section>'
        f'<section class="tab" id="grants">{"".join(_grant_panel(r) for r in results.grants.values())}</section>'
        f'<section class="tab" id="flags">{_flags(flags)}</section>'
        f'<section class="tab" id="projection">{_projection(results)}</section>'
        f'<section class="tab" id="method">{_method(results)}</section>'
        '<footer class="glass">Generated by grant-track. Review every flag against the actual award terms.</footer>'
        "</div>"
    )
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Grant Tracker Report</title><style>{CSS}</style><script>{JS}</script></head>"
        f"<body>{body}</body></html>\n"
    )
