"""Quality gates for the independent, versioned Guomi policy pack."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml
from packaging.version import Version

from cryptaloom import __version__
from cryptaloom.core.enums import UsageType
from cryptaloom.policies.guomi import GuomiEngine, load_guomi_pack
from cryptaloom.policies.guomi.loader import (
    BUILTIN_GUOMI_PACK,
    GuomiRulePackError,
    parse_guomi_pack,
)
from cryptaloom.policies.guomi.models import GuomiCandidateRole

EXPECTED_ALGORITHMS = {
    "sm2": ("elliptic_curve", 6, GuomiCandidateRole.SIGNATURE),
    "sm9": ("identity_based", 6, GuomiCandidateRole.SIGNATURE),
    "sm3": ("hash", 2, GuomiCandidateRole.HASH),
    "sm3-hmac": ("mac", 1, GuomiCandidateRole.MAC),
    "sm4": ("block_cipher", 3, GuomiCandidateRole.SYMMETRIC),
    "zuc": ("stream_cipher", 3, GuomiCandidateRole.STREAM),
    "zuc256": ("stream_cipher", 3, GuomiCandidateRole.STREAM),
    "tlcp": ("protocol", 1, GuomiCandidateRole.PROTOCOL),
}

RULE_IDS = tuple(rule.rule_id for rule in load_guomi_pack().rules)


def _payload() -> dict[str, Any]:
    loaded = yaml.safe_load(BUILTIN_GUOMI_PACK.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_builtin_guomi_pack_is_inside_the_package() -> None:
    assert BUILTIN_GUOMI_PACK.is_file()
    assert (
        BUILTIN_GUOMI_PACK.parent.parent
        == Path(__file__).parents[2] / "src" / "cryptaloom" / "policies" / "guomi"
    )


def test_builtin_pack_is_compatible_with_current_engine_version() -> None:
    pack = load_guomi_pack()
    assert pack.rule_pack_id == "cryptaloom.guomi.policy"
    assert pack.rule_pack_version == "1.0.0"
    # A policy pack keeps its declared minimum across engine releases; the
    # engine must not run a pack that asks for a newer engine than this build.
    assert Version(pack.min_engine_version) <= Version(__version__)
    assert pack.profile == "guomi"
    assert len(pack.algorithms) == 8
    assert len(pack.rules) == 23


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_positive(algorithm_id: str) -> None:
    pack = load_guomi_pack()
    entry = next(item for item in pack.algorithms if item.algorithm_id == algorithm_id)
    family, usage_count, role = EXPECTED_ALGORITHMS[algorithm_id]
    assert entry.family == family
    assert len(entry.usages) == usage_count
    assert entry.registry_version == 1
    assert entry.parameter_sets
    assert entry.references
    assert entry.tests.positive
    assert entry.tests.negative
    assert entry.tests.boundary
    assert role in {
        GuomiCandidateRole.SIGNATURE,
        GuomiCandidateRole.HASH,
        GuomiCandidateRole.MAC,
        GuomiCandidateRole.SYMMETRIC,
        GuomiCandidateRole.STREAM,
        GuomiCandidateRole.PROTOCOL,
    }


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_negative(algorithm_id: str) -> None:
    pack = load_guomi_pack()
    entry = next(item for item in pack.algorithms if item.algorithm_id == algorithm_id)
    if entry.family in {"hash", "mac"}:
        assert UsageType.PUBLIC_KEY_ENCRYPTION not in entry.usages
        assert UsageType.PROTOCOL not in entry.usages
    elif entry.family == "protocol":
        assert UsageType.SYMMETRIC_ENCRYPTION not in entry.usages
    else:
        assert UsageType.MESSAGE_DIGEST not in entry.usages


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_boundary(algorithm_id: str, make_asset: Any) -> None:
    source = {
        "sm2": ("rsa", UsageType.DIGITAL_SIGNATURE),
        "sm9": ("rsa", UsageType.DIGITAL_SIGNATURE),
        "sm3": ("sha256", UsageType.MESSAGE_DIGEST),
        "sm3-hmac": ("sha256", UsageType.MAC),
        "sm4": ("aes", UsageType.SYMMETRIC_ENCRYPTION),
        "zuc": ("rc4", UsageType.SYMMETRIC_ENCRYPTION),
        "zuc256": ("rc4", UsageType.SYMMETRIC_ENCRYPTION),
        "tlcp": ("tls", UsageType.PROTOCOL),
    }[algorithm_id]
    assessment = GuomiEngine().evaluate(make_asset(algorithm_id=source[0], usage_type=source[1]))
    candidate = next(item for item in assessment.candidates if item.algorithm_id == algorithm_id)
    registry_entry = next(
        item for item in load_guomi_pack().algorithms if item.algorithm_id == algorithm_id
    )
    assert candidate.parameter_sets == registry_entry.parameter_sets
    assert candidate.requires_manual_decision
    assert candidate.impacts
    assert assessment.compliance_claimed is False


def test_every_algorithm_and_rule_has_sources_rationale_and_all_test_kinds() -> None:
    pack = load_guomi_pack()
    for entry in (*pack.algorithms, *pack.rules):
        assert entry.references
        assert entry.rationale
        assert entry.tests.positive
        assert entry.tests.negative
        assert entry.tests.boundary
        for reference in entry.references:
            assert reference.identifier
            assert reference.version
        for test_reference in (
            *entry.tests.positive,
            *entry.tests.negative,
            *entry.tests.boundary,
        ):
            path, separator, node = test_reference.partition("::")
            assert separator
            assert node
            assert (Path(__file__).parents[2] / path).is_file(), test_reference


def test_candidate_references_use_declared_usages() -> None:
    pack = load_guomi_pack()
    algorithms = {entry.algorithm_id: entry for entry in pack.algorithms}
    for rule in pack.rules:
        for candidate_id in rule.candidate_ids:
            candidate = algorithms[candidate_id]
            assert set(rule.usages).issubset(candidate.usages)


def test_missing_file_is_an_explicit_error(tmp_path: Path) -> None:
    with pytest.raises(GuomiRulePackError, match="cannot read"):
        load_guomi_pack(tmp_path / "missing.yaml")


def test_invalid_yaml_is_an_explicit_error(tmp_path: Path) -> None:
    target = tmp_path / "broken.yaml"
    target.write_text("rules: [\n", encoding="utf-8")
    with pytest.raises(GuomiRulePackError, match=r"broken\.yaml"):
        load_guomi_pack(target)


def test_non_mapping_yaml_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "list.yaml"
    target.write_text("- not\n- a\n- mapping\n", encoding="utf-8")
    with pytest.raises(GuomiRulePackError, match="mapping"):
        load_guomi_pack(target)


def test_future_engine_requirement_is_rejected() -> None:
    payload = _payload()
    payload["min_engine_version"] = "99.0.0"
    with pytest.raises(GuomiRulePackError, match="requires engine"):
        parse_guomi_pack(payload)


def test_unknown_fields_are_rejected() -> None:
    payload = _payload()
    payload["unexpected"] = True
    with pytest.raises(GuomiRulePackError, match="unexpected"):
        parse_guomi_pack(payload)


@pytest.mark.parametrize("section", ["algorithms", "rules"])
@pytest.mark.parametrize("field", ["references", "rationale", "tests"])
def test_quality_gate_rejects_missing_metadata(section: str, field: str) -> None:
    payload = _payload()
    del payload[section][0][field]
    with pytest.raises(GuomiRulePackError, match=field):
        parse_guomi_pack(payload)


@pytest.mark.parametrize("field", ["positive", "negative", "boundary"])
def test_quality_gate_requires_each_test_kind(field: str) -> None:
    payload = _payload()
    payload["rules"][0]["tests"][field] = []
    with pytest.raises(GuomiRulePackError, match=field):
        parse_guomi_pack(payload)


def test_unknown_candidate_is_rejected() -> None:
    payload = _payload()
    payload["rules"][0]["candidate_ids"] = ["not-registered"]
    with pytest.raises(GuomiRulePackError, match="unknown Guomi candidate"):
        parse_guomi_pack(payload)


def test_duplicate_rule_ids_are_rejected() -> None:
    payload = _payload()
    payload["rules"].append(deepcopy(payload["rules"][0]))
    with pytest.raises(GuomiRulePackError, match="rule ids must be unique"):
        parse_guomi_pack(payload)


def test_fallback_cannot_invent_candidates_or_matchers() -> None:
    payload = _payload()
    fallback = next(rule for rule in payload["rules"] if rule.get("fallback"))
    fallback["candidate_ids"] = ["sm2"]
    with pytest.raises(GuomiRulePackError, match="fallback rules"):
        parse_guomi_pack(payload)


def test_exactly_one_fallback_is_required() -> None:
    payload = _payload()
    payload["rules"] = [rule for rule in payload["rules"] if not rule.get("fallback")]
    with pytest.raises(GuomiRulePackError, match="exactly one fallback"):
        parse_guomi_pack(payload)


def test_non_fallback_rule_requires_usages() -> None:
    payload = _payload()
    del payload["rules"][0]["usages"]
    with pytest.raises(GuomiRulePackError, match="at least one usage"):
        parse_guomi_pack(payload)


def test_outcome_must_match_exposure_and_candidates() -> None:
    payload = _payload()
    payload["rules"][0]["exposure"] = "guomi_algorithm"
    with pytest.raises(GuomiRulePackError, match="requires traditional_algorithm"):
        parse_guomi_pack(payload)


def test_rule_category_must_match_its_usages() -> None:
    payload = _payload()
    payload["rules"][0]["usages"] = ["key_exchange"]
    with pytest.raises(GuomiRulePackError, match="cannot route usage"):
        parse_guomi_pack(payload)


def test_overlapping_matchers_are_rejected_at_load_time() -> None:
    payload = _payload()
    duplicate = deepcopy(payload["rules"][0])
    duplicate["rule_id"] = "guomi.signature.duplicate"
    payload["rules"].append(duplicate)
    with pytest.raises(GuomiRulePackError, match="ambiguous Guomi matchers"):
        parse_guomi_pack(payload)
