from datetime import date
from decimal import Decimal

import pytest
from conftest import build, expense, grant

from grant_track.engine import (
    DrawdownPosition,
    compute,
    elapsed_days,
    expended_through,
    project,
)

D = Decimal


def one(as_of=date(2026, 6, 30), **kw):
    return compute(build(as_of=as_of, **kw)).grants["G1"]


@pytest.mark.parametrize(
    ("as_of", "expected"),
    [
        (date(2025, 12, 31), 0),
        (date(2026, 1, 1), 1),
        (date(2026, 1, 31), 31),
        (date(2026, 6, 30), 181),
        (date(2026, 12, 30), 364),
        (date(2026, 12, 31), 365),
        (date(2027, 6, 1), 365),
    ],
)
def test_elapsed_days_inclusive_and_clamped(as_of, expected):
    g = build().grants["G1"]
    assert elapsed_days(g, as_of) == expected


def test_total_days_inclusive_leap_year():
    g = build(grants=[grant(start=date(2028, 1, 1), end=date(2028, 12, 31))]).grants["G1"]
    assert g.total_days == 366


def test_single_day_grant():
    g = build(grants=[grant(start=date(2026, 3, 1), end=date(2026, 3, 1))]).grants["G1"]
    assert g.total_days == 1 and elapsed_days(g, date(2026, 3, 1)) == 1


def test_bva_rows_budget_actual_variance():
    r = one(expenses=[expense(1, category="personnel", amount="12000.00"), expense(2, amount="2500.00")])
    rows = {x.category: x for x in r.rows}
    assert rows["personnel"].actual == D("12000.00")
    assert rows["personnel"].variance == D("38000.00")
    assert rows["personnel"].pct_used == D("24.0")
    assert rows["supplies"].actual == D("2500.00")
    assert rows["equipment"].actual == D("0")


def test_unbudgeted_category_appears_with_no_percent():
    r = one(expenses=[expense(1, category="utilities", amount="80.00")])
    row = [x for x in r.rows if x.category == "utilities"][0]
    assert row.budget == D("0") and row.variance == D("-80.00") and row.pct_used is None


def test_bva_category_order_budget_first_then_alpha():
    r = one(expenses=[expense(1, category="zeta"), expense(2, category="alpha")])
    assert [x.category for x in r.rows] == ["personnel", "supplies", "equipment", "alpha", "zeta", "indirect"]


def test_expended_is_direct_plus_indirect():
    r = one(expenses=[expense(1, amount="1000.00")])
    assert r.direct == D("1000.00") and r.indirect.amount == D("100.00") and r.expended == D("1100.00")
    assert r.remaining == D("98900.00")


def test_expenses_after_as_of_excluded_from_actuals():
    r = one(as_of=date(2026, 3, 1), expenses=[expense(1, date="2026-03-01"), expense(2, date="2026-03-02")])
    assert r.direct == D("100.00")


def test_expense_on_as_of_included():
    r = one(as_of=date(2026, 3, 1), expenses=[expense(1, date="2026-03-01")])
    assert r.direct == D("100.00")


def test_pct_spent_and_elapsed_and_burn():
    r = one(expenses=[expense(1, amount="45000.00", category="personnel")])
    # expended 45000 + 4500 indirect = 49500 = 49.5% of award; 181/365 days = 49.6%
    assert r.pct_spent == D("49.5")
    assert r.pct_elapsed == D("49.6")
    assert r.burn_ratio == D("1.00")


def test_burn_ratio_none_before_start():
    r = one(as_of=date(2025, 12, 1))
    assert r.burn_ratio is None


def test_projection_worked_example():
    g = grant(award="120000.00", budget={"personnel": "120000.00"}, indirect_rate_pct="0")
    r = one(grants=[g], expenses=[expense(1, category="personnel", amount="50000.00")])
    p = r.projection
    assert (p.elapsed_days, p.total_days) == (181, 365)
    assert p.projected == D("100828.73")
    assert p.projected_variance == D("19171.27")
    assert "50000.00 x 365 / 181 = 100828.73" in p.math


def test_projection_none_before_start():
    g = build().grants["G1"]
    p = project(g, D("0"), date(2025, 6, 1))
    assert p.projected is None and p.projected_variance is None
    assert "no projection" in p.math


def test_projection_at_end_equals_spent():
    g = build().grants["G1"]
    p = project(g, D("98765.43"), date(2026, 12, 31))
    assert p.projected == D("98765.43")


def test_projection_after_end_equals_spent():
    g = build().grants["G1"]
    assert project(g, D("10.00"), date(2027, 3, 1)).projected == D("10.00")


def test_projection_one_day():
    g = build().grants["G1"]
    assert project(g, D("1.00"), date(2026, 1, 1)).projected == D("365.00")


def test_projection_rounds_half_up():
    g = build(grants=[grant(start=date(2026, 1, 1), end=date(2026, 1, 8))]).grants["G1"]
    # 0.01 x 8 / 16? use 3 elapsed of 8: 1.00 x 8 / 3 = 2.6666 -> 2.67
    assert project(g, D("1.00"), date(2026, 1, 3)).projected == D("2.67")


def dd(i, d, req, rec, gid="G1"):
    return {"id": f"D{i}", "date": d, "grant_id": gid, "requested": req, "received": rec}


def test_drawdown_reimbursement_receivable():
    r = one(expenses=[expense(1, amount="1000.00")], drawdowns=[dd(1, "2026-04-01", "800.00", "800.00")])
    d = r.drawdown
    assert d.receivable == D("300.00")  # 1100 expended - 800 received
    assert d.label == "receivable" and d.amount == D("300.00")


def test_drawdown_reimbursement_ahead_of_costs():
    r = one(expenses=[expense(1, amount="1000.00")], drawdowns=[dd(1, "2026-04-01", "2000.00", "2000.00")])
    assert r.drawdown.label == "drawn ahead of costs" and r.drawdown.amount == D("900.00")


def test_drawdown_advance_cash_on_hand():
    r = one(grants=[grant(payment="advance")], expenses=[expense(1, amount="1000.00")],
            drawdowns=[dd(1, "2026-01-02", "5000.00", "5000.00")])
    assert r.drawdown.cash_on_hand == D("3900.00")
    assert r.drawdown.label == "cash on hand" and r.drawdown.amount == D("3900.00")


def test_drawdown_advance_overspent_becomes_receivable():
    r = one(grants=[grant(payment="advance")], expenses=[expense(1, amount="1000.00")],
            drawdowns=[dd(1, "2026-01-02", "500.00", "500.00")])
    assert r.drawdown.label == "receivable" and r.drawdown.amount == D("600.00")


def test_drawdown_pending_amount():
    r = one(drawdowns=[dd(1, "2026-04-01", "800.00", ""), dd(2, "2026-05-01", "200.00", "200.00")])
    assert r.drawdown.requested == D("1000.00") and r.drawdown.received == D("200.00") and r.drawdown.pending == D("800.00")


def test_drawdowns_after_as_of_ignored():
    r = one(as_of=date(2026, 4, 30), drawdowns=[dd(1, "2026-05-01", "800.00", "800.00")])
    assert r.drawdown.received == D("0")


def test_drawdowns_other_grant_ignored():
    r = compute(build(grants=[grant(), grant(id="G2")], drawdowns=[dd(1, "2026-02-01", "5.00", "5.00", gid="G2")]))
    assert r.grants["G1"].drawdown.requested == D("0") and r.grants["G2"].drawdown.requested == D("5.00")


def test_drawdown_position_dataclass_direct():
    p = DrawdownPosition("reimbursement", D("10"), D("4"), D("3"))
    assert (p.pending, p.receivable, p.cash_on_hand) == (D("1"), D("7"), D("-7"))


def test_expended_through_date():
    ds = build(expenses=[expense(1, amount="100.00", date="2026-02-01"), expense(2, amount="200.00", date="2026-03-01")])
    res = compute(ds)
    g = ds.grants["G1"]
    charges = res.grants["G1"].charges
    assert expended_through(g, charges, ds.settings, date(2026, 2, 1)) == D("110.00")
    assert expended_through(g, charges, ds.settings, date(2026, 3, 1)) == D("330.00")
    assert expended_through(g, charges, ds.settings, date(2026, 1, 31)) == D("0")


def test_match_expected_pro_rata():
    r = one(grants=[grant(match_required="10000.00")], expenses=[expense(1, amount="3000.00", cost_share="true", category="personnel")])
    m = r.match
    assert m.recorded == D("3000.00")
    assert m.expected_to_date == D("4958.90")  # 10000 x 181 / 365 = 4958.904 -> 4958.90
    assert m.pct_met == D("30.0") and m.shortfall == D("7000.00")


def test_match_not_counted_as_spending():
    r = one(grants=[grant(match_required="10000.00")], expenses=[expense(1, amount="3000.00", cost_share="true")])
    assert r.direct == D("0") and r.expended == D("0")


def test_effort_implied_salary():
    eff = [{"person": "P", "grant_id": "G1", "month": "2026-01", "percent": "50", "monthly_salary": "4000.01"},
           {"person": "P", "grant_id": "G1", "month": "2026-07", "percent": "50", "monthly_salary": "4000.00"}]
    r = one(effort=eff)
    assert r.effort_salary == D("2000.01")  # 2000.005 half-up; July is after as_of


def test_unassigned_total():
    res = compute(build(expenses=[expense(1, grant_id="", amount="45.00"), expense(2, amount="5.00")]))
    assert res.unassigned_total == D("45.00")


def test_unknown_grant_charges_not_counted():
    res = compute(build(expenses=[expense(1, grant_id="NOPE", amount="45.00")]))
    assert res.grants["G1"].direct == D("0")


def test_split_charges_land_in_each_grant():
    res = compute(build(grants=[grant(), grant(id="G2")], expenses=[expense(1, grant_id="split", amount="100.00")],
                        allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "75"},
                                     {"expense_id": "E1", "grant_id": "G2", "percent": "25"}]))
    assert res.grants["G1"].direct == D("75.00") and res.grants["G2"].direct == D("25.00")
