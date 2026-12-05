"""Turn expenses (plus split rows) into per-grant charges.

Rules:
- An expense with rows in allocations.csv is split by those rows, in file
  order. Its own grant_id is ignored (write ``split`` there for clarity).
- Splits are applied until 100% is reached. Anything beyond 100% is dropped,
  so an expense is never charged more than once in total. The issue is
  reported (GT007) either way.
- Each share is ``amount * percent / 100`` rounded half-up to the cent. When
  the applied splits reach exactly 100%, the last share takes the remainder
  so the shares add back to the expense amount to the cent.
- An expense with no split rows and a blank or ``unassigned`` grant_id is
  unassigned: it is charged to nothing and reported.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .models import UNASSIGNED, Allocation, Expense
from .money import HUNDRED, ZERO, cents


@dataclass(frozen=True)
class Charge:
    expense: Expense
    grant_id: str
    amount: Decimal
    percent: Decimal
    allocation: Allocation | None = None

    @property
    def unit_amount(self) -> Decimal:
        return self.amount / self.expense.units


@dataclass(frozen=True)
class AllocationIssue:
    kind: str  # "unassigned", "under", "over"
    expense: Expense
    total_percent: Decimal
    allocations: tuple[Allocation, ...]


def split_amount(amount: Decimal, percents: list[Decimal]) -> list[Decimal]:
    """Split ``amount`` by ``percents`` (already capped to at most 100 total)."""
    shares = [cents(amount * p / HUNDRED) for p in percents]
    if percents and sum(percents, ZERO) == HUNDRED:
        shares[-1] = amount - sum(shares[:-1], ZERO)
    return shares


def resolve(expenses: list[Expense], allocations: list[Allocation]) -> tuple[list[Charge], list[AllocationIssue]]:
    by_expense: dict[str, list[Allocation]] = defaultdict(list)
    for a in allocations:
        by_expense[a.expense_id].append(a)
    charges: list[Charge] = []
    issues: list[AllocationIssue] = []
    for e in expenses:
        splits = by_expense.get(e.id)
        if not splits:
            if e.grant_id.strip().lower() in UNASSIGNED:
                issues.append(AllocationIssue("unassigned", e, ZERO, ()))
            else:
                charges.append(Charge(e, e.grant_id, e.amount, HUNDRED))
            continue
        total = sum((a.percent for a in splits), ZERO)
        applied: list[tuple[Allocation, Decimal]] = []
        remaining = HUNDRED
        for a in splits:
            p = min(a.percent, remaining)
            if p <= 0:
                break
            applied.append((a, p))
            remaining -= p
        shares = split_amount(e.amount, [p for _, p in applied])
        for (a, p), share in zip(applied, shares, strict=True):
            charges.append(Charge(e, a.grant_id, share, p, a))
        if total != HUNDRED:
            issues.append(AllocationIssue("over" if total > HUNDRED else "under", e, total, tuple(splits)))
    return charges, issues


def orphan_allocations(expenses: list[Expense], allocations: list[Allocation]) -> list[Allocation]:
    """Split rows that point at an expense id that does not exist."""
    ids = {e.id for e in expenses}
    return [a for a in allocations if a.expense_id not in ids]
