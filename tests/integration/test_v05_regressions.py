"""v0.5 regression scenarios found by the post-release audit.

These tests use one real SQLite database and a real project tree for every
scenario. They intentionally cross boundaries that the individual unit suites
cannot: multiple scans, source deletion, parameter refinement, report time
travel, graph-to-asset navigation and fixture labelling.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths


@pytest.fixture
def app_client(tmp_path):
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="0.5.0-regression")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client, app


def _create_project(client: TestClient, root: Path, name: str) -> dict:
    response = client.post("/api/projects", json={"root_path": str(root), "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _scan(client: TestClient, project_id: str, *, timeout: float = 20) -> dict:
    started = client.post(f"/api/projects/{project_id}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            assert scan["status"] in {"completed", "partial"}, scan
            return scan
        time.sleep(0.02)
    raise AssertionError("scan did not finish")


def _assets(client: TestClient, project_id: str, **params) -> dict:
    response = client.get("/api/assets", params={"project_id": project_id, **params})
    assert response.status_code == 200, response.text
    return response.json()


def _one_asset(client: TestClient, project_id: str, **params) -> dict:
    payload = _assets(client, project_id, **params)
    assert payload["matched"] == 1, json.dumps(payload, ensure_ascii=False)
    return payload["items"][0]


def test_line_shift_and_parameter_refinement_keep_one_reviewed_asset(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "lifecycle"
    root.mkdir()
    source = root / "service.py"
    source.write_text(
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import rsa\n"
        "\n"
        "\n"
        "def sign(data: bytes, padding_choice: object) -> bytes:\n"
        "    rsa_private = rsa.generate_private_key(public_exponent=65537, key_size=3072)\n"
        "    return rsa_private.sign(data, padding_choice, hashes.SHA256())\n",
        encoding="utf-8",
    )
    project = _create_project(client, root, "lifecycle")
    project_id = project["project_id"]
    first_scan = _scan(client, project_id)

    first = _one_asset(client, project_id, operation="sign")
    assert first["algorithm_id"] == "rsa"
    assert first["review_status"] == "needs_review"
    assert "padding" in first["unknown_fields"]
    original_id = first["asset_id"]
    original_line = first["source_locations"][0]["line_start"]

    # Same call, 7 blank lines later, and the previously unknown padding is now
    # a fully literal PSS object. Neither location nor parameter knowledge may
    # fork the asset or erase the human decision.
    source.write_text(
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import padding, rsa\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "def sign(data: bytes) -> bytes:\n"
        "    rsa_private = rsa.generate_private_key(public_exponent=65537, key_size=3072)\n"
        "    return rsa_private.sign(\n"
        "        data,\n"
        "        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),\n"
        "        hashes.SHA256(),\n"
        "    )\n",
        encoding="utf-8",
    )
    second_scan = _scan(client, project_id)

    second = _one_asset(client, project_id, operation="sign")
    assert second["asset_id"] == original_id
    assert second["review_status"] == "unreviewed", json.dumps(second, ensure_ascii=False)
    assert second["unknown_fields"] == [], json.dumps(second, ensure_ascii=False)
    assert second["finding_count"] == 2
    assert second["first_seen_scan_id"] == first_scan["scan_id"]
    assert second["last_seen_scan_id"] == second_scan["scan_id"]
    assert second["source_locations"][0]["line_start"] > original_line
    assert second["parameters"]["padding"] == "pss"
    accepted = client.put(
        "/api/assets/review",
        json={"asset_ids": [original_id], "review_status": "accepted"},
    )
    assert accepted.status_code == 200, accepted.text
    reviewed = _one_asset(client, project_id, operation="sign")
    assert reviewed["review_status"] == "accepted"
    current = _assets(client, project_id)
    assert current["summary"]["stale_total"] == 0


def test_deleted_source_asset_becomes_historical_and_is_excluded_by_default(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "deletion"
    root.mkdir()
    source = root / "old.py"
    source.write_text("import hashlib\nhashlib.sha256(b'old')\n", encoding="utf-8")
    project = _create_project(client, root, "deletion")
    project_id = project["project_id"]
    first_scan = _scan(client, project_id)

    first = _one_asset(client, project_id, algorithm="sha256")
    accepted = client.put(
        "/api/assets/review",
        json={"asset_ids": [first["asset_id"]], "review_status": "accepted"},
    )
    assert accepted.status_code == 200, accepted.text

    source.unlink()
    (root / "new.py").write_text("import hashlib\nhashlib.md5(b'new')\n", encoding="utf-8")
    second_scan = _scan(client, project_id)

    current = _assets(client, project_id, algorithm="sha256")
    assert current["matched"] == 0
    assert current["items"] == []
    stale = _one_asset(client, project_id, algorithm="sha256", include_stale="true")
    assert stale["asset_id"] == first["asset_id"]
    assert stale["is_current"] is False
    assert stale["review_status"] == "accepted"
    assert stale["first_seen_scan_id"] == first_scan["scan_id"]
    assert stale["last_seen_scan_id"] == first_scan["scan_id"]

    listing = _assets(client, project_id)
    assert listing["total"] == 1
    assert listing["items"][0]["algorithm_id"] == "md5"
    summary = listing["summary"]
    assert summary["current_total"] == 1
    assert summary["historical_total"] == 2
    assert summary["stale_total"] == 1
    assert summary["needs_review"] == 0
    history = _assets(client, project_id, include_stale="true")
    assert history["matched"] == 2
    assert len(history["items"]) == 2
    assert any(item["last_seen_scan_id"] != second_scan["scan_id"] for item in history["items"])


def test_dashboard_recent_and_asset_totals_come_from_the_database(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "dashboard"
    root.mkdir()
    (root / "hash.py").write_text(
        "import hashlib\nhashlib.md5(b'a')\nhashlib.sha256(b'b')\n", encoding="utf-8"
    )
    project = _create_project(client, root, "dashboard")
    scan = _scan(client, project["project_id"])

    payload = client.get("/api/summary").json()
    assert len(payload["scans"]["recent"]) == 1
    assert payload["scans"]["recent"][0]["scan_id"] == scan["scan_id"]
    assert payload["scans"]["recent"][0]["status"] == "completed"
    inventory = payload["asset_inventory"]
    assert inventory["total"] == 2
    assert inventory["current_total"] == 2
    assert inventory["historical_total"] == 2
    assert inventory["stale_total"] == 0
    assert inventory["needs_review"] == 0


def test_single_scan_report_excludes_later_assets_and_marks_graph_origin(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "report-time-travel"
    root.mkdir()
    (root / "old.py").write_text("import hashlib\nhashlib.md5(b'old')\n", encoding="utf-8")
    project = _create_project(client, root, "report-time-travel")
    first_scan = _scan(client, project["project_id"])

    (root / "later.py").write_text("import hashlib\nhashlib.sha256(b'later')\n", encoding="utf-8")
    second_scan = _scan(client, project["project_id"])

    first = client.get(
        f"/api/scans/{first_scan['scan_id']}/report", params={"format": "json"}
    ).json()
    assert first["asset_inventory"]["as_of_scan_id"] == first_scan["scan_id"]
    assert first["asset_inventory"]["total"] == 1
    assert {item["algorithm_id"] for item in first["asset_inventory"]["items"]} == {"md5"}
    assert first["asset_inventory"]["project_current_total"] == 2
    assert first["report_scope"]["asset_as_of_scan_id"] == first_scan["scan_id"]
    assert first["report_scope"]["graph_matches_selected_scan"] is False
    assert first["report_scope"]["graph_from_scan_id"] == second_scan["scan_id"]
    assert first["graph"]["matches_selected_scan"] is False
    assert first["coverage"]["findings_total"] == 1
    assert first["coverage"]["findings_exported"] == 1
    assert first["coverage"]["findings_truncated"] is False

    html = client.get(f"/api/scans/{first_scan['scan_id']}/report", params={"format": "html"}).text
    assert "扫描覆盖与未覆盖范围" in html
    assert "命中 1 条，报告导出 1 条" in html
    assert first_scan["scan_id"] in html
    assert "关系图不是本报告扫描的独立图" in html
    assert "资产快照：截至本扫描" in html
    assert "<h2>资产清单</h2>" in html
    assert "md5" in html

    later = client.get(
        f"/api/scans/{second_scan['scan_id']}/report", params={"format": "json"}
    ).json()
    assert later["asset_inventory"]["total"] == 2
    assert later["report_scope"]["graph_matches_selected_scan"] is True


def test_report_marks_finding_export_truncation_but_keeps_the_real_total(
    app_client, monkeypatch
) -> None:
    from cryptaloom.services import reports

    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "report-truncated"
    root.mkdir()
    (root / "hash.py").write_text(
        "import hashlib\nhashlib.md5(b'a')\nhashlib.sha1(b'b')\nhashlib.sha256(b'c')\n",
        encoding="utf-8",
    )
    project = _create_project(client, root, "report-truncated")
    scan = _scan(client, project["project_id"])

    monkeypatch.setattr(reports, "MAX_REPORT_FINDINGS", 2)
    payload = client.get(f"/api/scans/{scan['scan_id']}/report", params={"format": "json"}).json()
    assert payload["coverage"]["findings_total"] == 3
    assert payload["coverage"]["findings_exported"] == 2
    assert payload["coverage"]["findings_truncated"] is True
    # The time-of-scan asset snapshot is computed from all findings, not from
    # the truncated export list, so the inventory still sees three assets.
    assert payload["asset_inventory"]["total"] == 3


def test_graph_exposes_asset_nodes_that_open_the_exact_asset_detail(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "graph-assets"
    root.mkdir()
    (root / "hash.py").write_text(
        "import hashlib\nhashlib.md5(b'x')\nhashlib.sha256(b'y')\n", encoding="utf-8"
    )
    project = _create_project(client, root, "graph-assets")
    _scan(client, project["project_id"])

    graph = client.get(
        f"/api/projects/{project['project_id']}/graph",
        params={"node_limit": 2000, "edge_limit": 5000},
    ).json()
    asset_nodes = [node for node in graph["nodes"] if node["kind"] == "asset"]
    assert len(asset_nodes) == 2
    assert graph["counts"]["by_kind"]["asset"] == 2
    assert all(node["properties"]["asset_id"] for node in asset_nodes)
    assert any(
        edge["relation"] == "contains" and edge["target_id"] == asset_nodes[0]["node_id"]
        for edge in graph["edges"]
    )
    assert any(
        edge["relation"] == "implements_algorithm"
        and edge["source_id"] == asset_nodes[0]["node_id"]
        for edge in graph["edges"]
    )

    asset_id = asset_nodes[0]["properties"]["asset_id"]
    detail = client.get(f"/api/assets/{asset_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["asset"]["asset_id"] == asset_id
    assert detail.json()["asset"]["source_locations"]


def test_fixture_projects_are_explicitly_labelled_and_keep_their_own_assets(app_client) -> None:
    client, app = app_client
    base = Path(app.state.paths.data_dir).parent
    fixture_root = base / "fixture-root"
    fixture_root.mkdir()
    (fixture_root / "app.py").write_text(
        "import hashlib\nhashlib.sha256(b'fixture')\n", encoding="utf-8"
    )
    normal_root = base / "normal-root"
    normal_root.mkdir()
    (normal_root / "app.py").write_text(
        "import hashlib\nhashlib.md5(b'normal')\n", encoding="utf-8"
    )

    fixture = app.state.projects.add(fixture_root, name="[FIXTURE] regression", is_fixture=True)
    normal = _create_project(client, normal_root, "normal")
    _scan(client, fixture.project_id)
    _scan(client, normal["project_id"])

    listed = client.get("/api/projects").json()
    by_id = {item["project_id"]: item for item in listed}
    assert by_id[fixture.project_id]["is_fixture"] is True
    assert by_id[normal["project_id"]]["is_fixture"] is False

    fixture_assets = _assets(client, fixture.project_id)
    normal_assets = _assets(client, normal["project_id"])
    assert {item["algorithm_id"] for item in fixture_assets["items"]} == {"sha256"}
    assert {item["algorithm_id"] for item in normal_assets["items"]} == {"md5"}


def test_legacy_asset_identity_is_rebuilt_and_review_is_transferred(app_client) -> None:
    client, app = app_client
    root = Path(app.state.paths.data_dir).parent / "legacy-identity"
    root.mkdir()
    (root / "hash.py").write_text("import hashlib\nhashlib.md5(b'x')\n", encoding="utf-8")
    project = _create_project(client, root, "legacy-identity")
    project_id = project["project_id"]
    _scan(client, project_id)

    asset = _one_asset(client, project_id)
    accepted = client.put(
        "/api/assets/review",
        json={"asset_ids": [asset["asset_id"]], "review_status": "accepted"},
    )
    assert accepted.status_code == 200, accepted.text

    legacy_id = "ast_legacy00000000000000000001"
    with app.state.db.transaction() as conn:
        conn.execute("PRAGMA defer_foreign_keys = ON")
        conn.execute(
            "UPDATE crypto_assets SET asset_id = ? WHERE asset_id = ?",
            (legacy_id, asset["asset_id"]),
        )
        conn.execute(
            "UPDATE asset_findings SET asset_id = ? WHERE asset_id = ?",
            (legacy_id, asset["asset_id"]),
        )
        conn.execute(
            "UPDATE projects SET asset_identity_version = 0 WHERE project_id = ?",
            (project_id,),
        )

    # The next read must not serve the old id. It rebuilds from findings and
    # carries accepted over through the overlapping evidence row.
    rebuilt = _one_asset(client, project_id)
    assert rebuilt["asset_id"] != legacy_id
    assert rebuilt["review_status"] == "accepted"
    assert _assets(client, project_id, include_stale="true")["matched"] == 1


def test_large_graph_and_asset_list_stay_bounded(app_client) -> None:
    client, _ = app_client
    root = Path(client.app.state.paths.data_dir).parent / "large-graph"
    root.mkdir()
    calls = "\n".join(
        f"def digest_{index:04d}(value: bytes) -> bytes:\n"
        f"    return hashlib.sha256(value + b'{index}').digest()\n"
        for index in range(2000)
    )
    (root / "bulk.py").write_text(f"import hashlib\n\n\n{calls}", encoding="utf-8")
    project = _create_project(client, root, "large-graph")
    scan = _scan(client, project["project_id"], timeout=60)
    assert scan["summary"]["findings_total"] == 2000

    assets = _assets(client, project["project_id"], limit=10, offset=0)
    assert assets["total"] == 2000
    assert len(assets["items"]) == 10
    second_page = _assets(client, project["project_id"], limit=10, offset=10)
    assert {item["asset_id"] for item in assets["items"]}.isdisjoint(
        item["asset_id"] for item in second_page["items"]
    )

    graph = client.get(
        f"/api/projects/{project['project_id']}/graph",
        params={"node_limit": 2000, "edge_limit": 5000},
    )
    assert graph.status_code == 200, graph.text
    payload = graph.json()
    assert len(payload["nodes"]) <= 2000
    assert payload["truncated"] is True
    assert payload["counts"]["by_kind"]["asset"] >= 1000
    assert all(node["node_id"].startswith("nod_") for node in payload["nodes"])
