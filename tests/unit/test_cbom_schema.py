"""v1.2.3: offline local validation against the vendored official 1.7 schema."""

from __future__ import annotations

import hashlib
import json
from importlib import resources

import pytest

from cryptaloom.cbom import (
    CbomSchemaError,
    build_cbom,
    schema_provenance,
    validate_cbom,
    validation_errors,
)
from cryptaloom.cbom.validate import SCHEMA_SHA256, verify_vendored_integrity


def _minimal_payload() -> dict:
    return {
        "report_schema": "cryptaloom.report/v1",
        "generated_at": "2026-11-23T00:00:00+00:00",
        "generator": {"name": "CryptaLoom", "version": "1.2.0"},
        "scan_id": "scn_x",
        "project_id": "prj_x",
        "status": "completed",
        "scanner_version": "1.2.0",
        "rule_pack_versions": {},
        "project": {"project_id": "prj_x", "name": "x"},
        "coverage": {
            "scope": None,
            "statistics": {"truncated": False},
            "findings_breakdown": {},
            "truncation": {"scope_truncated": False, "findings_truncated": False},
        },
        "asset_inventory": {"items": [], "asset_scope": "selected_scan", "snapshot": "s"},
        "graph": {"nodes": [], "edges": []},
    }


class TestProvenance:
    def test_vendored_files_match_pinned_sha256(self) -> None:
        assert verify_vendored_integrity() is True
        for name, expected in SCHEMA_SHA256.items():
            data = resources.files("cryptaloom.cbom").joinpath("schema", name).read_bytes()
            assert hashlib.sha256(data).hexdigest() == expected

    def test_provenance_records_version_tag_and_source(self) -> None:
        provenance = schema_provenance()
        assert provenance.spec_version == "1.7"
        assert provenance.schema_tag == "1.7.2"
        assert "CycloneDX/specification" in provenance.source
        assert set(provenance.sha256) == set(SCHEMA_SHA256)

    def test_schema_is_draft07(self) -> None:
        schema = json.loads(
            resources.files("cryptaloom.cbom")
            .joinpath("schema", "bom-1.7.schema.json")
            .read_text(encoding="utf-8")
        )
        assert schema["$schema"] == "http://json-schema.org/draft-07/schema#"


class TestValidation:
    def test_minimal_bom_passes(self) -> None:
        validate_cbom({"bomFormat": "CycloneDX", "specVersion": "1.7", "version": 1})

    def test_adapter_output_passes_offline(self) -> None:
        export = build_cbom(_minimal_payload())
        validate_cbom(export.bom)
        assert validation_errors(export.bom) == []

    def test_missing_required_field_reports_reason(self) -> None:
        with pytest.raises(CbomSchemaError) as excinfo:
            validate_cbom({"bomFormat": "CycloneDX", "version": 1})
        assert "1.7.2" in str(excinfo.value)
        assert any("specVersion" in error["message"] for error in excinfo.value.errors)

    def test_invalid_asset_type_reports_json_pointer_path(self) -> None:
        bom = build_cbom(_minimal_payload()).bom
        bom["components"] = [
            {
                "type": "cryptographic-asset",
                "bom-ref": "ast_bad",
                "name": "bad",
                "cryptoProperties": {"assetType": "not-a-real-type"},
            }
        ]
        errors = validation_errors(bom)
        assert any(error["path"] == "/components/0/cryptoProperties/assetType" for error in errors)
        with pytest.raises(CbomSchemaError):
            validate_cbom(bom)

    def test_subschema_ref_resolves_offline(self) -> None:
        """algorithmFamily is validated via the relative cryptography-defs ref."""
        bom = build_cbom(_minimal_payload()).bom
        bom["components"] = [
            {
                "type": "cryptographic-asset",
                "bom-ref": "ast_bad",
                "name": "bad",
                "cryptoProperties": {
                    "assetType": "algorithm",
                    "algorithmProperties": {"algorithmFamily": "TotallyFakeFamily"},
                },
            }
        ]
        errors = validation_errors(bom)
        assert any("algorithmFamily" in error["path"] for error in errors)
        # A real family passes the same subschema path.
        bom["components"][0]["cryptoProperties"]["algorithmProperties"]["algorithmFamily"] = "SM4"
        assert validation_errors(bom) == []
