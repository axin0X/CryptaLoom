"""Positive, negative and boundary behaviour of the PQC assessment engine."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from cryptaloom.core.enums import ConfidenceLevel, FindingStatus, UsageType
from cryptaloom.core.models import SourceLocation
from cryptaloom.policies.pqc import PQCAssessmentContext, PQCEngine
from cryptaloom.policies.pqc.loader import PQCRulePackError

RULE_CASES = [
    ("pqc.signature.rsa", "rsa", UsageType.DIGITAL_SIGNATURE),
    ("pqc.signature.ecdsa_dsa", "ec", UsageType.SIGNATURE_VERIFICATION),
    ("pqc.key_establishment.rsa", "rsa", UsageType.PUBLIC_KEY_ENCRYPTION),
    ("pqc.key_establishment.ecdh_dh", "ecdh", UsageType.KEY_EXCHANGE),
    ("pqc.hash.sha2_sha3", "sha256", UsageType.MESSAGE_DIGEST),
    ("pqc.hash.extended", "hkdf", UsageType.KDF),
    ("pqc.hash.legacy", "md5", UsageType.MESSAGE_DIGEST),
    ("pqc.symmetric.aes", "aes", UsageType.SYMMETRIC_ENCRYPTION),
    ("pqc.symmetric.chacha20", "chacha20", UsageType.AEAD),
    ("pqc.mac.classical", "hmac-sha256", UsageType.MAC),
    ("pqc.symmetric.legacy_block", "3des", UsageType.SYMMETRIC_ENCRYPTION),
    ("pqc.symmetric.other_block", "camellia", UsageType.SYMMETRIC_ENCRYPTION),
    ("pqc.symmetric.fernet", "fernet", UsageType.SYMMETRIC_ENCRYPTION),
    ("pqc.out_of_scope.not_applicable", "not_applicable", UsageType.RANDOM),
    ("pqc.standardized.ml_kem", "ml-kem", UsageType.KEY_ENCAPSULATION),
    ("pqc.standardized.signatures", "ml-dsa", UsageType.DIGITAL_SIGNATURE),
    ("pqc.fallback.unknown", "unlisted", UsageType.UNKNOWN),
]
# Stable node ids are part of the machine-readable test references in the pack.
RULE_PARAMS = [pytest.param(*case, id=case[0]) for case in RULE_CASES]


@pytest.mark.parametrize(("rule_id", "algorithm_id", "usage"), RULE_PARAMS)
def test_rule_positive(rule_id: str, algorithm_id: str, usage: UsageType, make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(make_asset(algorithm_id=algorithm_id, usage_type=usage))
    assert assessment.rule.rule_id == rule_id
    assert assessment.rule.rule_version == 1
    assert assessment.rule.references
    assert assessment.status == "evaluated"
    assert assessment.migration_status == "not_started"
    assert assessment.current_compromise_asserted is False


@pytest.mark.parametrize(("rule_id", "algorithm_id", "usage"), RULE_PARAMS)
def test_rule_negative(rule_id: str, algorithm_id: str, usage: UsageType, make_asset: Any) -> None:
    if rule_id == "pqc.fallback.unknown":
        assessment = PQCEngine().evaluate(
            make_asset(algorithm_id="rsa", usage_type=UsageType.UNKNOWN)
        )
        assert assessment.rule.rule_id == rule_id
        assert not assessment.candidates
        return
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="unlisted-algorithm", usage_type=UsageType.UNKNOWN)
    )
    assert assessment.rule.rule_id == "pqc.fallback.unknown"
    assert assessment.rule.rule_id != rule_id
    assert not assessment.candidates


@pytest.mark.parametrize(("rule_id", "algorithm_id", "usage"), RULE_PARAMS)
def test_rule_boundary(rule_id: str, algorithm_id: str, usage: UsageType, make_asset: Any) -> None:
    asset = make_asset(
        algorithm_id=algorithm_id,
        usage_type=usage,
        unknown_fields=("semantic_context",),
    )
    assessment = PQCEngine().evaluate(asset)
    assert "semantic_context" in assessment.unknowns
    assert assessment.manual_review
    assert assessment.limitations
    assert assessment == PQCEngine().evaluate(asset)


def test_same_rsa_algorithm_has_distinct_signature_and_key_transport_paths(make_asset: Any) -> None:
    engine = PQCEngine()
    signature = engine.evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    )
    transport = engine.evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.PUBLIC_KEY_ENCRYPTION)
    )
    assert signature.rule.rule_id == "pqc.signature.rsa"
    assert transport.rule.rule_id == "pqc.key_establishment.rsa"
    assert {item.algorithm_id for item in signature.candidates} == {"ml-dsa", "slh-dsa"}
    assert {item.algorithm_id for item in transport.candidates} == {"ml-kem"}
    assert signature.assessment_id != transport.assessment_id


def test_ed25519_signature_uses_the_signature_migration_path(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="ed25519", usage_type=UsageType.DIGITAL_SIGNATURE)
    )
    assert assessment.rule.rule_id == "pqc.signature.ecdsa_dsa"
    assert assessment.exposure == "quantum_vulnerable"
    assert {item.algorithm_id for item in assessment.candidates} == {"ml-dsa", "slh-dsa"}


def test_not_applicable_is_out_of_scope_not_unknown(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="not_applicable", usage_type=UsageType.PROTOCOL)
    )
    assert assessment.rule.rule_id == "pqc.out_of_scope.not_applicable"
    assert assessment.exposure == "not_primary_pqc_target"
    assert assessment.verdict == "no_unconditional_replacement"
    assert not assessment.candidates


@pytest.mark.parametrize("usage", [UsageType.MESSAGE_DIGEST, UsageType.MAC, UsageType.KDF])
def test_sha2_never_gets_a_pqc_replacement(usage: UsageType, make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(make_asset(algorithm_id="sha256", usage_type=usage))
    assert assessment.exposure == "not_primary_pqc_target"
    assert assessment.verdict == "no_unconditional_replacement"
    assert not assessment.candidates
    assert "data_confidentiality_years" not in assessment.unknowns


@pytest.mark.parametrize(
    "usage",
    [UsageType.SYMMETRIC_ENCRYPTION, UsageType.SYMMETRIC_DECRYPTION, UsageType.AEAD],
)
def test_aes_never_gets_a_pqc_replacement(usage: UsageType, make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(make_asset(algorithm_id="aes", usage_type=usage))
    assert assessment.exposure == "not_primary_pqc_target"
    assert assessment.verdict == "no_unconditional_replacement"
    assert not assessment.candidates
    assert "key_size_or_security_target" in assessment.unknowns


def test_aes_key_size_is_used_without_turning_it_into_a_risk_score(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(
            algorithm_id="aes",
            usage_type=UsageType.AEAD,
            parameters={"key_size": 256, "mode": "GCM"},
        )
    )
    assert "key_size_or_security_target" not in assessment.unknowns
    assert assessment.risk_factors[0].factor_id == "rule_basis"


def test_hndl_is_limited_to_long_confidentiality_key_establishment(make_asset: Any) -> None:
    context = PQCAssessmentContext(data_confidentiality_years=15)
    engine = PQCEngine()
    exchange = engine.evaluate(
        make_asset(algorithm_id="ecdh", usage_type=UsageType.KEY_EXCHANGE), context
    )
    signature = engine.evaluate(
        make_asset(algorithm_id="ec", usage_type=UsageType.DIGITAL_SIGNATURE), context
    )
    assert "harvest_now_decrypt_later" in {item.factor_id for item in exchange.risk_factors}
    assert "harvest_now_decrypt_later" not in {item.factor_id for item in signature.risk_factors}
    assert "不表示当前数据已经被攻破" in exchange.risk_factors[1].description


def test_zero_confidentiality_years_does_not_invent_hndl_factor(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="ecdh", usage_type=UsageType.KEY_EXCHANGE),
        PQCAssessmentContext(data_confidentiality_years=0),
    )
    assert "harvest_now_decrypt_later" not in {item.factor_id for item in assessment.risk_factors}


def test_migration_window_is_explicit_when_duration_exceeds_data_lifetime(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.KEY_EXCHANGE),
        PQCAssessmentContext(data_confidentiality_years=3, migration_duration_years=5),
    )
    assert "migration_window_exceeded" in {item.factor_id for item in assessment.risk_factors}


def test_missing_context_is_unknown_not_a_guess(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="ecdh", usage_type=UsageType.KEY_EXCHANGE)
    )
    assert {"data_confidentiality_years", "migration_duration_years", "deployment_protocol"} <= set(
        assessment.unknowns
    )


def test_signature_does_not_require_data_confidentiality_lifetime(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.SIGNATURE_VERIFICATION)
    )
    assert "data_confidentiality_years" not in assessment.unknowns
    assert "deployment_protocol" in assessment.unknowns


def test_size_and_performance_constraints_create_checks_not_automatic_rejection(
    make_asset: Any,
) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE),
        PQCAssessmentContext(
            deployment_protocol="TLS 1.3",
            performance_constraints=("low-latency", "embedded"),
            max_signature_bytes=1024,
            max_public_key_bytes=2048,
        ),
    )
    assert len(assessment.candidates) == 2
    for candidate in assessment.candidates:
        assert len(candidate.constraint_checks) == 3
        assert any("未实测不淘汰候选" in check for check in candidate.constraint_checks)
        assert any("TLS 1.3" in item for item in candidate.preconditions)
    assert "candidate_performance_and_size_fit" in assessment.unknowns


def test_ciphertext_constraint_only_applies_to_key_establishment(make_asset: Any) -> None:
    context = PQCAssessmentContext(max_ciphertext_bytes=1200)
    engine = PQCEngine()
    exchange = engine.evaluate(
        make_asset(algorithm_id="ecdh", usage_type=UsageType.KEY_EXCHANGE), context
    )
    signature = engine.evaluate(
        make_asset(algorithm_id="ec", usage_type=UsageType.DIGITAL_SIGNATURE), context
    )
    assert exchange.candidates[0].constraint_checks
    assert not signature.candidates[0].constraint_checks


def test_standardized_pqc_assets_get_context_review_not_replacement(make_asset: Any) -> None:
    engine = PQCEngine()
    for algorithm_id, usage in [
        ("ml-kem", UsageType.KEY_ENCAPSULATION),
        ("ml-dsa", UsageType.DIGITAL_SIGNATURE),
        ("slh-dsa", UsageType.SIGNATURE_VERIFICATION),
    ]:
        assessment = engine.evaluate(make_asset(algorithm_id=algorithm_id, usage_type=usage))
        assert assessment.exposure == "already_standardized_pqc"
        assert assessment.verdict == "context_review"
        assert not assessment.candidates
        assert assessment.migration_status == "not_started"


def test_unknown_usage_does_not_fall_back_to_algorithm_replacement(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(make_asset(algorithm_id="rsa", usage_type=UsageType.UNKNOWN))
    assert assessment.rule.rule_id == "pqc.fallback.unknown"
    assert assessment.exposure == "unknown"
    assert assessment.verdict == "needs_review"
    assert not assessment.candidates


def test_confidence_does_not_change_quantum_risk(make_asset: Any) -> None:
    engine = PQCEngine()
    candidate = engine.evaluate(
        make_asset(
            algorithm_id="rsa",
            confidence_level=ConfidenceLevel.C0,
            finding_status=FindingStatus.CANDIDATE,
        )
    )
    validated = engine.evaluate(
        make_asset(
            algorithm_id="rsa",
            confidence_level=ConfidenceLevel.C4,
            finding_status=FindingStatus.TEST_VALIDATED,
        )
    )
    assert candidate.exposure == validated.exposure
    assert candidate.risk_factors == validated.risk_factors


def test_impact_scope_and_source_locations_are_traceable(make_asset: Any) -> None:
    assessment = PQCEngine().evaluate(
        make_asset(
            algorithm_id="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            component_id="cmp.auth",
            library_id="lib.openssl",
            protocol_id="proto.tls",
            source_locations=(SourceLocation(path="src/auth.py", line_start=12),),
        )
    )
    assert assessment.impacted_components == (
        "component:cmp.auth",
        "library:lib.openssl",
        "protocol:proto.tls",
        "source:src/auth.py",
    )
    assert "source:src/auth.py" in assessment.candidates[0].impact_scope


def test_evaluation_is_deterministic_and_sorted(make_asset: Any) -> None:
    assets = [
        make_asset(asset_id="ast_z", algorithm_id="aes", usage_type=UsageType.AEAD),
        make_asset(asset_id="ast_a", algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE),
    ]
    engine = PQCEngine()
    first = engine.evaluate_many(assets)
    second = engine.evaluate_many(reversed(assets))
    assert first == second
    assert [item.asset_id for item in first] == ["ast_a", "ast_z"]


def test_context_digest_is_independent_of_constraint_order() -> None:
    first = PQCAssessmentContext(performance_constraints=("b", "a", "b"))
    second = PQCAssessmentContext(performance_constraints=("a", "b"))
    assert first.digest == second.digest
    assert first.performance_constraints == ("a", "b")


def test_context_cannot_be_mutated_after_an_assessment() -> None:
    context = PQCAssessmentContext(data_confidentiality_years=7)
    before = context.digest
    with pytest.raises(ValidationError, match="frozen"):
        context.data_confidentiality_years = 99  # type: ignore[misc]
    assert context.digest == before


def test_ambiguous_rules_are_rejected_instead_of_silently_selected(make_asset: Any) -> None:
    engine = PQCEngine()
    duplicate = engine.pack.rules[0].model_copy(update={"rule_id": "pqc.signature.duplicate"})
    ambiguous = PQCEngine(engine.pack.model_copy(update={"rules": (*engine.pack.rules, duplicate)}))
    with pytest.raises(PQCRulePackError, match="ambiguous PQC rules"):
        ambiguous.evaluate(make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE))


@pytest.mark.parametrize(
    ("context", "message"),
    [
        ({"data_confidentiality_years": -1}, "greater than or equal to 0"),
        ({"migration_duration_years": -1}, "greater than or equal to 0"),
        ({"max_signature_bytes": 0}, "greater than 0"),
        ({"max_public_key_bytes": 0}, "greater than 0"),
        ({"max_ciphertext_bytes": 0}, "greater than 0"),
        ({"performance_constraints": [""]}, "at least 1 character"),
        ({"performance_constraints": ["x" * 201]}, "at most 200 characters"),
        ({"performance_constraints": [str(index) for index in range(17)]}, "at most 16 items"),
    ],
)
def test_invalid_context_is_rejected(context: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        PQCAssessmentContext.model_validate(context)
