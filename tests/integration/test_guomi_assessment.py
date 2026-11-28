"""Guomi profile contracts across API, CLI, evidence and reports."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.cli.main import main
from cryptaloom.core.config import AppPaths
from cryptaloom.policies.guomi import GuomiProjectAssessmentPage


@pytest.fixture
def app_client(tmp_path: Path):
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="0.7.0-test")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def _scan(client: TestClient, root: Path) -> dict:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "guomi"})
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
    root = tmp_path / "guomi-project"
    root.mkdir()
    (root / "crypto_usage.py").write_text(
        "import hashlib\n"
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import padding, rsa\n"
        "hashlib.md5(b'x')\n"
        "def sign(data: bytes) -> bytes:\n"
        "    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
        "    return key.sign(\n"
        "        data,\n"
        "        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),\n"
        "        hashes.SHA256(),\n"
        "    )\n",
        encoding="utf-8",
    )
    return _scan(app_client, root)


def test_project_guomi_assessment_is_independent_and_usage_specific(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    response = app_client.post(
        f"/api/projects/{project_id}/assessments/guomi",
        json={
            "deployment_protocol": "TLCP 1.1",
            "target_runtime": "gmssl",
            "key_management_constraints": ["hsm-required"],
            "data_format_constraints": ["der-only"],
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["profile"] == "guomi"
    assert payload["status"] == "evaluated"
    assert payload["context_scope"] == "provided"
    assert payload["compliance_claimed"] is False
    assert payload["rule_pack_id"] == "cryptaloom.guomi.policy"
    assert payload["total"] >= 2
    assert payload["returned"] == len(payload["items"])
    assert sum(payload["verdict_counts"].values()) == payload["total"]
    page = GuomiProjectAssessmentPage.model_validate(payload)
    assert page.compliance_claimed is False
    assert page.context.target_runtime == "gmssl"

    items = payload["items"]
    hash_item = next(item for item in items if item["rule"]["rule_id"].startswith("guomi.hash"))
    assert hash_item["verdict"] == "guomi_candidate"
    assert any(candidate["algorithm_id"] == "sm3" for candidate in hash_item["candidates"])
    signature_item = next(
        item for item in items if item["rule"]["rule_id"] == "guomi.signature.rsa"
    )
    assert signature_item["sm2_role"] == "signature"
    assert any(candidate["algorithm_id"] == "sm2" for candidate in signature_item["candidates"])
    assert all(item["compliance_claimed"] is False for item in items)

    pqc = app_client.post(
        f"/api/projects/{project_id}/assessments/pqc", json={"deployment_protocol": "TLCP 1.1"}
    )
    assert pqc.status_code == 200, pqc.text
    assert pqc.json()["profile"] == "pqc"
    assert pqc.json()["rule_pack_id"] != payload["rule_pack_id"]
    assert pqc.json()["migration_status"] == "not_started"


def test_guomi_assessment_pagination_stays_consistent(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    first = app_client.post(
        f"/api/projects/{project_id}/assessments/guomi", json={}, params={"limit": 1}
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["total"] >= 2
    assert body["returned"] == 1
    assert len(body["items"]) == 1
    second = app_client.post(
        f"/api/projects/{project_id}/assessments/guomi",
        json={},
        params={"limit": 1, "offset": 1},
    )
    assert second.status_code == 200, second.text
    assert second.json()["items"][0]["asset_id"] != body["items"][0]["asset_id"]
    digest = body["snapshot_digest"]
    assert isinstance(digest, str)
    assert len(digest) == 64
    assert second.json()["snapshot_digest"] == digest


def test_asset_endpoints_embed_the_guomi_profile(scanned: dict, app_client: TestClient) -> None:
    project_id = scanned["project"]["project_id"]
    listing = app_client.get("/api/assets", params={"project_id": project_id, "algorithm": "md5"})
    assert listing.status_code == 200, listing.text
    item = listing.json()["items"][0]
    assert item["guomi_assessment"]["profile"] == "guomi"
    assert item["guomi_assessment"]["verdict"] == "guomi_candidate"
    assert item["guomi_assessment"]["compliance_claimed"] is False

    detail = app_client.get(f"/api/assets/{item['asset_id']}")
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["assessments"]["guomi"]["profile"] == "guomi"
    assert (
        body["assessments"]["guomi"]["assessment_id"] == item["guomi_assessment"]["assessment_id"]
    )


def test_cli_assess_guomi_json_reports_context_and_degraded_evidence(
    scanned: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    bad_pem = tmp_path / "broken.pem"
    bad_pem.write_text("not a certificate", encoding="utf-8")
    tlcp = tmp_path / "tlcp.cnf"
    tlcp.write_text(
        "protocols = TLCPv1.1\nciphers = ECDHE-SM2-WITH-SM4-SM3\n",
        encoding="utf-8",
    )
    code = main(
        [
            "--data-dir",
            str(tmp_path / "data"),
            "assess",
            "guomi",
            project_id,
            "--protocol",
            "TLCP 1.1",
            "--target-runtime",
            "gmssl",
            "--key-constraint",
            "hsm-required",
            "--data-format",
            "der-only",
            "--certificate",
            str(bad_pem),
            "--tlcp-config",
            str(tlcp),
            "--probe-tools",
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"] == "guomi"
    assert payload["context_scope"] == "provided"
    assert payload["context"]["target_runtime"] == "gmssl"
    assert payload["context"]["key_management_constraints"] == ["hsm-required"]
    assert payload["evidence"]["certificates"]["status"] == "partial"
    assert payload["evidence"]["certificates"]["errors"]
    assert payload["evidence"]["tlcp_configs"][0]["has_tlcp_evidence"] is True
    assert payload["evidence"]["tlcp_errors"] == []
    assert payload["evidence"]["tools"] is not None
    assert "不发起网络连接" in payload["limitation"]


def test_cli_assess_guomi_text_keeps_guomi_out_of_pqc_verdicts(
    scanned: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    code = main(["--data-dir", str(tmp_path / "data"), "assess", "guomi", project_id])
    assert code == 0
    output = capsys.readouterr().out
    assert "Guomi assessment" in output
    assert "compliance_claimed=False" in output
    assert "context       default;" in output
    assert "sm2_role=signature" in output
    assert "candidates=sm3/hash" in output
    assert "certificates  not_requested" in output
    assert "static only, no network" in output


def test_html_report_has_an_independent_guomi_section(
    scanned: dict, app_client: TestClient
) -> None:
    scan_id = scanned["scan"]["scan_id"]
    html = app_client.get(f"/api/scans/{scan_id}/report", params={"format": "html"}).text
    assert "Guomi 工程评估" in html
    assert "合规声明：False" in html
    assert "SM2 用途" in html
    assert "不是国密合规认证" in html
    assert "TLCP 只做静态配置检查" in html


def test_guomi_evidence_endpoint_and_catalog_are_read_only(
    scanned: dict, app_client: TestClient
) -> None:
    project_id = scanned["project"]["project_id"]
    response = app_client.post(
        f"/api/projects/{project_id}/assessments/guomi-evidence", params={"level": 4}
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["profile"] == "guomi_evidence"
    assert payload["compliance_claimed"] is False
    assert payload["context"]["system_level"] == 4
    assert payload["total_controls"] == 12
    assert len(payload["items"]) == 12
    assert sum(payload["status_counts"].values()) == 12
    assert payload["report_id"].startswith("gmev_")
    assert payload["scope"]["certificate_status"] == "not_requested"
    assert payload["scope"]["tlcp_status"] == "not_requested"
    assert all(item["level"] == 4 for item in payload["items"])
    assert all(item["clause"].startswith("9.") for item in payload["items"])
    assert all(item["status"] != "evidence_missing" for item in payload["items"])
    assert "score" not in payload
    assert "passed" not in payload

    catalog = app_client.get("/api/standards/guomi")
    assert catalog.status_code == 200, catalog.text
    assert len(catalog.json()["standards"]) == 22
    assert catalog.json()["verification_date"] == "2026-11-27"


def test_cli_guomi_standards_and_evidence_json(
    scanned: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    standards_code = main(["--data-dir", str(tmp_path / "data"), "standards", "guomi", "--json"])
    assert standards_code == 0
    catalog = json.loads(capsys.readouterr().out)
    assert len(catalog["standards"]) == 22
    assert catalog["catalog_id"] == "cryptaloom.guomi.standards"

    evidence_code = main(
        [
            "--data-dir",
            str(tmp_path / "data"),
            "assess",
            "guomi-evidence",
            project_id,
            "--json",
        ]
    )
    assert evidence_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["profile"] == "guomi_evidence"
    assert report["total_controls"] == 12
    assert sum(report["status_counts"].values()) == 12
    assert report["compliance_claimed"] is False


def test_cli_guomi_evidence_reports_certificate_and_tlcp_scope(
    scanned: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_id = scanned["project"]["project_id"]
    bad_pem = tmp_path / "broken.pem"
    bad_pem.write_text("not a certificate", encoding="utf-8")
    tlcp = tmp_path / "tlcp.cnf"
    tlcp.write_text(
        "protocols = TLCPv1.1\nciphers = ECDHE-SM2-WITH-SM4-SM3\n",
        encoding="utf-8",
    )
    code = main(
        [
            "--data-dir",
            str(tmp_path / "data"),
            "assess",
            "guomi-evidence",
            project_id,
            "--certificate",
            str(bad_pem),
            "--tlcp-config",
            str(tlcp),
            "--json",
        ]
    )
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["scope"]["certificate_status"] == "partial"
    assert report["scope"]["certificate_count"] == 0
    assert report["scope"]["tlcp_status"] == "completed"
    assert report["scope"]["tlcp_config_count"] == 1
    network = next(item for item in report["items"] if item["control_id"] == "network.entity_auth")
    assert network["status"] == "manual_review"
    assert any(ref["kind"] == "tlcp_config" for ref in network["evidence"])
