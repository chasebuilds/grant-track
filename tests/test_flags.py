from datetime import date

import pytest
from conftest import expense, grant, ids, run

from grant_track.flags import CATALOG, SEVERITY_ORDER, Flag, check, counts, has_high


def only(flags, fid):
    return [f for f in flags if f.id == fid]


# GT001 expense outside period -------------------------------------------------

@pytest.mark.parametrize(
    ("d", "flagged"),
    [("2025-12-31", True), ("2026-01-01", False), ("2026-06-15", False), ("2026-12-31", False), ("2027-01-01", True)],
)
def test_gt001_period_boundaries_inclusive(d, flagged):
    _, flags = run(as_of=date(2027, 2, 1), expenses=[expense(1, date=d)])
    assert bool(only(flags, "GT001")) is flagged


def test_gt001_message_and_ref():
    _, flags = run(expenses=[expense(1, date="2025-12-31")])
    f = only(flags, "GT001")[0]
    assert f.severity == "high" and f.ref == "expenses.csv:2" and "before start" in f.message


def test_gt001_after_end_message():
    _, flags = run(as_of=date(2027, 2, 1), expenses=[expense(1, date="2027-01-01")])
    assert "after end" in only(flags, "GT001")[0].message


def test_gt001_applies_to_split_charges():
    g2 = grant(id="G2", start=date(2026, 6, 1))
    _, flags = run(grants=[grant(), g2], expenses=[expense(1, grant_id="split", date="2026-03-01")],
                   allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "50"},
                                {"expense_id": "E1", "grant_id": "G2", "percent": "50"}])
    assert [f.grant_id for f in only(flags, "GT001")] == ["G2"]


# GT002 category rules ---------------------------------------------------------

def test_gt002_disallowed():
    _, flags = run(grants=[grant(rules={"disallowed_categories": ["alcohol"]})], expenses=[expense(1, category="alcohol")])
    f = only(flags, "GT002")[0]
    assert f.severity == "high" and "disallowed" in f.message


def test_gt002_allowed_list_miss():
    _, flags = run(grants=[grant(rules={"allowed_categories": ["personnel"]})], expenses=[expense(1, category="supplies")])
    assert "not on the allowed list" in only(flags, "GT002")[0].message


def test_gt002_allowed_list_hit():
    _, flags = run(grants=[grant(rules={"allowed_categories": ["supplies"]})], expenses=[expense(1, category="supplies")])
    assert not only(flags, "GT002")


def test_gt002_negative_no_rules():
    _, flags = run(expenses=[expense(1, category="alcohol")])
    assert not only(flags, "GT002")


def test_gt002_case_insensitive():
    _, flags = run(grants=[grant(rules={"disallowed_categories": ["Alcohol"]})], expenses=[expense(1, category="ALCOHOL")])
    assert only(flags, "GT002")


# GT003 rebudget tolerance -----------------------------------------------------

@pytest.mark.parametrize(
    ("amount", "flagged"),
    [("30000.00", False), ("30000.01", True), ("20000.00", False), ("29999.99", False)],
)
def test_gt003_tolerance_boundary(amount, flagged):
    # supplies budget 20,000; tolerance 10% of 100,000 award = 10,000; flag only when over by more than 10,000.
    _, flags = run(expenses=[expense(1, amount=amount)])
    assert bool(only(flags, "GT003")) is flagged


def test_gt003_configurable_tolerance():
    _, flags = run(expenses=[expense(1, amount="21000.01")], settings={"rebudget_tolerance_pct": "1"})
    f = only(flags, "GT003")[0]
    assert f.ref == "grants.toml:G1" and "$1,000.00" in f.message


def test_gt003_unbudgeted_category():
    _, flags = run(expenses=[expense(1, category="consulting", amount="10000.01")])
    assert "consulting" in only(flags, "GT003")[0].message


def test_gt003_ignores_indirect_row():
    g = grant(indirect_rate_pct="50", budget={"supplies": "100000.00"})
    _, flags = run(grants=[g], expenses=[expense(1, amount="50000.00")])
    assert not only(flags, "GT003")


# GT004 equipment threshold ----------------------------------------------------

@pytest.mark.parametrize(
    ("amount", "units", "flagged"),
    [("5000.00", "1", True), ("4999.99", "1", False), ("12000.00", "3", False), ("15000.00", "3", True), ("7200.00", "1", True)],
)
def test_gt004_unit_cost_threshold(amount, units, flagged):
    _, flags = run(expenses=[expense(1, category="equipment", amount=amount, units=units)])
    assert bool(only(flags, "GT004")) is flagged


def test_gt004_approved_expense_not_flagged():
    _, flags = run(grants=[grant(rules={"approved_expenses": ["E1"]})], expenses=[expense(1, category="equipment", amount="9000.00")])
    assert not only(flags, "GT004")


def test_gt004_configurable_threshold():
    _, flags = run(grants=[grant(rules={"equipment_threshold": "10000"})], expenses=[expense(1, category="equipment", amount="9000.00")])
    assert not only(flags, "GT004")


def test_gt004_other_category_not_flagged():
    _, flags = run(expenses=[expense(1, category="supplies", amount="9000.00")])
    assert not only(flags, "GT004")


def test_gt004_message_shows_unit_math():
    _, flags = run(expenses=[expense(1, category="equipment", amount="15000.00", units="3")])
    assert "$15,000.00 / 3 unit(s)" in only(flags, "GT004")[0].message


# GT005 match ------------------------------------------------------------------

def match_grant(**kw):
    return grant(match_required="10000.00", **kw)


def cs(n, amount, d="2026-03-01"):
    return expense(n, amount=amount, cost_share="true", category="personnel", date=d)


def test_gt005_behind_pace():
    _, flags = run(grants=[match_grant()], expenses=[cs(1, "1000.00")])
    f = only(flags, "GT005")[0]
    assert f.severity == "medium" and "181/365" in f.message


def test_gt005_on_pace_not_flagged():
    _, flags = run(grants=[match_grant()], expenses=[cs(1, "4500.00")])
    assert not only(flags, "GT005")


@pytest.mark.parametrize(("amount", "flagged"), [("4215.06", True), ("4215.07", False)])
def test_gt005_floor_boundary(amount, flagged):
    # expected 4958.90; floor 85% = 4215.065 -> 4215.07
    _, flags = run(grants=[match_grant()], expenses=[cs(1, amount)])
    assert bool(only(flags, "GT005")) is flagged


def test_gt005_period_end_shortfall_high():
    _, flags = run(as_of=date(2026, 12, 31), grants=[match_grant()], expenses=[cs(1, "9999.99")])
    f = only(flags, "GT005")[0]
    assert f.severity == "high" and "short $0.01" in f.message


def test_gt005_period_end_met():
    _, flags = run(as_of=date(2027, 1, 15), grants=[match_grant()], expenses=[cs(1, "10000.00")])
    assert not only(flags, "GT005")


def test_gt005_too_early_to_judge():
    _, flags = run(as_of=date(2026, 1, 20), grants=[match_grant()])
    assert not only(flags, "GT005")


def test_gt005_no_requirement():
    _, flags = run(expenses=[])
    assert not only(flags, "GT005")


# GT006 effort -----------------------------------------------------------------

def eff(person, gid, month, p):
    return {"person": person, "grant_id": gid, "month": month, "percent": p, "monthly_salary": "5000"}


def test_gt006_over_100():
    _, flags = run(grants=[grant(), grant(id="G2")], effort=[eff("P", "G1", "2026-03", "60"), eff("P", "G2", "2026-03", "50")])
    f = only(flags, "GT006")[0]
    assert f.severity == "high" and "= 110%" in f.message and "effort.csv:3" in f.message


def test_gt006_exactly_100_ok():
    _, flags = run(grants=[grant(), grant(id="G2")], effort=[eff("P", "G1", "2026-03", "60"), eff("P", "G2", "2026-03", "40")])
    assert not only(flags, "GT006")


def test_gt006_different_months_ok():
    _, flags = run(grants=[grant(), grant(id="G2")], effort=[eff("P", "G1", "2026-03", "60"), eff("P", "G2", "2026-04", "60")])
    assert not only(flags, "GT006")


def test_gt006_different_people_ok():
    _, flags = run(grants=[grant(), grant(id="G2")], effort=[eff("P", "G1", "2026-03", "60"), eff("Q", "G2", "2026-03", "60")])
    assert not only(flags, "GT006")


def test_gt006_single_row_over_100():
    _, flags = run(effort=[eff("P", "G1", "2026-03", "100.5")])
    assert "100.5%" in only(flags, "GT006")[0].message


# GT007 allocation -------------------------------------------------------------

def test_gt007_unassigned_low():
    _, flags = run(expenses=[expense(1, grant_id="unassigned")])
    f = only(flags, "GT007")[0]
    assert f.severity == "low" and "not assigned" in f.message


def test_gt007_over_high():
    _, flags = run(expenses=[expense(1, grant_id="split")],
                   allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "70"}, {"expense_id": "E1", "grant_id": "G1", "percent": "40"}])
    f = only(flags, "GT007")[0]
    assert f.severity == "high" and "110" in f.message and "allocations.csv:2" in f.message


def test_gt007_under_medium():
    _, flags = run(expenses=[expense(1, grant_id="split", amount="310.00")],
                   allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "80"}])
    f = only(flags, "GT007")[0]
    assert f.severity == "medium" and "$62.00" in f.message


def test_gt007_exact_100_not_flagged():
    _, flags = run(expenses=[expense(1, grant_id="split")], allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "100"}])
    assert not only(flags, "GT007")


def test_gt007_assigned_not_flagged():
    _, flags = run(expenses=[expense(1)])
    assert not only(flags, "GT007")


# GT008 drawdowns ahead of costs -----------------------------------------------

def dd(i, d, req, gid="G1"):
    return {"id": f"D{i}", "date": d, "grant_id": gid, "requested": req, "received": req}


def test_gt008_request_ahead_of_costs():
    _, flags = run(expenses=[expense(1, amount="1000.00", date="2026-02-01")], drawdowns=[dd(1, "2026-03-01", "1100.01")])
    f = only(flags, "GT008")[0]
    assert f.severity == "high" and f.ref == "drawdowns.csv:2" and "by $0.01" in f.message


def test_gt008_request_equal_to_costs_ok():
    _, flags = run(expenses=[expense(1, amount="1000.00", date="2026-02-01")], drawdowns=[dd(1, "2026-03-01", "1100.00")])
    assert not only(flags, "GT008")


def test_gt008_uses_costs_to_drawdown_date_not_today():
    # Costs incurred later do not cover an early request.
    _, flags = run(expenses=[expense(1, amount="1000.00", date="2026-05-01")], drawdowns=[dd(1, "2026-03-01", "500.00")])
    assert only(flags, "GT008")


def test_gt008_cumulative():
    _, flags = run(expenses=[expense(1, amount="1000.00", date="2026-02-01")],
                   drawdowns=[dd(1, "2026-03-01", "600.00"), dd(2, "2026-04-01", "600.00")])
    assert [f.ref for f in only(flags, "GT008")] == ["drawdowns.csv:3"]


def test_gt008_advance_grant_exempt():
    _, flags = run(grants=[grant(payment="advance")], drawdowns=[dd(1, "2026-01-05", "50000.00")])
    assert not only(flags, "GT008")


# GT009 pace -------------------------------------------------------------------

def pace_grant():
    return grant(award="120000.00", budget={"personnel": "120000.00"}, indirect_rate_pct="0")


def test_gt009_under_spend_worked_example():
    _, flags = run(grants=[pace_grant()], expenses=[expense(1, category="personnel", amount="50000.00")])
    f = only(flags, "GT009")[0]
    assert "under-spend" in f.message and "100828.73" in f.message and "$19,171.27" in f.message


def test_gt009_on_pace_ok():
    _, flags = run(grants=[pace_grant()], expenses=[expense(1, category="personnel", amount="59000.00")])
    assert not only(flags, "GT009")


def test_gt009_over_spend():
    _, flags = run(grants=[pace_grant()], expenses=[expense(1, category="personnel", amount="61000.00")])
    assert "over-spend" in only(flags, "GT009")[0].message


def test_gt009_not_before_min_elapsed():
    _, flags = run(as_of=date(2026, 1, 31), grants=[pace_grant()])
    assert not only(flags, "GT009")


def test_gt009_not_after_period_end():
    _, flags = run(as_of=date(2026, 12, 31), grants=[pace_grant()])
    assert not only(flags, "GT009")


def test_gt009_tolerance_configurable():
    _, flags = run(grants=[pace_grant()], expenses=[expense(1, category="personnel", amount="50000.00")],
                   settings={"pace_tolerance_pct": "20"})
    assert not only(flags, "GT009")


# GT010 duplicates -------------------------------------------------------------

def test_gt010_duplicate():
    _, flags = run(expenses=[expense(1, vendor="Acme"), expense(2, vendor="acme ")])
    f = only(flags, "GT010")[0]
    assert f.ref == "expenses.csv:3" and "E1" in f.message


@pytest.mark.parametrize("change", [{"date": "2026-03-02"}, {"amount": "100.01"}, {"vendor": "Other"}])
def test_gt010_any_difference_not_duplicate(change):
    _, flags = run(expenses=[expense(1, vendor="Acme"), expense(2, **{"vendor": "Acme", **change})])
    assert not only(flags, "GT010")


def test_gt010_triplicate_two_flags():
    _, flags = run(expenses=[expense(i, vendor="Acme") for i in range(1, 4)])
    assert len(only(flags, "GT010")) == 2


# GT011 item caps --------------------------------------------------------------

@pytest.mark.parametrize(("amount", "units", "flagged"), [("1500.00", "1", False), ("1500.01", "1", True), ("3000.00", "2", False)])
def test_gt011_item_cap(amount, units, flagged):
    _, flags = run(grants=[grant(rules={"item_caps": {"supplies": "1500"}})], expenses=[expense(1, amount=amount, units=units)])
    assert bool(only(flags, "GT011")) is flagged


def test_gt011_cap_uses_charged_share():
    _, flags = run(grants=[grant(rules={"item_caps": {"supplies": "1500"}})], expenses=[expense(1, amount="2000.00", grant_id="split")],
                   allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": "50"}])
    assert not only(flags, "GT011")


# GT012 prior approval ---------------------------------------------------------

@pytest.mark.parametrize(("amount", "flagged"), [("9999.99", False), ("10000.00", True)])
def test_gt012_threshold(amount, flagged):
    _, flags = run(grants=[grant(rules={"prior_approval_threshold": "10000"})], expenses=[expense(1, amount=amount)])
    assert bool(only(flags, "GT012")) is flagged


def test_gt012_approved():
    _, flags = run(grants=[grant(rules={"prior_approval_threshold": "10000", "approved_expenses": ["E1"]})],
                   expenses=[expense(1, amount="12000.00")])
    assert not only(flags, "GT012")


def test_gt012_no_threshold_configured():
    _, flags = run(expenses=[expense(1, amount="19000.00")])
    assert not only(flags, "GT012")


def test_cost_share_skips_approval_checks():
    _, flags = run(grants=[grant(rules={"prior_approval_threshold": "10"})], expenses=[expense(1, amount="5000.00", category="equipment", cost_share="true")])
    assert not only(flags, "GT004") and not only(flags, "GT012")


# GT013 unknown references -----------------------------------------------------

def test_gt013_expense_unknown_grant():
    _, flags = run(expenses=[expense(1, grant_id="G-TYPO")])
    f = only(flags, "GT013")[0]
    assert f.grant_id == "G-TYPO" and f.ref == "expenses.csv:2"


def test_gt013_split_to_unknown_grant_refs_split_row():
    _, flags = run(expenses=[expense(1, grant_id="split")], allocations=[{"expense_id": "E1", "grant_id": "G-X", "percent": "100"}])
    assert only(flags, "GT013")[0].ref == "allocations.csv:2"


def test_gt013_orphan_split_row():
    _, flags = run(expenses=[expense(1)], allocations=[{"expense_id": "E404", "grant_id": "G1", "percent": "100"}])
    assert "E404" in only(flags, "GT013")[0].message


def test_gt013_drawdown_and_effort_unknown():
    _, flags = run(drawdowns=[dd(1, "2026-02-01", "1.00", gid="G-X")], effort=[eff("P", "G-Y", "2026-02", "10")])
    assert sorted(f.ref.split(":")[0] for f in only(flags, "GT013")) == ["drawdowns.csv", "effort.csv"]


def test_gt013_clean_data():
    _, flags = run(expenses=[expense(1)])
    assert not only(flags, "GT013")


# General ----------------------------------------------------------------------

def test_clean_dataset_has_no_flags():
    _, flags = run(expenses=[expense(1, category="personnel", amount="45000.00")])
    assert flags == []


def test_sorted_by_severity_then_id_then_row():
    _, flags = run(as_of=date(2026, 1, 20),
                   expenses=[expense(1, grant_id="unassigned"), expense(2, date="2025-01-01"), expense(3, grant_id="X")])
    assert [SEVERITY_ORDER[f.severity] for f in flags] == sorted(SEVERITY_ORDER[f.severity] for f in flags)
    assert ids(flags) == ["GT001", "GT013", "GT007"]


def test_sort_numeric_rows():
    a = Flag("GT001", "high", "G", "expenses.csv:10", "m")
    b = Flag("GT001", "high", "G", "expenses.csv:9", "m")
    assert sorted([a, b], key=Flag.sort_key) == [b, a]


def test_counts_and_has_high():
    fl = [Flag("GT001", "high", "", "x", ""), Flag("GT010", "medium", "", "x", ""), Flag("GT007", "low", "", "x", "")]
    assert counts(fl) == {"high": 1, "medium": 1, "low": 1}
    assert has_high(fl) and not has_high(fl[1:])


def test_every_flag_has_title():
    assert all(Flag(k, "low", "", "", "").title == v for k, v in CATALOG.items())
    assert list(CATALOG) == [f"GT{i:03d}" for i in range(1, 14)]


def test_check_is_deterministic():
    res, flags = run(expenses=[expense(1, grant_id="unassigned"), expense(2, date="2025-01-01")])
    assert check(res) == flags
