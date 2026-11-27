"""Compatibility checks: old databases upgrade without losing projects."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from cryptaloom import __version__
from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths
from cryptaloom.rules.registry import build_builtin_registry
from cryptaloom.services.projects import ProjectService
from cryptaloom.storage.db import Database
from cryptaloom.storage.migrations import LATEST_VERSION, MIGRATIONS
from cryptaloom.storage.repositories import ProjectRepository, SettingsRepository


def _database_at_version(path: Path, target: int) -> Database:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = Database(path)
    with db.transaction() as conn:
        conn.execute(
            "CREATE TABLE schema_migrations ("
            "version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        for migration in MIGRATIONS:
            if migration.version > target:
                break
            for statement in migration.statements:
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) "
                "VALUES (?, ?, datetime('now'))",
                (migration.version, migration.name),
            )
    return db


def test_v7_database_upgrades_to_v9_and_keeps_the_project(tmp_path) -> None:
    assert LATEST_VERSION == 9

    old = _database_at_version(tmp_path / "old" / "cryptaloom.sqlite3", 7)
    assert old.current_version() == 7

    root = tmp_path / "project"
    root.mkdir()
    paths = AppPaths.resolve(tmp_path / "old")
    project_service = ProjectService(ProjectRepository(old), SettingsRepository(old), paths)
    project = project_service.add(root)

    applied = old.migrate()
    assert applied == [8, 9]
    assert old.current_version() == 9
    assert ProjectRepository(old).get(project.project_id).name == project.name


def test_v7_database_serves_api_after_v9_upgrade(tmp_path) -> None:
    old = _database_at_version(tmp_path / "old" / "cryptaloom.sqlite3", 7)
    root = tmp_path / "project"
    root.mkdir()
    paths = AppPaths.resolve(tmp_path / "old")
    project = ProjectService(ProjectRepository(old), SettingsRepository(old), paths).add(root)

    app = create_app(paths, registry=build_builtin_registry())
    with TestClient(app, base_url="http://127.0.0.1") as client:
        health = client.get("/api/health").json()
        assert health["version"] == __version__
        assert health["schema_version"] == 9
        projects = client.get("/api/projects").json()
        assert any(item["project_id"] == project.project_id for item in projects)


def test_v7_backup_restores_into_v9_and_migrates_forward(tmp_path) -> None:
    old = _database_at_version(tmp_path / "old" / "cryptaloom.sqlite3", 7)
    root = tmp_path / "project"
    root.mkdir()
    project = ProjectService(
        ProjectRepository(old), SettingsRepository(old), AppPaths.resolve(tmp_path / "old")
    ).add(root)
    backup = old.backup_to(tmp_path / "backups" / "v7.db")

    new = Database(tmp_path / "new" / "cryptaloom.sqlite3")
    new.path.parent.mkdir(parents=True)
    new.migrate()
    new.restore_from(backup)
    assert new.current_version() == 9
    assert ProjectRepository(new).get(project.project_id).name == project.name
