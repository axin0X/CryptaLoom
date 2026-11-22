"""Large, mixed Guomi samples and edge-case evidence tests.

The fixtures here are generated deterministically at test time: 528 routing
combinations, 5,000 mixed assets, a 209-certificate hierarchy and a 120-section
TLCP configuration. They complement the small rule/unit tests and do not
require OpenSSL, GmSSL or the ``cryptography`` package.
"""

from __future__ import annotations

import base64
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, cast

import pytest

from cryptaloom.adapters import tlcp
from cryptaloom.certificates import build_chain, parse_certificates
from cryptaloom.core.enums import ConfidenceLevel, FindingStatus, UsageType
from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.guomi import GuomiEngine, GuomiProjectAssessment
from cryptaloom.policies.guomi.engine import _role_for_usage
from cryptaloom.policies.guomi.models import (
    GuomiAssessmentContext,
    GuomiCandidateRole,
)
from cryptaloom.services.guomi import GuomiService

# A representative asset-name surface: registered algorithms plus the legacy
# aliases and sentinels that appear in real inventories and engine contracts.
ALGORITHMS = (
    "3des",
    "aes",
    "blake2b",
    "blake2s",
    "chacha20",
    "dh",
    "dsa",
    "ec",
    "ecdh",
    "ed25519",
    "hkdf",
    "md5",
    "not_applicable",
    "pbkdf2",
    "rc4",
    "rsa",
    "sha1",
    "sha256",
    "sha3-256",
    "sha384",
    "sha512",
    "sm2",
    "sm3",
    "sm3-hmac",
    "sm4",
    "sm9",
    "tls",
    "tlcp",
    "unknown",
    "x25519",
    "x509",
    "zuc",
    "zuc256",
)
SM2_ROLES = {
    GuomiCandidateRole.SIGNATURE,
    GuomiCandidateRole.KEY_EXCHANGE,
    GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION,
    GuomiCandidateRole.CERTIFICATE,
}


# ---------------------------------------------------------------------------
# Minimal DER/PEM builder (same hand-written approach as the focused tests)
# ---------------------------------------------------------------------------


def _der_len(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(value)) + value


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _set(*items: bytes) -> bytes:
    return _tlv(0x31, b"".join(items))


def _int(number: int) -> bytes:
    raw = number.to_bytes(max(1, (number.bit_length() + 7) // 8), "big")
    return _tlv(0x02, raw)


def _null() -> bytes:
    return _tlv(0x05, b"")


def _oid(dotted: str) -> bytes:
    arcs = [int(part) for part in dotted.split(".")]
    first = 40 * arcs[0] + arcs[1] if arcs[0] < 2 else 80 + arcs[1]
    encoded = [first]
    for arc in arcs[2:]:
        chunks = [arc & 0x7F]
        arc >>= 7
        while arc:
            chunks.append(0x80 | (arc & 0x7F))
            arc >>= 7
        encoded.extend(reversed(chunks))
    return _tlv(0x06, bytes(encoded))


def _utf8(text: str) -> bytes:
    return _tlv(0x0C, text.encode("utf-8"))


def _printable(text: str) -> bytes:
    return _tlv(0x13, text.encode("ascii"))


def _bmp(text: str) -> bytes:
    return _tlv(0x1E, text.encode("utf-16-be"))


def _time(moment: datetime, tag: int = 0x18) -> bytes:
    if tag == 0x17:
        return _tlv(tag, moment.strftime("%y%m%d%H%M%SZ").encode("ascii"))
    return _tlv(tag, moment.strftime("%Y%m%d%H%M%SZ").encode("ascii"))


def _dn(*attributes: tuple[str, str]) -> bytes:
    return _seq(*(_set(_seq(_oid(oid), _utf8(text))) for oid, text in attributes))


def _bit_string(value: bytes, unused: int = 0) -> bytes:
    return _tlv(0x03, bytes([unused]) + value)


def _octets(value: bytes) -> bytes:
    return _tlv(0x04, value)


def _bool(value: bool) -> bytes:
    return _tlv(0x01, b"\xff" if value else b"\x00")


def _extension(oid: str, value: bytes, *, critical: bool = False) -> bytes:
    return _seq(_oid(oid), *((_bool(True),) if critical else ()), _octets(value))


def _spki(*, rsa: bool) -> bytes:
    if rsa:
        return _seq(_seq(_oid("1.2.840.113549.1.1.1"), _null()), _bit_string(b"\x01\x02"))
    return _seq(
        _seq(_oid("1.2.156.10197.1.301"), _oid("1.2.156.10197.1.301")),
        _bit_string(b"\x01\x02"),
    )


def _cert(
    *,
    subject: str,
    issuer: str,
    serial: int = 7,
    ca: bool | None = None,
    san: tuple[str, ...] = (),
    key_usage: bytes | None = None,
    sig_oid: str = "1.2.156.10197.1.501",
    version: int = 2,
    include_version: bool = True,
    not_before: datetime = datetime(2026, 1, 1, tzinfo=UTC),
    not_after: datetime = datetime(2031, 1, 1, tzinfo=UTC),
    time_tag: int = 0x18,
    rsa: bool = False,
    extra_extensions: tuple[bytes, ...] = (),
) -> bytes:
    extensions: list[bytes] = []
    if ca is not None:
        extensions.append(_extension("2.5.29.19", _seq(_bool(ca)), critical=True))
    if key_usage is not None:
        extensions.append(_extension("2.5.29.15", _bit_string(key_usage, 2), critical=True))
    if san:
        general_names = []
        for name in san:
            if name.startswith("ip:"):
                raw = bytes(int(part) for part in name[3:].split("."))
                general_names.append(_tlv(0x87, raw))
            elif name.startswith("email:"):
                general_names.append(_tlv(0x81, name[6:].encode("ascii")))
            elif name.startswith("dns:"):
                general_names.append(_tlv(0x82, name[4:].encode("ascii")))
            else:
                general_names.append(_tlv(0x82, name.encode("ascii")))
        extensions.append(_extension("2.5.29.17", _seq(*general_names)))
    extensions.extend(extra_extensions)
    tbs_items: list[bytes] = []
    if include_version:
        tbs_items.append(_tlv(0xA0, _int(version)))
    tbs_items.extend(
        [
            _int(serial),
            _seq(_oid(sig_oid), _oid("1.2.156.10197.1.401")),
            _dn(("2.5.4.3", issuer)),
            _seq(_time(not_before, time_tag), _time(not_after, time_tag)),
            _dn(("2.5.4.3", subject)),
            _spki(rsa=rsa),
        ]
    )
    if extensions:
        tbs_items.append(_tlv(0xA3, _seq(*extensions)))
    return _seq(
        _seq(*tbs_items),
        _seq(_oid(sig_oid), _oid("1.2.156.10197.1.401")),
        _bit_string(b"\x00\x01"),
    )


def _pem(der: bytes) -> str:
    payload = base64.b64encode(der).decode("ascii")
    return f"-----BEGIN CERTIFICATE-----\n{payload}\n-----END CERTIFICATE-----\n"


def _asset(asset_id: str, algorithm: str, usage: UsageType, **overrides: Any) -> CryptoAsset:
    payload: dict[str, Any] = {
        "asset_id": asset_id,
        "algorithm_id": algorithm,
        "usage_type": usage,
        "confidence_level": ConfidenceLevel.C2,
        "finding_status": FindingStatus.CONFIRMED_STATIC,
    }
    payload.update(overrides)
    return CryptoAsset.model_validate(payload)


def _expected_rule_id(engine: GuomiEngine, algorithm: str, usage: UsageType) -> str:
    matches = [
        rule
        for rule in engine.pack.rules
        if rule.enabled
        and not rule.fallback
        and algorithm in rule.algorithms
        and usage in rule.usages
    ]
    assert len(matches) <= 1
    return matches[0].rule_id if matches else "guomi.fallback.unknown"


def test_full_algorithm_usage_matrix_routes_without_role_leaks() -> None:
    engine = GuomiEngine()
    seen_rules: set[str] = set()
    combinations = 0
    for algorithm in ALGORITHMS:
        for usage in UsageType:
            combinations += 1
            asset = _asset(f"ast_matrix_{algorithm}_{usage.value}", algorithm, usage)
            assessment = engine.evaluate(asset)
            seen_rules.add(assessment.rule.rule_id)
            expected_rule = next(
                rule for rule in engine.pack.rules if rule.rule_id == assessment.rule.rule_id
            )
            assert assessment.rule.rule_id == _expected_rule_id(engine, algorithm, usage)
            assert assessment.compliance_claimed is False
            assert assessment.assessment_id.startswith("guomi_")
            assert assessment.context_digest == assessment.context.digest
            if expected_rule.fallback:
                assert assessment.verdict == "needs_review"
                assert assessment.candidates == ()
                assert assessment.sm2_role is None
                assert "unsupported_algorithm_or_usage" in assessment.unknowns
            elif "sm2" in expected_rule.candidate_ids or algorithm == "sm2":
                role = _role_for_usage(usage)
                assert role in SM2_ROLES
                assert assessment.sm2_role is role
            else:
                assert assessment.sm2_role is None
            if assessment.verdict == "already_guomi":
                assert assessment.candidates == ()
            if assessment.verdict == "guomi_candidate":
                assert assessment.candidates
                assert all(
                    candidate.requires_manual_decision for candidate in assessment.candidates
                )
                assert all(
                    {"interface", "certificate", "protocol", "key_management", "data_format"}
                    <= {impact.scope.value for impact in candidate.impacts}
                    for candidate in assessment.candidates
                )
    assert combinations == len(ALGORITHMS) * len(UsageType) == 528
    assert len(seen_rules) == 23


def test_five_thousand_mixed_assets_are_linear_and_contract_stable() -> None:
    engine = GuomiEngine()
    context = GuomiAssessmentContext(
        deployment_protocol="TLCP 1.1",
        target_runtime="gmssl",
        key_management_constraints=("hsm", "rotation"),
        data_format_constraints=("der", "legacy-length"),
    )
    assets: list[CryptoAsset] = []
    for index in range(5_000):
        algorithm = ALGORITHMS[index % len(ALGORITHMS)]
        usage = list(UsageType)[index % len(UsageType)]
        parameters: dict[str, str | int] = {}
        if algorithm == "sm4" and index % 3 == 0:
            parameters.update({"mode": "gcm", "key_size": 128, "authentication": "aead_tag"})
        if algorithm in {"zuc", "zuc256"} and index % 4 == 0:
            parameters.update({"mode": "confidentiality", "iv_size": 16})
        if algorithm in {"sm2", "sm9"} and index % 5 == 0:
            parameters["user_id"] = "alice@example"
        assets.append(
            _asset(
                f"ast_bulk_{index:05d}",
                algorithm,
                usage,
                parameters=parameters,
                component_id=f"component-{index % 17}",
                library_id=f"library-{index % 11}",
                unknown_fields=("legacy-context",) if index % 7 == 0 else (),
            )
        )

    started = perf_counter()
    results = engine.evaluate_many(assets, context)
    elapsed = perf_counter() - started

    assert len(results) == 5_000
    assert [item.asset_id for item in results] == sorted(item.asset_id for item in results)
    assert len({item.assessment_id for item in results}) == 5_000
    assert all(item.compliance_claimed is False for item in results)
    assert all(item.context_digest == context.digest for item in results)
    assert all(item.sm2_role is None or item.sm2_role in SM2_ROLES for item in results)
    assert not any(
        item.rule.rule_id == "guomi.fallback.unknown" and item.sm2_role is not None
        for item in results
    )
    # A deliberately loose guard against accidental quadratic behaviour. The
    # benchmark script records the actual throughput separately.
    assert elapsed < 30.0


def test_project_page_keeps_full_counts_but_serialises_only_the_page() -> None:
    engine = GuomiEngine()
    context = GuomiAssessmentContext(target_runtime="gmssl")
    assets = [
        _asset(
            f"ast_page_{index:02d}",
            ("rsa", "aes", "sm2", "sm4", "mystery")[index % 5],
            (UsageType.DIGITAL_SIGNATURE, UsageType.SYMMETRIC_ENCRYPTION)[index % 2],
        )
        for index in range(10)
    ]
    items = engine.evaluate_many(assets, context)
    counts = Counter(item.verdict for item in items)
    exposures = Counter(item.exposure for item in items)
    project = GuomiProjectAssessment(
        project_id="project-page",
        rule_pack_id=engine.pack.rule_pack_id,
        rule_pack_version=engine.pack.rule_pack_version,
        context=context,
        context_digest=context.digest,
        total=len(items),
        items=items,
        verdict_counts=dict(sorted(counts.items())),
        exposure_counts=dict(sorted(exposures.items())),
        limitation="静态工程评估，不构成合规认证",
    )
    page = project.page(limit=3, offset=2, context_scope="provided")
    assert page.total == 10
    assert page.returned == 3
    assert page.limit == 3
    assert page.offset == 2
    assert page.context_scope == "provided"
    assert page.items == project.items[2:5]
    assert page.verdict_counts == project.verdict_counts
    assert page.exposure_counts == project.exposure_counts


def test_large_209_certificate_hierarchy_builds_a_complete_name_chain() -> None:
    root = _cert(subject="root", issuer="ROOT", serial=1, ca=True, key_usage=bytes([0x84]))
    intermediates = [
        _cert(
            subject=f"intermediate-{index}",
            issuer="ROOT",
            serial=10 + index,
            ca=True,
            key_usage=bytes([0x84]),
        )
        for index in range(8)
    ]
    leaves = [
        _cert(
            subject=f"leaf-{index:03d}",
            issuer=f"INTERMEDIATE-{index % 8}",
            serial=1_000 + index,
            ca=False,
            san=(f"dns:leaf-{index:03d}.example", "email:ops@example", "ip:192.0.2.1"),
        )
        for index in range(200)
    ]
    payload = "".join(_pem(cert) for cert in (*leaves, *intermediates, root)).encode("ascii")
    started = perf_counter()
    records, errors = parse_certificates(payload, source="large-chain.pem")
    parse_elapsed = perf_counter() - started
    assert not errors
    assert len(records) == 209
    assert all(record.is_sm2 and record.curve_name == "sm2p256v1" for record in records)
    assert records[-1].self_issued is True
    started = perf_counter()
    chain = build_chain(records)
    chain_elapsed = perf_counter() - started
    assert chain.linkage_complete is True
    assert chain.root_self_issued is True
    assert len(chain.links) == 209
    assert sum(link.linkage == "self_issued" for link in chain.links) == 1
    assert sum(link.linkage == "matched_by_name" for link in chain.links) == 208
    assert chain.chain_id.startswith("gmcert_")
    assert chain.certificate_ids == tuple(record.certificate_id for record in records)
    assert parse_elapsed < 5.0
    assert chain_elapsed < 1.0
    assert records[0].subject_alt_names == (
        "leaf-000.example",
        "ops@example",
        "192.0.2.1",
    )


def test_certificate_structure_edges_include_v1_rsa_and_unknown_extensions() -> None:
    der = _cert(
        subject="rsa-leaf",
        issuer="rsa-root",
        serial=42,
        include_version=False,
        rsa=True,
        sig_oid="1.2.840.113549.1.1.11",
        extra_extensions=(
            _extension("1.2.3.4.5", b"\x05\x00", critical=True),
            _extension("1.2.3.4.6", b"\x05\x00", critical=False),
        ),
    )
    record = parse_certificates(der, source="rsa-v1.der")[0][0]
    assert record.version == 1
    assert record.is_sm2 is False
    assert record.curve_name is None
    assert record.is_ca is None
    assert record.key_usage == ()
    assert any("未解释关键扩展" in warning for warning in record.parse_warnings)
    assert not any("1.2.3.4.6" in warning for warning in record.parse_warnings)


def test_malformed_extension_becomes_a_warning_and_certificate_still_parses() -> None:
    der = _cert(
        subject="leaf",
        issuer="root",
        ca=False,
        key_usage=bytes([0x84]),
        extra_extensions=(_extension("2.5.29.15", b"\x00"),),
    )
    record = parse_certificates(der, source="bad-extension.der")[0][0]
    assert record.is_ca is False
    assert any("扩展 2.5.29.15 解析失败" in warning for warning in record.parse_warnings)


def test_certificate_summary_keeps_cross_file_as_a_documented_boundary(tmp_path) -> None:
    service = GuomiService(cast(Any, None), cast(Any, None))
    root = _cert(subject="root", issuer="root", ca=True)
    leaf = _cert(subject="leaf", issuer="root", ca=False)
    root_path = tmp_path / "root.pem"
    leaf_path = tmp_path / "leaf.pem"
    root_path.write_text(_pem(root), encoding="ascii")
    leaf_path.write_text(_pem(leaf), encoding="ascii")

    separate = service.certificate_summary([root_path, leaf_path])
    assert separate.status == "partial"
    assert len(separate.certificates) == 2
    assert len(separate.chains) == 2
    assert any(chain.linkage_complete for chain in separate.chains)
    assert any(not chain.linkage_complete for chain in separate.chains)
    assert any("linkage" in error for error in separate.errors)

    bundle_path = tmp_path / "bundle.pem"
    bundle_path.write_text(_pem(root) + _pem(leaf), encoding="ascii")
    bundled = service.certificate_summary([bundle_path])
    assert bundled.status == "completed"
    assert len(bundled.chains) == 1
    assert bundled.chains[0].linkage_complete is True

    empty_path = tmp_path / "empty.pem"
    empty_path.write_text("", encoding="utf-8")
    empty = service.certificate_summary([empty_path])
    assert empty.status == "partial"
    assert any("未找到" in error for error in empty.errors)

    unreadable = service.certificate_summary([tmp_path])
    assert unreadable.status == "partial"
    assert any("无法读取证书文件" in error for error in unreadable.errors)


def test_large_tlcp_config_exercises_sections_paths_and_commands() -> None:
    blocks = ["global {"]
    blocks.extend(
        [
            "  ssl_protocols TLCPv1.1 TLSv1.3;",
            '  ssl_ciphers "ECC-SM4-SM3:ECDHE-SM2-SM4-SM3";',
            "  ssl_ecdh_curve SM2;",
            "  ssl_verify_client optional;",
            "  ssl_verify_depth 4;",
            "  ssl_conf_command Ciphersuites TLS_SM4_GCM_SM3;",
            "  ssl_certificate C:\\pki\\leaf.pem;  # drive colon stays in value",
            "  ssl_certificate_key C:/pki/leaf.key;",
            "  ssl_custom_extension enabled;",
            "}",
        ]
    )
    for index in range(120):
        blocks.extend(
            [
                f"server-{index} {{",
                f"  ssl_certificate C:\\pki\\server-{index}.pem;",
                f"  ssl_certificate_key C:/pki/server-{index}.key;",
                "  ssl_ciphers ECDHE-SM2-SM4-SM3;",
                "  ssl_protocols TLCPv1.1;",
                "}",
            ]
        )
    content = "\n".join(blocks) + "\n"
    report = tlcp.parse_tlcp_config(content, source="large-tlcp.cnf")
    assert report.section_count == 122  # global, global/global and 120 named servers
    assert report.has_tlcp_evidence is True
    assert report.certificate_paths[0] == "C:\\pki\\leaf.pem"
    assert report.private_key_paths[0] == "C:/pki/leaf.key"
    assert "TLS_SM4_GCM_SM3" in report.ciphers
    assert len(report.certificate_paths) == 121
    assert len(report.private_key_paths) == 121
    assert "ssl_custom_extension" in report.unknown_keys
    assert not any(finding.code == "tlcp.deprecated_protocol" for finding in report.findings)
    assert not any(finding.code == "tlcp.certificate_without_key" for finding in report.findings)
    assert not any(finding.code == "tlcp.curve_evidence_missing" for finding in report.findings)


def test_service_evidence_degrades_for_bad_tlcp_and_optional_tools(tmp_path) -> None:
    service = GuomiService(cast(Any, None), cast(Any, None))
    bad = tmp_path / "bad.cnf"
    bad.write_bytes(b"\xff\xfe\x00")
    reports, errors = service.tlcp_reports([bad])
    assert reports == ()
    assert len(errors) == 1
    assert "无法读取 TLCP 配置" in errors[0]

    evidence = service.inspect_evidence(probe_tools=False)
    assert evidence["certificates"]["status"] == "not_requested"
    assert evidence["tools"] is None
    assert evidence["tlcp_errors"] == []


def test_page_limit_must_be_positive() -> None:
    engine = GuomiEngine()
    context = GuomiAssessmentContext()
    items = engine.evaluate_many(
        [_asset("ast_one", "rsa", UsageType.DIGITAL_SIGNATURE)],
        context,
    )
    project = GuomiProjectAssessment(
        project_id="project-page-invalid",
        rule_pack_id=engine.pack.rule_pack_id,
        rule_pack_version=engine.pack.rule_pack_version,
        context=context,
        context_digest=context.digest,
        total=1,
        items=items,
        verdict_counts={"guomi_candidate": 1},
        exposure_counts={"traditional_algorithm": 1},
        limitation="static only",
    )
    with pytest.raises(ValueError, match="greater than or equal to 1"):
        project.page(limit=0, offset=0)
