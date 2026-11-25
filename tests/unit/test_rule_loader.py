"""Rule pack loading: structure, version gate and the quality gate.

The loader is the boundary between "a YAML file on disk" and "rules the engine
will execute". Everything it rejects here would otherwise become either a crash
during a scan or, worse, a rule that silently never matches.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from cryptaloom import __version__
from cryptaloom.core.enums import RuleType
from cryptaloom.rules import (
    BUILTIN_PACK_DIR,
    RulePackError,
    build_builtin_registry,
    load_builtin_packs,
    load_rule_pack,
    parse_rule_pack,
)


def _rule(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "rule_id": "crypto.api.demo.sign",
        "rule_version": 1,
        "rule_type": "api_detection",
        "language": "c",
        "library": "demo",
        "symbols": ["Demo_SignInit"],
        "match_kind": "call",
        "semantic": {"algorithm": "demo", "usage": "digital_signature"},
        "confidence_requirement": "C2",
        "evidence_requirements": ["AST_CALL"],
        "limitations": ["只证明调用点存在，不证明运行到该路径"],
        "references": [{"identifier": "DEMO-1", "title": "Demo API reference"}],
        "tests": {"positive": ["p.c"], "negative": ["n.c"], "boundary": ["b.c"]},
    }
    payload.update(overrides)
    return payload


def _pack(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "rule_pack_id": "crypto.api.demo",
        "rule_pack_version": "1.0.0",
        "description": "demo pack",
        "min_engine_version": "0.2.0",
        "rules": [_rule()],
    }
    payload.update(overrides)
    return payload


class TestBuiltinPacks:
    def test_every_builtin_pack_loads(self) -> None:
        packs = load_builtin_packs()
        assert {pack.rule_pack_id for pack in packs} == {
            "crypto.algorithms",
            "crypto.api.c.bearssl",
            "crypto.api.c.gmssl",
            "crypto.api.c.libgcrypt",
            "crypto.api.c.libsodium",
            "crypto.api.c.mbedtls",
            "crypto.api.c.nettle",
            "crypto.api.c.nss",
            "crypto.api.c.openssl",
            "crypto.api.c.wolfssl",
            "crypto.api.cpp.botan",
            "crypto.api.cpp.cryptopp",
            "crypto.api.java.jca",
            "crypto.api.java.provider_bc",
            "crypto.api.python.argon2_cffi",
            "crypto.api.python.bcrypt",
            "crypto.api.python.cryptography",
            "crypto.api.python.ecdsa",
            "crypto.api.python.m2crypto",
            "crypto.api.python.passlib",
            "crypto.api.python.pycryptodome",
            "crypto.api.python.pyjwt",
            "crypto.api.python.pynacl",
            "crypto.api.python.pyopenssl",
            "crypto.api.python.python_jose",
            "crypto.api.python.rsa",
            "crypto.api.python.stdlib",
            "crypto.libraries",
            "crypto.libraries.extended",
            "crypto.libraries.python_extended",
        }

    def test_registry_packs_carry_their_entries(self) -> None:
        packs = {pack.rule_pack_id: pack for pack in load_builtin_packs()}
        algorithms = packs["crypto.algorithms"].rules
        libraries = packs["crypto.libraries"].rules
        assert algorithms
        assert libraries
        assert all(rule.algorithm_entry is not None for rule in algorithms)
        assert all(rule.library_entry is not None for rule in libraries)

    def test_pack_directory_is_inside_the_package(self) -> None:
        """The packs must ship in the wheel, not only in a source checkout."""
        assert BUILTIN_PACK_DIR.is_dir()
        assert Path(BUILTIN_PACK_DIR).parent.name == "rules"

    def test_every_builtin_rule_passes_the_quality_gate(self) -> None:
        registry = build_builtin_registry()
        for rule in registry.rules:
            if rule.rule_type is not RuleType.API_DETECTION:
                continue
            assert rule.symbols
            assert rule.tests.positive
            assert rule.tests.negative
            assert rule.tests.boundary
            assert rule.limitations
            assert rule.evidence_requirements
            assert rule.references

    def test_no_builtin_rule_is_disabled_by_accident(self) -> None:
        registry = build_builtin_registry()
        assert all(rule.enabled for rule in registry.rules)

    def test_pack_versions_are_semver(self) -> None:
        for pack in load_builtin_packs():
            parts = pack.rule_pack_version.split(".")
            assert len(parts) == 3
            assert all(part.isdigit() for part in parts)

    def test_missing_directory_is_an_explicit_error(self, tmp_path: Path) -> None:
        with pytest.raises(RulePackError, match="missing"):
            load_builtin_packs(tmp_path / "nowhere")

    def test_empty_directory_is_an_explicit_error(self, tmp_path: Path) -> None:
        with pytest.raises(RulePackError, match="no rule packs"):
            load_builtin_packs(tmp_path)


class TestFileLoading:
    def test_yaml_round_trip(self, tmp_path: Path) -> None:
        target = tmp_path / "pack.yaml"
        target.write_text(yaml.safe_dump(_pack()), encoding="utf-8")
        pack = load_rule_pack(target)
        assert pack.rule_pack_id == "crypto.api.demo"
        assert pack.rules[0].symbols == ("Demo_SignInit",)

    def test_json_round_trip(self, tmp_path: Path) -> None:
        target = tmp_path / "pack.json"
        target.write_text(json.dumps(_pack()), encoding="utf-8")
        assert load_rule_pack(target).rule_pack_version == "1.0.0"

    def test_missing_file_is_an_explicit_error(self, tmp_path: Path) -> None:
        with pytest.raises(RulePackError, match="not found"):
            load_rule_pack(tmp_path / "absent.yaml")

    def test_unknown_extension_is_rejected(self, tmp_path: Path) -> None:
        target = tmp_path / "pack.toml"
        target.write_text("rule_pack_id = 'x'", encoding="utf-8")
        with pytest.raises(RulePackError, match="unsupported"):
            load_rule_pack(target)

    def test_broken_yaml_is_reported_with_the_file_name(self, tmp_path: Path) -> None:
        target = tmp_path / "pack.yaml"
        target.write_text("rules: [\n", encoding="utf-8")
        with pytest.raises(RulePackError, match=r"pack\.yaml"):
            load_rule_pack(target)

    def test_non_mapping_document_is_rejected(self, tmp_path: Path) -> None:
        target = tmp_path / "pack.yaml"
        target.write_text("- just\n- a\n- list\n", encoding="utf-8")
        with pytest.raises(RulePackError, match="mapping"):
            load_rule_pack(target)


class TestVersionGate:
    def test_pack_for_a_newer_engine_is_refused(self) -> None:
        with pytest.raises(RulePackError, match="requires engine"):
            parse_rule_pack(_pack(min_engine_version="99.0.0"))

    def test_pack_for_this_engine_is_accepted(self) -> None:
        assert parse_rule_pack(_pack(min_engine_version=__version__)).rules

    def test_min_engine_version_is_optional(self) -> None:
        payload = _pack()
        del payload["min_engine_version"]
        assert parse_rule_pack(payload).min_engine_version is None


class TestStructureValidation:
    def test_missing_rules_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="contains no rules"):
            parse_rule_pack(_pack(rules=[]))

    def test_duplicate_rule_id_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="defined twice"):
            parse_rule_pack(_pack(rules=[_rule(), _rule()]))

    def test_bad_pack_id_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="rule_pack_id"):
            parse_rule_pack(_pack(rule_pack_id="Not A Pack"))

    def test_bad_pack_version_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="rule_pack_version"):
            parse_rule_pack(_pack(rule_pack_version="1.0"))

    def test_unknown_rule_key_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="regex_override"):
            parse_rule_pack(_pack(rules=[_rule(regex_override=".*")]))

    def test_invented_confidence_is_rejected(self) -> None:
        with pytest.raises(RulePackError, match="confidence_requirement"):
            parse_rule_pack(_pack(rules=[_rule(confidence_requirement="C9")]))


class TestRuleQualityGate:
    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"symbols": []}, "at least one symbol"),
            ({"tests": {"negative": ["n.c"], "boundary": ["b.c"]}}, "positive fixture"),
            ({"tests": {"positive": ["p.c"], "boundary": ["b.c"]}}, "negative fixture"),
            ({"tests": {"positive": ["p.c"], "negative": ["n.c"]}}, "boundary fixture"),
            ({"evidence_requirements": []}, "evidence requirements"),
            ({"limitations": []}, "cannot prove"),
        ],
    )
    def test_incomplete_rules_are_rejected(
        self, overrides: dict[str, object], message: str
    ) -> None:
        with pytest.raises(RulePackError, match=message):
            parse_rule_pack(_pack(rules=[_rule(**overrides)]))

    def test_reference_is_required(self) -> None:
        with pytest.raises(RulePackError, match="cite at least one reference"):
            parse_rule_pack(_pack(rules=[_rule(references=[])]))

    def test_python_rules_may_not_use_bare_call_matching(self) -> None:
        with pytest.raises(RulePackError, match="qualified_call"):
            parse_rule_pack(
                _pack(rules=[_rule(language="python", match_kind="call", symbols=["sign"])])
            )

    def test_match_kind_is_required_for_api_detection(self) -> None:
        payload = _rule()
        del payload["match_kind"]
        with pytest.raises(RulePackError, match="match_kind"):
            parse_rule_pack(_pack(rules=[payload]))


class TestNonDetectionRules:
    def test_library_rule_needs_no_fixtures(self) -> None:
        payload = {
            "rule_id": "crypto.library.demo",
            "rule_version": 1,
            "rule_type": "library",
            "library_entry": {"library_id": "demo", "name": "Demo", "ecosystem": "python_stdlib"},
        }
        pack = parse_rule_pack(_pack(rules=[payload]))
        assert pack.rules[0].rule_type.value == "library"
        assert pack.rules[0].symbols == ()

    def test_policy_rule_is_refused(self) -> None:
        """No code evaluates a policy rule yet, so loading one would be a lie."""
        payload = {
            "rule_id": "policy.pqc.forbid-rsa1024",
            "rule_version": 1,
            "rule_type": "policy",
            "references": [{"identifier": "NIST-SP-800-57", "title": "Key management"}],
        }
        with pytest.raises(RulePackError, match="not supported by this engine version"):
            parse_rule_pack(_pack(rules=[payload]))

    def test_algorithm_registry_rule_must_carry_its_entry(self) -> None:
        payload = {
            "rule_id": "crypto.algo.demo",
            "rule_version": 1,
            "rule_type": "algorithm_registry",
        }
        with pytest.raises(RulePackError, match="algorithm_entry"):
            parse_rule_pack(_pack(rules=[payload]))

    def test_registry_rule_may_not_declare_symbols(self) -> None:
        payload = {
            "rule_id": "crypto.algo.demo",
            "rule_version": 1,
            "rule_type": "algorithm_registry",
            "symbols": ["demo_hash"],
            "algorithm_entry": {"algorithm_id": "demo", "name": "Demo", "family": "hash"},
        }
        with pytest.raises(RulePackError, match="not matchers"):
            parse_rule_pack(_pack(rules=[payload]))
