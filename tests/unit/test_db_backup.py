"""Database backup and restore tests (v1.0)."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from cryptaloom.storage.db import StorageError


def test_backup_is_consistent_and_restore_round_trips(database, repos, project_service, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("import hashlib\nhashlib.sha256(b'x')\n", encoding="utf-8")
    project = project_service.add(root)
    backup = database.backup_to(tmp_path / "backups" / "round-trip.db")

    database.delete_all_data()
    assert repos["projects"].list_all() == []

    database.restore_from(backup)
    assert repos["projects"].get(project.project_id).name == project.name


def test_backup_refuses_to_overwrite_or_copy_the_live_database(database, tmp_path):
    occupied = tmp_path / "same.db"
    occupied.write_text("occupied", encoding="utf-8")
    with pytest.raises(StorageError, match="already exists"):
        database.backup_to(occupied)
    with pytest.raises(StorageError, match="must differ"):
        database.backup_to(database.path)


def test_restore_rejects_a_non_cryptaloom_or_corrupt_file(database, tmp_path):
    foreign = tmp_path / "foreign.db"
    with closing(sqlite3.connect(foreign)) as conn:
        conn.execute("CREATE TABLE unrelated (id INTEGER)")
        conn.commit()

    with pytest.raises(StorageError, match="not a CryptaLoom database"):
        database.restore_from(foreign)

    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"not a sqlite file")
    with pytest.raises(StorageError, match="cannot be opened"):
        database.restore_from(corrupt)
