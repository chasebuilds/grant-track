"""The README's hand-worked numbers and sample output must match the engine."""

import re
from datetime import date
from decimal import Decimal

import pytest
from conftest import ROOT, build, expense, grant

from grant_track.allocation import resolve
from grant_track.engine import compute
from grant_track.flags import CATALOG, check

README = (ROOT / "README.md").read_text(encoding="utf-8")
D = Decimal

ALLOWED_URL_PREFIXES = ("https://github.com/chasebuilds/",)
# Pages actually fetched while writing this project and cited in the README. Empty on purpose:
# the regulation page could not be fetched, so the README cites no external page.
ALLOWED_URLS: set[str] = set()


def mtdc_example(base):
    budget = {"personnel": "30000.00", "supplies": "5000.00", "equipment": "8000.00", "rent": "2000.00",
              "subaward": "40000.00", "participant_support": "5000.00", "indirect": "10000.00"}
    rows = [expense(1, category="personnel", amount="30000.00"), expense(2, category="supplies", amount="5000.00"),
            expense(3, category="equipment", amount="8000.00"), expense(4, category="rent", amount="2000.00"),
            expense(5, category="subaward", amount="40000.00")]
    return compute(build(grants=[grant(indirect_base=base, budget=budget)], expenses=rows)).grants["G1"].indirect


def test_example_1_mtdc():
    i = mtdc_example("mtdc")
    assert (i.tdc, i.base, i.amount) == (D("85000.00"), D("60000.00"), D("6000.00"))
    for s in ("**$85,000.00**", "$60,000.00", "**$6,000.00**"):
        assert s in README


def test_example_1_tdc():
    assert mtdc_example("tdc").amount == D("8500.00")
    assert "**$8,500.00**" in README


def test_example_2_split():
    ds = build(grants=[grant(), grant(id="G2"), grant(id="G3")], expenses=[expense(1, amount="1000.01", grant_id="split")],
               allocations=[{"expense_id": "E1", "grant_id": g, "percent": p} for g, p in (("G1", "50"), ("G2", "30"), ("G3", "20"))])
    charges, _ = resolve(ds.expenses, ds.allocations)
    assert [c.amount for c in charges] == [D("500.01"), D("300.00"), D("200.00")]
    for s in ("**$500.01**", "**$300.00**", "**$200.00**"):
        assert s in README


def test_example_3_projection():
    g = grant(award="120000.00", budget={"personnel": "120000.00"}, indirect_rate_pct="0")
    res = compute(build(as_of=date(2026, 6, 30), grants=[g], expenses=[expense(1, category="personnel", amount="50000.00")]))
    p = res.grants["G1"].projection
    assert p.elapsed_days == 181 and p.projected == D("100828.73") and p.projected_variance == D("19171.27")
    assert "GT009" in {f.id for f in check(res)}
    for s in ("**$100,828.73**", "**$19,171.27**", "$102,000.00", "181 days elapsed"):
        assert s in README


def test_example_4_match():
    res = compute(build(as_of=date(2026, 6, 30), grants=[grant(match_required="10000.00")]))
    assert res.grants["G1"].match.expected_to_date == D("4958.90")
    assert "**$4,958.90**" in README and "**$4,215.07**" in README
    floor_flag = [f for f in check(res) if f.id == "GT005"][0]
    assert "$4,215.07" in floor_flag.message


SAMPLES = re.findall(r"<!-- sample:([\w.]+) -->\n```\n(.*?)```", README, re.S)


def test_samples_found():
    assert {name for name, _ in SAMPLES} == {"projection.txt", "report.txt", "flags.txt"}


@pytest.mark.parametrize(("name", "block"), SAMPLES)
def test_sample_output_matches_real_output(name, block):
    real = (ROOT / "examples" / "demo" / "output" / name).read_text(encoding="utf-8")
    assert block in real


def test_every_flag_documented():
    for fid in CATALOG:
        assert f"| {fid} |" in README


def test_honest_limits_section():
    section = README.split("## Honest limits", 1)[1].split("\n## ", 1)[0]
    for needle in ("synthetic data", "not accounting, legal, tax or audit advice", "Not affiliated with any grant management vendor or any funder",
                   "Not a system of record"):
        assert needle.lower() in section.lower()


def test_structure():
    assert README.startswith("# grant-track\n")
    assert "## Quickstart" in README and "## License" in README
    assert "docs/overview-light.png" in README and "docs/flags-dark.png" in README
    assert (ROOT / "docs" / "overview-light.png").stat().st_size > 10_000
    assert (ROOT / "docs" / "flags-dark.png").stat().st_size > 10_000


def test_no_compliance_claims():
    low = README.lower()
    assert "2 cfr" not in low and "uniform guidance" not in low
    assert "compliant with" not in low and "ensures compliance" not in low
    assert "illustrative defaults" in low


def test_readme_urls_allowlisted():
    urls = re.findall(r"https?://[^\s)\]>\"'`]+", README)
    for url in urls:
        assert url in ALLOWED_URLS or url.startswith(ALLOWED_URL_PREFIXES), url
