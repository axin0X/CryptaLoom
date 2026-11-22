"""Quality gates for the independent, versioned PQC policy pack."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from cryptaloom import __version__
from cryptaloom.core.enums import UsageType
from cryptaloom.policies.pqc import PQCEngine, load_pqc_pack
from cryptaloom.policies.pqc.loader import BUILTIN_PQC_PACK, PQCRulePackError, parse_pqc_pack
from cryptaloom.policies.pqc.models import PQCCategory

EXPECTED_ALGORITHMS = {
    "ml-kem": (
        PQCCategory.KEY_ESTABLISHMENT,
        frozenset({UsageType.KEY_ENCAPSULATION}),
        3,
    ),
    "ml-dsa": (
        PQCCategory.SIGNATURE,
        frozenset({UsageType.DIGITAL_SIGNATURE, UsageType.SIGNATURE_VERIFICATION}),
        3,
    ),
    "slh-dsa": (
        PQCCategory.SIGNATURE,
        frozenset({UsageType.DIGITAL_SIGNATURE, UsageType.SIGNATURE_VERIFICATION}),
        12,
    ),
}


def _payload() -> dict[str, Any]:
    loaded = yaml.safe_load(BUILTIN_PQC_PACK.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_builtin_pqc_pack_is_inside_the_package() -> None:
    assert BUILTIN_PQC_PACK.is_file()
    assert (
        BUILTIN_PQC_PACK.parent.parent
        == Path(__file__).parents[2] / "src" / "cryptaloom" / "policies" / "pqc"
    )


def test_builtin_pack_loads_with_current_engine_version() -> None:
    pack = load_pqc_pack()
    assert pack.rule_pack_id == "cryptaloom.pqc.migration"
    assert pack.rule_pack_version == "1.1.0"
    assert tuple(int(part) for part in pack.min_engine_version.split(".")) <= tuple(
        int(part) for part in __version__.split(".")
    )
    assert len(pack.rules) == 13


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_positive(algorithm_id: str) -> None:
    pack = load_pqc_pack()
    entry = next(item for item in pack.algorithms if item.algorithm_id == algorithm_id)
    category, usages, parameter_count = EXPECTED_ALGORITHMS[algorithm_id]
    assert entry.category is category
    assert frozenset(entry.usages) == usages
    assert len(entry.parameter_sets) == parameter_count
    assert entry.registry_version == 1
    assert entry.references[0].version == "Final, 2024-08-13"
    assert entry.references[0].url.startswith("https://csrc.nist.gov/pubs/fips/")


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_negative(algorithm_id: str) -> None:
    pack = load_pqc_pack()
    entry = next(item for item in pack.algorithms if item.algorithm_id == algorithm_id)
    if entry.category is PQCCategory.KEY_ESTABLISHMENT:
        assert UsageType.DIGITAL_SIGNATURE not in entry.usages
        assert UsageType.MESSAGE_DIGEST not in entry.usages
    else:
        assert UsageType.KEY_ENCAPSULATION not in entry.usages
        assert UsageType.SYMMETRIC_ENCRYPTION not in entry.usages


@pytest.mark.parametrize("algorithm_id", sorted(EXPECTED_ALGORITHMS))
def test_algorithm_registration_boundary(algorithm_id: str, make_asset: Any) -> None:
    source = {
        "ml-kem": ("rsa", UsageType.PUBLIC_KEY_ENCRYPTION),
        "ml-dsa": ("rsa", UsageType.DIGITAL_SIGNATURE),
        "slh-dsa": ("ec", UsageType.SIGNATURE_VERIFICATION),
    }[algorithm_id]
    assessment = PQCEngine().evaluate(make_asset(algorithm_id=source[0], usage_type=source[1]))
    candidate = next(item for item in assessment.candidates if item.algorithm_id == algorithm_id)
    registry_entry = next(
        item for item in load_pqc_pack().algorithms if item.algorithm_id == algorithm_id
    )
    assert candidate.parameter_sets == registry_entry.parameter_sets
    assert candidate.requires_manual_decision
    assert len(candidate.parameter_sets) > 1  # no silent parameter-set selection


def test_every_algorithm_and_rule_has_sources_rationale_and_all_test_kinds() -> None:
    pack = load_pqc_pack()
    for entry in (*pack.algorithms, *pack.rules):
        assert entry.references
        assert entry.rationale
        assert entry.tests.positive
        assert entry.tests.negative
        assert entry.tests.boundary
        for reference in entry.references:
            assert reference.identifier
            assert reference.version
            assert reference.url.startswith("https://")
        for test_reference in (
            *entry.tests.positive,
            *entry.tests.negative,
            *entry.tests.boundary,
        ):
            path, separator, node = test_reference.partition("::")
            assert separator
            assert node
            assert (Path(__file__).parents[2] / path).is_file(), test_reference
        subject = entry.rule_id if hasattr(entry, "rule_id") else entry.algorithm_id
        file = "test_pqc_engine.py" if hasattr(entry, "rule_id") else "test_pqc_rules.py"
        function = "test_rule" if hasattr(entry, "rule_id") else "test_algorithm_registration"
        assert entry.tests.positive == (f"tests/unit/{file}::{function}_positive[{subject}]",)
        assert entry.tests.negative == (f"tests/unit/{file}::{function}_negative[{subject}]",)
        assert entry.tests.boundary == (f"tests/unit/{file}::{function}_boundary[{subject}]",)


def test_candidates_always_match_the_rule_category() -> None:
    pack = load_pqc_pack()
    algorithms = {entry.algorithm_id: entry for entry in pack.algorithms}
    for rule in pack.rules:
        for candidate_id in rule.candidate_ids:
            assert algorithms[candidate_id].category is rule.category


def test_missing_file_is_an_explicit_error(tmp_path: Path) -> None:
    with pytest.raises(PQCRulePackError, match="cannot read"):
        load_pqc_pack(tmp_path / "missing.yaml")


def test_invalid_yaml_is_an_explicit_error(tmp_path: Path) -> None:
    target = tmp_path / "broken.yaml"
    target.write_text("rules: [\n", encoding="utf-8")
    with pytest.raises(PQCRulePackError, match=r"broken\.yaml"):
        load_pqc_pack(target)


def test_non_mapping_yaml_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "list.yaml"
    target.write_text("- not\n- a\n- mapping\n", encoding="utf-8")
    with pytest.raises(PQCRulePackError, match="mapping"):
        load_pqc_pack(target)


def test_future_engine_requirement_is_rejected() -> None:
    payload = _payload()
    payload["min_engine_version"] = "99.0.0"
    with pytest.raises(PQCRulePackError, match="requires engine"):
        parse_pqc_pack(payload)


def test_unknown_fields_are_rejected() -> None:
    payload = _payload()
    payload["unexpected"] = True
    with pytest.raises(PQCRulePackError, match="unexpected"):
        parse_pqc_pack(payload)


@pytest.mark.parametrize("section", ["algorithms", "rules"])
@pytest.mark.parametrize("field", ["references", "rationale", "tests"])
def test_quality_gate_rejects_missing_metadata(section: str, field: str) -> None:
    payload = _payload()
    del payload[section][0][field]
    with pytest.raises(PQCRulePackError, match=field):
        parse_pqc_pack(payload)


@pytest.mark.parametrize("field", ["positive", "negative", "boundary"])
def test_quality_gate_requires_each_test_kind(field: str) -> None:
    payload = _payload()
    payload["rules"][0]["tests"][field] = []
    with pytest.raises(PQCRulePackError, match=field):
        parse_pqc_pack(payload)


def test_cross_category_candidate_is_rejected() -> None:
    payload = _payload()
    payload["rules"][0]["candidate_ids"] = ["ml-kem"]
    with pytest.raises(PQCRulePackError, match="cannot map signature"):
        parse_pqc_pack(payload)


def test_unknown_candidate_is_rejected() -> None:
    payload = _payload()
    payload["rules"][0]["candidate_ids"] = ["not-registered"]
    with pytest.raises(PQCRulePackError, match="unknown PQC candidate"):
        parse_pqc_pack(payload)


def test_duplicate_rule_ids_are_rejected() -> None:
    payload = _payload()
    payload["rules"].append(deepcopy(payload["rules"][0]))
    with pytest.raises(PQCRulePackError, match="rule ids must be unique"):
        parse_pqc_pack(payload)


def test_fallback_cannot_invent_candidates_or_matchers() -> None:
    payload = _payload()
    fallback = next(rule for rule in payload["rules"] if rule.get("fallback"))
    fallback["candidate_ids"] = ["ml-dsa"]
    with pytest.raises(PQCRulePackError, match="fallback rules"):
        parse_pqc_pack(payload)


def test_exactly_one_fallback_is_required() -> None:
    payload = _payload()
    payload["rules"] = [rule for rule in payload["rules"] if not rule.get("fallback")]
    with pytest.raises(PQCRulePackError, match="exactly one fallback"):
        parse_pqc_pack(payload)


def test_non_fallback_rule_requires_usages() -> None:
    payload = _payload()
    del payload["rules"][0]["usages"]
    with pytest.raises(PQCRulePackError, match="at least one usage"):
        parse_pqc_pack(payload)


def test_outcome_must_match_exposure_and_candidates() -> None:
    payload = _payload()
    payload["rules"][0]["exposure"] = "not_primary_pqc_target"
    with pytest.raises(PQCRulePackError, match="requires quantum_vulnerable"):
        parse_pqc_pack(payload)


def test_rule_category_must_match_its_usages() -> None:
    payload = _payload()
    payload["rules"][0]["usages"] = ["key_exchange"]
    with pytest.raises(PQCRulePackError, match="cannot route usage"):
        parse_pqc_pack(payload)


def test_overlapping_matchers_are_rejected_at_load_time() -> None:
    payload = _payload()
    duplicate = deepcopy(payload["rules"][0])
    duplicate["rule_id"] = "pqc.signature.duplicate"
    payload["rules"].append(duplicate)
    with pytest.raises(PQCRulePackError, match="ambiguous PQC matchers"):
        parse_pqc_pack(payload)


DEFERRED_ALGORITHM_USAGES = {
    ("sm2", "digital_signature"),
    ("sm2", "signature_verification"),
    ("sm2", "public_key_encryption"),
    ("sm2", "public_key_decryption"),
    ("sm2", "key_exchange"),
    ("sm3", "message_digest"),
    ("sm3-hmac", "mac"),
    ("sm4", "symmetric_encryption"),
    ("sm4", "symmetric_decryption"),
    # Guomi-only families are assessed by the independent guomi profile.
    ("sm9", "digital_signature"),
    ("sm9", "signature_verification"),
    ("sm9", "public_key_encryption"),
    ("sm9", "public_key_decryption"),
    ("sm9", "key_exchange"),
    ("sm9", "key_encapsulation"),
    ("zuc", "symmetric_encryption"),
    ("zuc", "symmetric_decryption"),
    ("zuc", "mac"),
    ("zuc256", "symmetric_encryption"),
    ("zuc256", "symmetric_decryption"),
    ("zuc256", "mac"),
}


def test_every_registered_algorithm_usage_is_explicitly_routed(make_asset: Any) -> None:
    """Registry growth cannot silently become PQC `unknown` without an exemption."""
    algorithms_path = BUILTIN_PQC_PACK.parents[3] / "rules" / "packs" / "crypto.algorithms.yaml"
    registry = yaml.safe_load(algorithms_path.read_text(encoding="utf-8"))
    engine = PQCEngine()
    seen: set[tuple[str, str]] = set()
    for entry in registry["rules"]:
        algorithm = entry.get("algorithm_entry")
        if algorithm is None:
            continue
        for usage_value in algorithm.get("usages", []):
            key = (algorithm["algorithm_id"], usage_value)
            if key in seen:
                continue
            seen.add(key)
            assessment = engine.evaluate(
                make_asset(
                    algorithm_id=algorithm["algorithm_id"],
                    usage_type=UsageType(usage_value),
                )
            )
            if key in DEFERRED_ALGORITHM_USAGES:
                assert assessment.rule.rule_id == "pqc.fallback.unknown", key
            else:
                assert assessment.rule.rule_id != "pqc.fallback.unknown", key
    assert seen >= DEFERRED_ALGORITHM_USAGES
