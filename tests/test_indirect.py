from datetime import date
from decimal import Decimal

import pytest
from conftest import build, expense, grant

from grant_track.engine import compute

D = Decimal

BIG_BUDGET = {"personnel": "30000.00", "supplies": "5000.00", "equipment": "8000.00", "rent": "2000.00",
              "subaward": "40000.00", "participant_support": "5000.00", "indirect": "10000.00"}


def mixed(base="mtdc", rate="10", settings=None, extra=()):
    rows = [
        expense(1, category="personnel", amount="30000.00"),
        expense(2, category="supplies", amount="5000.00"),
        expense(3, category="equipment", amount="8000.00"),
        expense(4, category="rent", amount="2000.00"),
        expense(5, category="subaward", amount="40000.00", vendor="Partner X"),
        *extra,
    ]
    g = grant(indirect_base=base, indirect_rate_pct=rate, budget=BIG_BUDGET)
    return compute(build(grants=[g], expenses=rows, settings=settings)).grants["G1"]


def test_mtdc_worked_example():
    r = mixed()
    i = r.indirect
    assert i.tdc == D("85000.00")
    assert i.excluded_by_category == {"equipment": D("8000.00"), "rent": D("2000.00")}
    assert i.subaward_excess == {"Partner X": D("15000.00")}
    assert i.base == D("60000.00")
    assert i.amount == D("6000.00")
    assert r.expended == D("91000.00")


def test_tdc_worked_example():
    i = mixed(base="tdc").indirect
    assert i.base == D("85000.00") and i.amount == D("8500.00")
    assert i.excluded_by_category == {} and i.subaward_excess == {}


def test_excluded_total():
    assert mixed().indirect.excluded_total == D("25000.00")


def test_participant_support_excluded_by_default():
    r = mixed(extra=[expense(6, category="participant_support", amount="1000.00")])
    assert r.indirect.excluded_by_category["participant_support"] == D("1000.00")
    assert r.indirect.base == D("60000.00")


def test_exclusions_configurable():
    r = mixed(settings={"mtdc_excluded_categories": ["equipment"]})
    assert r.indirect.base == D("62000.00")


def test_subaward_cap_configurable():
    r = mixed(settings={"subaward_mtdc_cap": "50000"})
    assert r.indirect.subaward_excess == {}
    assert r.indirect.base == D("75000.00")


def test_subaward_cap_is_per_subaward():
    extra = [expense(6, category="subaward", amount="20000.00", vendor="Partner Y")]
    r = mixed(extra=extra)
    assert r.indirect.subaward_excess == {"Partner X": D("15000.00")}
    assert r.indirect.subaward_totals["Partner Y"] == D("20000.00")


def test_subaward_cap_cumulative_across_invoices():
    rows = [expense(i, category="subaward", amount="10000.00", vendor="P", date=f"2026-0{i}-01") for i in range(1, 4)]
    g = grant(budget=BIG_BUDGET)
    i = compute(build(grants=[g], expenses=rows)).grants["G1"].indirect
    assert i.subaward_excess == {"P": D("5000.00")}
    assert i.base == D("25000.00")


def test_subaward_exactly_at_cap_has_no_excess():
    rows = [expense(1, category="subaward", amount="25000.00", vendor="P")]
    i = compute(build(grants=[grant(budget=BIG_BUDGET)], expenses=rows)).grants["G1"].indirect
    assert i.subaward_excess == {} and i.base == D("25000.00")


def test_subaward_one_cent_over_cap():
    rows = [expense(1, category="subaward", amount="25000.01", vendor="P")]
    i = compute(build(grants=[grant(budget=BIG_BUDGET)], expenses=rows)).grants["G1"].indirect
    assert i.subaward_excess == {"P": D("0.01")}


def test_subaward_vendor_whitespace_ignored():
    rows = [expense(1, category="subaward", amount="20000.00", vendor="P"),
            expense(2, category="subaward", amount="20000.00", vendor=" P ", date="2026-04-01")]
    i = compute(build(grants=[grant(budget=BIG_BUDGET)], expenses=rows)).grants["G1"].indirect
    assert i.subaward_excess == {"P": D("15000.00")}


@pytest.mark.parametrize(
    ("amount", "rate", "expected"),
    [("333.33", "10", "33.33"), ("100.05", "10", "10.01"), ("100.04", "10", "10.00"), ("1000.00", "0", "0.00"),
     ("1234.56", "26.5", "327.16"), ("0.10", "5", "0.01")],
)
def test_indirect_rounding_half_up(amount, rate, expected):
    g = grant(indirect_rate_pct=rate)
    r = compute(build(grants=[g], expenses=[expense(1, category="supplies", amount=amount)])).grants["G1"]
    assert r.indirect.amount == D(expected)


def test_indirect_rounded_once_on_total_not_per_expense():
    # Three 0.05 charges at 10%: per-expense rounding would give 3 x 0.01 = 0.03; total gives 0.015 -> 0.02.
    rows = [expense(i, amount="0.05", vendor=f"V{i}") for i in range(1, 4)]
    r = compute(build(expenses=rows)).grants["G1"]
    assert r.indirect.amount == D("0.02")


def test_cost_share_not_in_indirect_base():
    rows = [expense(1, amount="1000.00"), expense(2, amount="500.00", cost_share="true")]
    r = compute(build(expenses=rows)).grants["G1"]
    assert r.indirect.tdc == D("1000.00")
    assert r.match.recorded == D("500.00")


def test_indirect_row_in_bva():
    r = mixed()
    row = [x for x in r.rows if x.category == "indirect"][0]
    assert row.actual == D("6000.00") and row.budget == D("10000.00")


def test_no_indirect_row_when_rate_zero_and_not_budgeted():
    g = grant(indirect_rate_pct="0", budget={"supplies": "100000.00"})
    r = compute(build(grants=[g], expenses=[expense(1)], as_of=date(2026, 6, 30))).grants["G1"]
    assert [x.category for x in r.rows] == ["supplies"]
