"""Compliance flags. Each flag has a stable id, a severity, a grant, a row
reference (file:line, or grants.toml:<grant id>) and a reason with the math.

Flags are review prompts, not findings of non-compliance.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .allocation import orphan_allocations
from .engine import Results, expended_through, project
from .money import HUNDRED, ZERO, cents, fmt_money, fmt_pct, pct

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

CATALOG: dict[str, str] = {
    "GT001": "Expense outside grant period",
    "GT002": "Disallowed category",
    "GT003": "Category over budget beyond rebudget tolerance",
    "GT004": "Equipment at or over threshold without prior approval",
    "GT005": "Match behind schedule or short at period end",
    "GT006": "Effort over 100% across grants",
    "GT007": "Unallocated or mis-allocated expense",
    "GT008": "Drawdown exceeds expenditures (reimbursement grant)",
    "GT009": "Spending pace risk (linear projection)",
    "GT010": "Possible duplicate expense",
    "GT011": "Per-item cap exceeded",
    "GT012": "Prior-approval threshold exceeded without approval",
    "GT013": "Reference to unknown grant or expense",
}


@dataclass(frozen=True)
class Flag:
    id: str
    severity: str
    grant_id: str
    ref: str
    message: str

    @property
    def title(self) -> str:
        return CATALOG[self.id]

    def sort_key(self) -> tuple:
        file, _, line = self.ref.partition(":")
        num = int(line) if line.isdigit() else 0
        return (SEVERITY_ORDER[self.severity], self.id, file, num, line, self.grant_id, self.message)


def _period(results: Results) -> list[Flag]:
    out = []
    for c in results.charges:
        g = results.dataset.grants.get(c.grant_id)
        if g and not (g.start <= c.expense.date <= g.end):
            side = "before start" if c.expense.date < g.start else "after end"
            out.append(Flag("GT001", "high", g.id, c.expense.ref,
                            f"{c.expense.id} dated {c.expense.date} is {side} of period {g.start} to {g.end} (inclusive)"))
    return out


def _category(results: Results) -> list[Flag]:
    out = []
    for c in results.charges:
        g = results.dataset.grants.get(c.grant_id)
        if not g:
            continue
        cat = c.expense.category
        if cat in g.rules.disallowed_categories:
            out.append(Flag("GT002", "high", g.id, c.expense.ref,
                            f"{c.expense.id} category '{cat}' is on the disallowed list ({fmt_money(c.amount)} charged)"))
        elif g.rules.allowed_categories and cat not in g.rules.allowed_categories:
            out.append(Flag("GT002", "high", g.id, c.expense.ref,
                            f"{c.expense.id} category '{cat}' is not on the allowed list ({fmt_money(c.amount)} charged)"))
    return out


def _rebudget(results: Results) -> list[Flag]:
    out = []
    tol_pct = results.dataset.settings.rebudget_tolerance_pct
    icat = results.dataset.settings.indirect_category
    for gid, r in results.grants.items():
        tolerance = cents(r.grant.award * tol_pct / HUNDRED)
        for row in r.rows:
            if row.category == icat:
                continue
            over = row.actual - row.budget
            if over > tolerance:
                out.append(Flag("GT003", "medium", gid, f"grants.toml:{gid}",
                                f"'{row.category}' actual {fmt_money(row.actual)} vs budget {fmt_money(row.budget)}: "
                                f"over by {fmt_money(over)}, tolerance is {fmt_pct(tol_pct)} of award {fmt_money(r.grant.award)} = {fmt_money(tolerance)}"))
    return out


def _approval(results: Results) -> list[Flag]:
    out = []
    eq_cat = results.dataset.settings.equipment_category
    for c in results.charges:
        g = results.dataset.grants.get(c.grant_id)
        if not g or c.expense.cost_share:
            continue
        rules = g.rules
        approved = c.expense.id in rules.approved_expenses
        e = c.expense
        if e.category == eq_cat and e.unit_cost >= rules.equipment_threshold and not approved:
            out.append(Flag("GT004", "high", g.id, e.ref,
                            f"{e.id} unit cost {fmt_money(e.unit_cost)} ({fmt_money(e.amount)} / {e.units} unit(s)) "
                            f"is at or over equipment threshold {fmt_money(rules.equipment_threshold)} with no approval on file"))
        cap = rules.item_caps.get(e.category)
        if cap is not None and c.unit_amount > cap:
            out.append(Flag("GT011", "medium", g.id, e.ref,
                            f"{e.id} charges {fmt_money(c.unit_amount)} per unit to '{e.category}', cap is {fmt_money(cap)}"))
        threshold = rules.prior_approval_threshold
        if threshold is not None and c.amount >= threshold and not approved:
            out.append(Flag("GT012", "medium", g.id, e.ref,
                            f"{e.id} charges {fmt_money(c.amount)}, at or over prior-approval threshold {fmt_money(threshold)} with no approval on file"))
    return out


def _match(results: Results) -> list[Flag]:
    out = []
    s = results.dataset.settings
    for gid, r in results.grants.items():
        m = r.match
        if m.required <= 0:
            continue
        if results.as_of >= r.grant.end:
            if m.recorded < m.required:
                out.append(Flag("GT005", "high", gid, f"grants.toml:{gid}",
                                f"period ended {r.grant.end}: match recorded {fmt_money(m.recorded)} of {fmt_money(m.required)} required, short {fmt_money(m.shortfall)}"))
            continue
        if r.pct_elapsed < s.pace_min_elapsed_pct:
            continue
        floor = cents(m.expected_to_date * (HUNDRED - s.pace_tolerance_pct) / HUNDRED)
        if m.recorded < floor:
            out.append(Flag("GT005", "medium", gid, f"grants.toml:{gid}",
                            f"match recorded {fmt_money(m.recorded)}; pro-rata expected {fmt_money(m.required)} x "
                            f"{r.projection.elapsed_days}/{r.projection.total_days} days = {fmt_money(m.expected_to_date)}, "
                            f"floor after {fmt_pct(s.pace_tolerance_pct)} tolerance = {fmt_money(floor)}"))
    return out


def _effort(results: Results) -> list[Flag]:
    out = []
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for e in results.dataset.effort:
        groups[(e.person, e.month)].append(e)
    for (person, month), rows in groups.items():
        total = sum((e.percent for e in rows), ZERO)
        if total > HUNDRED:
            parts = " + ".join(f"{e.grant_id} {e.percent}%" for e in rows)
            refs = ", ".join(e.ref for e in rows[1:])
            out.append(Flag("GT006", "high", rows[0].grant_id, rows[0].ref,
                            f"{person} in {month}: {parts} = {total}% (also {refs})" if refs else
                            f"{person} in {month}: {parts} = {total}%"))
    return out


def _allocation(results: Results) -> list[Flag]:
    out = []
    for i in results.allocation_issues:
        e = i.expense
        if i.kind == "unassigned":
            out.append(Flag("GT007", "low", "", e.ref,
                            f"{e.id} {fmt_money(e.amount)} is not assigned to any grant and has no split rows"))
        else:
            refs = ", ".join(a.ref for a in i.allocations)
            if i.kind == "over":
                out.append(Flag("GT007", "high", i.allocations[0].grant_id, e.ref,
                                f"{e.id} split rows add to {i.total_percent}% (over 100%); splits applied only up to 100% ({refs})"))
            else:
                share = cents(e.amount * (HUNDRED - i.total_percent) / HUNDRED)
                out.append(Flag("GT007", "medium", i.allocations[0].grant_id, e.ref,
                                f"{e.id} split rows add to {i.total_percent}% (under 100%); about {fmt_money(share)} left unallocated ({refs})"))
    return out


def _drawdowns(results: Results) -> list[Flag]:
    out = []
    ds = results.dataset
    for gid, r in results.grants.items():
        if r.grant.payment != "reimbursement":
            continue
        cumulative = ZERO
        for d in sorted((d for d in ds.drawdowns if d.grant_id == gid), key=lambda d: (d.date, d.row)):
            cumulative += d.requested
            spent = expended_through(r.grant, r.charges, ds.settings, d.date)
            if cumulative > spent:
                out.append(Flag("GT008", "high", gid, d.ref,
                                f"{d.id} on {d.date}: cumulative requested {fmt_money(cumulative)} exceeds costs incurred to date "
                                f"{fmt_money(spent)} by {fmt_money(cumulative - spent)}"))
    return out


def _pace(results: Results) -> list[Flag]:
    out = []
    s = results.dataset.settings
    for gid, r in results.grants.items():
        g = r.grant
        if not (g.start <= results.as_of < g.end) or r.pct_elapsed < s.pace_min_elapsed_pct:
            continue
        p = project(g, r.expended, results.as_of)
        if p.projected is None:
            continue
        floor = cents(g.award * (HUNDRED - s.pace_tolerance_pct) / HUNDRED)
        if p.projected < floor:
            out.append(Flag("GT009", "medium", gid, f"grants.toml:{gid}",
                            f"projected under-spend: {p.math}; floor {fmt_money(floor)} "
                            f"({fmt_pct(s.pace_tolerance_pct)} tolerance), {fmt_money(g.award - p.projected)} "
                            f"({fmt_pct(pct(g.award - p.projected, g.award))}) of award would go unspent"))
        elif p.projected > g.award:
            out.append(Flag("GT009", "medium", gid, f"grants.toml:{gid}",
                            f"projected over-spend: {p.math}; over award by {fmt_money(p.projected - g.award)}"))
    return out


def _duplicates(results: Results) -> list[Flag]:
    out = []
    seen: dict[tuple, object] = {}
    for e in sorted(results.dataset.expenses, key=lambda e: e.row):
        key = (e.date, e.amount, e.vendor.strip().lower())
        first = seen.get(key)
        if first is None:
            seen[key] = e
            continue
        out.append(Flag("GT010", "medium", e.grant_id, e.ref,
                        f"{e.id} has the same date {e.date}, amount {fmt_money(e.amount)} and vendor '{e.vendor}' as {first.id} ({first.ref})"))
    return out


def _unknown(results: Results) -> list[Flag]:
    out = []
    ds = results.dataset
    grants = ds.grants
    for c in results.charges:
        if c.grant_id not in grants:
            ref = c.allocation.ref if c.allocation else c.expense.ref
            out.append(Flag("GT013", "high", c.grant_id, ref,
                            f"{c.expense.id} charges {fmt_money(c.amount)} to unknown grant '{c.grant_id}'; not counted anywhere"))
    for a in orphan_allocations(ds.expenses, ds.allocations):
        out.append(Flag("GT013", "high", a.grant_id, a.ref, f"split row points at unknown expense '{a.expense_id}'"))
    for d in ds.drawdowns:
        if d.grant_id not in grants:
            out.append(Flag("GT013", "high", d.grant_id, d.ref, f"drawdown {d.id} is for unknown grant '{d.grant_id}'"))
    for e in ds.effort:
        if e.grant_id not in grants:
            out.append(Flag("GT013", "high", e.grant_id, e.ref, f"effort row for {e.person} names unknown grant '{e.grant_id}'"))
    return out


CHECKS = (_period, _category, _rebudget, _approval, _match, _effort, _allocation, _drawdowns, _pace, _duplicates, _unknown)


def check(results: Results) -> list[Flag]:
    flags = [f for fn in CHECKS for f in fn(results)]
    return sorted(flags, key=Flag.sort_key)


def has_high(flags: list[Flag]) -> bool:
    return any(f.severity == "high" for f in flags)


def counts(flags: list[Flag]) -> dict[str, int]:
    out = {"high": 0, "medium": 0, "low": 0}
    for f in flags:
        out[f.severity] += 1
    return out

