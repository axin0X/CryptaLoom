"""Rule coverage: every shipped rule proves itself against its own fixtures.

This file is the executable form of the v0.2 requirement "所有规则必须有正例、
负例和边界测试". It is parameterised over the registry rather than over a
hand-written list, so a new rule that forgets a fixture fails without anyone
remembering to add a test.

Three guarantees:

1. every rule fires on at least one call site in its positive fixtures, and every
   symbol it declares is exercised there;
2. every rule stays silent on its negative fixtures, and *no* built-in rule fires
   on a negative fixture at all;
3. every rule names a boundary fixture that exists and is analysable.

``docs/rules-coverage.md`` is generated from the same registry; the numbers in
this module's assertions describe what is actually shipped.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.core.enums import ConfidenceLevel, EvidenceType, RuleType, SourceLanguage
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.c_detector import detect_c
from cryptaloom.detection.java_detector import detect_java
from cryptaloom.detection.models import FileResult
from cryptaloom.detection.python_detector import detect_python
from cryptaloom.rules.registry import RuleRegistry, build_builtin_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY: RuleRegistry = build_builtin_registry()
#: Only matching rules are held to the fixture contract. The algorithm and
#: library registries describe entities; they never produce a finding, so
#: demanding a positive fixture from them would be a category error.
RULES: tuple[RuleDefinition, ...] = tuple(
    rule for rule in REGISTRY.rules if rule.rule_type is RuleType.API_DETECTION
)

RULE_IDS = [rule.rule_id for rule in RULES]


def _language_of(path: Path) -> SourceLanguage:
    suffix = path.suffix.lower()
    if suffix == ".py":
        return SourceLanguage.PYTHON
    if suffix in {".cpp", ".cc", ".cxx", ".hpp"}:
        return SourceLanguage.CPP
    if suffix == ".java":
        return SourceLanguage.JAVA
    return SourceLanguage.C


def _detect_file(path: Path) -> FileResult:
    """Analyse ``path`` with every rule that applies to its language."""
    language = _language_of(path)
    rules = REGISTRY.detection_rules(language)
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    if language is SourceLanguage.PYTHON:
        return detect_python(text, rules)
    if language is SourceLanguage.JAVA:
        return detect_java(text, rules)
    return detect_c(text, rules, language)


def _hits_for(rule: RuleDefinition, paths: tuple[str, ...]) -> list:
    collected = []
    for relative in paths:
        result = _detect_file(REPO_ROOT / relative)
        collected.extend(hit for hit in result.hits if hit.rule_id == rule.rule_id)
    return collected


# ---------------------------------------------------------------------------
# fixture bookkeeping
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_fixture_paths_exist(rule: RuleDefinition) -> None:
    for relative in (*rule.tests.positive, *rule.tests.negative, *rule.tests.boundary):
        path = REPO_ROOT / relative
        assert path.is_file(), f"{rule.rule_id}: missing fixture {relative}"
        assert path.suffix in {".py", ".c", ".h", ".cpp", ".cc", ".java"}, (
            f"{rule.rule_id}: fixture {relative} has no analysable extension"
        )


@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_rules_declare_all_three_fixture_kinds(rule: RuleDefinition) -> None:
    assert rule.tests.positive, rule.rule_id
    assert rule.tests.negative, rule.rule_id
    assert rule.tests.boundary, rule.rule_id


# ---------------------------------------------------------------------------
# positive: the rule must fire, and every symbol must be exercised
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_positive_fixture_produces_a_confirmed_call(rule: RuleDefinition) -> None:
    hits = _hits_for(rule, rule.tests.positive)

    assert hits, f"{rule.rule_id} matched nothing in {rule.tests.positive}"
    assert all(hit.degraded is False for hit in hits), (
        f"{rule.rule_id}: a positive fixture must parse, not fall back to tokens"
    )


@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_every_declared_symbol_is_exercised(rule: RuleDefinition) -> None:
    """A symbol nobody calls in a fixture is a symbol nobody has tested."""
    matched = {hit.symbol for hit in _hits_for(rule, rule.tests.positive)}
    missing = set(rule.symbols) - matched

    assert not missing, f"{rule.rule_id}: symbols without a positive call site: {sorted(missing)}"


# ---------------------------------------------------------------------------
# negative: nothing may fire
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_negative_fixture_is_silent_for_this_rule(rule: RuleDefinition) -> None:
    hits = _hits_for(rule, rule.tests.negative)

    assert not hits, (
        f"{rule.rule_id} fired on its negative fixture: "
        f"{[(hit.symbol, hit.line_start) for hit in hits]}"
    )


def test_negative_fixtures_produce_no_findings_at_all() -> None:
    """Stronger than per-rule silence: the whole file must be clean."""
    files = sorted({relative for rule in RULES for relative in rule.tests.negative})

    for relative in files:
        result = _detect_file(REPO_ROOT / relative)
        seen = [(hit.rule_id, hit.symbol, hit.line_start) for hit in result.hits]
        assert result.hits == [], f"{relative} produced {seen}"


# ---------------------------------------------------------------------------
# boundary: the fixture must parse and must be analysable
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_boundary_fixture_is_analysable(rule: RuleDefinition) -> None:
    for relative in rule.tests.boundary:
        result = _detect_file(REPO_ROOT / relative)
        assert result.hits is not None
        # A boundary fixture may legitimately contain a parse error (that is one
        # of the boundaries under test); what it must not do is crash.
        assert result.parse_ok or result.parse_error


def test_boundary_fixtures_cover_the_documented_limits() -> None:
    """Preprocessor boundaries after the v1.2 quality hardening.

    Function-like single-call macros now expand (a provable capability upgrade,
    recorded with a provenance note). What must stay silent: object-like
    aliases, pointers never assigned from a known symbol, and dead ``#if 0``
    branches.
    """
    boundary = REPO_ROOT / "tests" / "fixtures" / "detection" / "c"

    sign_boundary = _detect_file(boundary / "openssl_sign_boundary.c")
    assert [(hit.symbol, hit.line_start) for hit in sign_boundary.hits] == [
        ("EVP_DigestSignInit", 22)
    ], "SIGN_IT is a function-like single-call macro: expansion is provable"
    assert all(hit.provenance_note for hit in sign_boundary.hits)
    # The unassigned file-scope pointer `signer` and the #if 0 EVP_DigestSign
    # call produced no hits above.

    macro_alias = _detect_file(boundary / "gmssl_boundary.c")
    assert [(hit.symbol, hit.line_start) for hit in macro_alias.hits] == [("sm2_sign", 18)], (
        "SIGN is a function-like single-call macro: expansion is provable"
    )
    assert all(hit.provenance_note for hit in macro_alias.hits)
    # The local helper sm2_sign_local and the dead #if 0 sm2_verify stay silent.


# ---------------------------------------------------------------------------
# pack-level invariants
# ---------------------------------------------------------------------------
def test_registry_is_not_empty() -> None:
    assert len(RULES) >= 40, "v0.2 ships a first batch; a near-empty registry is a regression"
    detection_packs = {
        pack.rule_pack_id
        for pack in REGISTRY.packs
        if any(rule.rule_type is RuleType.API_DETECTION for rule in pack.rules)
    }
    assert len(detection_packs) == 26


def test_algorithm_registry_is_consistent() -> None:
    """Every algorithm a rule names must be registered, and vice versa is not required.

    This is the check that makes ``algorithm_registry`` more than decoration: a
    typo in ``semantic.algorithm`` used to travel into every finding and every
    per-algorithm count without anything noticing.
    """
    unresolved = REGISTRY.unresolved_references()
    assert unresolved["algorithms"] == []
    assert REGISTRY.algorithms, "the algorithm registry must not be empty"


def test_library_registry_is_consistent() -> None:
    unresolved = REGISTRY.unresolved_references()
    assert unresolved["libraries"] == []
    assert REGISTRY.libraries, "the library registry must not be empty"


def test_registry_entries_never_match_source() -> None:
    """A registry rule that could match would blur facts with call locations."""
    registry_ids = {
        rule.rule_id for rule in REGISTRY.rules if rule.rule_type is not RuleType.API_DETECTION
    }
    assert registry_ids
    for rule in REGISTRY.rules:
        if rule.rule_type is RuleType.API_DETECTION:
            continue
        assert rule.symbols == (), rule.rule_id
    for language in (
        SourceLanguage.PYTHON,
        SourceLanguage.C,
        SourceLanguage.CPP,
        SourceLanguage.JAVA,
    ):
        detect_ids = {rule.rule_id for rule in REGISTRY.detection_rules(language)}
        assert not (registry_ids & detect_ids), language


def test_every_rule_belongs_to_a_loaded_pack() -> None:
    pack_ids = {pack.rule_pack_id for pack in REGISTRY.packs}
    assert {REGISTRY.pack_id_for(rule.rule_id) for rule in RULES} <= pack_ids


def test_rule_ids_follow_the_naming_scheme() -> None:
    for rule in RULES:
        parts = rule.rule_id.split(".")
        assert parts[0] == "crypto", rule.rule_id
        assert parts[1] == "api", rule.rule_id
        assert parts[2] == rule.language.value, (
            f"{rule.rule_id}: the id says {parts[2]} but the rule is {rule.language.value}"
        )


def test_python_rules_only_use_qualified_matching() -> None:
    for rule in RULES:
        if rule.language is SourceLanguage.PYTHON:
            assert rule.effective_match_kind.value == "qualified_call", rule.rule_id


def test_c_rules_only_use_bare_call_matching() -> None:
    for rule in RULES:
        if rule.language is SourceLanguage.C:
            assert rule.effective_match_kind.value == "call", rule.rule_id
        if rule.language is SourceLanguage.CPP:
            assert rule.effective_match_kind.value in {"call", "type_reference"}, rule.rule_id


def test_cpp_type_references_are_c1_configuration_clues() -> None:
    """A declared type is not a call: it must stay a C1 configuration clue."""
    for rule in RULES:
        if rule.effective_match_kind.value != "type_reference":
            continue
        assert rule.language is SourceLanguage.CPP, rule.rule_id
        assert rule.confidence_requirement is ConfidenceLevel.C1, rule.rule_id
        assert EvidenceType.TYPE_REFERENCE in rule.evidence_requirements, rule.rule_id


def test_rules_never_declare_a_pattern_or_regex() -> None:
    """Detection must stay symbol-exact; a regex field would invite widening."""
    for rule in RULES:
        assert not hasattr(rule, "regex"), rule.rule_id
        for symbol in rule.symbols:
            assert "*" not in symbol, f"{rule.rule_id}: symbol {symbol!r} looks like a pattern"
            assert "|" not in symbol, f"{rule.rule_id}: symbol {symbol!r} looks like a pattern"


def test_limitations_are_rule_specific() -> None:
    """A copied boilerplate limitation tells the reader nothing about the rule."""
    texts = [tuple(rule.limitations) for rule in RULES]
    assert len(set(texts)) > len(texts) // 2, "limitations look copy-pasted across rules"
