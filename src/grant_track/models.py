"""Plain data records. Amounts are Decimal, dates are datetime.date."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

UNASSIGNED = ("", "unassigned", "split")


@dataclass(frozen=True)
class Settings:
    org_name: str = "Example Community Org (fictional)"
    as_of: date | None = None
    rebudget_tolerance_pct: Decimal = Decimal("10")
    mtdc_excluded_categories: tuple[str, ...] = ("equipment", "participant_support", "rent")
    subaward_category: str = "subaward"
    subaward_mtdc_cap: Decimal = Decimal("25000")
    equipment_category: str = "equipment"
    indirect_category: str = "indirect"
    pace_tolerance_pct: Decimal = Decimal("15")
    pace_min_elapsed_pct: Decimal = Decimal("15")


@dataclass(frozen=True)
class Rules:
    allowed_categories: tuple[str, ...] = ()
    disallowed_categories: tuple[str, ...] = ()
    item_caps: dict[str, Decimal] = field(default_factory=dict)
    prior_approval_threshold: Decimal | None = None
    equipment_threshold: Decimal = Decimal("5000")
    approved_expenses: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Grant:
    id: str
    funder: str
    name: str
    award: Decimal
    start: date
    end: date
    budget: dict[str, Decimal]
    indirect_rate_pct: Decimal = Decimal("0")
    indirect_base: str = "mtdc"
    match_required: Decimal = Decimal("0")
    payment: str = "reimbursement"
    rules: Rules = field(default_factory=Rules)

    @property
    def total_days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True)
class Expense:
    row: int
    id: str
    date: date
    amount: Decimal
    vendor: str
    account: str
    grant_id: str
    category: str
    description: str
    units: int = 1
    cost_share: bool = False

    @property
    def ref(self) -> str:
        return f"expenses.csv:{self.row}"

    @property
    def unit_cost(self) -> Decimal:
        return self.amount / self.units


@dataclass(frozen=True)
class Allocation:
    row: int
    expense_id: str
    grant_id: str
    percent: Decimal

    @property
    def ref(self) -> str:
        return f"allocations.csv:{self.row}"


@dataclass(frozen=True)
class Drawdown:
    row: int
    id: str
    date: date
    grant_id: str
    requested: Decimal
    received: Decimal

    @property
    def ref(self) -> str:
        return f"drawdowns.csv:{self.row}"


@dataclass(frozen=True)
class Effort:
    row: int
    person: str
    grant_id: str
    month: str
    percent: Decimal
    monthly_salary: Decimal

    @property
    def ref(self) -> str:
        return f"effort.csv:{self.row}"


@dataclass(frozen=True)
class Dataset:
    settings: Settings
    grants: dict[str, Grant]
    expenses: list[Expense] = field(default_factory=list)
    allocations: list[Allocation] = field(default_factory=list)
    drawdowns: list[Drawdown] = field(default_factory=list)
    effort: list[Effort] = field(default_factory=list)
