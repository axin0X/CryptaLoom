"""PQC assessment contracts across the API, reports and CLI."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.cli.main import main
from cryptaloom.core.config import AppPaths
from cryptaloom.policies.pqc import PQCProjectAssessmentPage


@pytest.fixture
def app_client(tmp_path: Path):
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="0.6.0-test")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def _scan(client: TestClient, root: Path) -> dict:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "pqc"})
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
def scanned(app_client: TestClient, tmp_path: Path) -> dict:
    root = tmp_path / "pqc-project"
    root.mkdir()
    (root / "crypto_usage.py").write_text(
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import padding, rsa\n"
        "rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
        "padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)\n"
        "padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)\n"
        "hashes.SHA256()\n",
        encoding="utf-8",
    )
    return _scan(app_client, root)


def test_project_assessment_separates_usage_and_context(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    response = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc",
        json={
            "data_confidentiality_years": 12,
            "migration_duration_years": 4,
            "deployment_protocol": "TLS 1.3",
            "performance_constraints": ["handshake-latency"],
            "max_signature_bytes": 4096,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "evaluated"
    assert payload["migration_status"] == "not_started"
    assert payload["context_scope"] == "provided"
    assert payload["rule_pack_id"] == "cryptaloom.pqc.migration"
    assert payload["total"] >= 3
    assert payload["returned"] == len(payload["items"])
    assert sum(payload["verdict_counts"].values()) == payload["total"]
    page = PQCProjectAssessmentPage.model_validate(payload)
    assert page.returned == len(page.items)
    assert page.total == payload["total"]
    by_rule = {item["rule"]["rule_id"]: item for item in payload["items"]}

    signature = by_rule["pqc.signature.rsa"]
    transport = by_rule["pqc.key_establishment.rsa"]
    digest = by_rule["pqc.hash.sha2_sha3"]
    assert {item["algorithm_id"] for item in signature["candidates"]} == {"ml-dsa", "slh-dsa"}
    assert {item["algorithm_id"] for item in transport["candidates"]} == {"ml-kem"}
    assert not digest["candidates"]
    assert "harvest_now_decrypt_later" in {item["factor_id"] for item in transport["risk_factors"]}
    assert "harvest_now_decrypt_later" not in {
        item["factor_id"] for item in signature["risk_factors"]
    }
    assert signature["current_compromise_asserted"] is False
    assert transport["current_compromise_asserted"] is False
    assert any("TLS 1.3" in item for item in signature["candidates"][0]["preconditions"])

    paged = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc",
        json={"data_confidentiality_years": 12},
        params={"limit": 1, "offset": 1},
    )
    assert paged.status_code == 200, paged.text
    paged_payload = paged.json()
    assert paged_payload["total"] == payload["total"]
    assert paged_payload["returned"] == 1
    assert len(paged_payload["items"]) == 1
    assert paged_payload["limit"] == 1
    assert paged_payload["offset"] == 1
    assert paged_payload["verdict_counts"] == payload["verdict_counts"]
    paged_page = PQCProjectAssessmentPage.model_validate(paged_payload)
    assert paged_page.returned == 1
    assert paged_page.total == payload["total"]


def test_assessment_pages_share_a_snapshot_digest_until_assets_change(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    first = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc", params={"limit": 1, "offset": 0}
    )
    assert first.status_code == 200, first.text
    digest = first.json()["snapshot_digest"]
    assert isinstance(digest, str)
    assert len(digest) == 64
    second = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc", params={"limit": 1, "offset": 1}
    )
    assert second.status_code == 200, second.text
    assert second.json()["snapshot_digest"] == digest

    # A rescan re-sees the same assets under a new scan id; the digest must
    # change so a paginated client notices the snapshot moved under it.
    started = app_client.post(f"/api/projects/{project_id}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        status = app_client.get(f"/api/scans/{scan_id}").json()["status"]
        if status in {"completed", "partial", "failed", "cancelled"}:
            break
        time.sleep(0.02)
    else:
        raise AssertionError("rescan did not finish")
    third = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc", params={"limit": 1, "offset": 0}
    )
    assert third.status_code == 200, third.text
    assert third.json()["snapshot_digest"] != digest


def test_assessment_rejects_invalid_context_and_missing_project(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    no_body = app_client.post(f"/api/projects/{project_id}/assessments/pqc")
    assert no_body.status_code == 200, no_body.text
    assert no_body.json()["context_scope"] == "default"
    invalid = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc",
        json={"data_confidentiality_years": -1},
    )
    assert invalid.status_code == 422
    unknown_field = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc",
        json={"confidence": "C4"},
    )
    assert unknown_field.status_code == 422
    missing = app_client.post("/api/projects/prj_000000000000000000000000/assessments/pqc", json={})
    assert missing.status_code == 404


def test_asset_detail_uses_the_same_engine(scanned: dict, app_client: TestClient) -> None:
    project_id = scanned["project"]["project_id"]
    assets = app_client.get("/api/assets", params={"project_id": project_id}).json()["items"]
    assert all(item["pqc_assessment"]["status"] == "evaluated" for item in assets)
    assert all(item["pqc_assessment"]["context_scope"] == "default" for item in assets)
    rsa_assets = [item for item in assets if item["algorithm_id"] == "rsa"]
    assert len(rsa_assets) >= 2
    assessments = []
    for asset in rsa_assets:
        detail = app_client.get(f"/api/assets/{asset['asset_id']}").json()
        assessments.append(detail["assessments"]["pqc"])
    assert {item["rule"]["rule_id"] for item in assessments} >= {
        "pqc.signature.rsa",
        "pqc.key_establishment.rsa",
    }
    assert all(item["current_compromise_asserted"] is False for item in assessments)
    assert all(item["migration_status"] == "not_started" for item in assessments)
    assert all(item["context_scope"] == "default" for item in assessments)


def test_report_embeds_assessments_without_marking_migration_complete(
    scanned: dict, app_client: TestClient
) -> None:
    scan_id = scanned["scan"]["scan_id"]
    payload = app_client.get(f"/api/scans/{scan_id}/report", params={"format": "json"}).json()
    pqc = payload["assessments"]["pqc"]
    assert pqc["status"] == "evaluated"
    assert pqc["migration_status"] == "not_started"
    assert pqc["total"] == payload["asset_inventory"]["total"]
    assert sum(pqc["verdict_counts"].values()) == pqc["total"]
    assert all(item["pqc_assessment"] for item in payload["asset_inventory"]["items"])
    guomi = payload["assessments"]["guomi"]
    assert guomi["status"] == "evaluated"
    assert guomi["compliance_claimed"] is False
    assert guomi["total"] == payload["asset_inventory"]["total"]
    assert sum(guomi["verdict_counts"].values()) == guomi["total"]
    assert all(item["guomi_assessment"] for item in payload["asset_inventory"]["items"])
    html = app_client.get(f"/api/scans/{scan_id}/report", params={"format": "html"}).text
    assert "PQC 迁移评估" in html
    assert "候选（不是替换指令）" in html
    assert "Guomi 工程评估" in html
    assert "不是国密合规认证" in html
    assert "https://csrc.nist.gov" not in html  # references show identifiers, not remote fetches
    assert "<script" not in html


def test_cli_assess_pqc_uses_persisted_assets(
    scanned: dict, app_client: TestClient, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    code = main(
        [
            "--data-dir",
            str(tmp_path / "data"),
            "assess",
            "pqc",
            project_id,
            "--data-years",
            "10",
            "--migration-years",
            "3",
            "--protocol",
            "TLS 1.3",
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project_id"] == project_id
    assert payload["status"] == "evaluated"
    assert payload["context_scope"] == "provided"
    assert payload["context"]["data_confidentiality_years"] == 10
    assert any(item["rule"]["rule_id"] == "pqc.signature.rsa" for item in payload["items"])


def test_cli_assess_pqc_prints_unknowns(
    scanned: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    code = main(["--data-dir", str(tmp_path / "data"), "assess", "pqc", project_id])
    assert code == 0
    output = capsys.readouterr().out
    assert "PQC assessment" in output
    assert "migration=not_started" in output
    assert "context       default;" in output
    assert "candidates=ml-kem" in output
    assert "data_confidentiality_years" in output
