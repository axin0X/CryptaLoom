"""Schema migration behaviour: forward-only, idempotent, ordered."""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.storage.db import Database, StorageError
from cryptaloom.storage.migrations import LATEST_VERSION, MIGRATIONS, Migration


class TestMigrationRunner:
    def test_fresh_database_reaches_latest(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "fresh.sqlite3")
        applied = db.migrate()
        assert applied == [migration.version for migration in MIGRATIONS]
        assert db.current_version() == LATEST_VERSION

    def test_migrate_is_idempotent(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "again.sqlite3")
        db.migrate()
        assert db.migrate() == []
        assert db.current_version() == LATEST_VERSION

    def test_versions_are_contiguous(self) -> None:
        versions = [migration.version for migration in MIGRATIONS]
        assert versions == list(range(1, len(versions) + 1))

    def test_newer_schema_is_refused(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "future.sqlite3")
        db.migrate()
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (LATEST_VERSION + 1, "from-the-future", "2026-01-01T00:00:00+00:00"),
            )
        with pytest.raises(StorageError, match="newer than this build"):
            db.migrate()

    def test_pragmas_are_applied(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "pragmas.sqlite3")
        db.migrate()
        with db.connect() as conn:
            journal = conn.execute("PRAGMA journal_mode").fetchone()
            foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()
        assert str(journal[0]).lower() == "wal"
        assert int(foreign_keys[0]) == 1

    def test_graph_tables_arrive_with_v4(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "graph.sqlite3")
        db.migrate()
        with db.connect() as conn:
            names = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
        assert {"graph_nodes", "graph_edges", "graph_builds"} <= names

    def test_transaction_rolls_back_on_error(self, tmp_path: Path) -> None:
        db = Database(tmp_path / "rollback.sqlite3")
        db.migrate()

        def failing_work() -> None:
            with db.transaction() as conn:
                conn.execute(
                    "INSERT INTO settings (key, value, updated_at) VALUES ('k', '1', 'now')"
                )
                raise RuntimeError("boom")

        with pytest.raises(RuntimeError, match="boom"):
            failing_work()

        with db.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM settings").fetchone()
        assert int(row[0]) == 0

    def test_failed_ddl_migration_leaves_no_partial_schema(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import cryptaloom.storage.db as db_module

        monkeypatch.setattr(
            db_module,
            "MIGRATIONS",
            (
                Migration(
                    version=1,
                    name="broken-ddl",
                    statements=(
                        "CREATE TABLE must_not_survive (value TEXT)",
                        "THIS IS NOT VALID SQL",
                    ),
                ),
            ),
        )
        monkeypatch.setattr(db_module, "LATEST_VERSION", 1)
        db = Database(tmp_path / "broken-ddl.sqlite3")

        with pytest.raises(StorageError, match=r"migration v1 \(broken-ddl\) failed"):
            db.migrate()

        assert db.current_version() == 0
        with db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?",
                ("must_not_survive",),
            ).fetchone()
        assert int(row[0]) == 0
