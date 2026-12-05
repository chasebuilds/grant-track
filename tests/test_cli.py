import json
import os
import subprocess
import sys

import pytest
from conftest import ROOT, expense, grant, texts

from grant_track.cli import OUTPUT_FILES, main


def write_input(folder, **kw):
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in texts(**kw).items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


@pytest.fixture
def clean(tmp_path):
    return write_input(tmp_path / "clean", expenses=[expense(1, category="personnel", amount="45000.00")])


@pytest.fixture
def dirty(tmp_path):
    return write_input(tmp_path / "dirty", expenses=[expense(1, date="2025-01-01")])


@pytest.fixture
def medium_only(tmp_path):
    return write_input(tmp_path / "med", expenses=[expense(1, vendor="A", category="personnel", amount="22500.00"),
                                                   expense(2, vendor="A", category="personnel", amount="22500.00")])


def test_check_clean_exit_0(clean, capsys):
    assert main(["check", str(clean), "--as-of", "2026-06-30"]) == 0
    assert capsys.readouterr().out.startswith("Flags: 0")


def test_check_high_exit_1(dirty, capsys):
    assert main(["check", str(dirty), "--as-of", "2026-06-30"]) == 1
    assert "GT001" in capsys.readouterr().out


def test_check_medium_only_exit_0(medium_only, capsys):
    assert main(["check", str(medium_only), "--as-of", "2026-06-30"]) == 0
    assert "GT010" in capsys.readouterr().out


def test_check_json(dirty, capsys):
    main(["check", str(dirty), "--as-of", "2026-06-30", "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data[0]["id"] == "GT001" and data[0]["ref"] == "expenses.csv:2"


def test_check_csv(dirty, capsys):
    main(["check", str(dirty), "--as-of", "2026-06-30", "--format", "csv"])
    assert capsys.readouterr().out.startswith("id,severity,grant_id,ref,title,message")


def test_check_grant_filter(tmp_path, capsys):
    folder = write_input(tmp_path / "two", grants=[grant(), grant(id="G2")], expenses=[expense(1, date="2025-01-01")])
    assert main(["check", str(folder), "--as-of", "2026-01-20", "--grant", "G2"]) == 0
    assert capsys.readouterr().out.startswith("Flags: 0")


def test_unknown_grant_filter_is_input_error(clean, capsys):
    assert main(["check", str(clean), "--grant", "NOPE"]) == 2
    assert "unknown grant" in capsys.readouterr().err


def test_as_of_changes_result(dirty, capsys):
    main(["report", str(dirty), "--as-of", "2026-01-31"])
    assert "As of 2026-01-31" in capsys.readouterr().out


def test_bad_as_of_rejected(clean):
    with pytest.raises(SystemExit) as info:
        main(["report", str(clean), "--as-of", "June"])
    assert info.value.code == 2


@pytest.mark.parametrize(("fmt", "start"), [("text", "grant-track report"), ("json", "{"), ("html", "<!doctype html>"), ("csv", "grant_id,")])
def test_report_formats(clean, capsys, fmt, start):
    assert main(["report", str(clean), "--format", fmt]) == 0
    assert capsys.readouterr().out.startswith(start)


def test_report_out_writes_every_file(clean, tmp_path):
    out = tmp_path / "out"
    assert main(["report", str(clean), "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(OUTPUT_FILES)


def test_project_all_and_one(clean, capsys):
    assert main(["project", str(clean), "--as-of", "2026-06-30"]) == 0
    assert "Linear projection" in capsys.readouterr().out
    assert main(["project", str(clean), "--as-of", "2026-06-30", "--grant", "G1"]) == 0
    assert capsys.readouterr().out.startswith("G1: 49500.00 spent over 181 of 365 days")


def test_missing_input_folder(tmp_path, capsys):
    assert main(["report", str(tmp_path / "nope")]) == 2
    assert "input error" in capsys.readouterr().err


def test_bad_input_is_exit_2_with_line(tmp_path, capsys):
    folder = write_input(tmp_path / "bad", expenses=[expense(1, amount="lots")])
    assert main(["check", str(folder)]) == 2
    assert "expenses.csv:2" in capsys.readouterr().err


def test_demo_writes_input_and_output(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d")]) == 0
    assert sorted(p.name for p in (tmp_path / "d" / "input").iterdir()) == [
        "allocations.csv", "drawdowns.csv", "effort.csv", "expenses.csv", "grants.toml"]
    assert sorted(p.name for p in (tmp_path / "d" / "output").iterdir()) == sorted(OUTPUT_FILES)


def test_demo_output_round_trips_through_report(tmp_path, capsys):
    main(["demo", str(tmp_path / "d")])
    out = tmp_path / "again"
    main(["report", str(tmp_path / "d" / "input"), "--out", str(out)])
    for name in OUTPUT_FILES:
        assert (out / name).read_text(encoding="utf-8") == (tmp_path / "d" / "output" / name).read_text(encoding="utf-8")


def test_demo_check_exits_1(tmp_path, capsys):
    main(["demo", str(tmp_path / "d")])
    assert main(["check", str(tmp_path / "d" / "input")]) == 1


def test_version(capsys):
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert "grant-track 0.1.0" in capsys.readouterr().out


def test_no_subcommand_is_usage_error():
    with pytest.raises(SystemExit) as info:
        main([])
    assert info.value.code == 2


def test_module_entry_point_subprocess(tmp_path):
    env_path = str(ROOT / "src")
    proc = subprocess.run([sys.executable, "-m", "grant_track", "demo", str(tmp_path / "d")], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": env_path}, check=False)
    assert proc.returncode == 0, proc.stderr
    proc = subprocess.run([sys.executable, "-m", "grant_track", "check", str(tmp_path / "d" / "input")], capture_output=True,
                          text=True, env={**os.environ, "PYTHONPATH": env_path}, check=False)
    assert proc.returncode == 1 and "GT001" in proc.stdout
