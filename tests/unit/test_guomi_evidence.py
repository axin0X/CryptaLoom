"""v1.6 Guomi standard catalog and technical evidence mapping."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from cryptaloom.certificates import CertificateFileReport, CertificateRecord, CertificateSummary
from cryptaloom.core.enums import FindingStatus, ReviewStatus, UsageType
from cryptaloom.guomi_evidence import (
    GuomiEvidenceContext,
    GuomiEvidenceEngine,
    GuomiEvidenceMapping,
    GuomiStandardCatalog,
    GuomiStandardEntry,
    load_evidence_mapping,
    load_standard_catalog,
)
from cryptaloom.policies.guomi import (
    GuomiAssessmentContext,
    GuomiEngine,
    GuomiProjectAssessment,
    load_guomi_pack,
)

STATUSES = {
    "evidence_observed",
    "no_evidence_in_scope",
    "manual_review",
    "not_assessable",
}


def _project_assessment(
    assets: tuple[Any, ...],
) -> GuomiProjectAssessment:
    guomi = GuomiEngine()
    items = guomi.evaluate_many(assets)
    context = GuomiAssessmentContext()
    return GuomiProjectAssessment(
        project_id="prj_evidence",
        rule_pack_id=guomi.pack.rule_pack_id,
        rule_pack_version=guomi.pack.rule_pack_version,
        context=context,
        context_digest=context.digest,
        total=len(items),
        items=items,
        limitation="test fixture",
    )


def _evaluate(
    assets: tuple[Any, ...],
    *,
    level: int = 3,
    certificate: CertificateSummary | None = None,
    tlcp_configs: tuple[dict[str, Any], ...] = (),
    tlcp_input: bool = False,
) -> Any:
    return GuomiEvidenceEngine().evaluate(
        project_id="prj_evidence",
        context=GuomiEvidenceContext(
            system_level=level,
            certificate_input=certificate is not None,
            tlcp_input=tlcp_input,
        ),
        assets=assets,
        assessment=_project_assessment(assets),
        certificate_summary=certificate,
        tlcp_configs=tlcp_configs,
    )


def _sm2_certificate() -> CertificateSummary:
    digest = "a" * 64
    record = CertificateRecord(
        certificate_id=f"sha256:{digest}",
        source="cert.pem",
        der_sha256=f"sha256:{digest}",
        der_length=100,
        version=3,
        serial_number="01",
        signature_algorithm_oid="1.2.156.10197.1.501",
        signature_algorithm_name="SM2-with-SM3",
        issuer="CN=test",
        issuer_key="issuer-key",
        subject="CN=server",
        subject_key="subject-key",
        not_before=datetime(2026, 1, 1, tzinfo=UTC),
        not_after=datetime(2026, 12, 31, tzinfo=UTC),
        public_key_algorithm_oid="1.2.156.10197.1.301",
        public_key_algorithm_name="SM2",
        curve_oid="1.2.156.10197.1.301",
        curve_name="sm2p256v1",
        is_sm2=True,
    )
    return CertificateSummary(
        status="completed",
        requested_paths=("cert.pem",),
        files=(CertificateFileReport(path="cert.pem", certificate_ids=(record.certificate_id,)),),
        certificates=(record,),
        limitation="test",
    )


def test_catalog_and_mapping_are_traceable_and_crosschecked() -> None:
    catalog = load_standard_catalog()
    mapping = load_evidence_mapping(catalog=catalog)
    assert isinstance(catalog, GuomiStandardCatalog)
    assert isinstance(mapping, GuomiEvidenceMapping)
    assert len(catalog.standards) == 22
    assert catalog.verification_date.isoformat() == "2026-11-27"
    assert len(mapping.controls) == 12
    assert mapping.supported_levels == (3, 4)
    assert mapping.requirements_standard_id == "GB/T 39786-2021"
    assert "GB/T 43206-2023" in mapping.assessment_standard_ids
    assert "GM/T 0116-2021" in mapping.process_standard_ids
    entry = catalog.entry("GM/T 0116-2021")
    assert entry.role == "process"
    assert entry.kind == "industry"
    assert "不是控制项目录" in " ".join(entry.notes)


def test_catalog_sources_are_stable_and_current_status_matches_dates() -> None:
    catalog = load_standard_catalog()
    assert all("searchText=" not in entry.source_url for entry in catalog.standards)
    with pytest.raises(ValueError, match="stable detail page"):
        GuomiStandardEntry.model_validate(
            catalog.standards[0].model_dump()
            | {"source_url": "https://std.samr.gov.cn/gb/search/gbQuery?keyword=x"}
        )

    future_entry = catalog.standards[0].model_copy(
        update={
            "standard_id": "GB/T TEST-2099",
            "status": "current",
            "published_at": date(2099, 1, 1),
            "effective_at": date(2099, 6, 1),
        }
    )
    with pytest.raises(ValueError, match="current standards must have effective_at"):
        GuomiStandardCatalog(
            catalog_id="test.catalog",
            catalog_version="1.0.0",
            verification_date=date(2026, 11, 27),
            description="test",
            standards=(future_entry,),
        )


def test_policy_references_cover_all_sm2_sm9_parts_and_separate_tlcp() -> None:
    pack = load_guomi_pack()
    sm2 = next(item for item in pack.algorithms if item.algorithm_id == "sm2")
    sm9 = next(item for item in pack.algorithms if item.algorithm_id == "sm9")
    tlcp = next(item for item in pack.algorithms if item.algorithm_id == "tlcp")
    certificate = next(rule for rule in pack.rules if rule.rule_id == "guomi.certificate.x509")
    tlcp_rule = next(rule for rule in pack.rules if rule.rule_id == "guomi.protocol.tlcp")

    sm2_ids = {reference.identifier for reference in sm2.references}
    assert {"GB/T 32918.3-2016", "GB/T 32918.5-2017"} <= sm2_ids
    sm9_ids = {reference.identifier for reference in sm9.references}
    assert "GM/T 0044.5-2025" in sm9_ids
    tlcp_ids = {reference.identifier for reference in tlcp.references}
    assert tlcp_ids == {"GB/T 38636-2020"}
    assert {reference.identifier for reference in tlcp_rule.references} == {"GB/T 38636-2020"}
    assert "GM/T 0015-2023" not in tlcp_ids
    cert_ids = {reference.identifier for reference in certificate.references}
    assert "GM/T 0015-2023" in cert_ids
    assert "GB/T 32918.5-2017" in cert_ids


def test_report_is_read_only_and_status_counts_are_consistent(
    make_asset: Any,
) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000001",
            algorithm_id="sm4",
            usage_type=UsageType.SYMMETRIC_ENCRYPTION,
        ),
        make_asset(
            asset_id="ast_000000000000000000000002",
            algorithm_id="sm3-hmac",
            usage_type=UsageType.MAC,
        ),
        make_asset(
            asset_id="ast_000000000000000000000003",
            algorithm_id="sm2",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
    )
    report = _evaluate(assets)
    assert report.report_id.startswith("gmev_")
    assert report.compliance_claimed is False
    assert report.total_controls == 12
    assert sum(report.status_counts.values()) == 12
    assert set(report.status_counts) <= STATUSES
    payload = report.model_dump()
    assert "score" not in payload
    assert "passed" not in payload
    assert "failed" not in payload
    assert report.input_digest.startswith("sha256:")
    assert report.context_digest == report.context.digest
    for item in report.items:
        assert item.status in STATUSES
        if item.status == "evidence_observed":
            assert item.evidence
            assert item.not_assessable_reason is None
        if item.status in {"no_evidence_in_scope", "not_assessable"}:
            assert not item.evidence
        if item.status == "not_assessable":
            assert item.not_assessable_reason
    assert report.status_counts["evidence_observed"] >= 1


def test_rejected_and_suppressed_assets_are_outside_evidence_scope(
    make_asset: Any,
) -> None:
    rejected = make_asset(
        asset_id="ast_000000000000000000000010",
        algorithm_id="sm2",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        review_status=ReviewStatus.REJECTED,
    )
    suppressed = make_asset(
        asset_id="ast_000000000000000000000011",
        algorithm_id="sm4",
        usage_type=UsageType.SYMMETRIC_ENCRYPTION,
        finding_status=FindingStatus.SUPPRESSED,
    )
    report = _evaluate((rejected, suppressed))
    assert report.scope.source_asset_count == 0
    auth = next(item for item in report.items if item.control_id == "app.user_auth")
    assert auth.status != "evidence_observed"
    assert auth.evidence == ()

    accepted = make_asset(
        asset_id="ast_000000000000000000000012",
        algorithm_id="sm2",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        review_status=ReviewStatus.ACCEPTED,
    )
    accepted_report = _evaluate((accepted,))
    accepted_auth = next(
        item for item in accepted_report.items if item.control_id == "app.user_auth"
    )
    assert accepted_auth.status == "evidence_observed"
    assert any(reference.ref_id == accepted.asset_id for reference in accepted_auth.evidence)


def test_evidence_references_expose_machine_readable_roles(make_asset: Any) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000013",
            algorithm_id="sm2",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
        make_asset(
            asset_id="ast_000000000000000000000014",
            algorithm_id="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
    )
    report = _evaluate(assets)
    auth = next(item for item in report.items if item.control_id == "app.user_auth")
    roles = {reference.ref_id: reference.evidence_role for reference in auth.evidence}
    assert roles["ast_000000000000000000000013"] == "direct"
    assert roles["ast_000000000000000000000014"] == "traditional"

    certificate_report = _evaluate(
        (),
        certificate=_sm2_certificate(),
        tlcp_configs=({"report_id": "tlcp_test", "has_tlcp_evidence": True},),
        tlcp_input=True,
    )
    network = next(
        item for item in certificate_report.items if item.control_id == "network.entity_auth"
    )
    assert all(reference.evidence_role == "supporting" for reference in network.evidence)


def test_report_identity_includes_catalog_and_mapping_ids(make_asset: Any) -> None:
    catalog = load_standard_catalog()
    mapping = load_evidence_mapping(catalog=catalog)
    asset = make_asset(
        asset_id="ast_000000000000000000000015",
        algorithm_id="sm4",
        usage_type=UsageType.SYMMETRIC_ENCRYPTION,
    )
    original = _evaluate((asset,))
    catalog_alias = catalog.model_copy(update={"catalog_id": "cryptaloom.guomi.standards.alias"})
    alias_report = GuomiEvidenceEngine(catalog=catalog_alias, mapping=mapping).evaluate(
        project_id="prj_evidence",
        context=GuomiEvidenceContext(),
        assets=(asset,),
        assessment=_project_assessment((asset,)),
    )
    assert original.report_id != alias_report.report_id


def test_level_four_uses_level_four_clauses(make_asset: Any) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000004",
            algorithm_id="sm4",
            usage_type=UsageType.SYMMETRIC_ENCRYPTION,
        ),
    )
    report = _evaluate(assets, level=4)
    assert report.context.system_level == 4
    assert all(item.level == 4 for item in report.items)
    assert all(item.clause.startswith("9.") for item in report.items)


def test_traditional_asset_is_supporting_not_guomi_evidence(
    make_asset: Any,
) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000005",
            algorithm_id="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
    )
    report = _evaluate(assets)
    auth = next(item for item in report.items if item.control_id == "app.user_auth")
    assert auth.status != "evidence_observed"
    assert auth.status in {"manual_review", "no_evidence_in_scope"}
    assert any("传统算法" in reference.summary for reference in auth.evidence)


def test_rationale_counts_only_direct_guomi_evidence(make_asset: Any) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000007",
            algorithm_id="sm2",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
        make_asset(
            asset_id="ast_000000000000000000000008",
            algorithm_id="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
        ),
    )
    report = _evaluate(assets)
    auth = next(item for item in report.items if item.control_id == "app.user_auth")
    assert auth.status == "evidence_observed"
    assert "观察到 1 条直接国密技术证据" in auth.rationale
    assert "另有 1 条支持性、候选或传统算法证据" in auth.rationale


def test_certificate_and_tlcp_are_static_supporting_evidence(make_asset: Any) -> None:
    assets = (
        make_asset(
            asset_id="ast_000000000000000000000006",
            algorithm_id="sm4",
            usage_type=UsageType.SYMMETRIC_ENCRYPTION,
        ),
    )
    report = _evaluate(
        assets,
        certificate=_sm2_certificate(),
        tlcp_configs=({"report_id": "tlcp_test", "has_tlcp_evidence": True},),
        tlcp_input=True,
    )
    entity_auth = next(item for item in report.items if item.control_id == "network.entity_auth")
    assert entity_auth.evidence
    assert any(reference.kind == "certificate" for reference in entity_auth.evidence)
    assert entity_auth.status == "manual_review"
    tlcp = next(
        item for item in report.items if item.control_id == "network.transport.confidentiality"
    )
    assert any(reference.kind == "tlcp_config" for reference in tlcp.evidence)
    assert tlcp.status == "manual_review"
    assert report.scope.certificate_status == "completed"
    assert report.scope.tlcp_status == "completed"


def test_no_inputs_is_not_assessable_and_not_evidence_missing(make_asset: Any) -> None:
    assets = (make_asset(asset_id="ast_000000000000000000000007"),)
    report = _evaluate(assets)
    assert report.status_counts["not_assessable"] >= 1
    for item in report.items:
        if item.status == "not_assessable":
            assert item.not_assessable_reason
        assert item.status != "evidence_missing"


def test_mapping_rejects_unknown_level() -> None:
    catalog = load_standard_catalog()
    mapping = load_evidence_mapping(catalog=catalog)
    assert mapping.controls_for_level(3)
    assert mapping.controls_for_level(4)
    assert mapping.controls_for_level(2) == ()
