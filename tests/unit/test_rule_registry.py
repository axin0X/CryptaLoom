"""Rule registry: indexing, language inheritance and version bookkeeping.

Two properties matter for correctness of later reports:

* a ``rule_id`` is unique across all packs, so a finding can name its rule;
* a C++ file sees the C rules, because those are the same C symbols. The
  inheritance must be one-directional; a C file seeing C++-only rules would be
  a category error.
"""

from __future__ import annotations

import pytest

from cryptaloom.core.enums import RuleType, SourceLanguage
from cryptaloom.core.models import RulePack
from cryptaloom.rules.loader import RulePackError
from cryptaloom.rules.registry import RuleRegistry, build_builtin_registry


def _rule(rule_id: str, language: SourceLanguage, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "rule_id": rule_id,
        "rule_version": 1,
        "rule_type": "api_detection",
        "language": language.value,
        "symbols": [f"Sym_{rule_id.replace('.', '_')}"],
        "match_kind": "qualified_call" if language is SourceLanguage.PYTHON else "call",
        "evidence_requirements": ["AST_CALL"],
        "limitations": ["demo only"],
        "references": [{"identifier": "DEMO-1", "title": "demo"}],
        "tests": {"positive": ["p"], "negative": ["n"], "boundary": ["b"]},
    }
    payload.update(overrides)
    return payload


def _pack(pack_id: str, *rules: dict[str, object], version: str = "1.0.0") -> RulePack:
    return RulePack.model_validate(
        {
            "rule_pack_id": pack_id,
            "rule_pack_version": version,
            "rules": list(rules),
        }
    )


class TestConstruction:
    def test_duplicate_rule_id_across_packs_is_rejected(self) -> None:
        first = _pack("crypto.api.demo", _rule("crypto.api.demo.sign", SourceLanguage.C))
        second = _pack("crypto.api.other", _rule("crypto.api.demo.sign", SourceLanguage.C))

        with pytest.raises(RulePackError, match="defined in both"):
            RuleRegistry([first, second])

    def test_rule_lookup_reports_unknown_ids(self) -> None:
        demo_rule = _rule("crypto.api.demo.sign", SourceLanguage.C)
        registry = RuleRegistry([_pack("crypto.api.demo", demo_rule)])
        with pytest.raises(KeyError, match="unknown rule"):
            registry.get("crypto.api.demo.absent")


class TestLanguageInheritance:
    def test_cpp_inherits_c_rules(self) -> None:
        registry = RuleRegistry(
            [_pack("crypto.api.demo", _rule("crypto.api.demo.openssl_sign", SourceLanguage.C))]
        )
        assert registry.detection_rules(SourceLanguage.CPP)
        assert registry.detection_rules(SourceLanguage.CPP) == registry.detection_rules(
            SourceLanguage.C
        )

    def test_c_does_not_inherit_cpp_rules(self) -> None:
        registry = RuleRegistry(
            [_pack("crypto.api.demo", _rule("crypto.api.demo.cpp_only", SourceLanguage.CPP))]
        )
        assert registry.detection_rules(SourceLanguage.C) == ()

    def test_python_does_not_inherit_anything(self) -> None:
        registry = build_builtin_registry()
        ids = {rule.rule_id for rule in registry.detection_rules(SourceLanguage.PYTHON)}
        assert ids
        assert all(".python." in rule_id for rule_id in ids)

    def test_other_languages_have_no_rules_yet(self) -> None:
        registry = build_builtin_registry()
        assert registry.detection_rules(SourceLanguage.RUST) == ()


class TestFiltering:
    def test_disabled_rules_are_excluded_by_default(self) -> None:
        rule = _rule("crypto.api.demo.sign", SourceLanguage.C, enabled=False)
        registry = RuleRegistry([_pack("crypto.api.demo", rule)])
        assert registry.detection_rules(SourceLanguage.C) == ()
        assert len(registry.for_language(SourceLanguage.C, only_enabled=False)) == 1

    def test_non_detection_rules_are_not_returned_as_detectors(self) -> None:
        library = {
            "rule_id": "crypto.library.demo",
            "rule_version": 1,
            "rule_type": "library",
            "language": "c",
            "library_entry": {
                "library_id": "demo",
                "name": "Demo",
                "ecosystem": "system_library",
            },
        }
        registry = RuleRegistry([_pack("crypto.library.demo", library)])
        assert registry.detection_rules(SourceLanguage.C) == ()
        assert registry.rules[0].rule_type is RuleType.LIBRARY


class TestRegistryReferences:
    def test_unknown_library_is_reported_instead_of_silently_passing(self) -> None:
        rule = _rule("crypto.api.demo.sign", SourceLanguage.C, library="typo")
        registry = RuleRegistry([_pack("crypto.api.demo", rule)])
        assert registry.unresolved_references()["libraries"] == ["crypto.api.demo.sign: typo"]

    def test_unknown_algorithm_is_reported_instead_of_silently_passing(self) -> None:
        rule = _rule(
            "crypto.api.demo.sign",
            SourceLanguage.C,
            semantic={"algorithm": "typo", "usage": "digital_signature"},
        )
        registry = RuleRegistry([_pack("crypto.api.demo", rule)])
        assert registry.unresolved_references()["algorithms"] == ["crypto.api.demo.sign: typo"]


class TestBuiltinRegistry:
    def test_version_map_lists_every_pack(self) -> None:
        registry = build_builtin_registry()
        versions = registry.version_map()
        assert len(versions) == len(registry.packs)
        assert all(value.count(".") == 2 for value in versions.values())

    def test_stats_are_consistent(self) -> None:
        registry = build_builtin_registry()
        stats = registry.stats()
        assert stats["packs"] == len(registry.packs)
        assert stats["rules"] == len(registry.rules)
        assert stats["enabled_rules"] == stats["rules"]
        assert stats["symbols"] == sum(len(rule.symbols) for rule in registry.rules)

    def test_every_symbol_belongs_to_one_rule_per_language(self) -> None:
        """A symbol claimed twice would make the rule that fired ambiguous."""
        registry = build_builtin_registry()
        for language in (SourceLanguage.PYTHON, SourceLanguage.C):
            seen: dict[str, str] = {}
            for rule in registry.for_language(language):
                for symbol in rule.symbols:
                    assert symbol not in seen, (
                        f"{symbol} is claimed by both {seen.get(symbol)} and {rule.rule_id} "
                        f"in {language.value}"
                    )
                    seen[symbol] = rule.rule_id

    def test_pack_id_is_resolvable_for_every_rule(self) -> None:
        registry = build_builtin_registry()
        pack_ids = {pack.rule_pack_id for pack in registry.packs}
        for rule in registry.rules:
            assert registry.pack_id_for(rule.rule_id) in pack_ids

    def test_summaries_match_the_rules(self) -> None:
        registry = build_builtin_registry()
        summaries = {item.rule_pack_id: item for item in registry.summaries()}
        total = sum(summary.rule_count for summary in summaries.values())
        assert total == len(registry.rules)
        # Detection packs declare a language; registry packs are facts and are
        # deliberately language-neutral, so an empty tuple is correct for them.
        detection_packs = {
            pack.rule_pack_id
            for pack in registry.packs
            if any(rule.rule_type is RuleType.API_DETECTION for rule in pack.rules)
        }
        assert detection_packs
        assert all(
            summary.languages
            for pack_id, summary in summaries.items()
            if pack_id in detection_packs
        )
        registry_packs = set(summaries) - detection_packs
        assert registry_packs
        assert all(summaries[pack_id].languages == () for pack_id in registry_packs)
