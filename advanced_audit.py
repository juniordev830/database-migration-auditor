"""Advanced static SQL migration auditor CLI.

Usage:
    python advanced_audit.py migrations/V1__users.sql migrations/V2__orders.sql
    python advanced_audit.py migrations/*.sql --format sarif --fail-on medium
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import tempfile

from migration_plan import MAX_PLAN_BYTES, audit_plan, load_migrations
from sql_risk_engine import RANK, counts, should_fail, summary, to_csv, to_json, to_markdown, to_sarif


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        description="Read-only SQL migration review; no database connections")
    cli.add_argument("files", nargs="+", help="SQL files in intended migration order")
    cli.add_argument("--format", choices=("json", "sarif", "csv", "markdown", "summary", "counts", "rule-counts"),
                     default="json", help="report format")
    cli.add_argument("--fail-on", choices=("high", "medium", "low", "none"),
                     default="high", help="minimum risk that produces exit status 2")
    cli.add_argument("--report-min-severity", choices=("high", "medium", "low"),
                     help="minimum risk shown in the report (does not change --fail-on)")
    cli.add_argument("--max-file-bytes", type=int, default=2_000_000,
                     help="per-file UTF-8 size cap, default 2 MB")
    cli.add_argument("--max-total-bytes", type=int, default=MAX_PLAN_BYTES,
                     help="combined input size cap in bytes, maximum 50 MB")
    cli.add_argument("--no-order-check", action="store_true",
                     help="skip ascending migration version check")
    cli.add_argument("--output", default="-",
                     help="write report to a UTF-8 file instead of stdout")
    return cli


def render(findings: list, format_name: str) -> str:
    if format_name == "json":
        return to_json(findings) + "\n"
    if format_name in {"counts", "rule-counts"}:
        report = {"version": 1, "total": len(findings), "counts": counts(findings)}
        if format_name == "rule-counts":
            report["rules"] = dict(sorted(Counter(finding.rule_id for finding in findings).items()))
        return json.dumps(report, indent=2) + "\n"
    if format_name == "sarif":
        return json.dumps(to_sarif(findings), ensure_ascii=False, indent=2) + "\n"
    if format_name == "csv":
        return to_csv(findings)
    if format_name == "markdown":
        return to_markdown(findings)
    if format_name == "summary":
        return summary(findings)
    raise ValueError("unknown report format")


def publish_report(destination: Path, report: bytes) -> None:
    """Stage a complete report beside its destination before replacing it."""
    if destination.exists() and not destination.is_file():
        raise ValueError("report output must be a regular file")
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
            staged = Path(output.name)
            output.write(report)
            output.flush()
            os.fsync(output.fileno())
        staged.replace(destination)
        staged = None
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    try:
        migrations = load_migrations(args.files, args.max_file_bytes,
                                     max_total_bytes=args.max_total_bytes)
        findings = audit_plan(migrations, check_order=not args.no_order_check)
        visible = findings
        if args.report_min_severity is not None:
            threshold = RANK[args.report_min_severity]
            visible = [finding for finding in findings if RANK[finding.severity] >= threshold]
        report = render(visible, args.format)
        if args.output == "-":
            output = getattr(sys.stdout, "buffer", None)
            if output is None:
                sys.stdout.write(report)
            else:
                # Do not let the console encoding or newline conversion change a report.
                sys.stdout.flush()
                output.write(report.encode("utf-8"))
        else:
            destination = Path(args.output)
            if destination.is_symlink():
                raise ValueError("refusing to overwrite a symlink")
            if any(destination.resolve() == Path(source).resolve()
                   or (destination.exists() and destination.samefile(source))
                   for source in args.files):
                raise ValueError("report output must not overwrite a migration input")
            publish_report(destination, report.encode("utf-8"))
    except (ValueError, OSError, UnicodeError) as error:
        cli.error("audit failed; check input, limits and output destination"
                  if args.format in {"counts", "rule-counts"} else str(error))
    return 2 if should_fail(findings, args.fail_on) else 0


if __name__ == "__main__":
    raise SystemExit(main())
