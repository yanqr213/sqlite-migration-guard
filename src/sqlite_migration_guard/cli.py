from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import MigrationError, MigrationGuard, findings_to_dict, plan_to_dict, results_to_dict, snapshot_to_dict
from .reports import render_drift_markdown, render_plan_markdown, render_results_markdown, write_json


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sqlite-migration-guard",
        description="Plan, apply, and guard SQLite migrations with drift checks.",
    )
    parser.add_argument("--db", required=True, help="Path to the SQLite database.")
    parser.add_argument("--migrations", required=True, help="Directory with '<version>__<name>.sql' files.")
    parser.add_argument("--table", default="schema_migrations", help="Migration metadata table name.")
    parser.add_argument("--format", choices=["json", "markdown"], default="json", help="Output format.")
    parser.add_argument("--output", help="Optional output file.")

    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan", help="Show pending migrations and checksum drift.")
    add_report_options(plan_parser)

    apply_parser = sub.add_parser("apply", help="Apply pending migrations.")
    add_report_options(apply_parser)
    apply_parser.add_argument("--dry-run", action="store_true", help="Show migrations that would be applied without changing the database.")
    apply_parser.add_argument("--limit", type=int, help="Apply at most this many pending migrations.")

    snapshot_parser = sub.add_parser("snapshot", help="Write a schema snapshot for future drift checks.")
    add_report_options(snapshot_parser)

    drift_parser = sub.add_parser("drift", help="Compare current schema with a snapshot JSON file.")
    add_report_options(drift_parser)
    drift_parser.add_argument("--baseline", required=True, help="Snapshot JSON created by the snapshot command.")
    return parser


def add_report_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=["json", "markdown"], default=argparse.SUPPRESS, help="Output format.")
    parser.add_argument("--output", default=argparse.SUPPRESS, help="Optional output file.")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    guard = MigrationGuard(args.db, args.migrations, args.table)

    try:
        if args.command == "plan":
            plan = guard.plan()
            if args.format == "json":
                text = write_json(plan_to_dict(plan), args.output)
            else:
                text = render_plan_markdown(plan)
                write_output(text, args.output)
            if not args.output:
                print(text, end="")
            return 0 if plan.ok else 2

        if args.command == "apply":
            results = guard.apply(dry_run=args.dry_run, limit=args.limit)
            failed = any(result.error for result in results)
            if args.format == "json":
                text = write_json({"dry_run": args.dry_run, "results": results_to_dict(results)}, args.output)
            else:
                text = render_results_markdown(results)
                write_output(text, args.output)
            if not args.output:
                print(text, end="")
            return 1 if failed else 0

        if args.command == "snapshot":
            snapshot = guard.snapshot()
            text = write_json(snapshot_to_dict(snapshot), args.output)
            if not args.output:
                print(text, end="")
            return 0

        if args.command == "drift":
            findings = guard.drift(args.baseline)
            if args.format == "json":
                text = write_json({"ok": not findings, "findings": findings_to_dict(findings)}, args.output)
            else:
                text = render_drift_markdown(findings)
                write_output(text, args.output)
            if not args.output:
                print(text, end="")
            return 0 if not findings else 2

    except (MigrationError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    parser.error(f"Unknown command: {args.command}")
    return 2


def write_output(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
