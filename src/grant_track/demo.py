"""Deterministic synthetic demo data.

Everything here is invented: the organization, funders, vendors and people.
The same seed always produces byte-identical files (random.Random(int), no built-in
hash seeding, no clock reads). Some problems are planted on purpose so every
flag id fires at least once; see PLANTED below.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .allocation import resolve
from .models import Allocation, Expense
from .money import HUNDRED, ZERO, cents

DEFAULT_SEED = 2026
AS_OF = date(2026, 6, 30)
ORG = "Example Community Org (fictional)"
D = Decimal

ACCOUNTS = {
    "personnel": "5100", "fringe": "5150", "supplies": "5300", "travel": "5400",
    "equipment": "5500", "participant_support": "5600", "contractual": "5700",
    "subaward": "5750", "rent": "5800", "utilities": "5810", "vehicle_ops": "5900",
    "alcohol": "6900",
}

VENDORS = {
    "supplies": ["Cobblestone Office Supply (fictional)", "Paper Lantern Books (fictional)", "Riverside Print Works (fictional)"],
    "travel": ["Tin Roof Travel Desk (fictional)", "Bluebird Bus Charter (fictional)"],
    "participant_support": ["Kettle Hill Catering (fictional)", "Bluebird Bus Charter (fictional)", "Paper Lantern Books (fictional)"],
    "contractual": ["Lamplight Evaluation Group (fictional)", "Saffron Paint Supply (fictional)"],
    "vehicle_ops": ["Northgate Fuel Co-op (fictional)", "Gearbox Garage (fictional)"],
    "food": ["Juniper Grocers Wholesale (fictional)", "Cobblestone Office Supply (fictional)"],
    "art": ["Saffron Paint Supply (fictional)", "Riverside Print Works (fictional)"],
}

DESCRIPTIONS = {
    "supplies": ["Program supplies", "Printing and copies", "Classroom materials", "Workshop kits"],
    "travel": ["Mileage reimbursement", "Site visit travel", "Training travel"],
    "participant_support": ["Participant meals", "Participant bus passes", "Take-home book packs"],
    "contractual": ["Artist fee installment", "Consultant services"],
    "vehicle_ops": ["Van fuel", "Van maintenance"],
    "food": ["Pantry restock", "Fresh produce order", "Shelf-stable food order"],
    "art": ["Mural paint", "Brushes and rollers", "Primer and sealant"],
}

# Each grant: id, funder, name, award, start, end, rate, base, match, payment,
# budget, rules (TOML text), random spend plan [(category, pace factor, count, vendor key)],
# people [(person, monthly salary, percent)].
GRANTS = [
    {
        "id": "G-RIVER", "funder": "Riverbend Imaginary Foundation (fictional)", "name": "Youth Literacy Nights",
        "award": D("240000.00"), "start": date(2025, 7, 1), "end": date(2027, 6, 30),
        "rate": D("10"), "base": "mtdc", "match": D("24000.00"), "payment": "reimbursement",
        "budget": {"personnel": D("120000.00"), "fringe": D("24000.00"), "supplies": D("18000.00"), "travel": D("6000.00"),
                   "equipment": D("12000.00"), "participant_support": D("30000.00"), "contractual": D("8400.00"),
                   "rent": D("3600.00"), "indirect": D("18000.00")},
        "rules": ('disallowed_categories = ["alcohol", "entertainment", "lobbying"]\n'
                  'item_caps = { travel = "1500.00" }\n'
                  'prior_approval_threshold = "10000.00"\n'
                  'equipment_threshold = "5000.00"\n'
                  'approved_expenses = ["{approved}"]\n'),
        "plan": [("supplies", D("0.8"), 28, "supplies"), ("travel", D("0.8"), 6, "travel"),
                 ("participant_support", D("0.6"), 18, "participant_support")],
        "people": [("Staff Member A", D("6000.00"), D("45")), ("Staff Member C", D("5000.00"), D("40"))],
    },
    {
        "id": "G-LANTERN", "funder": "Lantern Street Pretend Trust (fictional)", "name": "Neighborhood Food Pantry",
        "award": D("150000.00"), "start": date(2025, 1, 1), "end": date(2026, 12, 31),
        "rate": D("8"), "base": "tdc", "match": D("0.00"), "payment": "advance",
        "budget": {"personnel": D("70000.00"), "supplies": D("44000.00"), "rent": D("12000.00"), "travel": D("3000.00"),
                   "contractual": D("9888.89"), "indirect": D("11111.11")},
        "rules": ('disallowed_categories = ["alcohol", "entertainment"]\n'
                  'equipment_threshold = "5000.00"\n'),
        "plan": [("supplies", D("0.93"), 46, "food"), ("travel", D("0.9"), 5, "travel"),
                 ("contractual", D("0.9"), 8, "contractual")],
        "people": [("Staff Member B", D("5500.00"), D("35")), ("Staff Member D", D("4000.00"), D("25"))],
    },
    {
        "id": "G-MAPLE", "funder": "Maple Hollow Make-Believe Fund (fictional)", "name": "Senior Ride Share",
        "award": D("90000.00"), "start": date(2026, 1, 1), "end": date(2026, 12, 31),
        "rate": D("15"), "base": "mtdc", "match": D("10000.00"), "payment": "reimbursement",
        "budget": {"personnel": D("40000.00"), "fringe": D("8000.00"), "vehicle_ops": D("24000.00"), "supplies": D("8000.00"),
                   "indirect": D("10000.00")},
        "rules": ('allowed_categories = ["personnel", "fringe", "vehicle_ops", "supplies", "travel"]\n'
                  'equipment_threshold = "5000.00"\n'),
        "plan": [("vehicle_ops", D("0.95"), 18, "vehicle_ops"), ("supplies", D("0.9"), 8, "supplies")],
        "people": [("Staff Member E", D("5000.00"), D("40")), ("Staff Member D", D("4000.00"), D("30"))],
    },
    {
        "id": "G-ORBIT", "funder": "Orbit Placeholder County Program (fictional)", "name": "Workforce Skills Cohort",
        "award": D("300000.00"), "start": date(2025, 10, 1), "end": date(2027, 9, 30),
        "rate": D("12"), "base": "mtdc", "match": D("30000.00"), "payment": "reimbursement",
        "budget": {"personnel": D("110000.00"), "fringe": D("22000.00"), "subaward": D("60000.00"),
                   "participant_support": D("40000.00"), "supplies": D("15000.00"), "travel": D("8000.00"),
                   "equipment": D("15000.00"), "indirect": D("30000.00")},
        "rules": ('disallowed_categories = ["alcohol", "entertainment", "lobbying"]\n'
                  'equipment_threshold = "5000.00"\n'),
        "plan": [("participant_support", D("0.2"), 4, "participant_support"), ("supplies", D("0.25"), 4, "supplies"),
                 ("travel", D("0.25"), 3, "travel")],
        "people": [("Staff Member C", D("5000.00"), D("30")), ("Staff Member F", D("6500.00"), D("25"))],
    },
    {
        "id": "G-SPARROW", "funder": "Sparrow Sample Arts Council (fictional)", "name": "Community Mural Project",
        "award": D("40000.00"), "start": date(2025, 9, 1), "end": date(2026, 8, 31),
        "rate": D("5"), "base": "tdc", "match": D("0.00"), "payment": "advance",
        "budget": {"personnel": D("18000.00"), "supplies": D("6000.00"), "contractual": D("12000.00"),
                   "travel": D("2095.24"), "indirect": D("1904.76")},
        "rules": ('disallowed_categories = ["alcohol", "entertainment"]\n'
                  'equipment_threshold = "5000.00"\n'),
        "plan": [("supplies", D("2.3"), 16, "art"), ("contractual", D("1.0"), 5, "contractual"),
                 ("travel", D("1.0"), 3, "travel")],
        "people": [("Staff Member B", D("5500.00"), D("20")), ("Staff Member A", D("6000.00"), D("7"))],
    },
]

PLANTED = {
    "GT001": "G-MAPLE brochure printing dated before the period starts",
    "GT002": "G-LANTERN volunteer appreciation wine (alcohol)",
    "GT003": "G-SPARROW supplies far over its line",
    "GT004": "G-ORBIT single 7,200.00 equipment item with no approval",
    "GT005": "G-MAPLE match far behind pro-rata",
    "GT006": "Staff Member C at 110% in 2026-03",
    "GT007": "one unassigned expense, one split over 100%, one under 100%",
    "GT008": "G-MAPLE drawdown request ahead of costs",
    "GT009": "G-ORBIT projected under-spend, G-SPARROW projected over-spend",
    "GT010": "duplicate supplies receipt on G-RIVER",
    "GT011": "G-RIVER airfare over the travel per-item cap",
    "GT012": "G-RIVER evaluation contract over the prior-approval threshold",
    "GT013": "expense charged to a grant id that does not exist",
}


@dataclass
class Row:
    date: date
    amount: Decimal
    vendor: str
    grant_id: str
    category: str
    description: str
    units: int = 1
    cost_share: bool = False
    key: str = ""


def _month_ends(start: date, end: date) -> list[date]:
    out = []
    y, m = start.year, start.month
    while True:
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        last = nxt - timedelta(days=1)
        if last > end:
            break
        if last >= start:
            out.append(last)
        y, m = nxt.year, nxt.month
    return out


def _split_total(rng: random.Random, total: Decimal, n: int) -> list[Decimal]:
    weights = [rng.randint(60, 140) for _ in range(n)]
    s = sum(weights)
    parts = [cents(total * w / s) for w in weights[:-1]]
    parts.append(total - sum(parts, ZERO))
    return parts


def _rand_date(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def _rows(rng: random.Random) -> list[Row]:
    rows: list[Row] = []
    for g in GRANTS:
        last = min(g["end"], AS_OF)
        elapsed = Decimal((last - g["start"]).days + 1) / Decimal((g["end"] - g["start"]).days + 1)
        for month_end in _month_ends(g["start"], last):
            pay = sum((cents(sal * p / HUNDRED) for _, sal, p in g["people"]), ZERO)
            if g["id"] == "G-ORBIT" and month_end == date(2026, 3, 31):
                pay += D("2000.00")  # Staff Member C at 70% this month
            rows.append(Row(month_end, pay, "Payroll run (internal)", g["id"], "personnel", f"Payroll {month_end:%Y-%m}, {g['name']}"))
            if "fringe" in g["budget"]:
                rows.append(Row(month_end, cents(pay * D("0.20")), "Benefits provider (fictional)", g["id"], "fringe", f"Fringe 20% {month_end:%Y-%m}"))
        for cat, factor, n, vkey in g["plan"]:
            total = cents(g["budget"][cat] * elapsed * factor)
            for amount in _split_total(rng, total, n):
                rows.append(Row(_rand_date(rng, g["start"], last), amount, rng.choice(VENDORS[vkey]), g["id"], cat,
                                rng.choice(DESCRIPTIONS.get(vkey, DESCRIPTIONS[cat]))))
    # Shared rent: G-LANTERN alone before G-RIVER starts, then a 75/25 split.
    for m in range(1, 19):
        y, mo = 2025 + (m - 1) // 12, (m - 1) % 12 + 1
        day = date(y, mo, 1)
        if day < date(2025, 7, 1):
            rows.append(Row(day, D("600.00"), "Oak Plaza Leasing (fictional)", "G-LANTERN", "rent", f"Rent {day:%Y-%m}"))
        else:
            rows.append(Row(day, D("800.00"), "Oak Plaza Leasing (fictional)", "split", "rent", f"Shared rent {day:%Y-%m}", key=f"rent-{day:%Y-%m}"))
    # Equipment, subawards, contracts.
    rows += [
        Row(date(2025, 11, 12), D("6500.00"), "Gadget Barn Electronics (fictional)", "G-RIVER", "equipment", "Book scanner (prior approval on file)", key="approved"),
        Row(date(2026, 2, 10), D("7200.00"), "Gadget Barn Electronics (fictional)", "G-ORBIT", "equipment", "Training display cart"),
        Row(date(2026, 4, 22), D("4600.00"), "Gadget Barn Electronics (fictional)", "G-ORBIT", "equipment", "Four training laptops", units=4),
        Row(date(2025, 12, 15), D("10000.00"), "Partner Org A (fictional)", "G-ORBIT", "subaward", "Subaward invoice 1"),
        Row(date(2026, 3, 15), D("10000.00"), "Partner Org A (fictional)", "G-ORBIT", "subaward", "Subaward invoice 2"),
        Row(date(2026, 6, 15), D("7500.00"), "Partner Org A (fictional)", "G-ORBIT", "subaward", "Subaward invoice 3"),
        Row(date(2026, 5, 20), D("3000.00"), "Partner Org B (fictional)", "G-ORBIT", "subaward", "Subaward invoice 1"),
        Row(date(2026, 1, 1), D("265.40"), "Riverside Print Works (fictional)", "G-MAPLE", "supplies", "Rider sign-up cards (first day of period)"),
    ]
    # Cost share (match) entries.
    for i, (d, amt) in enumerate([(date(2025, 9, 30), "2400.00"), (date(2025, 12, 31), "2600.00"), (date(2026, 2, 28), "2450.00"),
                                  (date(2026, 4, 30), "2550.00"), (date(2026, 6, 30), "2500.00")]):
        rows.append(Row(d, D(amt), "In-kind volunteer tutors (fictional)", "G-RIVER", "personnel", f"Volunteer tutoring hours, batch {i + 1}", cost_share=True))
    for i, (d, amt) in enumerate([(date(2025, 12, 31), "2600.00"), (date(2026, 2, 27), "2700.00"), (date(2026, 4, 30), "2800.00"), (date(2026, 6, 30), "2900.00")]):
        rows.append(Row(d, D(amt), "In-kind trainer hours (fictional)", "G-ORBIT", "personnel", f"Donated trainer time, batch {i + 1}", cost_share=True))
    rows.append(Row(date(2026, 3, 31), D("1200.00"), "In-kind volunteer drivers (fictional)", "G-MAPLE", "personnel", "Volunteer driver hours", cost_share=True))
    # Planted problems.
    rows += [
        Row(date(2025, 12, 15), D("412.30"), "Riverside Print Works (fictional)", "G-MAPLE", "supplies", "Brochure printing before award start"),
        Row(date(2026, 2, 14), D("186.40"), "Juniper Grocers Wholesale (fictional)", "G-LANTERN", "alcohol", "Volunteer appreciation wine"),
        Row(date(2026, 2, 3), D("248.19"), "Paper Lantern Books (fictional)", "G-RIVER", "supplies", "Reading circle books"),
        Row(date(2026, 2, 3), D("248.19"), "Paper Lantern Books (fictional)", "G-RIVER", "supplies", "Reading circle books (receipt entered twice)"),
        Row(date(2026, 3, 9), D("1875.00"), "Tin Roof Travel Desk (fictional)", "G-RIVER", "travel", "Conference airfare and lodging"),
        Row(date(2026, 5, 4), D("10400.00"), "Lamplight Evaluation Group (fictional)", "G-RIVER", "contractual", "Evaluation consultant, phase 1"),
        Row(date(2026, 4, 18), D("245.00"), "Cobblestone Office Supply (fictional)", "unassigned", "supplies", "Printer toner, grant not chosen yet"),
        Row(date(2026, 5, 12), D("310.00"), "Harbor Light Utilities (fictional)", "split", "utilities", "Shared utilities", key="utilities"),
        Row(date(2026, 5, 28), D("520.00"), "Cobblestone Office Supply (fictional)", "G-COMET", "supplies", "Charged to a mistyped grant id"),
    ]
    return rows


def generate(seed: int = DEFAULT_SEED) -> dict[str, str]:
    """Return file name -> text for the demo input folder."""
    rng = random.Random(seed)
    rows = sorted(_rows(rng), key=lambda r: (r.date, r.grant_id, r.category, r.amount, r.description))
    expenses = []
    keys: dict[str, str] = {}
    for i, r in enumerate(rows, start=1):
        eid = f"E{i:04d}"
        if r.key:
            keys[r.key] = eid
        expenses.append(Expense(i + 1, eid, r.date, r.amount, r.vendor, ACCOUNTS.get(r.category, "5990"), r.grant_id,
                                r.category, r.description, r.units, r.cost_share))
    allocations = []
    for k, eid in sorted(keys.items()):
        if k.startswith("rent-"):
            river = D("40") if k == "rent-2026-04" else D("25")
            allocations += [(eid, "G-LANTERN", D("75")), (eid, "G-RIVER", river)]
    allocations += [(keys["utilities"], "G-LANTERN", D("50")), (keys["utilities"], "G-RIVER", D("30"))]
    allocations.sort(key=lambda a: (a[0], a[1]))
    alloc_objs = [Allocation(i + 2, e, g, p) for i, (e, g, p) in enumerate(allocations)]
    return {
        "grants.toml": _grants_toml(keys["approved"]),
        "expenses.csv": _expenses_csv(expenses),
        "allocations.csv": "expense_id,grant_id,percent\n" + "".join(f"{e},{g},{p}\n" for e, g, p in allocations),
        "drawdowns.csv": _drawdowns_csv(expenses, alloc_objs),
        "effort.csv": _effort_csv(),
    }


def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _grants_toml(approved: str) -> str:
    lines = [
        "# Synthetic demo data. Organization, funders, vendors and people are fictional.",
        "[settings]",
        f"org_name = {_q(ORG)}",
        f"as_of = {AS_OF.isoformat()}",
        'rebudget_tolerance_pct = "10"',
        'mtdc_excluded_categories = ["equipment", "participant_support", "rent"]',
        'subaward_category = "subaward"',
        'subaward_mtdc_cap = "25000.00"',
        'pace_tolerance_pct = "15"',
        'pace_min_elapsed_pct = "15"',
        "",
    ]
    for g in GRANTS:
        lines += [
            "[[grants]]",
            f"id = {_q(g['id'])}",
            f"funder = {_q(g['funder'])}",
            f"name = {_q(g['name'])}",
            f'award = "{g["award"]}"',
            f"start = {g['start'].isoformat()}",
            f"end = {g['end'].isoformat()}",
            f'indirect_rate_pct = "{g["rate"]}"',
            f"indirect_base = {_q(g['base'])}",
            f'match_required = "{g["match"]}"',
            f"payment = {_q(g['payment'])}",
            "",
            "[grants.budget]",
            *(f'{k} = "{v}"' for k, v in g["budget"].items()),
            "",
            "[grants.rules]",
            g["rules"].replace("{approved}", approved).rstrip("\n"),
            "",
        ]
    return "\n".join(lines)


def _csv_field(s: str) -> str:
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n') else s


def _expenses_csv(expenses: list[Expense]) -> str:
    out = ["id,date,amount,vendor,account,grant_id,category,description,units,cost_share"]
    for e in expenses:
        out.append(",".join([e.id, e.date.isoformat(), str(e.amount), _csv_field(e.vendor), e.account, e.grant_id, e.category,
                             _csv_field(e.description), str(e.units), "true" if e.cost_share else "false"]))
    return "\n".join(out) + "\n"


def _drawdowns_csv(expenses: list[Expense], allocations: list[Allocation]) -> str:
    charges, _ = resolve(expenses, allocations)
    rows = []
    quarter_ends = [date(2025, 9, 30), date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30)]
    for g in GRANTS:
        gid = g["id"]
        if g["payment"] != "reimbursement" or gid == "G-MAPLE":
            continue
        drawn = ZERO
        for qe in quarter_ends:
            if qe < g["start"] or qe > AS_OF:
                continue
            direct = sum((c.amount for c in charges if c.grant_id == gid and not c.expense.cost_share and c.expense.date <= qe), ZERO)
            target = cents(direct * D("0.9"))
            req = target - drawn
            if req <= 0:
                continue
            drawn = target
            received = "" if qe == date(2026, 6, 30) else str(req)
            rows.append((qe, gid, req, received))
    rows.append((date(2026, 3, 31), "G-MAPLE", D("30000.00"), "30000.00"))
    rows += [
        (date(2025, 1, 6), "G-LANTERN", D("40000.00"), "40000.00"),
        (date(2025, 7, 7), "G-LANTERN", D("40000.00"), "40000.00"),
        (date(2026, 1, 5), "G-LANTERN", D("35000.00"), "35000.00"),
        (date(2025, 9, 2), "G-SPARROW", D("20000.00"), "20000.00"),
        (date(2026, 3, 2), "G-SPARROW", D("15000.00"), "15000.00"),
    ]
    rows.sort(key=lambda r: (r[0], r[1]))
    out = ["id,date,grant_id,requested,received"]
    for i, (d, gid, req, rec) in enumerate(rows, start=1):
        out.append(f"D{i:03d},{d.isoformat()},{gid},{req},{rec}")
    return "\n".join(out) + "\n"


def _effort_csv() -> str:
    out = ["person,grant_id,month,percent,monthly_salary"]
    rows = []
    for g in GRANTS:
        for month_end in _month_ends(g["start"], min(g["end"], AS_OF)):
            for person, salary, p in g["people"]:
                if g["id"] == "G-ORBIT" and person == "Staff Member C" and month_end == date(2026, 3, 31):
                    p = D("70")
                rows.append((person, g["id"], f"{month_end:%Y-%m}", p, salary))
    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    out += [f"{person},{gid},{month},{p},{salary}" for person, gid, month, p, salary in rows]
    return "\n".join(out) + "\n"
