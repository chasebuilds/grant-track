"""Text, CSV and JSON renderings. Output is deterministic: same input, same bytes."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal

from .engine import GrantResult, Results
from .flags import CATALOG, Flag, counts
from .money import fmt_money, fmt_pct


def used(value: Decimal | None) -> str:
    return "n/a" if value is None else fmt_pct(value)

DISCLAIMER = "Synthetic-data tool output. Not accounting, legal, tax or audit advice. Not a system of record."


def _table(headers: list[str], rows: list[list[str]], right: set[int]) -> list[str]:
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]

    def line(cells: list[str]) -> str:
        return "  ".join(c.rjust(w) if i in right else c.ljust(w) for i, (c, w) in enumerate(zip(cells, widths, strict=True))).rstrip()

    return [line(headers), line(["-" * w for w in widths])] + [line(r) for r in rows]


def bva_table(r: GrantResult) -> list[str]:
    rows = [[row.category, fmt_money(row.budget), fmt_money(row.actual), fmt_money(row.variance), used(row.pct_used)] for row in r.rows]
    budget = sum((row.budget for row in r.rows), Decimal("0"))
    rows.append(["TOTAL", fmt_money(budget), fmt_money(r.expended), fmt_money(budget - r.expended), fmt_pct(r.pct_spent)])
    return _table(["Category", "Budget", "Actual", "Variance", "Used"], rows, {1, 2, 3, 4})


def indirect_lines(r: GrantResult) -> list[str]:
    i = r.indirect
    pairs = [("Total direct costs (TDC)", fmt_money(i.tdc))]
    pairs += [(f"less excluded '{cat}'", f"-{fmt_money(amt)}") for cat, amt in sorted(i.excluded_by_category.items())]
    pairs += [(f"less subaward over cap: {v} (total {fmt_money(i.subaward_totals[v])})", f"-{fmt_money(amt)}")
              for v, amt in sorted(i.subaward_excess.items())]
    pairs.append((f"{i.base_type.upper()} base", fmt_money(i.base)))
    lw = max(len(a) for a, _ in pairs)
    vw = max(len(b) for _, b in pairs)
    lines = [f"Indirect ({i.base_type.upper()} base, rate {i.rate_pct}%):"]
    lines += [f"  {a.ljust(lw)}  {b.rjust(vw)}" for a, b in pairs]
    lines.append(f"  Indirect = {fmt_money(i.base)} x {i.rate_pct}% = {fmt_money(i.amount)} (half-up to cents)")
    return lines


def statement(r: GrantResult) -> list[str]:
    g = r.grant
    p = r.projection
    d = r.drawdown
    m = r.match
    burn = "n/a" if r.burn_ratio is None else str(r.burn_ratio)
    lines = [
        f"== {g.id}: {g.name}",
        f"Funder: {g.funder}",
        f"Period: {g.start} to {g.end} ({g.total_days} days, inclusive); payment: {g.payment}",
        f"Award {fmt_money(g.award)} | expended {fmt_money(r.expended)} ({fmt_pct(r.pct_spent)}) | remaining {fmt_money(r.remaining)}",
        f"Period elapsed {p.elapsed_days}/{p.total_days} days ({fmt_pct(r.pct_elapsed)}); burn ratio {burn} (1.00 = on pace)",
        "",
        *bva_table(r),
        "",
        *indirect_lines(r),
        "",
    ]
    if m.required:
        lines.append(f"Match: {fmt_money(m.recorded)} of {fmt_money(m.required)} required ({fmt_pct(m.pct_met)}); pro-rata expected to date {fmt_money(m.expected_to_date)}")
    else:
        lines.append(f"Match: none required (recorded {fmt_money(m.recorded)})")
    lines.append(f"Drawdowns: requested {fmt_money(d.requested)}, received {fmt_money(d.received)}, pending {fmt_money(d.pending)}; {d.label} {fmt_money(d.amount)}")
    lines.append(f"Effort-implied salary to date: {fmt_money(r.effort_salary)} (from effort.csv, not added to actuals)")
    lines.append(f"Projection: {p.math}")
    return lines


def flag_lines(flags: list[Flag]) -> list[str]:
    c = counts(flags)
    lines = [f"Flags: {len(flags)} (high {c['high']}, medium {c['medium']}, low {c['low']})"]
    for f in flags:
        lines.append(f"{f.id} {f.severity:<6} {f.grant_id or '-':<10} {f.ref:<20} {f.message}")
    return lines


def projection_lines(results: Results) -> list[str]:
    lines = [f"Linear projection as of {results.as_of}: projected = spent x total_days / elapsed_days (half-up to cents)", ""]
    rows = []
    for gid, r in results.grants.items():
        p = r.projection
        proj = "n/a" if p.projected is None else fmt_money(p.projected)
        var = "n/a" if p.projected_variance is None else fmt_money(p.projected_variance)
        rows.append([gid, fmt_money(p.award), fmt_money(p.expended), f"{p.elapsed_days}/{p.total_days}", proj, var])
    lines += _table(["Grant", "Award", "Spent", "Days", "Projected", "Award - projected"], rows, {1, 2, 3, 4, 5})
    lines.append("")
    for gid, r in results.grants.items():
        lines.append(f"{gid}: {r.projection.math}")
    return lines


def text_report(results: Results, flags: list[Flag]) -> str:
    ds = results.dataset
    lines = [
        f"grant-track report: {ds.settings.org_name}",
        f"As of {results.as_of}. {DISCLAIMER}",
        "",
    ]
    for r in results.grants.values():
        lines += statement(r) + [""]
    if results.unassigned_total:
        lines += [f"Unassigned expenses (not charged to any grant): {fmt_money(results.unassigned_total)}", ""]
    lines += flag_lines(flags)
    return "\n".join(lines) + "\n"


def flags_text(flags: list[Flag]) -> str:
    return "\n".join(flag_lines(flags)) + "\n"


def projection_text(results: Results) -> str:
    return "\n".join(projection_lines(results)) + "\n"


def _csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def bva_csv(results: Results) -> str:
    rows = []
    for gid, r in results.grants.items():
        for row in r.rows:
            rows.append([gid, row.category, str(row.budget), str(row.actual), str(row.variance), "" if row.pct_used is None else str(row.pct_used)])
        rows.append([gid, "TOTAL", str(r.grant.award), str(r.expended), str(r.remaining), str(r.pct_spent)])
    return _csv(["grant_id", "category", "budget", "actual", "variance", "pct_used"], rows)


def flags_csv(flags: list[Flag]) -> str:
    return _csv(["id", "severity", "grant_id", "ref", "title", "message"],
                [[f.id, f.severity, f.grant_id, f.ref, f.title, f.message] for f in flags])


def to_dict(results: Results, flags: list[Flag]) -> dict:
    s = str
    grants = {}
    for gid, r in results.grants.items():
        g, i, p, d, m = r.grant, r.indirect, r.projection, r.drawdown, r.match
        grants[gid] = {
            "funder": g.funder,
            "name": g.name,
            "award": s(g.award),
            "period": {"start": s(g.start), "end": s(g.end), "total_days": g.total_days, "elapsed_days": p.elapsed_days},
            "payment": g.payment,
            "expended": s(r.expended),
            "direct": s(r.direct),
            "remaining": s(r.remaining),
            "pct_spent": s(r.pct_spent),
            "pct_elapsed": s(r.pct_elapsed),
            "burn_ratio": None if r.burn_ratio is None else s(r.burn_ratio),
            "budget_vs_actual": [
                {"category": row.category, "budget": s(row.budget), "actual": s(row.actual), "variance": s(row.variance), "pct_used": None if row.pct_used is None else s(row.pct_used)}
                for row in r.rows
            ],
            "indirect": {
                "base_type": i.base_type,
                "rate_pct": s(i.rate_pct),
                "tdc": s(i.tdc),
                "excluded_by_category": {k: s(v) for k, v in sorted(i.excluded_by_category.items())},
                "subaward_excess": {k: s(v) for k, v in sorted(i.subaward_excess.items())},
                "base": s(i.base),
                "amount": s(i.amount),
            },
            "match": {"required": s(m.required), "recorded": s(m.recorded), "expected_to_date": s(m.expected_to_date)},
            "drawdown": {"requested": s(d.requested), "received": s(d.received), "pending": s(d.pending), "position": d.label, "amount": s(d.amount)},
            "projection": {"projected": None if p.projected is None else s(p.projected), "math": p.math},
            "effort_salary": s(r.effort_salary),
        }
    return {
        "org_name": results.dataset.settings.org_name,
        "as_of": s(results.as_of),
        "disclaimer": DISCLAIMER,
        "grants": grants,
        "unassigned_total": s(results.unassigned_total),
        "flag_counts": counts(flags),
        "flags": [{"id": f.id, "severity": f.severity, "grant_id": f.grant_id, "ref": f.ref, "title": f.title, "message": f.message} for f in flags],
        "flag_catalog": CATALOG,
    }


def json_report(results: Results, flags: list[Flag]) -> str:
    return json.dumps(to_dict(results, flags), indent=2, ensure_ascii=True) + "\n"
