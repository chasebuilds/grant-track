from decimal import Decimal

import pytest
from conftest import ROOT

from grant_track.cli import demo_files
from grant_track.demo import DEFAULT_SEED, GRANTS, PLANTED, generate
from grant_track.engine import compute
from grant_track.flags import CATALOG, check
from grant_track.loader import load_texts

EXAMPLES = ROOT / "examples" / "demo"


@pytest.fixture(scope="module")
def files():
    return demo_files()


@pytest.fixture(scope="module")
def results():
    return compute(load_texts(generate()))


def test_generator_deterministic():
    assert generate() == generate()
    assert demo_files() == demo_files()


def test_different_seed_changes_data():
    assert generate(DEFAULT_SEED + 1)["expenses.csv"] != generate()["expenses.csv"]


def test_other_seed_still_loads():
    res = compute(load_texts(generate(7)))
    assert len(res.grants) == 5


@pytest.mark.parametrize("part", ["input", "output"])
def test_examples_equal_generator_output(files, part):
    folder = EXAMPLES / part
    on_disk = {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()}
    assert on_disk == files[part]


def test_docs_example_report_equals_generator(files):
    assert (ROOT / "docs" / "example-report.html").read_text(encoding="utf-8") == files["output"]["report.html"]


def test_about_300_expenses(results):
    assert 280 <= len(results.dataset.expenses) <= 320


def test_four_to_five_grants(results):
    assert 4 <= len(results.grants) <= 5


def test_every_flag_fires(results):
    fired = {f.id for f in check(results)}
    assert fired == set(CATALOG)
    assert set(PLANTED) == set(CATALOG)


def test_all_names_fictional(results):
    ds = results.dataset
    assert ds.settings.org_name == "Example Community Org (fictional)"
    assert all("(fictional)" in g.funder for g in ds.grants.values())
    vendors = {e.vendor for e in ds.expenses}
    assert all("(fictional)" in v or "(internal)" in v for v in vendors)


def test_budgets_sum_to_awards():
    for g in GRANTS:
        assert sum(g["budget"].values(), Decimal("0")) == g["award"]


def test_mtdc_subaward_excess_in_demo(results):
    assert results.grants["G-ORBIT"].indirect.subaward_excess == {"Partner Org A (fictional)": Decimal("2500.00")}


def test_demo_has_both_payment_types(results):
    assert {r.grant.payment for r in results.grants.values()} == {"reimbursement", "advance"}
    assert results.grants["G-LANTERN"].drawdown.label == "cash on hand"


def test_demo_has_both_bases(results):
    assert {r.grant.indirect_base for r in results.grants.values()} == {"mtdc", "tdc"}


def test_demo_approved_equipment_not_flagged(results):
    flagged = {f.ref for f in check(results) if f.id == "GT004"}
    river_eq = [e for e in results.dataset.expenses if e.grant_id == "G-RIVER" and e.category == "equipment"]
    assert river_eq and river_eq[0].ref not in flagged


def test_demo_start_date_expense_not_flagged(results):
    first_day = [e for e in results.dataset.expenses if e.grant_id == "G-MAPLE" and str(e.date) == "2026-01-01"]
    assert first_day
    assert not [f for f in check(results) if f.ref == first_day[0].ref]


def test_split_amounts_add_up(results):
    by_expense = {}
    for c in results.charges:
        by_expense.setdefault(c.expense.id, Decimal("0"))
        by_expense[c.expense.id] += c.amount
    for e in results.dataset.expenses:
        if e.id in by_expense:
            assert by_expense[e.id] <= e.amount


def test_files_use_lf_only(files):
    for part in files.values():
        for text in part.values():
            assert "\r" not in text
