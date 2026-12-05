import csv
import io
import json
import re
from datetime import date

from conftest import expense, grant, run

from grant_track.html_report import html_report
from grant_track.reports import (
    bva_csv,
    flags_csv,
    flags_text,
    json_report,
    projection_text,
    text_report,
)


def sample():
    g = grant(match_required="5000.00", rules={"disallowed_categories": ["alcohol"]})
    return run(grants=[g], expenses=[expense(1, amount="1000.00"), expense(2, category="alcohol", amount="20.00"),
                                     expense(3, category="subaward", amount="30000.00", vendor="Partner <Q>")],
               drawdowns=[{"id": "D1", "date": "2026-04-01", "grant_id": "G1", "requested": "500", "received": "500"}])


def test_text_report_sections():
    res, flags = sample()
    t = text_report(res, flags)
    assert t.startswith("grant-track report: Example Community Org (fictional)")
    for needle in ("== G1: Test grant", "Category", "TOTAL", "Indirect (MTDC base, rate 10%):", "Match:", "Drawdowns:",
                   "Projection:", "Flags:", "Not accounting, legal, tax or audit advice"):
        assert needle in t


def test_text_report_shows_subaward_exclusion():
    res, flags = sample()
    assert "less subaward over cap: Partner <Q>" in text_report(res, flags)


def test_text_unbudgeted_shows_na():
    res, flags = sample()
    line = [ln for ln in text_report(res, flags).splitlines() if ln.startswith("alcohol")][0]
    assert line.endswith("n/a")


def test_text_total_matches_engine():
    res, flags = sample()
    r = res.grants["G1"]
    total = [ln for ln in text_report(res, flags).splitlines() if ln.startswith("TOTAL")][0]
    assert f"${r.expended:,.2f}" in total


def test_bva_csv_rows_parse_and_total():
    res, _ = sample()
    rows = list(csv.DictReader(io.StringIO(bva_csv(res))))
    assert rows[-1]["category"] == "TOTAL"
    assert rows[-1]["actual"] == str(res.grants["G1"].expended)
    alcohol = [r for r in rows if r["category"] == "alcohol"][0]
    assert alcohol["pct_used"] == ""


def test_flags_csv_has_one_row_per_flag():
    res, flags = sample()
    rows = list(csv.DictReader(io.StringIO(flags_csv(flags))))
    assert len(rows) == len(flags)
    assert set(rows[0]) == {"id", "severity", "grant_id", "ref", "title", "message"}


def test_flags_text_header_counts():
    res, flags = sample()
    assert flags_text(flags).splitlines()[0].startswith(f"Flags: {len(flags)} (high ")


def test_json_report_money_as_strings():
    res, flags = sample()
    data = json.loads(json_report(res, flags))
    g = data["grants"]["G1"]
    assert g["indirect"]["subaward_excess"] == {"Partner <Q>": "5000.00"}
    assert isinstance(g["expended"], str)
    assert data["flag_counts"]["high"] >= 1
    assert data["flag_catalog"]["GT001"].startswith("Expense outside")


def test_json_has_no_floats():
    res, flags = sample()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        else:
            assert not isinstance(x, float)

    walk(json.loads(json_report(res, flags)))


def test_projection_text_math():
    res, _ = sample()
    t = projection_text(res)
    assert "projected = spent x total_days / elapsed_days" in t and "G1:" in t


def test_projection_text_na_before_start():
    res, _ = run(as_of=date(2025, 6, 1))
    assert "n/a" in projection_text(res)


def test_html_self_contained():
    res, flags = sample()
    h = html_report(res, flags)
    assert h.startswith("<!doctype html>")
    assert not re.search(r"""(src|href)=["']?(https?:)?//""", h)
    assert "@import" not in h and "url(" not in h
    assert not re.search(r"<link[ >]", h)


def test_html_escapes_input():
    res, flags = sample()
    h = html_report(res, flags)
    assert "Partner &lt;Q&gt;" in h and "Partner <Q>" not in h


def test_html_has_glass_and_pill_nav_and_dark_mode():
    res, flags = sample()
    h = html_report(res, flags)
    assert "backdrop-filter" in h and 'class="pills glass"' in h
    assert "prefers-color-scheme:dark" in h and ':root[data-theme="dark"]' in h
    for tab in ("overview", "grants", "flags", "projection", "method"):
        assert f'id="{tab}"' in h


def test_html_lists_every_flag():
    res, flags = sample()
    h = html_report(res, flags)
    assert h.count('<tr data-sev="') == len(flags)


def test_reports_deterministic():
    a = sample()
    b = sample()
    assert text_report(*a) == text_report(*b)
    assert html_report(*a) == html_report(*b)
    assert json_report(*a) == json_report(*b)
