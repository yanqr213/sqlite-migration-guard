import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from sqlite_migration_guard.core import (
    MigrationError,
    MigrationGuard,
    load_migrations,
    migration_checksum,
    normalize_sql,
    plan_to_dict,
    snapshot_to_dict,
)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.migrations = self.root / "migrations"
        self.migrations.mkdir()
        self.db = self.root / "app.sqlite"

    def tearDown(self):
        self.tmp.cleanup()

    def write_migration(self, name, sql):
        path = self.migrations / name
        path.write_text(sql, encoding="utf-8")
        return path

    def guard(self):
        return MigrationGuard(self.db, self.migrations)

    def test_checksum_normalizes_line_endings_and_outer_space(self):
        self.assertEqual(migration_checksum("  CREATE TABLE a(id);\r\n"), migration_checksum("CREATE TABLE a(id);\n"))

    def test_load_migrations_sorts_and_parses_names(self):
        self.write_migration("002__two.sql", "CREATE TABLE two(id INTEGER);")
        self.write_migration("001__one.sql", "CREATE TABLE one(id INTEGER);")
        migrations = load_migrations(self.migrations)
        self.assertEqual([item.version for item in migrations], ["001", "002"])
        self.assertEqual(migrations[0].id, "001__one")

    def test_invalid_filename_is_rejected(self):
        self.write_migration("001_create.sql", "SELECT 1;")
        with self.assertRaises(MigrationError):
            load_migrations(self.migrations)

    def test_duplicate_versions_are_rejected(self):
        self.write_migration("001__one.sql", "SELECT 1;")
        self.write_migration("001__two.sql", "SELECT 2;")
        with self.assertRaises(MigrationError):
            load_migrations(self.migrations)

    def test_plan_reports_pending_migrations(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER PRIMARY KEY);")
        plan = self.guard().plan()
        self.assertTrue(plan.ok)
        self.assertEqual(len(plan.pending), 1)
        self.assertEqual(plan.pending[0].migration.name, "create_users")

    def test_dry_run_does_not_create_user_table(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER PRIMARY KEY);")
        results = self.guard().apply(dry_run=True)
        self.assertFalse(results[0].applied)
        with closing(sqlite3.connect(self.db)) as conn:
            names = conn.execute("SELECT name FROM sqlite_master WHERE name='users'").fetchall()
        self.assertEqual(names, [])

    def test_apply_records_migration_and_table(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER PRIMARY KEY);")
        results = self.guard().apply()
        self.assertTrue(results[0].applied)
        plan = self.guard().plan()
        self.assertEqual(len(plan.pending), 0)
        self.assertEqual(plan.applied[0].version, "001")

    def test_apply_limit_runs_only_selected_count(self):
        self.write_migration("001__one.sql", "CREATE TABLE one(id INTEGER);")
        self.write_migration("002__two.sql", "CREATE TABLE two(id INTEGER);")
        results = self.guard().apply(limit=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(len(self.guard().plan().pending), 1)

    def test_bad_sql_rolls_back_and_reports_error(self):
        self.write_migration("001__bad.sql", "CREATE TABL broken(id INTEGER);")
        results = self.guard().apply()
        self.assertFalse(results[0].applied)
        self.assertIn("syntax", results[0].error.lower())
        self.assertEqual(len(self.guard().plan().pending), 1)

    def test_checksum_mismatch_blocks_apply(self):
        path = self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER);")
        self.guard().apply()
        path.write_text("CREATE TABLE users(id INTEGER, email TEXT);", encoding="utf-8")
        plan = self.guard().plan()
        self.assertFalse(plan.ok)
        self.assertEqual(plan.checksum_mismatches[0]["version"], "001")
        with self.assertRaises(MigrationError):
            self.guard().apply()

    def test_missing_file_is_reported(self):
        path = self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER);")
        self.guard().apply()
        path.unlink()
        plan = self.guard().plan()
        self.assertFalse(plan.ok)
        self.assertEqual(plan.missing_files[0]["version"], "001")

    def test_snapshot_contains_schema_objects_and_checksum(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER);")
        self.guard().apply()
        snapshot = self.guard().snapshot()
        self.assertTrue(snapshot.checksum)
        self.assertIn("users", {item["name"] for item in snapshot.objects})
        self.assertIn("objects", snapshot_to_dict(snapshot))

    def test_drift_detects_new_and_changed_objects(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER);")
        guard = self.guard()
        guard.apply()
        baseline = self.root / "snapshot.json"
        baseline.write_text(json.dumps(snapshot_to_dict(guard.snapshot())), encoding="utf-8")
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("CREATE TABLE audit_log(id INTEGER)")
            conn.commit()
        findings = guard.drift(baseline)
        self.assertEqual(findings[0].code, "new-object")

    def test_invalid_table_name_is_rejected(self):
        with self.assertRaises(MigrationError):
            MigrationGuard(self.db, self.migrations, "schema_migrations;DROP")

    def test_plan_to_dict_has_stable_shape(self):
        self.write_migration("001__create_users.sql", "CREATE TABLE users(id INTEGER);")
        data = plan_to_dict(self.guard().plan())
        self.assertEqual(sorted(data.keys()), ["applied", "checksum_mismatches", "database", "migrations_dir", "missing_files", "ok", "pending"])

    def test_normalize_sql_collapses_whitespace(self):
        self.assertEqual(normalize_sql("CREATE   TABLE\nusers ( id INTEGER );"), "CREATE TABLE users ( id INTEGER );")


if __name__ == "__main__":
    unittest.main()
