# grant-track

Grant and restricted-fund tracker for small nonprofits. Point it at a folder of CSV and TOML files and it reports budget vs actual per grant, indirect costs on a modified total direct cost (MTDC) or total direct cost (TDC) base, match (cost share), drawdown position, a linear spend projection, and a list of compliance flags with the exact row and the math behind each one.

Standard library only at runtime. Money is `decimal.Decimal` from input to output; floats are rejected.

## Why

Small organizations often track restricted grants in a spreadsheet per funder. The common problems are the same everywhere: a receipt dated a week before the award started, a shared cost split 60/50, a staff member charged at 110% effort across two grants, a reimbursement request that runs ahead of the costs behind it, or a grant that will end with a third of the money unspent. `grant-track` checks for those on every run and says which row caused each flag.

![Overview tab, light theme](docs/overview-light.png)

![Flags tab, dark theme](docs/flags-dark.png)

## Quickstart

```
pip install -e .
grant-track demo demo-out                    # writes demo-out/input and demo-out/output
grant-track report demo-out/input            # text report to stdout
grant-track report demo-out/input --out out  # every format into out/
grant-track check demo-out/input             # flags only; exit 1 if any high-severity flag
grant-track project demo-out/input --grant G-ORBIT
```

Every subcommand that reads input takes `--as-of YYYY-MM-DD`. Without it the tool uses `settings.as_of` from `grants.toml`, then the latest dated row. `check` takes `--format text|json|csv` and `--grant ID` (repeatable). `report` takes `--format text|json|html|csv` or `--out DIR`. Exit codes: 0 ok, 1 high-severity flag (`check` only), 2 input error (with `file:line`).

The committed demo is in `examples/demo/` (input and output) and the HTML report is `docs/example-report.html`. A test regenerates both and compares them byte for byte.

## Input formats

One folder. Only `grants.toml` is required.

### grants.toml

```toml
[settings]
org_name = "Example Community Org (fictional)"
as_of = 2026-06-30
rebudget_tolerance_pct = "10"          # GT003: overage allowed per line, as % of total award
mtdc_excluded_categories = ["equipment", "participant_support", "rent"]
subaward_category = "subaward"
subaward_mtdc_cap = "25000.00"         # per subaward, cumulative
pace_tolerance_pct = "15"              # GT005 and GT009
pace_min_elapsed_pct = "15"            # no pace or match judgments before this

[[grants]]
id = "G-RIVER"
funder = "Riverbend Imaginary Foundation (fictional)"
name = "Youth Literacy Nights"
award = "240000.00"
start = 2025-07-01
end = 2027-06-30                       # both ends inclusive
indirect_rate_pct = "10"
indirect_base = "mtdc"                 # or "tdc"
match_required = "24000.00"
payment = "reimbursement"              # or "advance"

[grants.budget]                        # lines must add up to the award
personnel = "120000.00"
indirect = "18000.00"
# ...

[grants.rules]
allowed_categories = []                # empty = anything not disallowed
disallowed_categories = ["alcohol", "entertainment", "lobbying"]
item_caps = { travel = "1500.00" }     # per unit, on the amount charged to this grant
prior_approval_threshold = "10000.00"
equipment_threshold = "5000.00"        # per unit
approved_expenses = ["E0098"]          # expense ids with prior approval on file
```

Write amounts as strings or integers. TOML floats are read straight into Decimal, never through binary floating point.

### CSV files

| File | Columns | Notes |
|---|---|---|
| `expenses.csv` | `id, date, amount, vendor, account, grant_id, category, description` + optional `units, cost_share` | `grant_id` blank or `unassigned` = not charged; `split` = use allocations. `cost_share=true` counts toward match, not spending. `units` (default 1) sets per-unit cost for the equipment threshold and item caps. |
| `allocations.csv` | `expense_id, grant_id, percent` | Splits one expense across grants. Rows apply in file order up to 100%. |
| `drawdowns.csv` | `id, date, grant_id, requested, received` | Blank `received` = still pending. |
| `effort.csv` | `person, grant_id, month (YYYY-MM), percent, monthly_salary` | Used for GT006 and the effort-implied salary line. Not added to actuals. |

Line numbers in flags count the header as line 1, so `expenses.csv:2` is the first data row.

## How the numbers are computed

- **Rounding.** Half-up to the cent (0.005 goes away from zero), applied only at: each split share, the indirect total per grant (on the whole base, not per expense), the match expected to date, and the projected total. Percentages are rounded half-up to one decimal place.
- **Allocation.** Each share is `amount x percent / 100`. When the splits reach exactly 100%, the last share takes the remainder so the shares add back to the expense to the cent. Splits past 100% are dropped, so no expense is ever charged more than its amount. Anything other than 100% is flagged (GT007).
- **Indirect.** TDC base is every direct, award-funded charge. MTDC base is TDC minus the configured excluded categories and minus the part of each subaward's cumulative charges above the cap (subaward identified by vendor within the grant). Indirect is `base x rate`. Indirect is shown as its own row in budget vs actual and is part of "expended".
- **Period.** Both start and end dates are inclusive. Elapsed days run from the start through the as-of date, clamped to the period. Expenses dated after the as-of date are left out of actuals. Expenses outside the period are flagged (GT001) but still counted, so the totals match the books until someone moves them.
- **Burn ratio.** Share of award spent divided by share of period elapsed. 1.00 means on pace.
- **Drawdown position.** Reimbursement grants: expended minus received = receivable (negative means drawn ahead of costs). Advance grants: received minus expended = cash on hand (negative means a receivable).
- **Projection.** Linear: `spent x total_days / elapsed_days`.

### About the default thresholds

The $5,000 per-unit equipment threshold and the $25,000 per-subaward MTDC cutoff are **illustrative defaults**, not a statement of any current rule. Funder and regulatory thresholds change over time and differ between funders, so both are settings: `equipment_threshold` per grant and `subaward_mtdc_cap` (plus `mtdc_excluded_categories`) in `[settings]`. Set them from your award documents.

## Compliance flags

| Id | Severity | Fires when |
|---|---|---|
| GT001 | high | A charge is dated before the grant start or after its end (inclusive dates) |
| GT002 | high | Category is on the disallowed list, or an allowed list exists and the category is not on it |
| GT003 | medium | A budget line's actual exceeds its budget by more than the rebudget tolerance (% of total award) |
| GT004 | high | Equipment unit cost (amount / units) is at or over the grant's equipment threshold with no approval on file |
| GT005 | medium / high | Match recorded is below the pro-rata floor during the period (medium) or below the requirement once the period has ended (high) |
| GT006 | high | One person's effort across grants in a month is over 100% |
| GT007 | low / medium / high | Unassigned expense (low), split rows under 100% (medium), split rows over 100% (high) |
| GT008 | high | On a reimbursement grant, cumulative requested drawdowns exceed costs incurred through that drawdown's date |
| GT009 | medium | Linear projection falls below award x (1 - pace tolerance), or above the award |
| GT010 | medium | Same date, amount and vendor (vendor compared case- and space-insensitively) as an earlier row |
| GT011 | medium | Per-unit amount charged is over the category's item cap |
| GT012 | medium | Amount charged is at or over the prior-approval threshold with no approval on file |
| GT013 | high | Expense, split row, drawdown or effort row names a grant or expense that does not exist |

Flags are prompts to look at something, not findings.

## Hand-worked examples

Each number below is worked by hand here and asserted against the engine in `tests/test_readme.py`.

**1. Indirect on an MTDC base.** Grant with a 10% rate. Direct charges: personnel $30,000.00, supplies $5,000.00, equipment $8,000.00, rent $2,000.00, one subaward of $40,000.00.

- TDC = 30,000 + 5,000 + 8,000 + 2,000 + 40,000 = **$85,000.00**
- Exclusions: equipment 8,000 + rent 2,000 + subaward above the $25,000 cap (40,000 - 25,000 = 15,000) = 25,000
- MTDC base = 85,000 - 25,000 = $60,000.00, indirect = 60,000 x 10% = **$6,000.00**
- The same charges on a TDC base: 85,000 x 10% = **$8,500.00**

**2. Splitting $1,000.01 across three grants at 50 / 30 / 20.**

- 1,000.01 x 50% = 500.005, half-up to **$500.01**
- 1,000.01 x 30% = 300.003, to **$300.00**
- Last share takes the remainder: 1,000.01 - 500.01 - 300.00 = **$200.00** (20% would also give 200.002, to 200.00)

**3. Projection.** Award $120,000.00, period 2026-01-01 to 2026-12-31 (365 days), as of 2026-06-30 (181 days elapsed, both ends counted), $50,000.00 spent.

- Projected = 50,000 x 365 / 181 = 100,828.729..., half-up to **$100,828.73**
- Award minus projected = **$19,171.27** (16.0% of award). The projection is below the floor of 120,000 x 85% = $102,000.00, so GT009 fires.

**4. Match pace.** Required match $10,000.00 on the same 365-day period, as of day 181: expected to date = 10,000 x 181 / 365 = 4,958.904..., to **$4,958.90**. The floor after the 15% tolerance is 4,958.90 x 85% = 4,215.065, to **$4,215.07**.

## Sample output

From the committed demo (`examples/demo/output/projection.txt`):

<!-- sample:projection.txt -->
```
Grant            Award        Spent     Days    Projected  Award - projected
---------  -----------  -----------  -------  -----------  -----------------
G-RIVER    $240,000.00  $117,058.82  365/730  $234,117.64          $5,882.36
G-LANTERN  $150,000.00  $111,319.36  546/730  $148,833.58          $1,166.42
G-MAPLE     $90,000.00   $44,383.57  181/365   $89,502.78            $497.22
G-ORBIT    $300,000.00   $91,548.17  273/730  $244,799.14         $55,200.86
G-SPARROW   $40,000.00   $40,274.71  303/365   $48,515.74         -$8,515.74
```

The indirect block for one demo grant (`examples/demo/output/report.txt`), showing a subaward crossing the cap:

<!-- sample:report.txt -->
```
Indirect (MTDC base, rate 12%):
  Total direct costs (TDC)                                               $83,592.13
  less excluded 'equipment'                                             -$11,800.00
  less excluded 'participant_support'                                    -$2,991.78
  less subaward over cap: Partner Org A (fictional) (total $27,500.00)   -$2,500.00
  MTDC base                                                              $66,300.35
  Indirect = $66,300.35 x 12% = $7,956.04 (half-up to cents)
```

The first lines of `grant-track check examples/demo/input`:

<!-- sample:flags.txt -->
```
Flags: 16 (high 7, medium 8, low 1)
GT001 high   G-MAPLE    expenses.csv:121     E0120 dated 2025-12-15 is before start of period 2026-01-01 to 2026-12-31 (inclusive)
GT002 high   G-LANTERN  expenses.csv:175     E0174 category 'alcohol' is on the disallowed list ($186.40 charged)
```

## The demo data

`grant-track demo` builds "Example Community Org (fictional)" with five fictional grants (two advance-paid, three reimbursement; MTDC and TDC bases), about 300 expenses, shared rent split across two grants, drawdowns and monthly effort. It uses `random.Random(2026)` and no clock, so the output is identical on every run and platform. Some problems are planted so every flag id fires at least once (see `PLANTED` in `src/grant_track/demo.py`). All organization, funder, vendor and person names are invented.

## Development

```
pip install -e . pytest ruff
python -m pytest
ruff check .
```

The HTML report is one self-contained file: inline CSS and a small inline script, no CDN, fonts or images. `#theme=dark` or `#theme=light` and `#tab=flags` in the URL pick the theme and tab. Without JavaScript every section shows on one page.

## Honest limits

- The demo is synthetic data. The organization, funders, vendors and people are fictional.
- This is not accounting, legal, tax or audit advice, and it does not determine compliance with any regulation, funder agreement or policy. Flags are prompts for a person to review.
- Not affiliated with any grant management vendor or any funder.
- Not a system of record. It reads exports and computes from them; it does not store, post or reconcile anything. Your accounting system and award documents remain the source of truth.
- Thresholds and exclusions are configurable defaults. Rules change over time and vary by funder; set them from your own award terms.
- Projections are straight-line. Seasonal programs, one-time purchases and late invoices will make them wrong in predictable ways.
- One currency, no multi-year budget periods within a grant, no carryover, no program income, no fringe or indirect rate changes mid-award.

## Related projects

- [budget-var](https://github.com/chasebuilds/budget-var): budget vs actual variance analysis

## License

MIT. See [LICENSE](LICENSE). Repository: https://github.com/chasebuilds/grant-track
