"""Budget vs actual, indirect costs, match, drawdown position and projection.

All money is Decimal, rounded half-up to cents at these points only:
split shares (see allocation.py), the indirect total per grant, the match
expected to date, and the projected total. Sums of cent values stay exact.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .allocation import AllocationIssue, Charge, resolve
from .models import Dataset, Drawdown, Grant, Settings
from .money import HUNDRED, ZERO, cents, pct


@dataclass(frozen=True)
class IndirectCalc:
    base_type: str
    rate_pct: Decimal
    tdc: Decimal
    excluded_by_category: dict[str, Decimal]
    subaward_totals: dict[str, Decimal]
    subaward_excess: dict[str, Decimal]
    base: Decimal
    amount: Decimal

    @property
    def excluded_total(self) -> Decimal:
        return sum(self.excluded_by_category.values(), ZERO) + sum(self.subaward_excess.values(), ZERO)


@dataclass(frozen=True)
class BvaRow:
    category: str
    budget: Decimal
    actual: Decimal

    @property
    def variance(self) -> Decimal:
        """Budget minus actual: positive = room left, negative = over."""
        return self.budget - self.actual

    @property
    def pct_used(self) -> Decimal | None:
        """Percent of the line used; None when the line has no budget."""
        return None if self.budget == 0 else pct(self.actual, self.budget)


@dataclass(frozen=True)
class Projection:
    as_of: date
    total_days: int
    elapsed_days: int
    expended: Decimal
    projected: Decimal | None
    award: Decimal

    @property
    def elapsed_fraction(self) -> Decimal:
        return Decimal(self.elapsed_days) / Decimal(self.total_days)

    @property
    def projected_variance(self) -> Decimal | None:
        """Award minus projected total: positive = projected under-spend."""
        return None if self.projected is None else self.award - self.projected

    @property
    def math(self) -> str:
        if self.projected is None:
            return f"no projection: 0 of {self.total_days} days elapsed as of {self.as_of}"
        return (
            f"{self.expended} spent over {self.elapsed_days} of {self.total_days} days; "
            f"{self.expended} x {self.total_days} / {self.elapsed_days} = {self.projected} projected "
            f"vs award {self.award}"
        )


@dataclass(frozen=True)
class DrawdownPosition:
    payment: str
    expended: Decimal
    requested: Decimal
    received: Decimal

    @property
    def pending(self) -> Decimal:
        return self.requested - self.received

    @property
    def receivable(self) -> Decimal:
        """Costs incurred but not yet received. Negative means drawn ahead of costs."""
        return self.expended - self.received

    @property
    def cash_on_hand(self) -> Decimal:
        """Advance received but not yet spent. Negative means costs ahead of cash."""
        return self.received - self.expended

    @property
    def label(self) -> str:
        if self.payment == "advance":
            return "cash on hand" if self.cash_on_hand >= 0 else "receivable"
        return "receivable" if self.receivable >= 0 else "drawn ahead of costs"

    @property
    def amount(self) -> Decimal:
        if self.payment == "advance":
            return abs(self.cash_on_hand)
        return abs(self.receivable)


@dataclass(frozen=True)
class MatchStatus:
    required: Decimal
    recorded: Decimal
    expected_to_date: Decimal

    @property
    def pct_met(self) -> Decimal:
        return pct(self.recorded, self.required)

    @property
    def shortfall(self) -> Decimal:
        return max(self.required - self.recorded, ZERO)


@dataclass(frozen=True)
class GrantResult:
    grant: Grant
    rows: list[BvaRow]
    indirect: IndirectCalc
    direct: Decimal
    expended: Decimal
    match: MatchStatus
    drawdown: DrawdownPosition
    projection: Projection
    effort_salary: Decimal
    charges: list[Charge] = field(default_factory=list)

    @property
    def remaining(self) -> Decimal:
        return self.grant.award - self.expended

    @property
    def pct_spent(self) -> Decimal:
        return pct(self.expended, self.grant.award)

    @property
    def pct_elapsed(self) -> Decimal:
        return pct(Decimal(self.projection.elapsed_days), Decimal(self.projection.total_days))

    @property
    def burn_ratio(self) -> Decimal | None:
        """Share of award spent divided by share of period elapsed (1.00 = on pace)."""
        if self.projection.elapsed_days == 0:
            return None
        spent = self.expended / self.grant.award
        return (spent / self.projection.elapsed_fraction).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Results:
    dataset: Dataset
    as_of: date
    grants: dict[str, GrantResult]
    charges: list[Charge]
    allocation_issues: list[AllocationIssue]

    @property
    def unassigned_total(self) -> Decimal:
        return sum((i.expense.amount for i in self.allocation_issues if i.kind == "unassigned"), ZERO)


def elapsed_days(grant: Grant, as_of: date) -> int:
    """Days of the period elapsed through ``as_of``, both ends inclusive, clamped."""
    if as_of < grant.start:
        return 0
    if as_of >= grant.end:
        return grant.total_days
    return (as_of - grant.start).days + 1


def compute_indirect(grant: Grant, charges: list[Charge], settings: Settings) -> IndirectCalc:
    """Indirect cost on direct award-funded charges.

    TDC base: every direct charge.
    MTDC base: TDC minus charges in ``settings.mtdc_excluded_categories`` and
    minus, for each subaward (identified by vendor within this grant), the part
    of its cumulative charges above ``settings.subaward_mtdc_cap``. Charges are
    taken in date then row order so the first dollars up to the cap count.
    """
    direct = [c for c in charges if not c.expense.cost_share]
    tdc = sum((c.amount for c in direct), ZERO)
    excluded: dict[str, Decimal] = {}
    sub_totals: dict[str, Decimal] = {}
    sub_excess: dict[str, Decimal] = {}
    if grant.indirect_base == "mtdc":
        for c in sorted(direct, key=lambda c: (c.expense.date, c.expense.row)):
            cat = c.expense.category
            if cat in settings.mtdc_excluded_categories:
                excluded[cat] = excluded.get(cat, ZERO) + c.amount
            elif cat == settings.subaward_category:
                key = c.expense.vendor.strip()
                before = sub_totals.get(key, ZERO)
                after = before + c.amount
                sub_totals[key] = after
                over = max(after - settings.subaward_mtdc_cap, ZERO) - max(before - settings.subaward_mtdc_cap, ZERO)
                if over:
                    sub_excess[key] = sub_excess.get(key, ZERO) + over
    base = tdc - sum(excluded.values(), ZERO) - sum(sub_excess.values(), ZERO)
    amount = cents(base * grant.indirect_rate_pct / HUNDRED)
    return IndirectCalc(grant.indirect_base, grant.indirect_rate_pct, tdc, excluded, sub_totals, sub_excess, base, amount)


def expended_through(grant: Grant, charges: list[Charge], settings: Settings, through: date) -> Decimal:
    """Direct plus indirect for award-funded charges dated on or before ``through``."""
    subset = [c for c in charges if c.expense.date <= through and not c.expense.cost_share]
    direct = sum((c.amount for c in subset), ZERO)
    return direct + compute_indirect(grant, subset, settings).amount


def project(grant: Grant, expended: Decimal, as_of: date) -> Projection:
    """Linear projection: spending so far, extended at the same daily rate."""
    days = elapsed_days(grant, as_of)
    projected = None if days == 0 else cents(expended * Decimal(grant.total_days) / Decimal(days))
    return Projection(as_of, grant.total_days, days, expended, projected, grant.award)


def drawdown_position(grant: Grant, drawdowns: list[Drawdown], expended: Decimal, as_of: date) -> DrawdownPosition:
    mine = [d for d in drawdowns if d.grant_id == grant.id and d.date <= as_of]
    return DrawdownPosition(
        grant.payment,
        expended,
        sum((d.requested for d in mine), ZERO),
        sum((d.received for d in mine), ZERO),
    )


def compute(ds: Dataset) -> Results:
    settings = ds.settings
    as_of = settings.as_of
    assert as_of is not None
    charges, issues = resolve(ds.expenses, ds.allocations)
    by_grant: dict[str, list[Charge]] = defaultdict(list)
    for c in charges:
        by_grant[c.grant_id].append(c)
    results: dict[str, GrantResult] = {}
    for gid, grant in ds.grants.items():
        mine = [c for c in by_grant.get(gid, []) if c.expense.date <= as_of]
        award_charges = [c for c in mine if not c.expense.cost_share]
        actual: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for c in award_charges:
            actual[c.expense.category] += c.amount
        indirect = compute_indirect(grant, award_charges, settings)
        direct = sum(actual.values(), ZERO)
        icat = settings.indirect_category
        categories = [k for k in grant.budget if k != icat]
        categories += sorted(k for k in actual if k not in grant.budget and k != icat)
        rows = [BvaRow(k, grant.budget.get(k, ZERO), actual.get(k, ZERO)) for k in categories]
        if grant.indirect_rate_pct or icat in grant.budget:
            rows.append(BvaRow(icat, grant.budget.get(icat, ZERO), indirect.amount))
        expended = direct + indirect.amount
        days = elapsed_days(grant, as_of)
        recorded = sum((c.amount for c in mine if c.expense.cost_share), ZERO)
        expected = cents(grant.match_required * Decimal(days) / Decimal(grant.total_days))
        effort_salary = sum(
            (cents(e.monthly_salary * e.percent / HUNDRED) for e in ds.effort
             if e.grant_id == gid and e.month <= as_of.strftime("%Y-%m")),
            ZERO,
        )
        results[gid] = GrantResult(
            grant=grant,
            rows=rows,
            indirect=indirect,
            direct=direct,
            expended=expended,
            match=MatchStatus(grant.match_required, recorded, expected),
            drawdown=drawdown_position(grant, ds.drawdowns, expended, as_of),
            projection=project(grant, expended, as_of),
            effort_salary=effort_salary,
            charges=by_grant.get(gid, []),
        )
    return Results(ds, as_of, results, charges, issues)
