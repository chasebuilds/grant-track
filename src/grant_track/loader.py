"""Read an input directory: grants.toml plus optional CSV files.

TOML floats are parsed straight to Decimal (``parse_float=Decimal``) so no
amount ever passes through binary floating point.
"""

from __future__ import annotations

import csv
import io
import re
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

from .models import (
    Allocation,
    Dataset,
    Drawdown,
    Effort,
    Expense,
    Grant,
    Rules,
    Settings,
)
from .money import MoneyError, to_decimal, to_money

GRANTS_FILE = "grants.toml"
EXPENSES_FILE = "expenses.csv"
ALLOCATIONS_FILE = "allocations.csv"
DRAWDOWNS_FILE = "drawdowns.csv"
EFFORT_FILE = "effort.csv"

EXPENSE_COLUMNS = ("id", "date", "amount", "vendor", "account", "grant_id", "category", "description")
ALLOCATION_COLUMNS = ("expense_id", "grant_id", "percent")
DRAWDOWN_COLUMNS = ("id", "date", "grant_id", "requested", "received")
EFFORT_COLUMNS = ("person", "grant_id", "month", "percent", "monthly_salary")

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TRUE_WORDS = {"true", "yes", "y", "1"}
FALSE_WORDS = {"false", "no", "n", "0", ""}


class InputError(ValueError):
    """A problem in the input files, with a file:line reference when known."""


def _date(value: object, where: str) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise InputError(f"{where}: {value!r} is not a YYYY-MM-DD date")


def _money(value: object, where: str) -> Decimal:
    try:
        return to_money(value, what=where)
    except MoneyError as exc:
        raise InputError(str(exc)) from exc


def _number(value: object, where: str) -> Decimal:
    try:
        return to_decimal(value, what=where)
    except MoneyError as exc:
        raise InputError(str(exc)) from exc


def _cat(value: object) -> str:
    return str(value).strip().lower()


def _bool(value: str, where: str) -> bool:
    word = value.strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise InputError(f"{where}: {value!r} is not true/false")


def parse_settings(raw: dict, as_of: date | None = None) -> Settings:
    defaults = Settings()
    s = raw or {}
    excluded = s.get("mtdc_excluded_categories", defaults.mtdc_excluded_categories)
    return Settings(
        org_name=str(s.get("org_name", defaults.org_name)),
        as_of=as_of or (_date(s["as_of"], "settings.as_of") if "as_of" in s else None),
        rebudget_tolerance_pct=_number(s.get("rebudget_tolerance_pct", defaults.rebudget_tolerance_pct), "settings.rebudget_tolerance_pct"),
        mtdc_excluded_categories=tuple(_cat(c) for c in excluded),
        subaward_category=_cat(s.get("subaward_category", defaults.subaward_category)),
        subaward_mtdc_cap=_money(s.get("subaward_mtdc_cap", defaults.subaward_mtdc_cap), "settings.subaward_mtdc_cap"),
        equipment_category=_cat(s.get("equipment_category", defaults.equipment_category)),
        indirect_category=_cat(s.get("indirect_category", defaults.indirect_category)),
        pace_tolerance_pct=_number(s.get("pace_tolerance_pct", defaults.pace_tolerance_pct), "settings.pace_tolerance_pct"),
        pace_min_elapsed_pct=_number(s.get("pace_min_elapsed_pct", defaults.pace_min_elapsed_pct), "settings.pace_min_elapsed_pct"),
    )


def parse_rules(raw: dict | None, where: str) -> Rules:
    r = raw or {}
    defaults = Rules()
    threshold = r.get("prior_approval_threshold")
    return Rules(
        allowed_categories=tuple(_cat(c) for c in r.get("allowed_categories", ())),
        disallowed_categories=tuple(_cat(c) for c in r.get("disallowed_categories", ())),
        item_caps={_cat(k): _money(v, f"{where}.item_caps.{k}") for k, v in r.get("item_caps", {}).items()},
        prior_approval_threshold=None if threshold is None else _money(threshold, f"{where}.prior_approval_threshold"),
        equipment_threshold=_money(r.get("equipment_threshold", defaults.equipment_threshold), f"{where}.equipment_threshold"),
        approved_expenses=frozenset(str(x).strip() for x in r.get("approved_expenses", ())),
    )


def parse_grant(raw: dict) -> Grant:
    gid = str(raw.get("id", "")).strip()
    if not gid:
        raise InputError("grants.toml: every [[grants]] entry needs an id")
    where = f"grants.toml:{gid}"
    for key in ("funder", "award", "start", "end", "budget"):
        if key not in raw:
            raise InputError(f"{where}: missing {key}")
    start = _date(raw["start"], f"{where}.start")
    end = _date(raw["end"], f"{where}.end")
    if end < start:
        raise InputError(f"{where}: end {end} is before start {start}")
    award = _money(raw["award"], f"{where}.award")
    budget = {_cat(k): _money(v, f"{where}.budget.{k}") for k, v in raw["budget"].items()}
    total = sum(budget.values(), Decimal("0"))
    if total != award:
        raise InputError(f"{where}: budget lines sum to {total}, award is {award}")
    base = str(raw.get("indirect_base", "mtdc")).strip().lower()
    if base not in ("mtdc", "tdc"):
        raise InputError(f"{where}: indirect_base must be 'mtdc' or 'tdc', got {base!r}")
    payment = str(raw.get("payment", "reimbursement")).strip().lower()
    if payment not in ("reimbursement", "advance"):
        raise InputError(f"{where}: payment must be 'reimbursement' or 'advance', got {payment!r}")
    rate = _number(raw.get("indirect_rate_pct", "0"), f"{where}.indirect_rate_pct")
    if rate < 0 or rate > 100:
        raise InputError(f"{where}: indirect_rate_pct {rate} must be between 0 and 100")
    return Grant(
        id=gid,
        funder=str(raw["funder"]),
        name=str(raw.get("name", gid)),
        award=award,
        start=start,
        end=end,
        budget=budget,
        indirect_rate_pct=rate,
        indirect_base=base,
        match_required=_money(raw.get("match_required", "0"), f"{where}.match_required"),
        payment=payment,
        rules=parse_rules(raw.get("rules"), f"{where}.rules"),
    )


def parse_grants_toml(text: str, as_of: date | None = None) -> tuple[Settings, dict[str, Grant]]:
    try:
        data = tomllib.loads(text, parse_float=Decimal)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"grants.toml: {exc}") from exc
    settings = parse_settings(data.get("settings", {}), as_of)
    grants: dict[str, Grant] = {}
    for raw in data.get("grants", []):
        grant = parse_grant(raw)
        if grant.id in grants:
            raise InputError(f"grants.toml: duplicate grant id {grant.id}")
        grants[grant.id] = grant
    if not grants:
        raise InputError("grants.toml: no [[grants]] entries")
    return settings, grants


def _rows(text: str, name: str, required: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in required if c not in header]
    if missing:
        raise InputError(f"{name}: missing column(s) {', '.join(missing)}")
    reader.fieldnames = header
    out = []
    for i, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        out.append((i, {k: (v or "").strip() for k, v in row.items() if k is not None and isinstance(v, str | type(None))}))
    return out


def parse_expenses(text: str) -> list[Expense]:
    out = []
    seen: set[str] = set()
    for row, r in _rows(text, EXPENSES_FILE, EXPENSE_COLUMNS):
        where = f"{EXPENSES_FILE}:{row}"
        if not r["id"]:
            raise InputError(f"{where}: missing id")
        if r["id"] in seen:
            raise InputError(f"{where}: duplicate expense id {r['id']}")
        seen.add(r["id"])
        units = r.get("units", "") or "1"
        if not units.isdigit() or int(units) < 1:
            raise InputError(f"{where}: units must be a whole number of at least 1")
        out.append(Expense(
            row=row,
            id=r["id"],
            date=_date(r["date"], where),
            amount=_money(r["amount"], where),
            vendor=r["vendor"],
            account=r["account"],
            grant_id=r["grant_id"],
            category=_cat(r["category"]),
            description=r["description"],
            units=int(units),
            cost_share=_bool(r.get("cost_share", ""), where),
        ))
    return out


def parse_allocations(text: str) -> list[Allocation]:
    out = []
    for row, r in _rows(text, ALLOCATIONS_FILE, ALLOCATION_COLUMNS):
        where = f"{ALLOCATIONS_FILE}:{row}"
        percent = _number(r["percent"], where)
        if percent <= 0:
            raise InputError(f"{where}: percent must be above zero")
        out.append(Allocation(row=row, expense_id=r["expense_id"], grant_id=r["grant_id"], percent=percent))
    return out


def parse_drawdowns(text: str) -> list[Drawdown]:
    out = []
    for row, r in _rows(text, DRAWDOWNS_FILE, DRAWDOWN_COLUMNS):
        where = f"{DRAWDOWNS_FILE}:{row}"
        out.append(Drawdown(
            row=row,
            id=r["id"],
            date=_date(r["date"], where),
            grant_id=r["grant_id"],
            requested=_money(r["requested"], where),
            received=_money(r["received"] or "0", where),
        ))
    return out


def parse_effort(text: str) -> list[Effort]:
    out = []
    for row, r in _rows(text, EFFORT_FILE, EFFORT_COLUMNS):
        where = f"{EFFORT_FILE}:{row}"
        if not MONTH_RE.match(r["month"]):
            raise InputError(f"{where}: month {r['month']!r} is not YYYY-MM")
        percent = _number(r["percent"], where)
        if percent < 0:
            raise InputError(f"{where}: percent cannot be negative")
        out.append(Effort(
            row=row,
            person=r["person"],
            grant_id=r["grant_id"],
            month=r["month"],
            percent=percent,
            monthly_salary=_money(r["monthly_salary"], where),
        ))
    return out


def default_as_of(expenses: list[Expense], drawdowns: list[Drawdown], grants: dict[str, Grant]) -> date:
    dates = [e.date for e in expenses] + [d.date for d in drawdowns]
    return max(dates) if dates else min(g.start for g in grants.values())


def load_texts(texts: dict[str, str], as_of: date | None = None) -> Dataset:
    """Build a Dataset from file name -> text. Only grants.toml is required."""
    if GRANTS_FILE not in texts:
        raise InputError(f"{GRANTS_FILE} not found")
    settings, grants = parse_grants_toml(texts[GRANTS_FILE], as_of)
    expenses = parse_expenses(texts[EXPENSES_FILE]) if EXPENSES_FILE in texts else []
    allocations = parse_allocations(texts[ALLOCATIONS_FILE]) if ALLOCATIONS_FILE in texts else []
    drawdowns = parse_drawdowns(texts[DRAWDOWNS_FILE]) if DRAWDOWNS_FILE in texts else []
    effort = parse_effort(texts[EFFORT_FILE]) if EFFORT_FILE in texts else []
    if settings.as_of is None:
        settings = Settings(**{**settings.__dict__, "as_of": default_as_of(expenses, drawdowns, grants)})
    return Dataset(settings, grants, expenses, allocations, drawdowns, effort)


def load_dir(path: str | Path, as_of: date | None = None) -> Dataset:
    folder = Path(path)
    if not folder.is_dir():
        raise InputError(f"input folder not found: {folder.name}")
    texts = {}
    for name in (GRANTS_FILE, EXPENSES_FILE, ALLOCATIONS_FILE, DRAWDOWNS_FILE, EFFORT_FILE):
        f = folder / name
        if f.is_file():
            texts[name] = f.read_text(encoding="utf-8")
    return load_texts(texts, as_of)
