"""v1.2.4 interoperability: real exports pass the official schema and keep evidence.

Uses the public demo fixture (real scan data, no hardcoded statistics) and a
fresh scan of the same tree. Asserts the product is a genuine CBOM (components
carry ``cryptoProperties``), not a plain SBOM mislabelled as CBOM.
"""

from __future__ import annotations

import json
from pathlib import Path

from cryptaloom.cbom import schema_provenance, validate_cbom
from cryptaloom.services.assets import AssetService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.reports import ReportService

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "examples" / "cbom-demo"
COMMITTED = DEMO / "demo.cbom.json"


def _crypto_assets(bom: dict) -> list[dict]:
    return [
        component
        for component in bom.get("components", [])
        if component.get("type") == "cryptographic-asset"
    ]


def _props(component: dict) -> dict[str, str]:
    return {prop["name"]: prop["value"] for prop in component.get("properties", [])}


class TestCommittedDemo:
    def test_committed_demo_passes_official_schema(self) -> None:
        bom = json.loads(COMMITTED.read_text(encoding="utf-8"))
        validate_cbom(bom)
        assert bom["bomFormat"] == "CycloneDX"
        assert bom["specVersion"] == "1.7"
        assert schema_provenance().schema_tag == "1.7.2"

    def test_demo_is_a_cbom_not_a_plain_sbom(self) -> None:
        bom = json.loads(COMMITTED.read_text(encoding="utf-8"))
        assets = _crypto_assets(bom)
        assert len(assets) == 3
        for component in assets:
            assert "cryptoProperties" in component
            assert component["cryptoProperties"]["assetType"] == "algorithm"

    def test_evidence_extensions_preserved(self) -> None:
        bom = json.loads(COMMITTED.read_text(encoding="utf-8"))
        for component in _crypto_assets(bom):
            props = _props(component)
            assert props["cryptaloom:finding_status"] in {
                "candidate",
                "confirmed_static",
                "configured",
                "runtime_observed",
                "test_validated",
                "unknown",
                "suppressed",
            }
            assert props["cryptaloom:confidence_level"] in {"C0", "C1", "C2", "C3", "C4"}
            assert props["cryptaloom:excerpt_digest"].startswith("sha256:")
            location = props["cryptaloom:source_location:0"]
            # Root-relative only: no drive letter, no leading slash.
            assert location.endswith(".py") or ".py:" in location
            assert not location.startswith(("/", "\\"))
            assert ":" not in location.split(".py")[0]
            assert json.loads(props["cryptaloom:limitations"])
        # The EC keygen asset keeps its unknown usage instead of being guessed.
        usages = {_props(component)["cryptaloom:usage_type"] for component in _crypto_assets(bom)}
        assert "unknown" in usages
        assert "message_digest" in usages

    def test_no_absolute_root_path_leak(self) -> None:
        text = COMMITTED.read_text(encoding="utf-8")
        assert "root_path" not in text
        assert str(ROOT) not in text
        assert "C:\\" not in text


class TestFreshScanInterop:
    def test_fresh_scan_of_demo_matches_committed_shape(
        self, project_service, scan_service, repos
    ) -> None:
        project = project_service.add(DEMO / "src", name="cbom-demo")
        run = scan_service.run_sync(project.project_id)
        reports = ReportService(
            repos["projects"],
            repos["scans"],
            repos["findings"],
            AssetService(repos["projects"], repos["findings"], repos["assets"]),
            GraphService(repos["projects"], repos["graph"]),
            version="1.2.0-test",
        )
        export = reports.cbom_export(run.scan_id)
        validate_cbom(export.bom)

        committed = json.loads(COMMITTED.read_text(encoding="utf-8"))
        fresh_assets = _crypto_assets(export.bom)
        assert len(fresh_assets) == len(_crypto_assets(committed)) == 3
        assert export.summary["completeness"] == "complete"
        # Same algorithm/usage inventory from the same sources.
        assert {(component["name"]) for component in fresh_assets} == {
            component["name"] for component in _crypto_assets(committed)
        }
