"""Repository hygiene: characters, paths, seeds, money types, packaging."""

import re
import tomllib

import pytest
from conftest import ROOT

TEXT_SUFFIXES = {".py", ".md", ".toml", ".csv", ".txt", ".json", ".html", ".yml", ".yaml", ".cfg", ""}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist", ".venv", "venv"}
EM_DASH = chr(0x2014)
LOCAL_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|[\\/](Users|home)[\\/]")


def text_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS or part.endswith(".egg-info") for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix in TEXT_SUFFIXES or p.name in {"LICENSE", ".gitignore", ".gitattributes"}:
            out.append(p)
    return sorted(out)


def published_files():
    roots = [ROOT / "README.md", *(ROOT / "docs").rglob("*"), *(ROOT / "examples").rglob("*")]
    return sorted(p for p in roots if p.is_file() and p.suffix != ".png")


def rel(p):
    return p.relative_to(ROOT).as_posix()


@pytest.mark.parametrize("path", text_files(), ids=rel)
def test_no_em_dash(path):
    assert EM_DASH not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", published_files(), ids=rel)
def test_no_local_paths_in_published_files(path):
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


def test_local_path_regex_works():
    assert LOCAL_PATH.search("C:" + "\\" + "x") and LOCAL_PATH.search("/" + "home/x") and LOCAL_PATH.search("\\Users\\x")
    assert not LOCAL_PATH.search("expenses.csv:12") and not LOCAL_PATH.search("https://github.com/chasebuilds/")


def test_generated_outputs_have_no_local_paths(tmp_path):
    from grant_track.cli import main

    main(["demo", str(tmp_path / "d")])
    for p in (tmp_path / "d").rglob("*"):
        if p.is_file():
            assert not LOCAL_PATH.search(p.read_text(encoding="utf-8")), p.name


def source_files():
    return sorted((ROOT / "src").rglob("*.py")) + sorted((ROOT / "tests").rglob("*.py"))


@pytest.mark.parametrize("path", source_files(), ids=rel)
def test_no_hash_seeding(path):
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w.])hash\(", text)
    assert "random.seed" + "(" not in text


@pytest.mark.parametrize("path", sorted((ROOT / "src").rglob("*.py")), ids=rel)
def test_no_float_in_engine(path):
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w.])float\(", text)


@pytest.mark.parametrize("path", sorted((ROOT / "src").rglob("*.py")), ids=rel)
def test_stdlib_only(path):
    allowed = {"__future__", "argparse", "collections", "csv", "dataclasses", "datetime", "decimal", "html", "io", "json",
               "pathlib", "random", "re", "sys", "tomllib"}
    for mod in re.findall(r"^(?:from|import) ([\w]+)", path.read_text(encoding="utf-8"), re.M):
        assert mod in allowed, mod


def test_pyproject():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["scripts"]["grant-track"] == "grant_track.cli:main"
    assert data["project"]["requires-python"] == ">=3.11"
    assert data["project"]["dependencies"] == []
    assert data["build-system"]["build-backend"] == "setuptools.build_meta"
    ini = data["tool"]["pytest"]["ini_options"]
    assert ini["pythonpath"] == ["src"]
    assert "-q" not in str(ini.get("addopts", ""))
    assert {"build", "dist"} <= set(data["tool"]["ruff"]["extend-exclude"])


def test_license():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License") and "Copyright (c) 2026 chasebuilds" in text


def test_gitattributes():
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in text and "*.png binary" in text


def test_ci_workflow():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for needle in ("ubuntu-latest", "windows-latest", '"3.11"', '"3.14"', "actions/checkout@v7", "actions/setup-python@v7",
                   "contents: read", "ruff check .", "pytest"):
        assert needle in text


def test_ascii_only_in_generated_demo():
    from grant_track.cli import demo_files

    for part in demo_files().values():
        for name, text in part.items():
            assert text.isascii(), name
