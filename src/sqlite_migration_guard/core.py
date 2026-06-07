from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable


VERSION_RE = re.compile(r"^(?P<version>[0-9][0-9A-Za-z._-]*)__(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\.sql$")
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class MigrationError(RuntimeError):
    """Raised when migration planning or execution cannot continue safely."""


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    path: str
    checksum: str
    sql: str

    @property
    def id(self) -> str:
        return f"{self.version}__{self.name}"


@dataclass(frozen=True)
class AppliedMigration:
    version: str
    name: str
    checksum: str
    applied_at: str
    execution_ms: int

    @property
    def id(self) -> str:
        return f"{self.version}__{self.name}"


@dataclass(frozen=True)
class PlanStep:
    migration: Migration
    action: str
    reason: str


@dataclass(frozen=True)
class Plan:
    database: str
    migrations_dir: str
    pending: list[PlanStep]
    applied: list[AppliedMigration]
    checksum_mismatches: list[dict[str, str]]
    missing_files: list[dict[str, str]]

    @property
    def ok(self) -> bool:
        return not self.checksum_mismatches and not self.missing_files


@dataclass(frozen=True)
class MigrationResult:
    migration: Migration
    applied: bool
    execution_ms: int
    error: str | None = None


@dataclass(frozen=True)
class SchemaSnapshot:
    objects: list[dict[str, Any]]
    checksum: str


@dataclass(frozen=True)
class DriftFinding:
    severity: str
    code: str
    object_name: str
    message: str


def migration_checksum(sql: str) -> str:
    normalized = sql.replace("\r\n", "\n").replace("\r", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def parse_migration_path(path: Path) -> tuple[str, str]:
    match = VERSION_RE.match(path.name)
    if not match:
        raise MigrationError(
            f"Invalid migration filename '{path.name}'. Use '<version>__<name>.sql', for example '001__create_users.sql'."
        )
    return match.group("version"), match.group("name")


def load_migrations(directory: str | Path) -> list[Migration]:
    root = Path(directory)
    if not root.exists():
        raise MigrationError(f"Migrations directory does not exist: {root}")
    if not root.is_dir():
        raise MigrationError(f"Migrations path is not a directory: {root}")

    migrations: list[Migration] = []
    seen_versions: set[str] = set()
    for path in sorted(root.glob("*.sql")):
        version, name = parse_migration_path(path)
        if version in seen_versions:
            raise MigrationError(f"Duplicate migration version: {version}")
        seen_versions.add(version)
        sql = path.read_text(encoding="utf-8")
        migrations.append(Migration(version, name, str(path), migration_checksum(sql), sql))
    return migrations


class MigrationGuard:
    def __init__(self, database: str | Path, migrations_dir: str | Path, table: str = "schema_migrations") -> None:
        if not IDENTIFIER_RE.match(table):
            raise MigrationError(f"Invalid migration table name: {table!r}")
        self.database = str(database)
        self.migrations_dir = str(migrations_dir)
        self.table = table

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        return conn

    def ensure_table(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {self.table} (
                version TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                execution_ms INTEGER NOT NULL
            )
            """
        )

    def applied(self, conn: sqlite3.Connection | None = None) -> list[AppliedMigration]:
        own = conn is None
        if conn is None:
            conn = self.connect()
        try:
            self.ensure_table(conn)
            rows = conn.execute(
                f"SELECT version, name, checksum, applied_at, execution_ms FROM {self.table} ORDER BY version"
            ).fetchall()
            return [
                AppliedMigration(
                    row["version"],
                    row["name"],
                    row["checksum"],
                    row["applied_at"],
                    int(row["execution_ms"]),
                )
                for row in rows
            ]
        finally:
            if own:
                conn.close()

    def plan(self) -> Plan:
        migrations = load_migrations(self.migrations_dir)
        conn = self.connect()
        try:
            applied = self.applied(conn)
        finally:
            conn.close()

        by_version = {migration.version: migration for migration in migrations}
        applied_by_version = {migration.version: migration for migration in applied}
        mismatches: list[dict[str, str]] = []
        missing: list[dict[str, str]] = []

        for version, applied_item in applied_by_version.items():
            migration = by_version.get(version)
            if migration is None:
                missing.append({"version": version, "name": applied_item.name, "checksum": applied_item.checksum})
            elif migration.checksum != applied_item.checksum:
                mismatches.append(
                    {
                        "version": version,
                        "name": migration.name,
                        "expected": applied_item.checksum,
                        "found": migration.checksum,
                    }
                )

        pending = [
            PlanStep(migration, "apply", "not present in migration table")
            for migration in migrations
            if migration.version not in applied_by_version
        ]
        return Plan(self.database, self.migrations_dir, pending, applied, mismatches, missing)

    def apply(self, dry_run: bool = False, limit: int | None = None) -> list[MigrationResult]:
        plan = self.plan()
        if not plan.ok:
            raise MigrationError("Refusing to apply migrations because checksum or missing-file drift was detected.")

        steps = plan.pending[:limit] if limit is not None else plan.pending
        results: list[MigrationResult] = []
        if dry_run:
            return [MigrationResult(step.migration, False, 0) for step in steps]

        conn = self.connect()
        try:
            self.ensure_table(conn)
            for step in steps:
                migration = step.migration
                start = time.perf_counter()
                try:
                    conn.executescript("BEGIN;\n" + migration.sql.rstrip() + "\n")
                    execution_ms = int((time.perf_counter() - start) * 1000)
                    conn.execute(
                        f"INSERT INTO {self.table} (version, name, checksum, applied_at, execution_ms) VALUES (?, ?, ?, datetime('now'), ?)",
                        (migration.version, migration.name, migration.checksum, execution_ms),
                    )
                    conn.commit()
                    results.append(MigrationResult(migration, True, execution_ms))
                except Exception as exc:  # pragma: no cover - defensive rollback branch is tested via bad SQL
                    conn.rollback()
                    execution_ms = int((time.perf_counter() - start) * 1000)
                    results.append(MigrationResult(migration, False, execution_ms, str(exc)))
                    break
        finally:
            conn.close()
        return results

    def snapshot(self) -> SchemaSnapshot:
        conn = self.connect()
        try:
            rows = conn.execute(
                """
                SELECT type, name, tbl_name, sql
                FROM sqlite_master
                WHERE type IN ('table', 'index', 'trigger', 'view')
                  AND name NOT LIKE 'sqlite_%'
                ORDER BY type, name
                """
            ).fetchall()
        finally:
            conn.close()
        objects = [
            {"type": row["type"], "name": row["name"], "table": row["tbl_name"], "sql": normalize_sql(row["sql"] or "")}
            for row in rows
        ]
        checksum = hashlib.sha256(json.dumps(objects, sort_keys=True).encode("utf-8")).hexdigest()
        return SchemaSnapshot(objects, checksum)

    def drift(self, baseline_file: str | Path) -> list[DriftFinding]:
        baseline_path = Path(baseline_file)
        if not baseline_path.exists():
            raise MigrationError(f"Baseline snapshot does not exist: {baseline_path}")
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        current = self.snapshot()
        expected_objects = {object_key(item): item for item in baseline.get("objects", [])}
        current_objects = {object_key(item): item for item in current.objects}
        findings: list[DriftFinding] = []

        for key, expected in expected_objects.items():
            if key not in current_objects:
                findings.append(DriftFinding("high", "missing-object", expected["name"], "Object exists in baseline but not in database."))
            elif expected.get("sql") != current_objects[key].get("sql"):
                findings.append(DriftFinding("high", "changed-object", expected["name"], "Object SQL differs from the baseline snapshot."))

        for key, current_item in current_objects.items():
            if key not in expected_objects:
                findings.append(DriftFinding("medium", "new-object", current_item["name"], "Object exists in database but not in baseline."))
        return findings


def normalize_sql(sql: str) -> str:
    return " ".join(sql.strip().split())


def object_key(item: dict[str, Any]) -> str:
    return f"{item.get('type')}:{item.get('name')}"


def snapshot_to_dict(snapshot: SchemaSnapshot) -> dict[str, Any]:
    return {"checksum": snapshot.checksum, "objects": snapshot.objects}


def plan_to_dict(plan: Plan) -> dict[str, Any]:
    return {
        "database": plan.database,
        "migrations_dir": plan.migrations_dir,
        "ok": plan.ok,
        "pending": [
            {
                "version": step.migration.version,
                "name": step.migration.name,
                "checksum": step.migration.checksum,
                "path": step.migration.path,
                "action": step.action,
                "reason": step.reason,
            }
            for step in plan.pending
        ],
        "applied": [asdict(item) for item in plan.applied],
        "checksum_mismatches": plan.checksum_mismatches,
        "missing_files": plan.missing_files,
    }


def results_to_dict(results: Iterable[MigrationResult]) -> list[dict[str, Any]]:
    return [
        {
            "version": result.migration.version,
            "name": result.migration.name,
            "checksum": result.migration.checksum,
            "applied": result.applied,
            "execution_ms": result.execution_ms,
            "error": result.error,
        }
        for result in results
    ]


def findings_to_dict(findings: Iterable[DriftFinding]) -> list[dict[str, str]]:
    return [asdict(finding) for finding in findings]
