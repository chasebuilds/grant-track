"""Command line: grant-track report | check | project | demo."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .demo import DEFAULT_SEED, generate
from .engine import Results, compute
from .flags import Flag, check, has_high
from .html_report import html_report
from .loader import InputError, load_dir, load_texts
from .reports import (
    bva_csv,
    flags_csv,
    flags_text,
    json_report,
    projection_text,
    text_report,
)

OUTPUT_FILES = ("report.txt", "report.json", "report.html", "budget_vs_actual.csv", "flags.csv", "flags.txt", "projection.txt")


def render_all(results: Results, flags: list[Flag]) -> dict[str, str]:
    return {
        "report.txt": text_report(results, flags),
        "report.json": json_report(results, flags),
        "report.html": html_report(results, flags),
        "budget_vs_actual.csv": bva_csv(results),
        "flags.csv": flags_csv(flags),
        "flags.txt": flags_text(flags),
        "projection.txt": projection_text(results),
    }


def write_files(folder: Path, files: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")


def demo_files(seed: int = DEFAULT_SEED) -> dict[str, dict[str, str]]:
    """Input and output files for the demo, as {"input": {...}, "output": {...}}."""
    inputs = generate(seed)
    results = compute(load_texts(inputs))
    return {"input": inputs, "output": render_all(results, check(results))}


def _as_of(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{value!r} is not YYYY-MM-DD") from exc


def _load(args: argparse.Namespace) -> tuple[Results, list[Flag]]:
    results = compute(load_dir(args.input, args.as_of))
    if getattr(args, "grant", None):
        missing = [g for g in args.grant if g not in results.grants]
        if missing:
            raise InputError(f"unknown grant id(s): {', '.join(missing)}")
    return results, check(results)


def _emit(text: str) -> None:
    sys.stdout.write(text)


def cmd_report(args: argparse.Namespace) -> int:
    results, flags = _load(args)
    files = render_all(results, flags)
    if args.out:
        write_files(Path(args.out), files)
        _emit(f"wrote {len(files)} files to {Path(args.out).name}/: {', '.join(files)}\n")
        return 0
    key = {"text": "report.txt", "json": "report.json", "html": "report.html", "csv": "budget_vs_actual.csv"}[args.format]
    _emit(files[key])
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    results, flags = _load(args)
    if args.grant:
        flags = [f for f in flags if f.grant_id in args.grant]
    if args.format == "json":
        _emit(json.dumps([{"id": f.id, "severity": f.severity, "grant_id": f.grant_id, "ref": f.ref, "message": f.message} for f in flags], indent=2) + "\n")
    elif args.format == "csv":
        _emit(flags_csv(flags))
    else:
        _emit(flags_text(flags))
    return 1 if has_high(flags) else 0


def cmd_project(args: argparse.Namespace) -> int:
    results, _ = _load(args)
    if args.grant:
        for gid in args.grant:
            _emit(f"{gid}: {results.grants[gid].projection.math}\n")
        return 0
    _emit(projection_text(results))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    out = Path(args.out)
    files = demo_files(args.seed)
    write_files(out / "input", files["input"])
    write_files(out / "output", files["output"])
    _emit(f"wrote demo to {out.name}/: input/ ({len(files['input'])} files), output/ ({len(files['output'])} files)\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="grant-track", description="Grant and restricted-fund tracker for small nonprofits.")
    p.add_argument("--version", action="version", version=f"grant-track {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("input", help="folder with grants.toml and optional CSV files")
        sp.add_argument("--as-of", type=_as_of, default=None, help="report date YYYY-MM-DD (default: settings.as_of, else latest dated row)")

    r = sub.add_parser("report", help="full report (text to stdout, or every format with --out)")
    common(r)
    r.add_argument("--format", choices=("text", "json", "html", "csv"), default="text")
    r.add_argument("--out", help="write every output format into this folder")
    r.set_defaults(func=cmd_report)

    c = sub.add_parser("check", help="flags only; exit 1 if any high-severity flag")
    common(c)
    c.add_argument("--format", choices=("text", "json", "csv"), default="text")
    c.add_argument("--grant", action="append", help="limit to a grant id (repeatable)")
    c.set_defaults(func=cmd_check)

    j = sub.add_parser("project", help="linear spend projection with the math")
    common(j)
    j.add_argument("--grant", action="append", help="limit to a grant id (repeatable)")
    j.set_defaults(func=cmd_project)

    d = sub.add_parser("demo", help="write synthetic demo input and every output format")
    d.add_argument("out", help="folder to write input/ and output/ into")
    d.add_argument("--seed", type=int, default=DEFAULT_SEED)
    d.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except InputError as exc:
        sys.stderr.write(f"grant-track: input error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
