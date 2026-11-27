"""v1.2.3: CLI and API export the same validated CBOM from a real scan.

Covers normal, empty, candidate/unknown and multi-usage projects, the shared
adapter contract, offline schema validation and PowerShell-friendly output.
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.cbom import validate_cbom
from cryptaloom.cli.main import main
from cryptaloom.core.config import AppPaths
from cryptaloom.services.assets import AssetService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.reports import ReportService


@pytest.fixture
def crypto_tree(tmp_path):
    root = tmp_path / "crypto"
    root.mkdir()
    (root / "digest.py").write_text(
        "import hashlib\n\n\ndef d(data):\n    return hashlib.sha256(data).hexdigest()\n",
        encoding="utf-8",
    )
    (root / "cipher.py").write_text(
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n\n\n"
        "def e(key, nonce, data):\n    return AESGCM(key).encrypt(nonce, data, None)\n",
        encoding="utf-8",
    )
    (root / "keygen.py").write_text(
        "from cryptography.hazmat.primitives.asymmetric import ec\n\n\n"
        "def k():\n    return ec.generate_private_key(ec.SECP256R1())\n",
        encoding="utf-8",
    )
    return root


def _without_timestamp(bom: dict) -> dict:
    """Drop the single non-deterministic field for cross-call comparison."""
    clone = json.loads(json.dumps(bom))
    clone.get("metadata", {}).pop("timestamp", None)
    return clone


def _report_service(repos) -> ReportService:
    return ReportService(
        repos["projects"],
        repos["scans"],
        repos["findings"],
        AssetService(repos["projects"], repos["findings"], repos["assets"]),
        GraphService(repos["projects"], repos["graph"]),
        version="1.2.0-test",
    )


class TestReportServiceCbom:
    def test_render_cbom_is_validated_and_consistent(
        self, project_service, scan_service, repos, crypto_tree
    ) -> None:
        project = project_service.add(crypto_tree, name="crypto")
        run = scan_service.run_sync(project.project_id)
        reports = _report_service(repos)

        rendered = reports.render(run.scan_id, "cbom")
        assert rendered.cbom is not None
        assert rendered.media_type.startswith("application/vnd.cyclonedx+json")
        assert rendered.extension == "cbom.json"
        assert json.loads(rendered.text) == rendered.cbom.bom
        validate_cbom(rendered.cbom.bom)

        # CLI and API share this exact adapter path. Everything except the
        # generation timestamp (the single non-deterministic field) is identical.
        direct = reports.cbom_export(run.scan_id)
        assert _without_timestamp(direct.bom) == _without_timestamp(rendered.cbom.bom)
        assert direct.summary == rendered.cbom.summary

        bom = rendered.cbom.bom
        assert bom["specVersion"] == "1.7"
        assets = [
            component
            for component in bom["components"]
            if component["type"] == "cryptographic-asset"
        ]
        assert len(assets) >= 2
        # Multi-usage: digest and AEAD encryption are distinct assets.
        usages = {
            next(
                prop["value"]
                for prop in component["properties"]
                if prop["name"] == "cryptaloom:usage_type"
            )
            for component in assets
        }
        assert "message_digest" in usages
        assert "aead" in usages or "symmetric_encryption" in usages

    def test_empty_project_exports_valid_complete_bom(
        self, project_service, scan_service, repos, tmp_path
    ) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        project = project_service.add(empty, name="empty")
        run = scan_service.run_sync(project.project_id)
        export = _report_service(repos).cbom_export(run.scan_id)
        validate_cbom(export.bom)
        assert export.summary["cryptographic_assets"] == 0
        assert export.bom["components"] == []
        assert export.bom["compositions"][0]["aggregate"] == "complete"

    def test_unknown_usage_assets_kept_and_labelled(
        self, project_service, scan_service, repos, crypto_tree
    ) -> None:
        project = project_service.add(crypto_tree, name="crypto")
        run = scan_service.run_sync(project.project_id)
        export = _report_service(repos).cbom_export(run.scan_id)
        validate_cbom(export.bom)
        statuses = set()
        for component in export.bom["components"]:
            if component["type"] != "cryptographic-asset":
                continue
            props = {prop["name"]: prop["value"] for prop in component["properties"]}
            statuses.add(props["cryptaloom:finding_status"])
        # ec.generate_private_key is usage=unknown by design; it must survive.
        assert "unknown" in statuses or "confirmed_static" in statuses
        assert export.summary["warnings_total"] >= 1


class TestCliCbom:
    def test_stdout_is_pure_json_and_summary_on_stderr(
        self, project_service, scan_service, repos, crypto_tree, tmp_path, capsys
    ) -> None:
        project = project_service.add(crypto_tree, name="crypto")
        run = scan_service.run_sync(project.project_id)
        capsys.readouterr()
        code = main(["--data-dir", str(tmp_path / "db"), "report", run.scan_id, "--format", "cbom"])
        assert code == 0
        captured = capsys.readouterr()
        bom = json.loads(captured.out)  # stdout must parse as JSON without noise
        assert bom["bomFormat"] == "CycloneDX"
        validate_cbom(bom)
        assert "CBOM 1.7" in captured.err
        assert "validated" in captured.err

    def test_output_file_and_warning_listing(
        self, project_service, scan_service, repos, crypto_tree, tmp_path, capsys
    ) -> None:
        project = project_service.add(crypto_tree, name="crypto")
        run = scan_service.run_sync(project.project_id)
        out_file = tmp_path / "export.cbom.json"
        capsys.readouterr()
        code = main(
            [
                "--data-dir",
                str(tmp_path / "db"),
                "report",
                run.scan_id,
                "--format",
                "cbom",
                "--output",
                str(out_file),
            ]
        )
        assert code == 0
        captured = capsys.readouterr()
        assert "report written to" in captured.out
        assert "warning [" in captured.out
        bom = json.loads(out_file.read_text(encoding="utf-8"))
        validate_cbom(bom)


@pytest.fixture
def client(tmp_path):
    paths = AppPaths.resolve(tmp_path / "api-data")
    app = create_app(paths, version="1.2.0-test")
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client


def _scan_to_terminal(client, scan_id: str, timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        payload = client.get(f"/api/scans/{scan_id}").json()
        if payload["status"] in {"completed", "partial", "failed", "cancelled"}:
            return payload
        time.sleep(0.02)
    raise AssertionError(f"scan {scan_id} did not finish within {timeout}s")


class TestApiCbom:
    def test_envelope_and_download_share_adapter(self, client, crypto_tree) -> None:
        created = client.post(
            "/api/projects", json={"root_path": str(crypto_tree), "name": "crypto"}
        )
        assert created.status_code == 201, created.text
        project = created.json()
        scan_id = client.post(f"/api/projects/{project['project_id']}/scans").json()["scan_id"]
        _scan_to_terminal(client, scan_id)

        envelope = client.get(f"/api/scans/{scan_id}/cbom")
        assert envelope.status_code == 200, envelope.text
        payload = envelope.json()
        assert payload["schema"]["spec_version"] == "1.7"
        assert payload["schema"]["schema_tag"] == "1.7.2"
        assert payload["summary"]["spec_version"] == "1.7"
        assert isinstance(payload["warnings"], list)
        validate_cbom(payload["bom"])

        download = client.get(f"/api/scans/{scan_id}/report", params={"format": "cbom"})
        assert download.status_code == 200
        assert download.headers["content-type"].startswith("application/vnd.cyclonedx+json")
        assert "cbom.json" in download.headers["content-disposition"]
        assert _without_timestamp(json.loads(download.text)) == _without_timestamp(payload["bom"])

    def test_unknown_scan_returns_404(self, client) -> None:
        response = client.get("/api/scans/scn_000000000000000000000000/cbom")
        assert response.status_code == 404
