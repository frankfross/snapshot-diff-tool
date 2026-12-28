"""Command-line interface: snapshot-diff BEFORE AFTER --key id"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .diff import diff_snapshots
from .loader import load_snapshot
from .report import render_json, render_markdown, render_text

RENDERERS = {"text": render_text, "json": render_json, "markdown": render_markdown}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="snapshot-diff",
        description="Diff two table snapshots (CSV/JSON/JSONL) by primary key: "
                    "added, removed, and changed rows.",
    )
    parser.add_argument("before", help="Path to the earlier snapshot")
    parser.add_argument("after", help="Path to the later snapshot")
    parser.add_argument(
        "--key", required=True,
        help="Primary key column(s), comma-separated for a composite key "
             "(e.g. --key customer_id or --key region,sku)",
    )
    parser.add_argument(
        "--ignore", default="",
        help="Comma-separated columns to exclude from comparison "
             "(e.g. --ignore updated_at,loaded_at)",
    )
    parser.add_argument(
        "--numeric-tolerance", type=float, default=0.0,
        help="Treat numeric values within this absolute difference as equal",
    )
    parser.add_argument(
        "--empty-as-null", action="store_true",
        help="Treat empty strings as NULL when comparing",
    )
    parser.add_argument(
        "--ignore-case", action="store_true",
        help="Compare string values case-insensitively",
    )
    parser.add_argument(
        "--format", choices=sorted(RENDERERS), default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--limit", type=int, default=20,
        help="Max rows shown per section; 0 means no limit (default: 20)",
    )
    parser.add_argument("--output", help="Write the report to this file instead of stdout")
    parser.add_argument(
        "--fail-on-diff", action="store_true",
        help="Exit with status 1 if any differences are found "
             "(useful as a CI / pipeline gate)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    key_columns = [c.strip() for c in args.key.split(",") if c.strip()]
    ignore = [c.strip() for c in args.ignore.split(",") if c.strip()]

    try:
        before = load_snapshot(args.before)
        after = load_snapshot(args.after)
        result = diff_snapshots(
            before, after, key_columns,
            ignore_columns=ignore,
            numeric_tolerance=args.numeric_tolerance,
            empty_as_null=args.empty_as_null,
            ignore_case=args.ignore_case,
        )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    limit = args.limit or None
    report = RENDERERS[args.format](result, limit=limit)
    if args.output:
        Path(args.output).write_text(report + "\n", encoding="utf-8")
    else:
        print(report)

    if args.fail_on_diff and result.has_differences:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
