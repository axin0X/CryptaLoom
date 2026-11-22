"""v0.3 semantic contracts: purpose, provenance and evidence axes."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from cryptaloom.core.enums import (
    NOT_APPLICABLE,
    ArgumentKind,
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    OperationType,
    ReviewStatus,
    UsageType,
)
from cryptaloom.core.models import ExtractedParameter, RuleSemantic, SemanticEvidence


def _evidence(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "algorithm": "rsa",
        "usage": UsageType.DIGITAL_SIGNATURE,
        "operation": OperationType.SIGN,
        "confidence_level": ConfidenceLevel.C2,
        "finding_status": FindingStatus.CONFIRMED_STATIC,
        "review_status": ReviewStatus.UNREVIEWED,
        "evidence_types": (EvidenceType.AST_CALL,),
    }
    payload.update(overrides)
    return payload


def test_usage_maps_to_the_unified_operation_vocabulary() -> None:
    assert UsageType.DIGITAL_SIGNATURE.operation_type is OperationType.SIGN
    assert UsageType.SIGNATURE_VERIFICATION.operation_type is OperationType.VERIFY
    assert UsageType.PUBLIC_KEY_ENCRYPTION.operation_type is OperationType.ENCRYPT
    assert UsageType.SYMMETRIC_DECRYPTION.operation_type is OperationType.DECRYPT
    assert UsageType.KEY_EXCHANGE.operation_type is OperationType.KEY_EXCHANGE
    assert UsageType.KEY_ENCAPSULATION.operation_type is OperationType.KEY_ENCAPSULATION
    assert UsageType.MESSAGE_DIGEST.operation_type is OperationType.HASH
    assert UsageType.MAC.operation_type is OperationType.MAC
    assert UsageType.KDF.operation_type is OperationType.KDF
    assert UsageType.RANDOM.operation_type is OperationType.RANDOM
    assert UsageType.CERTIFICATE.operation_type is OperationType.CERTIFICATE
    assert UsageType.PROTOCOL.operation_type is OperationType.PROTOCOL
    assert UsageType.UNKNOWN.operation_type is OperationType.UNKNOWN


def test_operation_type_follows_usage_unless_a_rule_narrows_it() -> None:
    derived = RuleSemantic(usage=UsageType.DIGITAL_SIGNATURE)
    assert derived.operation_type is OperationType.SIGN
    narrowed = RuleSemantic(usage=UsageType.DIGITAL_SIGNATURE, operation_type=OperationType.UNKNOWN)
    assert narrowed.operation_type is OperationType.UNKNOWN
    configured = RuleSemantic(
        usage=UsageType.DIGITAL_SIGNATURE, operation_type=OperationType.CONFIGURATION
    )
    assert configured.operation_type is OperationType.CONFIGURATION


def test_not_applicable_is_a_resolved_algorithm_answer() -> None:
    assert NOT_APPLICABLE == "not_applicable"
    evidence = SemanticEvidence(
        **_evidence(
            algorithm=NOT_APPLICABLE,
            usage=UsageType.RANDOM,
            operation=OperationType.RANDOM,
            unknown_fields=(),
            review_status=ReviewStatus.UNREVIEWED,
        )
    )
    assert evidence.algorithm == NOT_APPLICABLE
    assert evidence.review_status is ReviewStatus.UNREVIEWED


def test_extracted_parameter_keeps_unknown_reason_and_drops_sensitive_text() -> None:
    unknown = ExtractedParameter(
        name="padding",
        kind=ArgumentKind.NAME,
        unknown_reason="参数来自变量，静态分析不能确定值",
    )
    assert unknown.value is None
    with pytest.raises(ValidationError):
        ExtractedParameter(name="padding", kind=ArgumentKind.NAME)
    with pytest.raises(ValidationError):
        ExtractedParameter(
            name="key",
            kind=ArgumentKind.LITERAL,
            value="secret",
            expression="secret",
            sensitive=True,
        )


@pytest.mark.parametrize(
    ("level", "status", "types"),
    [
        (ConfidenceLevel.C0, FindingStatus.CANDIDATE, (EvidenceType.SOURCE_TEXT,)),
        (ConfidenceLevel.C2, FindingStatus.CONFIRMED_STATIC, (EvidenceType.AST_CALL,)),
        (
            ConfidenceLevel.C3,
            FindingStatus.CONFIRMED_STATIC,
            (EvidenceType.AST_CALL, EvidenceType.DATA_FLOW),
        ),
        (ConfidenceLevel.C4, FindingStatus.TEST_VALIDATED, (EvidenceType.TEST_RESULT,)),
    ],
)
def test_confidence_levels_carry_matching_evidence(
    level: ConfidenceLevel,
    status: FindingStatus,
    types: tuple[EvidenceType, ...],
) -> None:
    semantic = SemanticEvidence.model_validate(
        _evidence(confidence_level=level, finding_status=status, evidence_types=types)
    )
    assert semantic.confidence_level is level
    assert set(semantic.evidence_types) == set(types)


def test_c4_is_not_available_to_a_static_finding() -> None:
    with pytest.raises(ValidationError, match="cannot carry"):
        SemanticEvidence.model_validate(
            _evidence(confidence_level=ConfidenceLevel.C4, evidence_types=(EvidenceType.AST_CALL,))
        )


def test_c3_requires_a_proven_data_flow_or_call_graph() -> None:
    with pytest.raises(ValidationError, match="C3 evidence must"):
        SemanticEvidence.model_validate(
            _evidence(confidence_level=ConfidenceLevel.C3, evidence_types=(EvidenceType.AST_CALL,))
        )


def test_unknown_semantics_force_review_without_downgrading_the_call() -> None:
    semantic = SemanticEvidence.model_validate(
        _evidence(
            operation=OperationType.UNKNOWN,
            unknown_fields=("operation",),
            review_status=ReviewStatus.NEEDS_REVIEW,
        )
    )
    assert semantic.finding_status is FindingStatus.CONFIRMED_STATIC
    assert semantic.confidence_level is ConfidenceLevel.C2
    assert semantic.review_status is ReviewStatus.NEEDS_REVIEW


def test_review_state_is_not_a_confidence_claim() -> None:
    semantic = SemanticEvidence.model_validate(
        _evidence(
            confidence_level=ConfidenceLevel.C2,
            finding_status=FindingStatus.CONFIRMED_STATIC,
            review_status=ReviewStatus.REJECTED,
        )
    )
    assert semantic.confidence_level is ConfidenceLevel.C2
    assert semantic.review_status is ReviewStatus.REJECTED
