"""Command-line interface for env-lint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from env_lint.rules import lint_env_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="env-lint",
        description="Validate .env syntax, duplicate keys, schema drift, and leaked secrets.",
    )
    parser.add_argument("env_file", help="Path to the .env file to lint.")
    parser.add_argument(
        "--example",
        dest="example_file",
        default=None,
        help="Optional .env.example file to verify key parity.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (exit code 1).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_path = Path(args.env_file)
    if not env_path.is_file():
        print(f"error: env file not found: {env_path}")
        return 2

    example_text: str | None = None
    if args.example_file:
        ex_path = Path(args.example_file)
        if not ex_path.is_file():
            print(f"error: example file not found: {ex_path}")
            return 2
        example_text = ex_path.read_text(encoding="utf-8")

    report = lint_env_text(env_path.read_text(encoding="utf-8"), example_text=example_text)
    if args.json:
        print(json.dumps(report.to_dict(strict=args.strict), indent=2))
    else:
        for issue in report.issues:
            loc = f"line {issue.line}" if issue.line > 0 else "schema"
            print(f"[{issue.severity.upper()}] {loc} {issue.code}: {issue.message}")
        if not report.issues:
            print(f"OK: {env_path} ({report.entries_count} keys checked, 0 issues)")
    return 0 if report.passed(strict=args.strict) else 1


if __name__ == "__main__":
    raise SystemExit(main())
