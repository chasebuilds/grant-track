from decimal import Decimal

import pytest
from conftest import build, expense, grant

from grant_track.allocation import orphan_allocations, resolve, split_amount

D = Decimal


def two_grants():
    return [grant(), grant(id="G2")]


def alloc(eid, gid, p):
    return {"expense_id": eid, "grant_id": gid, "percent": p}


def charges_for(expenses, allocations):
    ds = build(grants=two_grants(), expenses=expenses, allocations=allocations)
    return resolve(ds.expenses, ds.allocations)


def test_direct_assignment_full_amount():
    charges, issues = charges_for([expense(1, amount="250.00")], [])
    assert [(c.grant_id, c.amount, c.percent) for c in charges] == [("G1", D("250.00"), D("100"))]
    assert issues == []


@pytest.mark.parametrize("gid", ["", "unassigned", "UNASSIGNED", "split"])
def test_unassigned_without_splits(gid):
    charges, issues = charges_for([expense(1, grant_id=gid)], [])
    assert charges == []
    assert [i.kind for i in issues] == ["unassigned"]


def test_split_exact_100():
    charges, issues = charges_for([expense(1, amount="1000.00", grant_id="split")], [alloc("E1", "G1", "60"), alloc("E1", "G2", "40")])
    assert [(c.grant_id, c.amount) for c in charges] == [("G1", D("600.00")), ("G2", D("400.00"))]
    assert issues == []


def test_split_rounding_half_up_and_last_takes_remainder():
    # 1000.01 x 50% = 500.005 -> 500.01 ; x 30% = 300.003 -> 300.00 ; last = 1000.01 - 800.01 = 200.00
    charges, _ = charges_for([expense(1, amount="1000.01", grant_id="split")],
                             [alloc("E1", "G1", "50"), alloc("E1", "G2", "30"), alloc("E1", "G1", "20")])
    assert [c.amount for c in charges] == [D("500.01"), D("300.00"), D("200.00")]
    assert sum(c.amount for c in charges) == D("1000.01")


def test_thirds_add_back_to_amount():
    charges, issues = charges_for([expense(1, amount="100.00", grant_id="split")],
                                  [alloc("E1", "G1", "33.33"), alloc("E1", "G2", "33.33"), alloc("E1", "G1", "33.34")])
    assert [c.amount for c in charges] == [D("33.33"), D("33.33"), D("33.34")]
    assert issues == []


def test_over_allocation_capped_at_100_and_flagged():
    charges, issues = charges_for([expense(1, amount="1000.00", grant_id="split")], [alloc("E1", "G1", "70"), alloc("E1", "G2", "50")])
    assert [(c.grant_id, c.amount, c.percent) for c in charges] == [("G1", D("700.00"), D("70")), ("G2", D("300.00"), D("30"))]
    assert sum(c.amount for c in charges) == D("1000.00")
    assert issues[0].kind == "over" and issues[0].total_percent == D("120")


def test_over_allocation_drops_rows_past_100():
    charges, issues = charges_for([expense(1, amount="100.00", grant_id="split")],
                                  [alloc("E1", "G1", "100"), alloc("E1", "G2", "25")])
    assert [(c.grant_id, c.amount) for c in charges] == [("G1", D("100.00"))]
    assert issues[0].kind == "over"


def test_under_allocation_leaves_remainder_uncharged():
    charges, issues = charges_for([expense(1, amount="310.00", grant_id="split")], [alloc("E1", "G1", "50"), alloc("E1", "G2", "30")])
    assert sum(c.amount for c in charges) == D("248.00")
    assert issues[0].kind == "under" and issues[0].total_percent == D("80")


def test_splits_override_expense_grant_id():
    charges, _ = charges_for([expense(1, amount="10.00", grant_id="G1")], [alloc("E1", "G2", "100")])
    assert [c.grant_id for c in charges] == ["G2"]


def test_charge_never_exceeds_expense_property():
    for pcts in (["10", "20", "30", "40", "50"], ["99.99", "0.02"], ["100", "100"], ["0.5"]):
        allocs = [alloc("E1", "G1" if i % 2 else "G2", p) for i, p in enumerate(pcts)]
        charges, _ = charges_for([expense(1, amount="777.77", grant_id="split")], allocs)
        assert sum(c.amount for c in charges) <= D("777.77")


@pytest.mark.parametrize(
    ("amount", "pcts", "expected"),
    [
        ("0.01", ["50", "50"], ["0.01", "0.00"]),
        ("0.03", ["33.3", "33.3", "33.4"], ["0.01", "0.01", "0.01"]),
        ("10.00", ["33.3", "33.3", "33.4"], ["3.33", "3.33", "3.34"]),
        ("99.99", ["25", "25", "25", "25"], ["25.00", "25.00", "25.00", "24.99"]),
        ("50.00", ["40"], ["20.00"]),
    ],
)
def test_split_amount(amount, pcts, expected):
    assert split_amount(D(amount), [D(p) for p in pcts]) == [D(x) for x in expected]


def test_unit_amount_divides_by_units():
    charges, _ = charges_for([expense(1, amount="900.00", units="3")], [])
    assert charges[0].unit_amount == D("300")


def test_orphan_allocations():
    ds = build(expenses=[expense(1)], allocations=[alloc("E1", "G1", "100"), alloc("E9", "G1", "100")])
    assert [a.expense_id for a in orphan_allocations(ds.expenses, ds.allocations)] == ["E9"]
