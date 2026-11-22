"""SQLite access layer.

Design notes (see ``docs/adr/0004-sqlite-persistence.md``):

* one short-lived connection per unit of work. SQLite serialises writers
  anyway, and on Windows a long-lived connection keeps a file lock that blocks
  ``data clear`` until the process exits - the exact failure PROJECT_PLAN
  §10.1 warns about;
* WAL journal so a running scan does not block the UI from reading;
* ``busy_timeout`` instead of immediate ``database is locked`` errors;
* every write goes through :meth:`Database.transaction`, which rolls back on
  any exception so a failed scan cannot leave a half-written record.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from cryptaloom.core.config import AppPaths
from cryptaloom.core.errors import CryptaLoomError
from cryptaloom.storage.migrations import LATEST_VERSION, MIGRATIONS

_BUSY_TIMEOUT_MS = 5000


class StorageError(CryptaLoomError):
    """A database operation failed in a way the caller must surface."""


class Database:
    """Thin, explicit wrapper around a SQLite file."""

    def __init__(self, db_path: Path) -> None:
        self._path = db_path

    @classmethod
    def for_paths(cls, paths: AppPaths) -> Database:
        paths.ensure()
        return cls(paths.db_path)

    @property
    def path(self) -> Path:
        return self._path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection with the project-wide pragmas applied."""
        try:
            conn = sqlite3.connect(self._path, timeout=_BUSY_TIMEOUT_MS / 1000)
        except sqlite3.Error as exc:
            raise StorageError(f"cannot open database {self._path}: {exc}") from exc
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
            conn.execute("PRAGMA journal_mode = WAL")
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run one serialised unit of work, including DDL, atomically.

        Python's sqlite3 module only opens an implicit transaction before DML;
        DDL such as ``CREATE TABLE`` would otherwise autocommit. ``BEGIN
        IMMEDIATE`` acquires the write lock up front, so two CLI/API processes
        cannot both observe an old schema version and race through migration.
        """
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.rollback()
                raise
            else:
                conn.commit()

    def current_version(self) -> int:
        """Return the highest applied migration version (``0`` for a new file)."""
        with self.connect() as conn:
            if not self._has_migration_table(conn):
                return 0
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            return int(row["v"]) if row and row["v"] is not None else 0

    def migrate(self) -> list[int]:
        """Apply pending migrations and return the versions applied now."""
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version    INTEGER PRIMARY KEY,
                    name       TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
                """
            )
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            applied = int(row["v"]) if row and row["v"] is not None else 0
            if applied > LATEST_VERSION:
                raise StorageError(
                    f"database schema version {applied} is newer than this build "
                    f"supports ({LATEST_VERSION}); upgrade CryptaLoom"
                )
            done: list[int] = []
            for migration in MIGRATIONS:
                if migration.version <= applied:
                    continue
                try:
                    for statement in migration.statements:
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) "
                        "VALUES (?, ?, datetime('now'))",
                        (migration.version, migration.name),
                    )
                except sqlite3.Error as exc:
                    raise StorageError(
                        f"migration v{migration.version} ({migration.name}) failed: {exc}"
                    ) from exc
                done.append(migration.version)
            return done

    def delete_all_data(self) -> None:
        """Remove every project, scan and setting while keeping the schema.

        Used by ``cryptaloom data clear`` and the Settings page. Rows are
        deleted rather than the file so an open connection elsewhere cannot
        resurrect a half-deleted database.

        ``VACUUM`` runs outside the delete transaction: SQLite refuses to
        vacuum inside one, and the file only shrinks once the rows are
        committed.
        """
        with self.transaction() as conn:
            conn.execute("DELETE FROM validation_runs")
            conn.execute("DELETE FROM migration_plan_decisions")
            conn.execute("DELETE FROM migration_plans")
            conn.execute("DELETE FROM asset_findings")
            conn.execute("DELETE FROM crypto_assets")
            conn.execute("DELETE FROM graph_edges")
            conn.execute("DELETE FROM graph_nodes")
            conn.execute("DELETE FROM graph_builds")
            conn.execute("DELETE FROM findings")
            conn.execute("DELETE FROM scan_entries")
            conn.execute("DELETE FROM scans")
            conn.execute("DELETE FROM projects")
            conn.execute("DELETE FROM settings")
        with self.connect() as conn:
            conn.isolation_level = None  # autocommit, required by VACUUM
            conn.execute("VACUUM")

    def delete_file(self) -> None:
        """Delete the database file and its WAL/SHM companions (best effort)."""
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(self._path) + suffix)
            candidate.unlink(missing_ok=True)

    def backup_to(self, destination: Path) -> Path:
        """Write a consistent snapshot using SQLite's online backup API.

        Copying a live WAL database with ``shutil.copy`` can miss committed
        frames. The backup API gives a single-file snapshot while readers and
        writers continue to use the source database.
        """
        destination = destination.expanduser().resolve()
        if destination == self._path.resolve():
            raise StorageError("backup destination must differ from the live database")
        if destination.exists():
            raise StorageError(f"backup destination already exists: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.connect() as source, closing(sqlite3.connect(destination)) as target:
                source.backup(target)
                target.commit()
        except sqlite3.Error as exc:
            destination.unlink(missing_ok=True)
            raise StorageError(f"database backup failed: {exc}") from exc
        self._assert_integrity(destination, label="backup")
        return destination

    def restore_from(self, source: Path) -> None:
        """Replace the live database with a validated CryptaLoom backup."""
        source = source.expanduser().resolve()
        if source == self._path.resolve():
            raise StorageError("restore source must differ from the live database")
        if not source.is_file():
            raise StorageError(f"backup file not found: {source}")
        self._assert_integrity(source, label="backup")
        try:
            with closing(sqlite3.connect(source)) as backup, self.connect() as target:
                backup.row_factory = sqlite3.Row
                if not self._has_migration_table(backup):
                    raise StorageError("restore source is not a CryptaLoom database")
                row = backup.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
                version = int(row["v"]) if row and row["v"] is not None else 0
                if version > LATEST_VERSION:
                    raise StorageError(
                        f"backup schema version {version} is newer than this build "
                        f"supports ({LATEST_VERSION}); upgrade CryptaLoom before restoring"
                    )
                backup.backup(target)
                target.commit()
        except sqlite3.Error as exc:
            raise StorageError(f"database restore failed: {exc}") from exc
        self._assert_integrity(self._path, label="restored database")
        self.migrate()

    def _assert_integrity(self, path: Path, *, label: str) -> None:
        try:
            with closing(sqlite3.connect(path)) as conn:
                row = conn.execute("PRAGMA integrity_check").fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"{label} cannot be opened: {exc}") from exc
        if row is None or row[0] != "ok":
            detail = row[0] if row else "no result"
            raise StorageError(f"{label} failed SQLite integrity_check: {detail}")

    @staticmethod
    def _has_migration_table(conn: sqlite3.Connection) -> bool:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
        ).fetchone()
        return row is not None
