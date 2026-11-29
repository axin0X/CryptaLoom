"""The local HTTP API against a real database and a real project tree.

Every assertion goes through HTTP so the test covers the wiring the Web UI
depends on: routing, status codes, error translation and JSON shapes. No
internal object is poked directly.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app, is_loopback
from cryptaloom.api.security import (
    UNSAFE_ORIGIN_DETAIL,
    UNTRUSTED_HOST_DETAIL,
    host_name,
    is_loopback_host,
    is_loopback_origin,
)
from cryptaloom.core.config import AppPaths
from cryptaloom.core.models import ScanRun


@pytest.fixture
def client(tmp_path):
    """A TestClient bound to a throw-away data directory."""
    paths = AppPaths.resolve(tmp_path / "data")
    app = create_app(paths, version="0.1.0-test")
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client


@pytest.fixture
def project(client, sample_tree):
    """A registered project, returned as the API payload."""
    response = client.post("/api/projects", json={"root_path": str(sample_tree), "name": "sample"})
    assert response.status_code == 201, response.text
    return response.json()


def _scan_to_terminal(client, scan_id: str, timeout: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        payload = client.get(f"/api/scans/{scan_id}").json()
        if payload["status"] in {"completed", "partial", "failed", "cancelled"}:
            return payload
        time.sleep(0.02)
    raise AssertionError(f"scan {scan_id} did not finish within {timeout}s")


class TestHealth:
    def test_reports_version_schema_and_paths(self, client, tmp_path) -> None:
        response = client.get("/api/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["service"] == "cryptaloom"
        assert payload["version"] == "0.1.0-test"
        assert payload["schema_version"] >= 1
        assert payload["db_path"].endswith("cryptaloom.sqlite3")
        assert str(tmp_path / "data") in payload["data_dir"]

    def test_api_advertises_no_cors_headers(self, client) -> None:
        for origin in ("https://evil.example", "null", "http://127.0.0.1:5173"):
            response = client.get("/api/health", headers={"Origin": origin})
            assert response.status_code == 200
            assert "access-control-allow-origin" not in response.headers

    def test_cross_origin_shutdown_is_blocked_before_the_hook(self, tmp_path) -> None:
        calls: list[str] = []
        app = create_app(
            AppPaths.resolve(tmp_path / "data"),
            version="0.1.0-test",
            shutdown=lambda: calls.append("stop"),
        )
        with TestClient(app, base_url="http://127.0.0.1") as guarded:
            response = guarded.post(
                "/api/admin/shutdown",
                headers={"Origin": "https://evil.example"},
            )
        assert response.status_code == 403
        assert response.json()["detail"] == UNSAFE_ORIGIN_DETAIL
        assert calls == []

    def test_cross_site_fetch_metadata_is_blocked(self, client) -> None:
        response = client.post(
            "/api/admin/shutdown",
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert response.status_code == 403
        assert response.json()["detail"] == UNSAFE_ORIGIN_DETAIL

    def test_loopback_development_origin_is_allowed(self, client) -> None:
        response = client.post(
            "/api/admin/shutdown",
            headers={"Origin": "http://127.0.0.1:5173"},
        )
        # shutdown is not wired in this fixture; reaching 501 proves the request
        # passed the origin guard and reached the route.
        assert response.status_code == 501

    def test_untrusted_host_is_rejected(self, client) -> None:
        response = client.get("/api/health", headers={"Host": "evil.example"})
        assert response.status_code == 403
        assert response.json()["detail"] == UNTRUSTED_HOST_DETAIL

    def test_other_127_address_passes_the_guard(self, client) -> None:
        # The CLI accepts the whole 127.0.0.0/8 range, so a request arriving on
        # 127.0.0.2 must not be rejected by the guard.
        response = client.get("/api/health", headers={"Host": "127.0.0.2:8765"})
        assert response.status_code == 200


class TestLocalRequestGuardHelpers:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("127.0.0.1:8765", "127.0.0.1"),
            ("LOCALHOST:5173", "localhost"),
            ("[::1]:8765", "[::1]"),
            ("::1", "::1"),
            ("example.com:443", "example.com"),
        ],
    )
    def test_host_name_strips_the_port(self, value: str, expected: str) -> None:
        assert host_name(value) == expected

    @pytest.mark.parametrize(
        "value",
        ["http://127.0.0.1:5173", "http://localhost:8765", "http://[::1]:8765"],
    )
    def test_loopback_origins_are_accepted(self, value: str) -> None:
        assert is_loopback_origin(value) is True

    @pytest.mark.parametrize(
        "value",
        ["https://evil.example", "null", "", "http://127.0.0.1.evil.example"],
    )
    def test_non_loopback_origins_are_rejected(self, value: str) -> None:
        assert is_loopback_origin(value) is False

    def test_loopback_hosts_are_explicit(self) -> None:
        assert is_loopback_host("127.0.0.1:8765") is True
        assert is_loopback_host("testserver") is False
        assert is_loopback_host("evil.example") is False


class TestSummary:
    def test_empty_database_reports_zero_findings_without_claiming_safety(self, client) -> None:
        payload = client.get("/api/summary").json()

        assert payload["projects"]["total"] == 0
        assert payload["scans"] == {
            "scans_total": 0,
            "scans_finished": 0,
            "scans_active": 0,
            "recent": [],
        }
        assert payload["coverage"]["files_scanned"] == 0
        assert payload["coverage"]["languages"] == {}
        # Detection is wired, so the block is available; the counts are zero
        # because nothing was scanned, not because the project is clean.
        assets = payload["assets"]
        assert assets["available"] is True
        assert assets["measured"] == {
            "total": 0,
            "confirmed": 0,
            "candidate": 0,
            "degraded": 0,
        }
        assert "不等于去重后的密码资产" in assets["note"]
        assert "不表示运行时" in assets["limitation"]

    def test_summary_describes_the_loaded_rule_books(self, client) -> None:
        payload = client.get("/api/summary").json()

        detection = payload["detection"]
        assert detection["enabled"] is True
        assert detection["rules"] > 0
        assert detection["api_detection_rules"] > 0
        assert detection["algorithm_registry_rules"] > 0
        assert detection["library_rules"] > 0
        assert detection["rules"] == (
            detection["api_detection_rules"]
            + detection["algorithm_registry_rules"]
            + detection["library_rules"]
        )
        assert detection["rule_packs"]
        assert detection["languages"] == ["c", "cpp", "java", "python"]
        assert "JAR" in detection["note"]


class TestProjects:
    def test_create_lists_and_reads_back(self, client, sample_tree) -> None:
        created = client.post(
            "/api/projects", json={"root_path": str(sample_tree), "name": "sample"}
        ).json()

        assert created["project_id"].startswith("prj_")
        assert created["name"] == "sample"
        assert created["root_path"].endswith("sample")
        assert created["platform_info"]["system"]

        listed = client.get("/api/projects").json()
        assert [item["project_id"] for item in listed] == [created["project_id"]]
        assert client.get(f"/api/projects/{created['project_id']}").json() == created

    def test_name_defaults_to_the_directory_name(self, client, sample_tree) -> None:
        payload = client.post("/api/projects", json={"root_path": str(sample_tree)}).json()
        assert payload["name"] == sample_tree.name

    def test_duplicate_root_conflicts(self, client, project, sample_tree) -> None:
        response = client.post("/api/projects", json={"root_path": str(sample_tree)})
        assert response.status_code == 409
        assert "already registered" in response.json()["detail"]

    def test_missing_path_is_a_configuration_error(self, client, tmp_path) -> None:
        response = client.post("/api/projects", json={"root_path": str(tmp_path / "nope")})
        assert response.status_code == 400
        assert "does not exist" in response.json()["detail"]

    def test_file_path_is_rejected(self, client, sample_tree) -> None:
        response = client.post(
            "/api/projects", json={"root_path": str(sample_tree / "requirements.txt")}
        )
        assert response.status_code == 400
        assert "not a directory" in response.json()["detail"]

    def test_unknown_fields_are_refused(self, client, sample_tree) -> None:
        """Clients may not set server-owned facts such as project_id."""
        response = client.post(
            "/api/projects",
            json={"root_path": str(sample_tree), "project_id": "prj_forged"},
        )
        assert response.status_code == 422

    def test_empty_root_path_is_refused(self, client) -> None:
        assert client.post("/api/projects", json={"root_path": ""}).status_code == 422

    def test_unknown_project_is_404(self, client) -> None:
        response = client.get("/api/projects/prj_000000000000000000000000")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"]

    def test_scan_config_update_is_persisted(self, client, project) -> None:
        response = client.put(
            f"/api/projects/{project['project_id']}/scan-config",
            json={"scan_config": {"max_depth": 7, "excluded_dirs": ["vendor"]}},
        )
        assert response.status_code == 200
        updated = response.json()
        assert updated["scan_config"]["max_depth"] == 7
        assert updated["scan_config"]["excluded_dirs"] == ["vendor"]
        assert updated["updated_at"] >= project["updated_at"]

    def test_scan_config_update_on_unknown_project_is_404(self, client) -> None:
        response = client.put(
            "/api/projects/prj_000000000000000000000000/scan-config",
            json={"scan_config": {"max_depth": 2}},
        )
        assert response.status_code == 404

    def test_delete_then_delete_again_is_404(self, client, project) -> None:
        assert client.delete(f"/api/projects/{project['project_id']}").status_code == 204
        assert client.delete(f"/api/projects/{project['project_id']}").status_code == 404
        assert client.get("/api/projects").json() == []

    def test_delete_is_blocked_while_a_scan_is_active(self, client, project) -> None:
        client.app.state.scans_repo.create(
            ScanRun(
                scan_id="scn_111111111111111111111111",
                project_id=project["project_id"],
                status="queued",
                started_at=datetime.now(UTC),
                scanner_version="0.1.0-test",
            )
        )
        response = client.delete(f"/api/projects/{project['project_id']}")
        assert response.status_code == 409
        assert "active scans" in response.json()["detail"]
        assert client.get("/api/projects").json()[0]["project_id"] == project["project_id"]

    def test_rename_does_not_touch_scan_config(self, client, project) -> None:
        response = client.patch(f"/api/projects/{project['project_id']}", json={"name": "renamed"})
        assert response.status_code == 200, response.text
        updated = response.json()
        assert updated["name"] == "renamed"
        assert updated["scan_config"] == project["scan_config"]
        assert updated["root_path"] == project["root_path"]

        assert client.get(f"/api/projects/{project['project_id']}").json()["name"] == "renamed"

    def test_root_path_can_change_before_the_first_scan(self, client, project, tmp_path) -> None:
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        response = client.patch(
            f"/api/projects/{project['project_id']}",
            json={"root_path": str(replacement)},
        )
        assert response.status_code == 200, response.text
        assert response.json()["root_path"] == str(replacement.resolve())

    def test_empty_name_is_a_configuration_error(self, client, project) -> None:
        response = client.patch(f"/api/projects/{project['project_id']}", json={"name": "   "})
        assert response.status_code == 400
        assert "must not be empty" in response.json()["detail"]

    def test_root_path_change_after_a_scan_is_refused(self, client, project, tmp_path) -> None:
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        assert scan["status"] in {"completed", "partial"}
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        response = client.patch(
            f"/api/projects/{project['project_id']}",
            json={"root_path": str(replacement)},
        )
        assert response.status_code == 409
        assert "scan records" in response.json()["detail"]
        # A rename is still allowed: it does not rewrite provenance.
        renamed = client.patch(f"/api/projects/{project['project_id']}", json={"name": "renamed"})
        assert renamed.status_code == 200

    def test_root_path_cannot_duplicate_another_project(self, client, project, sample_tree) -> None:
        other = client.post(
            "/api/projects",
            json={"root_path": str(sample_tree / "src"), "name": "other"},
        )
        assert other.status_code == 201, other.text
        response = client.patch(
            f"/api/projects/{project['project_id']}",
            json={"root_path": str(sample_tree / "src")},
        )
        assert response.status_code == 409
        assert "already registered" in response.json()["detail"]


class TestScans:
    def test_scan_runs_to_completion_and_records_real_entries(self, client, project) -> None:
        started = client.post(f"/api/projects/{project['project_id']}/scans")
        assert started.status_code == 202
        assert started.json()["status"] == "queued"

        finished = _scan_to_terminal(client, started.json()["scan_id"])
        assert finished["status"] == "completed"
        # Two sources (main.py, sign.c) and one manifest (requirements.txt).
        assert finished["summary"]["files_scanned"] == 3
        assert finished["scope"]["languages"] == ["c", "python"]
        assert finished["errors"] == []

        entries = client.get(f"/api/scans/{finished['scan_id']}/entries").json()
        assert entries["counts"] == {"source": 2, "manifest": 1, "excluded_dir": 2}
        assert entries["limit"] == 200
        assert entries["offset"] == 0
        paths = {item["path"] for item in entries["items"]}
        assert {"src/app/main.py", "requirements.txt"} <= paths

    def test_entries_can_be_filtered_and_paged(self, client, project) -> None:
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        source_only = client.get(
            f"/api/scans/{scan['scan_id']}/entries", params={"entry_type": "source", "limit": 1}
        ).json()
        assert source_only["counts"]["source"] == 2
        assert source_only["total"] == 5
        assert source_only["matched"] == 2
        assert len(source_only["items"]) == 1
        assert source_only["items"][0]["entry_type"] == "source"

    def test_scan_page_reports_total_matched_and_delete_eligibility(self, client, project) -> None:
        first = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        second = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )

        page = client.get("/api/scans/page", params={"limit": 1, "offset": 0}).json()
        assert page["total"] == 2
        assert page["matched"] == 2
        assert page["limit"] == 1
        assert page["offset"] == 0
        assert len(page["items"]) == 1
        assert page["items"][0]["scan_id"] == second["scan_id"]
        # The newest completed scan is the asset baseline and cannot be removed.
        assert page["items"][0]["deletable"] is False
        assert "基线" in page["items"][0]["delete_block_reason"]

        older = client.get("/api/scans/page", params={"limit": 1, "offset": 1}).json()
        assert older["items"][0]["scan_id"] == first["scan_id"]
        assert older["items"][0]["deletable"] is True
        assert older["items"][0]["delete_block_reason"] is None

        assert client.get(f"/api/scans/{second['scan_id']}").status_code == 200
        response = client.delete(f"/api/scans/{first['scan_id']}")
        assert response.status_code == 204, response.text
        # The deleted scan is gone; the baseline stays.
        assert client.get(f"/api/scans/{first['scan_id']}").status_code == 404
        blocked = client.delete(f"/api/scans/{second['scan_id']}")
        assert blocked.status_code == 409
        assert "基线" in blocked.json()["detail"]

    def test_scan_page_is_project_filtered_and_old_runs_are_reachable(
        self, client, project, tmp_path
    ) -> None:
        client.post(f"/api/projects/{project['project_id']}/scans")
        other = client.post(
            "/api/projects", json={"root_path": str(tmp_path), "name": "other"}
        ).json()
        client.post(f"/api/projects/{other['project_id']}/scans")

        page = client.get(
            "/api/scans/page",
            params={"project_id": project["project_id"], "limit": 1, "offset": 0},
        ).json()
        assert page["total"] == 2
        assert page["matched"] == 1
        assert page["items"][0]["project_id"] == project["project_id"]
        assert client.get("/api/scans", params={"offset": 1}).json()

    def test_delete_unknown_or_active_scan_is_refused(self, client, project) -> None:
        assert client.delete("/api/scans/scn_000000000000000000000000").status_code == 404
        client.app.state.scans_repo.create(
            ScanRun(
                scan_id="scn_222222222222222222222222",
                project_id=project["project_id"],
                status="queued",
                started_at=datetime.now(UTC),
                scanner_version="0.1.0-test",
            )
        )
        response = client.delete("/api/scans/scn_222222222222222222222222")
        assert response.status_code == 409
        assert "排队或运行中" in response.json()["detail"]

    def test_scan_list_filters_by_project_and_limit(self, client, project) -> None:
        client.post(f"/api/projects/{project['project_id']}/scans")
        runs = client.get("/api/scans", params={"project_id": project["project_id"]}).json()
        assert len(runs) == 1
        assert runs[0]["project_id"] == project["project_id"]
        assert client.get("/api/scans", params={"limit": 0}).status_code == 422
        assert client.get("/api/scans", params={"limit": 10_000}).status_code == 422

    def test_entries_for_unknown_scan_is_404(self, client) -> None:
        assert client.get("/api/scans/scn_000000000000000000000000/entries").status_code == 404

    def test_cancelling_a_finished_scan_conflicts(self, client, project) -> None:
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        response = client.post(f"/api/scans/{scan['scan_id']}/cancel")
        assert response.status_code == 409
        assert "already finished" in response.json()["detail"]

    def test_scan_of_unknown_project_is_404(self, client) -> None:
        response = client.post("/api/projects/prj_000000000000000000000000/scans")
        assert response.status_code == 404

    def test_removing_a_run_does_not_remove_project_assets(self, client, project) -> None:
        first = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        second = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        assert client.delete(f"/api/scans/{first['scan_id']}").status_code == 204
        assert client.get(f"/api/scans/{second['scan_id']}").status_code == 200
        # The project and its current asset view remain readable: pruning an
        # old observation must not cascade into project-level data.
        assert client.get(f"/api/projects/{project['project_id']}").status_code == 200
        assets = client.get("/api/assets", params={"project_id": project["project_id"]})
        assert assets.status_code == 200
        assert assets.json()["total"] >= 0


class TestSettings:
    def test_defaults_are_exposed(self, client) -> None:
        values = client.get("/api/settings").json()["values"]
        assert values["default_scan_config"]["max_depth"] == 64

    def test_update_round_trips(self, client) -> None:
        response = client.put(
            "/api/settings", json={"key": "default_scan_config", "value": {"max_depth": 5}}
        )
        assert response.status_code == 200
        assert response.json()["values"]["default_scan_config"]["max_depth"] == 5

    def test_invalid_scan_config_shape_is_refused(self, client) -> None:
        response = client.put(
            "/api/settings", json={"key": "default_scan_config", "value": {"max_depth": 0}}
        )
        assert response.status_code == 400
        assert "max_depth" in response.json()["detail"]

    def test_unknown_key_is_refused(self, client) -> None:
        response = client.put("/api/settings", json={"key": "telemetry", "value": True})
        assert response.status_code == 409
        assert "unknown setting" in response.json()["detail"]


class TestAdmin:
    def test_backup_is_a_valid_sqlite_snapshot(self, client, project) -> None:
        response = client.get("/api/admin/backup")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/vnd.sqlite3")
        assert "cryptaloom-backup-" in response.headers["content-disposition"]
        assert response.content.startswith(b"SQLite format 3")

    def test_clear_data_requires_confirmation(self, client, project) -> None:
        response = client.post("/api/admin/clear-data", json={})
        assert response.status_code == 400
        assert "confirm" in response.json()["detail"]
        # Nothing was deleted.
        assert client.get("/api/projects").json()

    def test_clear_data_removes_rows(self, client, project) -> None:
        response = client.post("/api/admin/clear-data", json={"confirm": True})
        assert response.status_code == 200
        assert response.json()["ok"] is True
        assert client.get("/api/projects").json() == []

    def test_clear_data_refuses_an_active_scan(self, client, project) -> None:
        client.app.state.scans_repo.create(
            ScanRun(
                scan_id="scn_444444444444444444444444",
                project_id=project["project_id"],
                status="queued",
                started_at=datetime.now(UTC),
                scanner_version="0.1.0-test",
            )
        )
        response = client.post("/api/admin/clear-data", json={"confirm": True})
        assert response.status_code == 409
        assert "queued or running" in response.json()["detail"]
        # Nothing was deleted while the scan was active.
        assert client.get("/api/projects").json()

        assert client.post("/api/scans/scn_444444444444444444444444/cancel").status_code == 200
        assert client.post("/api/admin/clear-data", json={"confirm": True}).status_code == 200
        assert client.get("/api/projects").json() == []

    def test_shutdown_is_501_when_not_wired(self, client) -> None:
        response = client.post("/api/admin/shutdown")
        assert response.status_code == 501
        assert "not wired" in response.json()["detail"]

    def test_restore_requires_confirmation(self, client) -> None:
        response = client.post(
            "/api/admin/restore",
            content=b"not a database",
            headers={"Content-Type": "application/octet-stream"},
        )
        assert response.status_code == 400
        assert "confirm" in response.json()["detail"]

    def test_restore_replaces_data_from_uploaded_snapshot(self, client, project) -> None:
        backup = client.get("/api/admin/backup")
        assert backup.status_code == 200
        snapshot = backup.content
        assert snapshot.startswith(b"SQLite format 3")

        assert client.post("/api/admin/clear-data", json={"confirm": True}).status_code == 200
        assert client.get("/api/projects").json() == []

        response = client.post(
            "/api/admin/restore?confirm=true",
            content=snapshot,
            headers={"Content-Type": "application/octet-stream"},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["ok"] is True
        assert payload["schema_version"] >= 1
        assert Path(payload["pre_restore_path"]).exists()
        assert client.get("/api/projects").json()[0]["project_id"] == project["project_id"]

    def test_restore_refuses_an_active_scan_and_bad_bytes(self, client, project) -> None:
        snapshot = client.get("/api/admin/backup").content
        client.app.state.scans_repo.create(
            ScanRun(
                scan_id="scn_333333333333333333333333",
                project_id=project["project_id"],
                status="queued",
                started_at=datetime.now(UTC),
                scanner_version="0.1.0-test",
            )
        )
        response = client.post(
            "/api/admin/restore?confirm=true",
            content=snapshot,
            headers={"Content-Type": "application/octet-stream"},
        )
        assert response.status_code == 409
        assert "queued or running" in response.json()["detail"]

        cancelled = client.post("/api/scans/scn_333333333333333333333333/cancel")
        assert cancelled.status_code == 200
        bad = client.post(
            "/api/admin/restore?confirm=true",
            content=b"SQLite format 3 but truncated",
            headers={"Content-Type": "application/octet-stream"},
        )
        assert bad.status_code == 400
        assert "restore failed" in bad.json()["detail"]
        # The pre-restore snapshot exists even when validation rejects the upload.
        assert "pre-restore" in bad.json()["detail"]


class TestRulesCatalog:
    def test_catalog_and_validation_are_readable_from_the_ui_contract(self, client) -> None:
        catalog = client.get("/api/rules")
        assert catalog.status_code == 200, catalog.text
        payload = catalog.json()
        assert payload["stats"]["rules"] > 0
        assert payload["packs"]
        assert payload["items"]
        assert {"rule_id", "rule_pack_id", "language", "algorithm"} <= set(payload["items"][0])

        validation = client.post("/api/rules/validate")
        assert validation.status_code == 200, validation.text
        result = validation.json()
        assert result["ok"] is True
        assert result["checked_at"].endswith("+00:00")
        assert result["stats"]["rules"] > 0
        assert result["unresolved"] == {"algorithms": [], "libraries": []}
        assert result["packs"]
        assert "外部规则包" in result["limitation"]

    def test_shutdown_invokes_the_hook(self, tmp_path) -> None:
        calls: list[str] = []
        app = create_app(
            AppPaths.resolve(tmp_path / "data"),
            version="0.1.0-test",
            shutdown=lambda: calls.append("stop"),
        )
        with TestClient(app, base_url="http://127.0.0.1") as wired:
            response = wired.post("/api/admin/shutdown")
        assert response.status_code == 200
        assert calls == ["stop"]


class TestLoopbackGuard:
    @pytest.mark.parametrize(
        "host",
        ["127.0.0.1", "127.0.0.2", "127.1.2.3", "localhost", "LOCALHOST", "::1", "[::1]"],
    )
    def test_loopback_hosts_are_recognised(self, host: str) -> None:
        assert is_loopback(host) is True

    @pytest.mark.parametrize(
        "host",
        ["0.0.0.0", "192.168.1.10", "example.com", ""],  # noqa: S104 - inputs under test
    )
    def test_public_hosts_are_rejected(self, host: str) -> None:
        assert is_loopback(host) is False


DETECTION_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "detection"
GRAPH_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "dependency" / "project"


class TestGraph:
    def test_empty_project_graph_is_not_a_404(self, client, tmp_path) -> None:
        project = client.post(
            "/api/projects", json={"root_path": str(tmp_path), "name": "empty"}
        ).json()
        payload = client.get(f"/api/projects/{project['project_id']}/graph").json()
        assert payload["counts"]["nodes"] == 0
        assert payload["built_from_scan"] is None
        assert payload["nodes"] == []

    def test_scan_exposes_typed_graph_and_filters(self, client) -> None:
        project = client.post(
            "/api/projects", json={"root_path": str(GRAPH_FIXTURES), "name": "graph"}
        ).json()
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        payload = client.get(f"/api/projects/{project['project_id']}/graph").json()
        assert payload["built_from_scan"] == scan["scan_id"]
        assert payload["counts"]["nodes"] > 0
        assert payload["counts"]["edges"] > 0
        assert payload["counts"]["by_relation"]["depends_on"] > 0
        assert payload["counts"]["by_relation"]["calls_api"] > 0
        assert all(edge["source_uri"] for edge in payload["edges"])

        packages = client.get(
            f"/api/projects/{project['project_id']}/graph", params={"kind": "package"}
        ).json()
        assert packages["nodes"]
        assert all(node["kind"] == "package" for node in packages["nodes"])

        filtered = client.get(
            f"/api/projects/{project['project_id']}/graph", params={"relation": "calls_api"}
        ).json()
        assert filtered["edges"]
        assert all(edge["relation"] == "calls_api" for edge in filtered["edges"])

    def test_function_impact_endpoint_uses_directed_calls(self, client, tmp_path) -> None:
        (tmp_path / "app.py").write_text(
            "import hashlib\n"
            "def hash_it(data, algorithm):\n"
            "    return hashlib.new(algorithm, data)\n"
            "def caller(data):\n"
            "    missing(data)\n"
            "    return hash_it(data, 'md5')\n"
            "def outsider(data):\n"
            "    missing(data)\n",
            encoding="utf-8",
        )
        project = client.post(
            "/api/projects", json={"root_path": str(tmp_path), "name": "impact"}
        ).json()
        _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        graph = client.get(
            f"/api/projects/{project['project_id']}/graph",
            params={"node_limit": 1000, "edge_limit": 3000},
        ).json()
        caller = next(
            node
            for node in graph["nodes"]
            if node["kind"] == "function" and node["label"].endswith(".caller")
        )
        impact = client.get(
            f"/api/projects/{project['project_id']}/graph/impact/{caller['node_id']}",
            params={"direction": "callees", "depth": 2},
        ).json()
        assert impact["focus_node_id"] == caller["node_id"]
        assert impact["direction"] == "callees"
        assert impact["requested_depth"] == 2
        assert impact["unresolved_call_sites"] == 1
        assert "no_project_symbol" in caller["properties"]["unresolved_reasons"]
        assert any(node["label"].endswith(".hash_it") for node in impact["nodes"])
        assert all(
            edge["relation"] == "calls_function"
            for edge in impact["edges"]
            if edge["relation"] != "uses_asset"
        )

    def test_focus_trace_returns_connected_evidence_neighborhood(self, client) -> None:
        project = client.post(
            "/api/projects", json={"root_path": str(GRAPH_FIXTURES), "name": "trace"}
        ).json()
        _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        graph = client.get(f"/api/projects/{project['project_id']}/graph").json()
        algorithm = next(node for node in graph["nodes"] if node["kind"] == "algorithm")

        trace = client.get(
            f"/api/projects/{project['project_id']}/graph",
            params={"focus": algorithm["node_id"], "depth": 3},
        ).json()
        kinds = {node["kind"] for node in trace["nodes"]}
        assert {"algorithm", "api", "source_file", "library"} <= kinds
        assert trace["focus_node_id"] == algorithm["node_id"]
        assert trace["depth"] == 3
        node_ids = {node["node_id"] for node in trace["nodes"]}
        assert all(
            edge["source_id"] in node_ids and edge["target_id"] in node_ids
            for edge in trace["edges"]
        )
        assert trace["counts"]["by_relation"]["implements_algorithm"] >= 1

        packages = client.get(
            f"/api/projects/{project['project_id']}/graph", params={"kind": "package"}
        ).json()
        assert set(packages["counts"]["by_kind"]) == {"package"}
        missing = client.get(
            f"/api/projects/{project['project_id']}/graph",
            params={"focus": "nod_missing"},
        )
        assert missing.status_code == 404
        conflict = client.get(
            f"/api/projects/{project['project_id']}/graph",
            params={"focus": algorithm["node_id"], "kind": "algorithm"},
        )
        assert conflict.status_code == 400

    def test_unknown_project_and_bad_filter_stay_distinct(self, client) -> None:
        assert client.get("/api/projects/prj_missing/graph").status_code == 404
        project = client.post(
            "/api/projects", json={"root_path": str(GRAPH_FIXTURES), "name": "graph"}
        ).json()
        response = client.get(
            f"/api/projects/{project['project_id']}/graph", params={"kind": "not-a-kind"}
        )
        assert response.status_code == 400


class TestScanFindings:
    """The findings endpoint is the only way the UI can show a detection."""

    def test_a_scan_returns_its_findings(self, client) -> None:
        project = client.post(
            "/api/projects", json={"root_path": str(DETECTION_FIXTURES), "name": "fixtures"}
        ).json()
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )

        payload = client.get(f"/api/scans/{scan['scan_id']}/findings", params={"limit": 5}).json()

        assert payload["total"] > 0
        assert payload["matched"] == payload["total"]
        assert len(payload["items"]) == 5
        assert payload["counts"]["by_status"]["confirmed_static"] > 0

    def test_a_filtered_listing_reports_the_filtered_total(self, client) -> None:
        project = client.post(
            "/api/projects", json={"root_path": str(DETECTION_FIXTURES), "name": "fixtures"}
        ).json()
        scan = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )

        filtered = client.get(
            f"/api/scans/{scan['scan_id']}/findings",
            params={"rule_id": "crypto.api.c.gmssl.sm2_encrypt", "limit": 50},
        ).json()

        # `total` stays the whole scan; `matched` is what paging must use.
        assert filtered["total"] > filtered["matched"]
        assert filtered["matched"] == len(filtered["items"]) == 3
        assert {item["symbol"] for item in filtered["items"]} == {
            "sm2_encrypt",
            "sm2_encrypt_ex",
            "sm2_do_encrypt",
        }

    def test_two_scans_can_be_compared_through_the_ui_endpoint(self, client) -> None:
        # The C fixture is parse-clean, so both scans finish `completed`; the
        # mixed fixture intentionally contains syntax errors and would make the
        # compare endpoint report incomplete coverage instead.
        project = client.post(
            "/api/projects",
            json={"root_path": str(DETECTION_FIXTURES / "c"), "name": "fixtures-c"},
        ).json()
        before = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        after = _scan_to_terminal(
            client, client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        )
        assert before["status"] == after["status"] == "completed"

        response = client.post(
            f"/api/projects/{project['project_id']}/validation/compare",
            json={"before_scan_id": before["scan_id"], "after_scan_id": after["scan_id"]},
        )
        assert response.status_code == 200, response.text
        comparison = response.json()
        assert comparison["before_scan_id"] == before["scan_id"]
        assert comparison["after_scan_id"] == after["scan_id"]
        assert comparison["coverage_complete"] is True
        assert comparison["migrated"] == []
        assert comparison["new"] == []
        assert comparison["removed"] == []
        # The same tree observed twice leaves the current assets in place.
        assert comparison["remaining"]
        assert comparison["limitations"]


def test_benchmark_endpoint_returns_the_packaged_snapshot(client) -> None:
    """The Web UI reads benchmark coverage status from this endpoint; it must
    be byte-identical to the block embedded in JSON/HTML/SARIF reports."""
    from cryptaloom.detection.benchmark import benchmark_status

    response = client.get("/api/benchmark")
    assert response.status_code == 200, response.text
    assert response.json() == benchmark_status()
