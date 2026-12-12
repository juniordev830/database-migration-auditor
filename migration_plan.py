"""Cross-file SQL migration plan checks; never executes database commands."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re

from sql_lexer import Statement
from sql_risk_engine import Finding, analyze_sql

_VERSION = re.compile(r"^(?:V)?(\d+(?:[._]\d+)*)__(.+)\.sql$", re.I)
MAX_PLAN_BYTES = 50_000_000

_SIMPLE_VERSION = re.compile(r"^(\d+)[_-](.+)\.sql$", re.I)


@dataclass(frozen=True)
class Migration:
    name: str
    sql: str
    source_identity: tuple[int, int] | Path | None = field(
        default=None, kw_only=True, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not self.name or not self.name.lower().endswith(".sql"):
            raise ValueError("migration name must end with .sql")
        if not isinstance(self.sql, str):
            raise TypeError("migration SQL must be a string")

    @property
    def version(self) -> tuple[int, ...] | None:
        filename = Path(self.name).name
        match = _VERSION.match(filename) or _SIMPLE_VERSION.match(filename)
        if not match:
            return None
        return tuple(int(part) for part in re.split(r"[._]", match.group(1)))


def _issue(migration: Migration, rule_id: str, reason: str,
           severity: str, recommendation: str, *, line: int = 1,
           column: int = 1) -> Finding:
    return Finding(
        file=migration.name,
        line=line,
        column=column,
        severity=severity,
        rule_id=rule_id,
        reason=reason,
        recommendation=recommendation,
        statement="",
    )


def _tables_in_statement(statement: Statement) -> list[tuple[str, ...]]:
    tokens = statement.tokens
    cursor = 2  # Immediately after CREATE TABLE or DROP TABLE.
    if cursor < len(tokens) and tokens[cursor].upper == "IF":
        cursor += 1
        if cursor < len(tokens) and tokens[cursor].upper == "NOT":
            cursor += 1
        if cursor >= len(tokens) or tokens[cursor].upper != "EXISTS":
            return []
        cursor += 1

    names: list[tuple[str, ...]] = []
    while cursor < len(tokens) and tokens[cursor].is_identifier:
        parts = [tokens[cursor].identifier()]
        cursor += 1
        if cursor < len(tokens) and tokens[cursor].kind == "SYMBOL" and tokens[cursor].value == ".":
            cursor += 1
            if cursor >= len(tokens) or not tokens[cursor].is_identifier:
                return []
            parts.append(tokens[cursor].identifier())
            cursor += 1

        names.append(tuple(part.casefold() for part in parts))
        if cursor >= len(tokens) or tokens[cursor].kind != "SYMBOL" or tokens[cursor].value != ",":
            return names
        cursor += 1

    return []


def audit_plan(migrations: list[Migration], check_order: bool = True) -> list[Finding]:
    """Audit SQL plus duplicate versions, order and repeated table creation."""
    if len(migrations) > 1000:
        raise ValueError("too many migration files")
    findings: list[Finding] = []
    versions: dict[tuple[int, ...], str] = {}
    names: set[str] = set()
    sources: set[tuple[int, int] | Path] = set()
    created_tables: dict[tuple[str, ...], str] = {}
    previous_version: tuple[int, ...] | None = None

    for migration in migrations:
        statements, file_findings = analyze_sql(migration.sql, migration.name)
        findings.extend(file_findings)
        identity = migration.source_identity
        if migration.name in names or (identity is not None and identity in sources):
            findings.append(_issue(
                migration, "PLAN-DUPLICATE-FILE", "duplicate migration file",
                "high", "Remove duplicate input paths from the migration plan."))
        names.add(migration.name)
        if identity is not None:
            sources.add(identity)

        version = migration.version
        if version is not None:
            if version in versions:
                findings.append(_issue(
                    migration, "PLAN-DUPLICATE-VERSION",
                    "migration version already used by " + versions[version],
                    "high", "Assign each migration a unique version."))
            else:
                versions[version] = migration.name
            if check_order and previous_version is not None and version < previous_version:
                findings.append(_issue(
                    migration, "PLAN-OUT-OF-ORDER", "migration version is out of order",
                    "medium", "Apply migrations in ascending version order."))
            previous_version = version

        for statement in statements:
            words = statement.words
            if len(words) < 2:
                continue
            if words[0] == "DROP" and words[1] == "TABLE":
                for table in _tables_in_statement(statement):
                    created_tables.pop(table, None)
            if words[0] == "CREATE" and words[1] == "TABLE":
                tables = _tables_in_statement(statement)
                if not tables:
                    continue
                table = tables[0]
                if table in created_tables:
                    findings.append(_issue(
                        migration, "PLAN-DUPLICATE-TABLE",
                        "table created more than once: " + ".".join(table),
                        "medium", "Use a reviewed migration order or explicit idempotency.",
                        line=statement.line, column=statement.column))
                created_tables[table] = migration.name

    return findings


def load_migrations(
    paths: list[str], max_bytes: int = 2_000_000, *,
    max_total_bytes: int = MAX_PLAN_BYTES,
) -> list[Migration]:
    """Load UTF-8 SQL bounded by file and plan bytes, without executing contents."""
    if not paths:
        raise ValueError("at least one migration file is required")
    if len(paths) > 1000:
        raise ValueError("too many migration paths")
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_PLAN_BYTES:
        raise ValueError("invalid file size limit")
    if type(max_total_bytes) is not int or not 1 <= max_total_bytes <= MAX_PLAN_BYTES:
        raise ValueError("invalid total size limit")
    migrations = []
    remaining = max_total_bytes
    for path in paths:
        file = Path(path)
        if not file.is_file():
            raise ValueError("migration file not found: " + path)
        try:
            # Count actual bytes, not metadata or decoded character length.
            with file.open("rb") as handle:
                info = os.fstat(handle.fileno())
                # Identify the open input, not the displayed path or its contents.
                identity = (info.st_dev, info.st_ino) if info.st_ino else file.resolve()
                raw = handle.read(min(max_bytes, remaining) + 1)
        except OSError as error:
            raise ValueError("cannot read migration: " + path) from error
        if len(raw) > max_bytes:
            raise ValueError("migration exceeds size limit: " + path)
        if len(raw) > remaining:
            raise ValueError("migration plan exceeds total size limit")
        remaining -= len(raw)
        try:
            sql = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError(f"cannot read migration: {path} (invalid UTF-8)") from error
        migrations.append(Migration(path, sql, source_identity=identity))
    return migrations
