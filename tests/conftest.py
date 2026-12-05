"""Shared builders: tests describe small datasets as dicts, not files."""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

import pytest

from grant_track.engine import compute
from grant_track.flags import check
from grant_track.loader import load_texts

ROOT = Path(__file__).resolve().parent.parent


def _toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list | tuple):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(x)}" for k, x in v.items()) + " }"
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def grant(**kw) -> dict:
    g = {
        "id": "G1",
        "funder": "Test Funder (fictional)",
        "name": "Test grant",
        "award": "100000.00",
        "start": date(2026, 1, 1),
        "end": date(2026, 12, 31),
        "indirect_rate_pct": "10",
        "indirect_base": "mtdc",
        "match_required": "0",
        "payment": "reimbursement",
        "budget": {"personnel": "50000.00", "supplies": "20000.00", "equipment": "20000.00", "indirect": "10000.00"},
        "rules": {},
    }
    g.update(kw)
    return g


def grants_toml(grants: list[dict], settings: dict | None = None) -> str:
    lines = []
    if settings:
        lines.append("[settings]")
        lines += [f"{k} = {_toml_value(v)}" for k, v in settings.items()]
        lines.append("")
    for g in grants:
        lines.append("[[grants]]")
        for k, v in g.items():
            if k in ("budget", "rules"):
                continue
            lines.append(f"{k} = {_toml_value(v)}")
        lines.append("[grants.budget]")
        lines += [f"{k} = {_toml_value(v)}" for k, v in g["budget"].items()]
        lines.append("[grants.rules]")
        lines += [f"{k} = {_toml_value(v)}" for k, v in g.get("rules", {}).items()]
        lines.append("")
    return "\n".join(lines)


def _csv(header: list[str], rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in header})
    return buf.getvalue()


def expense(n: int = 1, **kw) -> dict:
    e = {
        "id": f"E{n}",
        "date": "2026-03-01",
        "amount": "100.00",
        "vendor": f"Vendor {n}",
        "account": "5000",
        "grant_id": "G1",
        "category": "supplies",
        "description": "test",
        "units": "1",
        "cost_share": "false",
    }
    e.update({k: str(v) for k, v in kw.items()})
    return e


EXPENSE_HEADER = ["id", "date", "amount", "vendor", "account", "grant_id", "category", "description", "units", "cost_share"]


def texts(grants=None, expenses=(), allocations=(), drawdowns=(), effort=(), settings=None) -> dict[str, str]:
    t = {"grants.toml": grants_toml(grants or [grant()], settings)}
    if expenses:
        t["expenses.csv"] = _csv(EXPENSE_HEADER, list(expenses))
    if allocations:
        t["allocations.csv"] = _csv(["expense_id", "grant_id", "percent"], list(allocations))
    if drawdowns:
        t["drawdowns.csv"] = _csv(["id", "date", "grant_id", "requested", "received"], list(drawdowns))
    if effort:
        t["effort.csv"] = _csv(["person", "grant_id", "month", "percent", "monthly_salary"], list(effort))
    return t


def build(as_of: date | None = date(2026, 6, 30), **kw):
    return load_texts(texts(**kw), as_of)


def run(as_of: date | None = date(2026, 6, 30), **kw):
    results = compute(build(as_of, **kw))
    return results, check(results)


def ids(flags) -> list[str]:
    return [f.id for f in flags]


@pytest.fixture
def root() -> Path:
    return ROOT
