"""v1.2.2 CBOM adapter contract tests (read-only, loss-aware, stable)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

import cryptaloom
from cryptaloom.cbom import SPEC_VERSION, build_cbom, mapping


def _asset(
    asset_id: str,
    algorithm: str = "sha256",
    usage: str = "message_digest",
    operation: str = "hash",
    *,
    parameters: dict[str, Any] | None = None,
    status: str = "confirmed_static",
    confidence: str = "C2",
    **extra: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "asset_id": asset_id,
        "algorithm_id": algorithm,
        "usage_type": usage,
        "operation": operation,
        "parameters": parameters or {},
        "confidence_level": confidence,
        "finding_status": status,
        "review_status": "unreviewed",
        "finding_count": 1,
        "unknown_fields": [],
        "limitations": ["静态分析无法证明运行时执行"],
        "is_current": True,
        "source_locations": [{"path": "src/app/crypto.py", "line_start": 10, "line_end": 10}],
        "evidence": [
            {
                "finding_id": "fnd_1",
                "evidence_types": ["AST_CALL"],
                "excerpt_digest": "sha256:" + "ab" * 32,
                "limitations": ["静态分析无法证明运行时执行"],
            }
        ],
    }
    item.update(extra)
    return item


def _payload(
    *,
    assets: list[dict[str, Any]] | None = None,
    nodes: list[dict[str, Any]] | None = None,
    edges: list[dict[str, Any]] | None = None,
    status: str = "completed",
    truncated: bool = False,
) -> dict[str, Any]:
    return {
        "report_schema": "cryptaloom.report/v1",
        "generated_at": "2026-11-23T00:00:00+00:00",
        "generator": {"name": "CryptaLoom", "version": "1.2.0"},
        "scan_id": "scn_test",
        "project_id": "prj_test",
        "status": status,
        "scanner_version": "1.2.0",
        "rule_pack_versions": {"crypto.algorithms": "1.2.0"},
        "project": {
            "project_id": "prj_test",
            "name": "demo",
            "root_path": "C:\\secret\\demo",
        },
        "coverage": {
            "scope": {"paths": ["src"], "truncated": truncated},
            "statistics": {"eligible": 1, "scanned": 1, "truncated": truncated},
            "findings_breakdown": {"confirmed": len(assets or []), "candidate": 0},
            "truncation": {
                "scope_truncated": truncated,
                "entry_limit": 20000,
                "entries_dropped_files": 0,
                "entries_dropped_dirs": 0,
                "source_files_dropped": 0,
                "depth_limited_dirs": 0,
                "findings_truncated": False,
                "findings_dropped": 0,
                "graph_truncated": False,
                "note": "test",
            },
        },
        "asset_inventory": {
            "total": len(assets or []),
            "items": assets or [],
            "asset_scope": "selected_scan",
            "snapshot": "findings through the selected scan",
        },
        "graph": {"nodes": nodes or [], "edges": edges or []},
    }


def _components(bom: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {component["bom-ref"]: component for component in bom["components"]}


def _props(component: dict[str, Any]) -> dict[str, str]:
    return {prop["name"]: prop["value"] for prop in component.get("properties", [])}


class TestEnvelope:
    def test_empty_project_is_valid_and_complete(self) -> None:
        export = build_cbom(_payload())
        bom = export.bom
        assert bom["bomFormat"] == "CycloneDX"
        assert bom["specVersion"] == SPEC_VERSION == "1.7"
        assert bom["serialNumber"].startswith("urn:uuid:")
        assert bom["version"] == 1
        assert bom["components"] == []
        assert bom["dependencies"] == []
        assert bom["compositions"] == [{"aggregate": "complete", "assemblies": ["prj_test"]}]
        assert bom["metadata"]["component"]["bom-ref"] == "prj_test"
        assert bom["metadata"]["tools"]["components"][0]["name"] == "CryptaLoom"
        assert export.summary["cryptographic_assets"] == 0

    def test_serial_and_bytes_stable_across_exports(self) -> None:
        payload = _payload(
            assets=[_asset("ast_a"), _asset("ast_b", "aes", "symmetric_encryption", "encrypt")]
        )
        first = build_cbom(payload)
        second = build_cbom(payload)
        assert first.bom == second.bom
        assert json.dumps(first.bom, sort_keys=True) == json.dumps(second.bom, sort_keys=True)
        refs = [component["bom-ref"] for component in first.bom["components"]]
        assert refs == sorted(refs)

    def test_root_path_never_exported(self) -> None:
        export = build_cbom(_payload(assets=[_asset("ast_a")]))
        text = json.dumps(export.bom, ensure_ascii=False)
        assert "C:\\secret\\demo" not in text
        assert "secret" not in text
        assert "src/app/crypto.py:10-10" in text


class TestAssetMapping:
    def test_multi_usage_same_algorithm_not_merged(self) -> None:
        payload = _payload(
            assets=[
                _asset("ast_digest", "sha256", "message_digest", "hash"),
                _asset("ast_mac", "sha256", "mac", "mac"),
            ]
        )
        components = _components(build_cbom(payload).bom)
        assert len(components) == 2
        digest = components["ast_digest"]["cryptoProperties"]["algorithmProperties"]
        mac = components["ast_mac"]["cryptoProperties"]["algorithmProperties"]
        assert digest["primitive"] == "hash"
        assert mac["primitive"] == "mac"
        assert digest["cryptoFunctions"] == ["digest"]
        assert mac["cryptoFunctions"] == ["tag"]

    def test_unknown_and_candidate_preserved(self) -> None:
        payload = _payload(
            assets=[
                _asset(
                    "ast_cand",
                    "unknown",
                    "unknown",
                    "unknown",
                    status="candidate",
                    confidence="C1",
                    unknown_fields=["usage"],
                    review_status="needs_review",
                )
            ]
        )
        component = _components(build_cbom(payload).bom)["ast_cand"]
        algo = component["cryptoProperties"]["algorithmProperties"]
        assert component["cryptoProperties"]["assetType"] == "algorithm"
        assert algo["primitive"] == "unknown"
        assert algo["cryptoFunctions"] == ["unknown"]
        assert "algorithmFamily" not in algo
        props = _props(component)
        assert props["cryptaloom:finding_status"] == "candidate"
        assert props["cryptaloom:confidence_level"] == "C1"
        assert props["cryptaloom:review_status"] == "needs_review"
        assert json.loads(props["cryptaloom:unknown_fields"]) == ["usage"]

    def test_duplicate_asset_ids_deduplicated(self) -> None:
        payload = _payload(assets=[_asset("ast_dup"), _asset("ast_dup")])
        assert len(build_cbom(payload).bom["components"]) == 1

    def test_aes_parameter_set_and_mode(self) -> None:
        payload = _payload(
            assets=[
                _asset(
                    "ast_aes",
                    "aes",
                    "symmetric_encryption",
                    "encrypt",
                    parameters={"key_size": 128, "mode": "GCM"},
                )
            ]
        )
        algo = _components(build_cbom(payload).bom)["ast_aes"]["cryptoProperties"][
            "algorithmProperties"
        ]
        assert algo["algorithmFamily"] == "AES"
        assert algo["primitive"] == "block-cipher"
        assert algo["parameterSetIdentifier"] == "AES-128-GCM"
        assert algo["mode"] == "gcm"

    def test_java_cipher_direction_is_not_reported_as_block_mode(self) -> None:
        # Legacy Java scans stored ENCRYPT_MODE under ``mode``. The adapter must
        # keep it as a direction property, never invent ``mode: other``.
        export = build_cbom(
            _payload(
                assets=[
                    _asset(
                        "ast_java_cipher",
                        "aes",
                        "symmetric_encryption",
                        "configuration",
                        parameters={"mode": "encrypt"},
                    )
                ]
            )
        )
        algo = _components(export.bom)["ast_java_cipher"]["cryptoProperties"]["algorithmProperties"]
        assert "mode" not in algo
        props = _props(_components(export.bom)["ast_java_cipher"])
        assert props["cryptaloom:direction"] == "encrypt"
        assert "unknown_mode" not in {warning.code for warning in export.warnings}

    def test_key_generation_maps_to_keygen_function(self) -> None:
        export = build_cbom(
            _payload(assets=[_asset("ast_keygen", "aes", "key_generation", "key_generation")])
        )
        algo = _components(export.bom)["ast_keygen"]["cryptoProperties"]["algorithmProperties"]
        assert algo["algorithmFamily"] == "AES"
        assert algo["primitive"] == "other"
        assert algo["cryptoFunctions"] == ["keygen"]

    def test_ecdsa_family_and_official_curve(self) -> None:
        payload = _payload(
            assets=[
                _asset(
                    "ast_ec",
                    "ec",
                    "digital_signature",
                    "sign",
                    parameters={"curve": "secp256r1"},
                )
            ]
        )
        algo = _components(build_cbom(payload).bom)["ast_ec"]["cryptoProperties"][
            "algorithmProperties"
        ]
        assert algo["algorithmFamily"] == "ECDSA"
        assert algo["primitive"] == "signature"
        assert algo["ellipticCurve"] == "nist/P-256"
        assert algo["curve"] == "secp256r1"

    def test_guomi_algorithms_map_to_official_families(self) -> None:
        payload = _payload(
            assets=[
                _asset("ast_sm3", "sm3", "message_digest", "hash"),
                _asset(
                    "ast_sm4", "sm4", "symmetric_encryption", "encrypt", parameters={"mode": "cbc"}
                ),
                _asset(
                    "ast_sm2", "sm2", "digital_signature", "sign", parameters={"curve": "sm2p256v1"}
                ),
            ]
        )
        components = _components(build_cbom(payload).bom)
        assert (
            components["ast_sm3"]["cryptoProperties"]["algorithmProperties"]["algorithmFamily"]
            == "SM3"
        )
        sm4 = components["ast_sm4"]["cryptoProperties"]["algorithmProperties"]
        assert sm4["algorithmFamily"] == "SM4"
        assert sm4["mode"] == "cbc"
        assert sm4["primitive"] == "block-cipher"
        sm2 = components["ast_sm2"]["cryptoProperties"]["algorithmProperties"]
        assert sm2["algorithmFamily"] == "SM2"
        assert sm2["ellipticCurve"] == "oscaa/SM2"

    def test_ec_and_rsa_scheme_parameters_disambiguate_family(self) -> None:
        payload = _payload(
            assets=[
                _asset(
                    "ast_ec_signature",
                    "ec",
                    "unknown",
                    "configuration",
                    parameters={"digest": "sha256"},
                ),
                _asset(
                    "ast_rsa_signature",
                    "rsa",
                    "unknown",
                    "configuration",
                    parameters={"digest": "sha256"},
                ),
                _asset(
                    "ast_rsa_cipher",
                    "rsa",
                    "unknown",
                    "configuration",
                    parameters={"mode": "ecb", "padding": "oaep"},
                ),
                _asset(
                    "ast_rsa_oaep",
                    "rsa",
                    "unknown",
                    "configuration",
                    parameters={"padding": "oaep"},
                ),
                _asset(
                    "ast_rsa_pkcs1",
                    "rsa",
                    "unknown",
                    "configuration",
                    parameters={"mode": "ecb", "padding": "pkcs1v15"},
                ),
            ]
        )
        components = _components(build_cbom(payload).bom)
        assert (
            components["ast_ec_signature"]["cryptoProperties"]["algorithmProperties"][
                "algorithmFamily"
            ]
            == "ECDSA"
        )
        assert (
            components["ast_rsa_signature"]["cryptoProperties"]["algorithmProperties"][
                "algorithmFamily"
            ]
            == "RSASSA-PKCS1"
        )
        for asset_id in ("ast_rsa_cipher", "ast_rsa_oaep"):
            assert (
                components[asset_id]["cryptoProperties"]["algorithmProperties"]["algorithmFamily"]
                == "RSAES-OAEP"
            )
        assert (
            components["ast_rsa_pkcs1"]["cryptoProperties"]["algorithmProperties"][
                "algorithmFamily"
            ]
            == "RSAES-PKCS1"
        )

    def test_rsa_encryption_without_padding_is_not_defaulted(self) -> None:
        export = build_cbom(
            _payload(
                assets=[
                    _asset(
                        "ast_rsa_legacy_decrypt",
                        "rsa",
                        "public_key_decryption",
                        "decrypt",
                        parameters={"mode": "ecb", "direction": "decrypt"},
                    )
                ]
            )
        )
        algo = _components(export.bom)["ast_rsa_legacy_decrypt"]["cryptoProperties"][
            "algorithmProperties"
        ]
        assert "algorithmFamily" not in algo
        assert export.summary["ambiguous_algorithm_families"] == 1
        assert "unmapped_algorithm_family" not in {warning.code for warning in export.warnings}

    def test_generic_ec_rsa_key_family_is_ambiguous_not_unmapped(self) -> None:
        payload = _payload(
            assets=[
                _asset("ast_ec_keygen", "ec", "key_generation", "key_generation"),
                _asset("ast_rsa_config", "rsa", "unknown", "configuration"),
                _asset(
                    "ast_rsa_legacy_mode",
                    "rsa",
                    "unknown",
                    "configuration",
                    parameters={"mode": "ecb"},
                ),
            ]
        )
        export = build_cbom(payload)
        components = _components(export.bom)
        for asset_id in ("ast_ec_keygen", "ast_rsa_config", "ast_rsa_legacy_mode"):
            algo = components[asset_id]["cryptoProperties"]["algorithmProperties"]
            assert "algorithmFamily" not in algo
            assert _props(components[asset_id])["cryptaloom:algorithm_family_status"] == "ambiguous"
        assert "unmapped_algorithm_family" not in {warning.code for warning in export.warnings}
        assert export.summary["ambiguous_algorithm_families"] == 3

    def test_unmapped_family_and_curve_warn_not_fabricate(self) -> None:
        payload = _payload(
            assets=[
                _asset(
                    "ast_custom",
                    "custom-alg",
                    "message_digest",
                    "hash",
                    parameters={"curve": "weird-curve", "mode": "xts"},
                )
            ]
        )
        export = build_cbom(payload)
        algo = _components(export.bom)["ast_custom"]["cryptoProperties"]["algorithmProperties"]
        assert "algorithmFamily" not in algo
        assert "ellipticCurve" not in algo
        assert algo["curve"] == "weird-curve"
        assert algo["mode"] == "other"
        codes = {warning.code for warning in export.warnings}
        assert {"unmapped_algorithm_family", "unmapped_curve", "unknown_mode"} <= codes
        props = _props(_components(export.bom)["ast_custom"])
        assert props["cryptaloom:algorithm_id"] == "custom-alg"

    def test_security_and_execution_fields_omitted(self) -> None:
        export = build_cbom(_payload(assets=[_asset("ast_a")]))
        algo = _components(export.bom)["ast_a"]["cryptoProperties"]["algorithmProperties"]
        for field in (
            "classicalSecurityLevel",
            "nistQuantumSecurityLevel",
            "executionEnvironment",
            "implementationPlatform",
            "certificationLevel",
        ):
            assert field not in algo
        codes = {warning.code for warning in export.warnings}
        assert {"security_level_not_derived", "execution_context_not_derived"} <= codes

    def test_evidence_properties_preserved(self) -> None:
        export = build_cbom(_payload(assets=[_asset("ast_a")]))
        props = _props(_components(export.bom)["ast_a"])
        assert props["cryptaloom:excerpt_digest"] == "sha256:" + "ab" * 32
        assert json.loads(props["cryptaloom:evidence_types"]) == ["AST_CALL"]
        assert json.loads(props["cryptaloom:limitations"]) == ["静态分析无法证明运行时执行"]
        assert props["cryptaloom:source_location:0"] == "src/app/crypto.py:10-10"


class TestLibrariesAndDependencies:
    def test_multi_version_same_library_kept_separate(self) -> None:
        nodes = [
            {
                "node_id": "nod_pkg_old",
                "kind": "package",
                "key": "package:pypi:cryptography",
                "label": "cryptography",
                "properties": {"ecosystem": "pypi", "version": "43.0.0"},
            },
            {
                "node_id": "nod_pkg_new",
                "kind": "package",
                "key": "package:pypi:cryptography",
                "label": "cryptography",
                "properties": {"ecosystem": "pypi", "version": "44.0.0"},
            },
        ]
        components = _components(build_cbom(_payload(nodes=nodes)).bom)
        assert len(components) == 2
        assert components["nod_pkg_old"]["version"] == "43.0.0"
        assert components["nod_pkg_new"]["version"] == "44.0.0"
        assert components["nod_pkg_new"]["purl"] == "pkg:pypi/cryptography@44.0.0"

    def test_supply_chain_edges_only(self) -> None:
        nodes = [
            {
                "node_id": "nod_prj",
                "kind": "project",
                "key": "prj_test",
                "label": "demo",
                "properties": {},
            },
            {
                "node_id": "nod_pkg",
                "kind": "package",
                "key": "package:pypi:cryptography",
                "label": "cryptography",
                "properties": {"ecosystem": "pypi", "version": "44.0.0"},
            },
            {
                "node_id": "nod_lib",
                "kind": "library",
                "key": "library:cryptography",
                "label": "cryptography",
                "properties": {},
            },
            {
                "node_id": "nod_file",
                "kind": "source_file",
                "key": "file:src/a.py",
                "label": "a.py",
                "properties": {},
            },
            {"node_id": "nod_api", "kind": "api", "key": "api:x", "label": "x", "properties": {}},
        ]
        edges = [
            {"source_id": "nod_prj", "target_id": "nod_pkg", "relation": "depends_on"},
            {"source_id": "nod_pkg", "target_id": "nod_lib", "relation": "provides_library"},
            {"source_id": "nod_file", "target_id": "nod_api", "relation": "calls_api"},
        ]
        export = build_cbom(_payload(nodes=nodes, edges=edges))
        deps = {entry["ref"]: entry["dependsOn"] for entry in export.bom["dependencies"]}
        assert deps == {"prj_test": ["nod_pkg"], "nod_pkg": ["nod_lib"]}
        assert any(w.code == "evidence_edges_not_exported" for w in export.warnings)


class TestCompleteness:
    def test_partial_and_truncated_are_incomplete(self) -> None:
        assert (
            build_cbom(_payload(status="partial")).bom["compositions"][0]["aggregate"]
            == "incomplete"
        )
        assert (
            build_cbom(_payload(truncated=True)).bom["compositions"][0]["aggregate"] == "incomplete"
        )

    def test_failed_scan_is_unknown(self) -> None:
        assert (
            build_cbom(_payload(status="failed")).bom["compositions"][0]["aggregate"] == "unknown"
        )


class TestReadOnly:
    def test_payload_not_mutated(self) -> None:
        payload = _payload(assets=[_asset("ast_a")])
        before = copy.deepcopy(payload)
        build_cbom(payload)
        assert payload == before

    def test_internal_family_table_matches_registry(self) -> None:
        pack_path = Path(cryptaloom.__file__).parent / "rules" / "packs" / "crypto.algorithms.yaml"
        pack = yaml.safe_load(pack_path.read_text(encoding="utf-8"))
        registry = {
            rule["algorithm_entry"]["algorithm_id"]: rule["algorithm_entry"]["family"]
            for rule in pack["rules"]
            if rule["rule_type"] == "algorithm_registry"
        }
        for algorithm_id, family in mapping._INTERNAL_FAMILY.items():
            assert registry[algorithm_id] == family
