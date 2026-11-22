"""Repository behaviour against a real SQLite file."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from cryptaloom.core.enums import ScanStatus
from cryptaloom.core.errors import ConfigurationError, ConflictError, NotFoundError
from cryptaloom.core.models import ScanConfig
from cryptaloom.storage.repositories import DEFAULT_SETTINGS


class TestProjects:
    def test_roundtrip_preserves_fields(self, repos, make_project) -> None:
        project = make_project()
        repos["projects"].add(project)
        loaded = repos["projects"].get(project.project_id)
        assert loaded.name == project.name
        assert loaded.root_path == project.root_path
        assert loaded.created_at == project.created_at
        assert loaded.scan_config.max_depth == project.scan_config.max_depth

    def test_duplicate_root_is_rejected(self, repos, make_project) -> None:
        project = make_project()
        repos["projects"].add(project)
        duplicate = make_project(project_id="prj_ffffffffffffffffffffffff")
        with pytest.raises(ConflictError, match="already registered"):
            repos["projects"].add(duplicate)

    def test_unknown_id_raises(self, repos) -> None:
        with pytest.raises(NotFoundError):
            repos["projects"].get("prj_000000000000000000000000")

    def test_find_by_root_returns_none_when_absent(self, repos, make_project) -> None:
        assert repos["projects"].find_by_root("/nope") is None
        project = make_project()
        repos["projects"].add(project)
        assert repos["projects"].find_by_root(project.root_path) is not None

    def test_scan_config_update_is_persisted(self, repos, make_project) -> None:
        project = make_project()
        repos["projects"].add(project)
        when = project.updated_at + timedelta(minutes=5)
        repos["projects"].update_scan_config(
            project.project_id, ScanConfig(max_depth=3, excluded_dirs=("vendor",)), when
        )
        loaded = repos["projects"].get(project.project_id)
        assert loaded.scan_config.max_depth == 3
        assert loaded.scan_config.excluded_dirs == ("vendor",)
        assert loaded.updated_at == when

    def test_delete_reports_whether_a_row_existed(self, repos, make_project) -> None:
        project = make_project()
        repos["projects"].add(project)
        assert repos["projects"].delete(project.project_id) is True
        assert repos["projects"].delete(project.project_id) is False

    def test_count_reflects_rows(self, repos, make_project) -> None:
        assert repos["projects"].count() == 0
        repos["projects"].add(make_project())
        assert repos["projects"].count() == 1


class TestScans:
    def _store(self, repos, make_project, make_scan_run, **overrides):
        project = make_project()
        repos["projects"].add(project)
        run = make_scan_run(project_id=project.project_id, **overrides)
        return repos["scans"].create(run)

    def test_create_and_read_back(self, repos, make_project, make_scan_run) -> None:
        run = self._store(repos, make_project, make_scan_run, summary={"files_scanned": 4})
        loaded = repos["scans"].get(run.scan_id)
        assert loaded.status is ScanStatus.COMPLETED
        assert loaded.summary == {"files_scanned": 4}
        assert loaded.finished_at == run.finished_at

    def test_terminal_state_requires_finished_at(self, make_scan_run) -> None:
        # The invariant lives in the domain model, so an invalid run can never
        # reach SQL in the first place: the factory call itself is what fails.
        with pytest.raises(ValueError, match="requires finished_at"):
            make_scan_run(finished_at=None)

    def test_recent_orders_by_start_time(self, repos, make_project, make_scan_run) -> None:
        project = make_project()
        repos["projects"].add(project)
        now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
        repos["scans"].create(
            make_scan_run(
                project_id=project.project_id,
                scan_id="scn_" + "a" * 24,
                started_at=now - timedelta(hours=2),
                finished_at=now - timedelta(hours=1),
            )
        )
        repos["scans"].create(
            make_scan_run(
                project_id=project.project_id,
                scan_id="scn_" + "b" * 24,
                started_at=now - timedelta(minutes=5),
                finished_at=now,
            )
        )
        order = [scan.scan_id for scan in repos["scans"].recent(project_id=project.project_id)]
        assert order == ["scn_" + "b" * 24, "scn_" + "a" * 24]

    def test_entries_are_stored_and_aggregated(self, repos, make_project, make_scan_run) -> None:
        run = self._store(repos, make_project, make_scan_run)
        written = repos["scans"].save_entries(
            run.scan_id,
            [
                ("src/a.py", "source", "python", 10, None),
                ("src/b.c", "source", "c", 20, None),
                (".git", "excluded_dir", None, None, "excluded_directory"),
            ],
        )
        assert written == 3
        assert repos["scans"].entry_counts(run.scan_id) == {
            "source": 2,
            "excluded_dir": 1,
        }
        assert repos["scans"].language_totals() == {"python": 1, "c": 1}
        only_source = repos["scans"].entries(run.scan_id, entry_type="source", limit=10)
        assert [entry.path for entry in only_source] == ["src/a.py", "src/b.c"]

    def test_entries_are_scoped_to_their_scan(self, repos, make_project, make_scan_run) -> None:
        first = self._store(repos, make_project, make_scan_run)
        second_run = make_scan_run(project_id=first.project_id, scan_id="scn_" + "c" * 24)
        repos["scans"].create(second_run)
        repos["scans"].save_entries(first.scan_id, [("a.py", "source", "python", 1, None)])
        assert repos["scans"].entries(second_run.scan_id) == []

    def test_mark_interrupted_only_touches_active_runs(
        self, repos, make_project, make_scan_run
    ) -> None:
        project = make_project()
        repos["projects"].add(project)
        now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
        running = make_scan_run(
            project_id=project.project_id,
            scan_id="scn_" + "d" * 24,
            status=ScanStatus.RUNNING,
            finished_at=None,
        )
        done = make_scan_run(
            project_id=project.project_id,
            scan_id="scn_" + "e" * 24,
            status=ScanStatus.COMPLETED,
        )
        repos["scans"].create(running)
        repos["scans"].create(done)

        interrupted = repos["scans"].mark_interrupted(now, "interrupted by test")
        assert interrupted == [running.scan_id]
        recovered = repos["scans"].get(running.scan_id)
        assert recovered.status is ScanStatus.FAILED
        assert recovered.finished_at == now
        assert "interrupted by test" in recovered.errors
        assert repos["scans"].get(done.scan_id).status is ScanStatus.COMPLETED

    def test_coverage_totals_ignore_exclusions(self, repos, make_project, make_scan_run) -> None:
        run = self._store(repos, make_project, make_scan_run)
        repos["scans"].save_entries(
            run.scan_id,
            [
                ("a.py", "source", "python", 100, None),
                ("requirements.txt", "manifest", None, 50, None),
                (".git", "excluded_dir", None, None, "excluded_directory"),
            ],
        )
        assert repos["scans"].coverage_totals() == {"files": 2, "bytes": 150}

    def test_counts_on_empty_database_are_zero(self, repos) -> None:
        assert repos["scans"].counts() == {
            "scans_total": 0,
            "scans_finished": 0,
            "scans_active": 0,
        }


class TestSettings:
    def test_defaults_are_returned_for_a_new_database(self, repos) -> None:
        values = repos["settings"].all()
        assert set(values) == set(DEFAULT_SETTINGS)
        assert values["default_scan_config"]["max_depth"] == 64

    def test_set_overrides_default(self, repos) -> None:
        repos["settings"].set("default_scan_config", {"max_depth": 5})
        assert repos["settings"].all()["default_scan_config"] == {"max_depth": 5}

    def test_unknown_key_is_refused(self, repos) -> None:
        with pytest.raises(ConflictError, match="unknown setting"):
            repos["settings"].set("telemetry", True)

    def test_invalid_value_never_reaches_the_table(self, repos) -> None:
        """A bad shape must fail here, not on the next read."""
        with pytest.raises(ConfigurationError, match="max_depth"):
            repos["settings"].set("default_scan_config", {"max_depth": 0})
        assert repos["settings"].all()["default_scan_config"]["max_depth"] == 64


class TestDeleteAllData:
    def test_removes_rows_but_keeps_schema(
        self, repos, make_project, make_scan_run, database
    ) -> None:
        project = make_project()
        repos["projects"].add(project)
        repos["scans"].create(make_scan_run(project_id=project.project_id))

        database.delete_all_data()

        assert repos["projects"].count() == 0
        assert repos["scans"].counts()["scans_total"] == 0
        assert database.current_version() >= 1
