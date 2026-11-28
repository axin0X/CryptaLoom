"""HTTP contract for the asset inventory."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths


@pytest.fixture
def client(tmp_path):
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="0.5.0-test")
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client


def _scan(client: TestClient, root: Path) -> dict:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "assets"})
    assert created.status_code == 201, created.text
    project = created.json()
    started = client.post(f"/api/projects/{project['project_id']}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            return {"project": project, "scan": scan}
        time.sleep(0.02)
    raise AssertionError("scan did not finish")


@pytest.fixture
def scanned(client: TestClient, tmp_path: Path) -> dict:
    root = tmp_path / "api-assets"
    root.mkdir()
    (root / "hash.py").write_text(
        "import hashlib\nhashlib.md5(b'old')\nhashlib.sha256(b'new')\n",
        encoding="utf-8",
    )
    return _scan(client, root)


def test_asset_list_detail_and_review(scanned: dict, client: TestClient) -> None:
    project_id = scanned["project"]["project_id"]
    response = client.get("/api/assets", params={"project_id": project_id})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 2
    assert payload["matched"] == 2
    assert payload["summary"]["by_usage"] == {"message_digest": 2}
    assert "PQC 评估按资产用途生成迁移建议" in payload["limitation"]

    filtered = client.get(
        "/api/assets", params={"project_id": project_id, "q": "md5", "limit": 1}
    ).json()
    assert filtered["matched"] == 1
    assert filtered["items"][0]["algorithm_id"] == "md5"
    asset_id = filtered["items"][0]["asset_id"]

    by_confidence = client.get("/api/assets", params={"project_id": project_id, "confidence": "C2"})
    assert by_confidence.status_code == 200, by_confidence.text
    assert by_confidence.json()["matched"] == 2

    detail = client.get(f"/api/assets/{asset_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["asset"]["asset_id"] == asset_id
    assert body["findings"][0]["excerpt_digest"].startswith("sha256:")
    assert body["assessments"]["pqc"]["status"] == "evaluated"
    assert body["assessments"]["pqc"]["verdict"] == "needs_review"
    assert body["assessments"]["guomi"]["status"] == "evaluated"
    assert body["assessments"]["guomi"]["verdict"] in {
        "guomi_candidate",
        "needs_review",
        "not_applicable",
    }
    assert body["assessments"]["guomi"]["compliance_claimed"] is False

    reviewed = client.put(
        "/api/assets/review",
        json={"asset_ids": [asset_id], "review_status": "accepted"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["updated"] == 1
    assert reviewed.json()["items"][0]["review_status"] == "accepted"


def test_asset_validation_and_summary(scanned: dict, client: TestClient) -> None:
    project_id = scanned["project"]["project_id"]
    invalid = client.get("/api/assets", params={"sort": "sql injection"})
    assert invalid.status_code == 400

    missing = client.get("/api/assets/ast_000000000000000000000000")
    assert missing.status_code == 404

    summary = client.get("/api/summary").json()
    assert summary["asset_inventory"]["total"] == 2
    assert summary["assets"]["measured"]["total"] == 2
    by_project = client.get("/api/assets/summary", params={"project_id": project_id}).json()
    assert by_project["total"] == 2
    assert by_project["project_id"] == project_id


def test_json_and_html_reports_share_the_asset_inventory(scanned: dict, client: TestClient) -> None:
    scan_id = scanned["scan"]["scan_id"]
    response = client.get(f"/api/scans/{scan_id}/report", params={"format": "json"})
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["content-disposition"]
    payload = json.loads(response.text)
    assert payload["report_schema"] == "cryptaloom.report/v1"
    assert payload["scan_id"] == scan_id
    assert payload["asset_inventory"]["total"] == 2
    assert payload["coverage"]["findings_total"] == 2
    assert payload["rule_pack_versions"]
    assert payload["graph"]["counts"]["nodes"] > 0
    call_graph = payload["graph"]["call_graph"]
    assert call_graph["symbols_total"] >= 0
    assert call_graph["call_sites_total"] >= 1
    assert call_graph["call_sites_resolved"] >= 0
    assert call_graph["call_sites_external"] >= 1
    assert call_graph["call_graph_edges"] >= 0
    assert payload["report_scope"]["asset_as_of_scan_id"] == scan_id
    assert payload["report_scope"]["asset_scope"] == "selected_scan"
    assert payload["asset_inventory"]["asset_scope"] == "selected_scan"
    assert payload["asset_inventory"]["authoritative"] is True
    assert payload["assessments"]["pqc"]["status"] == "evaluated"
    assert payload["assessments"]["pqc"]["migration_status"] == "not_started"
    assert payload["assessments"]["pqc"]["context_scope"] == "default"
    assert payload["assessments"]["pqc"]["total"] == 2
    assert payload["report_scope"]["review_status_source"].startswith("latest project decision")
    assert all(
        item["pqc_assessment"]["context_scope"] == "default"
        for item in payload["asset_inventory"]["items"]
    )
    assert all(
        item["pqc_assessment"]["status"] == "evaluated"
        for item in payload["asset_inventory"]["items"]
    )
    assert all(item["evidence"] for item in payload["asset_inventory"]["items"])

    html = client.get(f"/api/scans/{scan_id}/report", params={"format": "html"})
    assert html.status_code == 200
    assert html.headers["content-type"].startswith("text/html")
    assert "CryptaLoom 密码资产报告" in html.text
    assert "资产快照：截至本扫描" in html.text
    assert "PQC 迁移评估" in html.text
    assert "当前已被攻破的断言：False" in html.text
    assert "PQC 规则限制" in html.text
    assert "人工复核" in html.text

    limited = client.get(f"/api/scans/{scan_id}/report", params={"format": "json", "limit": 1})
    assert limited.status_code == 200, limited.text
    limited_payload = limited.json()
    assert limited_payload["coverage"]["findings_exported"] == 1
    assert limited_payload["coverage"]["findings_truncated"] is True
    assert "md5" in html.text
    assert "sha256" in html.text
    assert "静态命中不证明代码在运行时执行" in html.text
    assert "<script" not in html.text

    sarif = client.get(f"/api/scans/{scan_id}/report", params={"format": "sarif"})
    assert sarif.status_code == 200
    assert sarif.headers["content-type"].startswith("application/sarif+json")
    sarif_payload = sarif.json()
    assert sarif_payload["version"] == "2.1.0"
    run = sarif_payload["runs"][0]
    assert run["tool"]["driver"]["name"] == "CryptaLoom"
    assert len(run["results"]) == 2
    assert all(result["level"] == "note" for result in run["results"])
    assert "content-disposition" in sarif.headers


def test_failed_scan_report_labels_project_current_assets(
    scanned: dict, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = scanned["project"]["project_id"]
    scan_service = client.app.state.scans
    builder = scan_service._graph_builder
    assert builder is not None

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("graph projection failed")

    monkeypatch.setattr(builder, "build", explode)
    started = client.post(f"/api/projects/{project_id}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        failed = client.get(f"/api/scans/{scan_id}").json()
        if failed["status"] in {"completed", "partial", "failed", "cancelled"}:
            break
        time.sleep(0.02)
    else:
        raise AssertionError("failed scan did not finish")
    assert failed["status"] == "failed"

    payload = client.get(f"/api/scans/{scan_id}/report", params={"format": "json"}).json()
    assert payload["status"] == "failed"
    assert payload["asset_inventory"]["authoritative"] is False
    assert payload["asset_inventory"]["asset_scope"] == "project_current"
    assert payload["asset_inventory"]["as_of_scan_id"] is None
    assert payload["asset_inventory"]["total"] == 2
    assert payload["report_scope"]["asset_scope"] == "project_current"
    assert payload["report_scope"]["asset_as_of_scan_id"] is None

    html = client.get(f"/api/scans/{scan_id}/report", params={"format": "html"}).text
    assert "项目当前权威基线" in html
    assert "本次扫描未发布资产快照" in html
