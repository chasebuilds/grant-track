from datetime import date
from decimal import Decimal

import pytest
from conftest import build, expense, grant, texts

from grant_track.loader import InputError, load_dir, load_texts


def test_minimal_grant_only():
    ds = build()
    assert list(ds.grants) == ["G1"]
    assert ds.expenses == []


def test_amounts_are_decimal_and_dates_are_dates():
    ds = build(expenses=[expense(1, amount="12.34")])
    e = ds.expenses[0]
    assert e.amount == Decimal("12.34") and isinstance(e.amount, Decimal)
    assert e.date == date(2026, 3, 1)


def test_toml_float_is_decimal_not_float():
    t = texts()
    t["grants.toml"] = t["grants.toml"].replace('indirect_rate_pct = "10"', "indirect_rate_pct = 10.5")
    ds = load_texts(t)
    assert ds.grants["G1"].indirect_rate_pct == Decimal("10.5")
    assert isinstance(ds.grants["G1"].indirect_rate_pct, Decimal)


def test_toml_string_dates_accepted():
    ds = build(grants=[grant(start="2026-01-01", end="2026-12-31")])
    assert ds.grants["G1"].start == date(2026, 1, 1)


def test_row_numbers_count_header_as_line_one():
    ds = build(expenses=[expense(1), expense(2)])
    assert [e.row for e in ds.expenses] == [2, 3]
    assert ds.expenses[1].ref == "expenses.csv:3"


def test_categories_lowercased():
    ds = build(expenses=[expense(1, category=" Supplies ")])
    assert ds.expenses[0].category == "supplies"


def test_units_default_and_cost_share():
    t = texts(expenses=[expense(1)])
    t["expenses.csv"] = "id,date,amount,vendor,account,grant_id,category,description\nE1,2026-03-01,10.00,V,5000,G1,supplies,x\n"
    e = load_texts(t).expenses[0]
    assert e.units == 1 and e.cost_share is False


@pytest.mark.parametrize("word", ["true", "yes", "Y", "1"])
def test_cost_share_true_words(word):
    assert build(expenses=[expense(1, cost_share=word)]).expenses[0].cost_share is True


def test_as_of_from_settings():
    ds = build(as_of=None, settings={"as_of": date(2026, 5, 1)})
    assert ds.settings.as_of == date(2026, 5, 1)


def test_as_of_argument_wins_over_settings():
    ds = build(as_of=date(2026, 2, 2), settings={"as_of": date(2026, 5, 1)})
    assert ds.settings.as_of == date(2026, 2, 2)


def test_as_of_defaults_to_latest_row():
    ds = build(as_of=None, expenses=[expense(1, date="2026-04-04"), expense(2, date="2026-02-02")])
    assert ds.settings.as_of == date(2026, 4, 4)


def test_settings_overrides():
    ds = build(settings={"rebudget_tolerance_pct": "5", "mtdc_excluded_categories": ["Rent"], "subaward_mtdc_cap": "50000"})
    assert ds.settings.rebudget_tolerance_pct == Decimal("5")
    assert ds.settings.mtdc_excluded_categories == ("rent",)
    assert ds.settings.subaward_mtdc_cap == Decimal("50000.00")


def test_rules_parsed():
    ds = build(grants=[grant(rules={"disallowed_categories": ["Alcohol"], "item_caps": {"travel": "1500"},
                                     "prior_approval_threshold": "10000", "approved_expenses": ["E9"]})])
    r = ds.grants["G1"].rules
    assert r.disallowed_categories == ("alcohol",)
    assert r.item_caps == {"travel": Decimal("1500.00")}
    assert r.prior_approval_threshold == Decimal("10000.00")
    assert r.approved_expenses == frozenset({"E9"})
    assert r.equipment_threshold == Decimal("5000.00")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"end": date(2025, 1, 1)}, "before start"),
        ({"indirect_base": "fancy"}, "indirect_base"),
        ({"payment": "cash"}, "payment"),
        ({"award": "99999.99"}, "budget lines sum"),
        ({"indirect_rate_pct": "150"}, "between 0 and 100"),
        ({"award": 1.5}, "budget lines sum"),
    ],
)
def test_grant_validation(change, message):
    with pytest.raises(InputError, match=message):
        build(grants=[grant(**change)])


def test_float_award_in_toml_parses_as_decimal():
    t = texts()
    t["grants.toml"] = t["grants.toml"].replace('award = "100000.00"', "award = 100000.00")
    assert load_texts(t).grants["G1"].award == Decimal("100000.00")


def test_missing_required_grant_key():
    t = texts()
    t["grants.toml"] = t["grants.toml"].replace('funder = "Test Funder (fictional)"\n', "")
    with pytest.raises(InputError, match="missing funder"):
        load_texts(t)


def test_duplicate_grant_id():
    with pytest.raises(InputError, match="duplicate grant id"):
        build(grants=[grant(), grant()])


def test_no_grants():
    with pytest.raises(InputError, match="no"):
        load_texts({"grants.toml": "[settings]\n"})


def test_bad_toml():
    with pytest.raises(InputError, match="grants.toml"):
        load_texts({"grants.toml": "[[grants]\n"})


def test_missing_grants_file():
    with pytest.raises(InputError, match="not found"):
        load_texts({})


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("date", "2026-13-01", "date"),
        ("amount", "ten", "not a number"),
        ("amount", "", "empty"),
        ("units", "0", "units"),
        ("units", "1.5", "units"),
        ("cost_share", "maybe", "true/false"),
        ("id", "", "missing id"),
    ],
)
def test_expense_row_errors_name_the_line(field, value, message):
    with pytest.raises(InputError, match=message) as info:
        build(expenses=[expense(1, **{field: value})])
    assert "expenses.csv:2" in str(info.value)


def test_duplicate_expense_id():
    with pytest.raises(InputError, match="duplicate expense id"):
        build(expenses=[expense(1), expense(1)])


def test_missing_column():
    t = texts()
    t["expenses.csv"] = "id,date,amount\nE1,2026-01-01,5\n"
    with pytest.raises(InputError, match="missing column"):
        load_texts(t)


def test_bom_and_blank_lines_tolerated():
    t = texts(expenses=[expense(1)])
    t["expenses.csv"] = "﻿" + t["expenses.csv"] + "\n,,,,,,,,,\n"
    assert len(load_texts(t).expenses) == 1


@pytest.mark.parametrize("percent", ["0", "-5"])
def test_allocation_percent_must_be_positive(percent):
    with pytest.raises(InputError, match="above zero"):
        build(expenses=[expense(1, grant_id="split")], allocations=[{"expense_id": "E1", "grant_id": "G1", "percent": percent}])


def test_drawdown_blank_received_is_zero():
    ds = build(drawdowns=[{"id": "D1", "date": "2026-02-01", "grant_id": "G1", "requested": "500", "received": ""}])
    assert ds.drawdowns[0].received == Decimal("0.00")


@pytest.mark.parametrize("month", ["2026-1", "2026-13", "26-01", "2026/01"])
def test_effort_month_format(month):
    with pytest.raises(InputError, match="YYYY-MM"):
        build(effort=[{"person": "P", "grant_id": "G1", "month": month, "percent": "10", "monthly_salary": "1000"}])


def test_effort_negative_percent():
    with pytest.raises(InputError, match="negative"):
        build(effort=[{"person": "P", "grant_id": "G1", "month": "2026-01", "percent": "-1", "monthly_salary": "1000"}])


def test_load_dir_reads_files(tmp_path):
    for name, text in texts(expenses=[expense(1)]).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    ds = load_dir(tmp_path, date(2026, 6, 30))
    assert len(ds.expenses) == 1


def test_load_dir_missing_folder(tmp_path):
    with pytest.raises(InputError, match="not found"):
        load_dir(tmp_path / "nope")
