"""Engine tests for the independent Guomi policy profile."""

from __future__ import annotations

from typing import Any

import pytest

from cryptaloom.core.enums import UsageType
from cryptaloom.policies.guomi import GuomiAssessmentContext, GuomiEngine, load_guomi_pack
from cryptaloom.policies.guomi.models import GuomiCandidateRole

RULE_IDS = tuple(rule.rule_id for rule in load_guomi_pack().rules)


def _asset_for_rule(make_asset: Any, rule_id: str) -> Any:
    rule = next(item for item in load_guomi_pack().rules if item.rule_id == rule_id)
    if rule.fallback:
        return make_asset(algorithm_id="mystery", usage_type=UsageType.UNKNOWN)
    return make_asset(algorithm_id=rule.algorithms[0], usage_type=rule.usages[0])


@pytest.mark.parametrize("rule_id", RULE_IDS)
def test_rule_positive(rule_id: str, make_asset: Any) -> None:
    assessment = GuomiEngine().evaluate(_asset_for_rule(make_asset, rule_id))
    assert assessment.rule.rule_id == rule_id
    assert assessment.profile == "guomi"
    assert assessment.compliance_claimed is False
    assert assessment.limitations
    rule = next(item for item in load_guomi_pack().rules if item.rule_id == rule_id)
    if rule.candidate_ids:
        assert assessment.candidates
        assert assessment.verdict == "guomi_candidate"
    if rule.verdict == "already_guomi":
        assert assessment.candidates == ()
    if rule.verdict == "needs_review":
        assert assessment.unknowns


@pytest.mark.parametrize("rule_id", RULE_IDS)
def test_rule_negative(rule_id: str, make_asset: Any) -> None:
    rule = next(item for item in load_guomi_pack().rules if item.rule_id == rule_id)
    if rule.fallback:
        asset = make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    else:
        other_usage = (
            UsageType.MESSAGE_DIGEST
            if rule.usages[0] is not UsageType.MESSAGE_DIGEST
            else UsageType.DIGITAL_SIGNATURE
        )
        asset = make_asset(algorithm_id=rule.algorithms[0], usage_type=other_usage)
    assessment = GuomiEngine().evaluate(asset)
    assert assessment.rule.rule_id != rule_id


@pytest.mark.parametrize("rule_id", RULE_IDS)
def test_rule_boundary(rule_id: str, make_asset: Any) -> None:
    assessment = GuomiEngine().evaluate(_asset_for_rule(make_asset, rule_id))
    assert assessment.rule.rule_id == rule_id
    assert assessment.status == "evaluated"
    assert assessment.context_digest == assessment.context.digest
    assert assessment.verdict in {
        "guomi_candidate",
        "already_guomi",
        "needs_review",
        "not_applicable",
    }
    if assessment.sm2_role is not None:
        assert assessment.sm2_role in {
            GuomiCandidateRole.SIGNATURE,
            GuomiCandidateRole.KEY_EXCHANGE,
            GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION,
            GuomiCandidateRole.CERTIFICATE,
        }


def test_sm2_three_usages_are_distinguished(make_asset: Any) -> None:
    engine = GuomiEngine()
    signature = engine.evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    )
    exchange = engine.evaluate(make_asset(algorithm_id="ecdh", usage_type=UsageType.KEY_EXCHANGE))
    encryption = engine.evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.PUBLIC_KEY_ENCRYPTION)
    )
    certificate = engine.evaluate(make_asset(algorithm_id="x509", usage_type=UsageType.CERTIFICATE))
    assert signature.sm2_role is GuomiCandidateRole.SIGNATURE
    assert exchange.sm2_role is GuomiCandidateRole.KEY_EXCHANGE
    assert encryption.sm2_role is GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION
    assert certificate.sm2_role is GuomiCandidateRole.CERTIFICATE
    assert {candidate.role for candidate in signature.candidates} == {GuomiCandidateRole.SIGNATURE}
    assert {candidate.role for candidate in exchange.candidates} == {
        GuomiCandidateRole.KEY_EXCHANGE
    }
    assert {candidate.role for candidate in encryption.candidates} == {
        GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION
    }


def test_sm4_context_is_not_invented_when_parameters_are_missing(make_asset: Any) -> None:
    assessment = GuomiEngine().evaluate(make_asset(algorithm_id="sm4", usage_type=UsageType.AEAD))
    assert "sm4_mode" in assessment.unknowns
    assert "sm4_authentication" in assessment.unknowns
    assert assessment.candidates == ()
    assert assessment.verdict == "already_guomi"


def test_sm4_context_is_recorded_when_parameters_exist(make_asset: Any) -> None:
    asset = make_asset(
        algorithm_id="sm4",
        usage_type=UsageType.AEAD,
        parameters={
            "mode": "gcm",
            "padding": "none",
            "authentication": "aead_tag",
            "key_size": 128,
        },
    )
    assessment = GuomiEngine().evaluate(asset)
    assert "sm4_mode" not in assessment.unknowns
    assert "sm4_authentication" not in assessment.unknowns
    # Context is reflected by the existing asset parameters; the assessment
    # must not silently claim a mode that the asset did not provide.
    assert assessment.candidates == ()


def test_candidate_impacts_cover_interface_certificate_protocol_key_and_data(
    make_asset: Any,
) -> None:
    assessment = GuomiEngine().evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    )
    candidate = next(item for item in assessment.candidates if item.algorithm_id == "sm2")
    scopes = {impact.scope.value for impact in candidate.impacts}
    assert {"interface", "certificate", "protocol", "key_management", "data_format"} <= scopes


def test_every_registered_algorithm_explains_all_five_impact_scopes() -> None:
    engine = GuomiEngine()
    expected = {"interface", "certificate", "protocol", "key_management", "data_format"}
    for algorithm in engine.pack.algorithms:
        scopes = {impact.scope.value for impact in algorithm.impacts}
        assert scopes == expected, algorithm.algorithm_id


def test_unknown_asset_gets_needs_review_without_candidate(make_asset: Any) -> None:
    assessment = GuomiEngine().evaluate(
        make_asset(algorithm_id="mystery", usage_type=UsageType.UNKNOWN)
    )
    assert assessment.rule.rule_id == "guomi.fallback.unknown"
    assert assessment.verdict == "needs_review"
    assert assessment.candidates == ()
    assert assessment.unknowns


@pytest.mark.parametrize(
    "usage",
    [
        UsageType.KEY_ENCAPSULATION,
        UsageType.SYMMETRIC_ENCRYPTION,
        UsageType.RANDOM,
        UsageType.UNKNOWN,
    ],
)
def test_sm2_fallback_never_leaks_a_non_sm2_role(make_asset: Any, usage: UsageType) -> None:
    assessment = GuomiEngine().evaluate(make_asset(algorithm_id="sm2", usage_type=usage))
    assert assessment.rule.rule_id == "guomi.fallback.unknown"
    assert assessment.verdict == "needs_review"
    assert assessment.sm2_role is None
    assert assessment.candidates == ()
    assert set(assessment.unknowns) == {"unsupported_algorithm_or_usage"}


@pytest.mark.parametrize(
    ("algorithm", "usage"),
    [
        ("sm4", UsageType.DIGITAL_SIGNATURE),
        ("zuc", UsageType.RANDOM),
        ("zuc256", UsageType.MESSAGE_DIGEST),
    ],
)
def test_fallback_does_not_add_algorithm_context_unknowns(
    make_asset: Any, algorithm: str, usage: UsageType
) -> None:
    assessment = GuomiEngine().evaluate(make_asset(algorithm_id=algorithm, usage_type=usage))
    assert assessment.rule.rule_id == "guomi.fallback.unknown"
    assert assessment.unknowns == ("unsupported_algorithm_or_usage",)


def test_context_is_bound_into_audit_identity(make_asset: Any) -> None:
    asset = make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    default = GuomiEngine().evaluate(asset)
    provided = GuomiEngine().evaluate(
        asset,
        GuomiAssessmentContext(
            deployment_protocol="TLCP 1.1",
            target_runtime="gmssl",
            key_management_constraints=("HSM",),
        ),
    )
    assert default.assessment_id != provided.assessment_id
    assert provided.context.digest == provided.context_digest
    assert "TLCP 1.1" in " ".join(provided.rationale)


def test_candidates_are_manual_decisions_and_never_auto_selected(make_asset: Any) -> None:
    assessment = GuomiEngine().evaluate(
        make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    )
    assert assessment.candidates
    assert all(candidate.requires_manual_decision for candidate in assessment.candidates)
    assert all(len(candidate.parameter_sets) >= 1 for candidate in assessment.candidates)
    assert all(
        candidate.constraint_checks == () or candidate.constraint_checks
        for candidate in assessment.candidates
    )
    assert "不是自动替换指令" in " ".join(assessment.manual_review)


def test_guomi_and_pqc_are_independent_profiles(make_asset: Any) -> None:
    from cryptaloom.policies.pqc import PQCEngine

    asset = make_asset(algorithm_id="rsa", usage_type=UsageType.DIGITAL_SIGNATURE)
    guomi = GuomiEngine().evaluate(asset)
    pqc = PQCEngine().evaluate(asset)
    assert guomi.profile == "guomi"
    assert pqc.profile == "pqc"
    assert guomi.assessment_id.startswith("guomi_")
    assert pqc.assessment_id.startswith("pqc_")
    assert guomi.verdict != "migration_recommended"
