"""Rule-pack schema tests.

The published JSON Schema is executable: the template pack and every built-in
pack must satisfy it, the Python data contract must accept the same content,
every referenced fixture must exist, and the schema vocabulary must not drift
from ``cryptaloom.core.enums``.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaValidationError

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    OperationType,
    RuleType,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.models import RuleDefinition
from cryptaloom.rules.loader import load_builtin_packs

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "rules" / "_schema" / "rule-pack.schema.json"
TEMPLATE_PACK = REPO_ROOT / "rules" / "_examples" / "template-rule-pack.yaml"


@pytest.fixture(scope="module")
def schema() -> dict[str, object]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pack() -> dict[str, object]:
    loaded = yaml.safe_load(TEMPLATE_PACK.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


@pytest.fixture(scope="module")
def validator(schema: dict[str, object]) -> Draft202012Validator:
    return Draft202012Validator(schema)


@pytest.fixture(scope="module")
def builtin_packs() -> list[dict[str, object]]:
    """Serialize the shipped packs as authored, without injected model defaults."""
    return [pack.model_dump(mode="json", exclude_unset=True) for pack in load_builtin_packs()]


class TestSchemaItself:
    def test_schema_is_valid_draft_2020_12(self, schema: dict[str, object]) -> None:
        Draft202012Validator.check_schema(schema)

    def test_schema_id_is_namespaced(self, schema: dict[str, object]) -> None:
        assert str(schema["$id"]).startswith("https://cryptaloom.dev/schemas/")


class TestTemplatePack:
    def test_template_pack_validates(self, validator, pack: dict[str, object]) -> None:
        validator.validate(pack)

    def test_template_rules_are_disabled(self, pack: dict[str, object]) -> None:
        """The template must never look like an active detection."""
        rules = pack["rules"]
        assert isinstance(rules, list)
        for rule in rules:
            assert rule["enabled"] is False

    def test_template_rules_fit_the_python_contract(self, pack: dict[str, object]) -> None:
        rules = pack["rules"]
        assert isinstance(rules, list)
        assert rules, "template pack is expected to demonstrate one rule"
        for rule in rules:
            parsed = RuleDefinition.model_validate(rule)
            assert parsed.rule_type is RuleType.API_DETECTION
            assert parsed.confidence_requirement is ConfidenceLevel.C2

    def test_referenced_fixtures_exist(self, pack: dict[str, object]) -> None:
        rules = pack["rules"]
        assert isinstance(rules, list)
        for rule in rules:
            tests = rule["tests"]
            for group in ("positive", "negative", "boundary"):
                for relative in tests.get(group, []):
                    assert (REPO_ROOT / relative).is_file(), f"missing fixture: {relative}"


class TestBuiltinPacks:
    def test_every_builtin_pack_matches_the_published_schema(
        self, validator: Draft202012Validator, builtin_packs: list[dict[str, object]]
    ) -> None:
        """A pack that loads at runtime but fails the published contract is a bug."""
        assert len(builtin_packs) == 10
        for pack in builtin_packs:
            validator.validate(pack)

    def test_registry_packs_need_no_detection_fields(
        self, builtin_packs: list[dict[str, object]]
    ) -> None:
        registry_packs = [
            pack
            for pack in builtin_packs
            if pack["rule_pack_id"] in {"crypto.algorithms", "crypto.libraries"}
        ]
        assert len(registry_packs) == 2
        for pack in registry_packs:
            rules = pack["rules"]
            assert isinstance(rules, list)
            assert "tests" not in rules[0]
            assert "evidence_requirements" not in rules[0]


class TestSchemaRejectsBadPacks:
    def test_missing_negative_fixture_is_rejected(self, validator, pack: dict[str, object]) -> None:
        broken = copy.deepcopy(pack)
        del broken["rules"][0]["tests"]["negative"]
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_missing_reference_is_rejected(self, validator, pack: dict[str, object]) -> None:
        """A rule without a checkable source may not claim authority."""
        broken = copy.deepcopy(pack)
        broken["rules"][0]["references"] = []
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_unknown_rule_key_is_rejected(self, validator, pack: dict[str, object]) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["regex_override"] = ".*"
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_invented_confidence_level_is_rejected(
        self, validator, pack: dict[str, object]
    ) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["confidence_requirement"] = "C9"
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_api_detection_without_symbols_is_rejected(
        self, validator, pack: dict[str, object]
    ) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["symbols"] = []
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_algorithm_registry_without_entry_is_rejected(
        self, validator, pack: dict[str, object]
    ) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["rule_type"] = "algorithm_registry"
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_library_without_entry_is_rejected(self, validator, pack: dict[str, object]) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["rule_type"] = "library"
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    def test_detection_rule_cannot_carry_a_registry_payload(
        self, validator, pack: dict[str, object]
    ) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["algorithm_entry"] = {
            "algorithm_id": "demo",
            "name": "Demo",
            "family": "hash",
        }
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)

    @pytest.mark.parametrize("rule_type", ["policy", "protocol"])
    def test_unimplemented_rule_types_are_rejected(
        self, validator, pack: dict[str, object], rule_type: str
    ) -> None:
        broken = copy.deepcopy(pack)
        broken["rules"][0]["rule_type"] = rule_type
        with pytest.raises(SchemaValidationError):
            validator.validate(broken)


class TestVocabularyParity:
    """The JSON schema and the Python enums must not drift apart."""

    def _enum(self, schema: dict[str, object], name: str) -> set[str]:
        defs = schema["$defs"]
        assert isinstance(defs, dict)
        node = defs[name]
        assert isinstance(node, dict)
        return set(node["enum"])

    @pytest.mark.parametrize(
        ("definition", "python_enum"),
        [
            ("confidence", ConfidenceLevel),
            ("evidence_type", EvidenceType),
            ("operation_type", OperationType),
            ("usage_type", UsageType),
            ("language", SourceLanguage),
            ("rule_type", RuleType),
        ],
    )
    def test_schema_enum_matches_python_enum(
        self, schema: dict[str, object], definition: str, python_enum: type
    ) -> None:
        assert self._enum(schema, definition) == {member.value for member in python_enum}
