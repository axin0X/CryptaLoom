"""v0.3 semantic acceptance tests.

Every detection rule must produce a semantic verdict on its positive fixtures,
stay silent on its negative fixtures and remain analysable on its boundary
fixtures. Separate tests pin the distinctions the task calls out explicitly:
RSA signature vs encryption, ECDSA vs ECDH, and SM2 signature / encryption /
key exchange.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths
from cryptaloom.core.enums import (
    NOT_APPLICABLE,
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    OperationType,
    ReviewStatus,
    RuleType,
    ScanStatus,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.ids import new_id
from cryptaloom.core.models import Finding, Project, RuleDefinition, ScanRun
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_builtin_registry
from cryptaloom.semantic import STATIC_RUNTIME_LIMITATION
from cryptaloom.storage.db import Database
from cryptaloom.storage.migrations import LATEST_VERSION
from cryptaloom.storage.repositories import FindingRepository, ProjectRepository, ScanRepository

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY = build_builtin_registry()
ENGINE = DetectionEngine(REGISTRY, version="0.3.0-test")
RULES: tuple[RuleDefinition, ...] = tuple(
    rule for rule in REGISTRY.rules if rule.rule_type is RuleType.API_DETECTION
)
RULE_IDS = [rule.rule_id for rule in RULES]


def _language(path: Path) -> SourceLanguage:
    if path.suffix == ".py":
        return SourceLanguage.PYTHON
    if path.suffix in {".cpp", ".cc", ".cxx", ".hpp"}:
        return SourceLanguage.CPP
    if path.suffix == ".java":
        return SourceLanguage.JAVA
    return SourceLanguage.C


def _findings(relative: str, *, scan_id: str = "scn_sem") -> list[Finding]:
    path = REPO_ROOT / relative
    entry = ScanEntry(
        path=relative,
        entry_type="source",
        language=_language(path).value,
        size_bytes=path.stat().st_size,
    )
    return ENGINE.run(REPO_ROOT, [entry], scan_id=scan_id).findings


def _for_rule(findings: list[Finding], rule_id: str) -> list[Finding]:
    return [finding for finding in findings if finding.rule_id == rule_id]


def _one(findings: list[Finding], rule_id: str) -> Finding:
    matches = _for_rule(findings, rule_id)
    assert matches, f"{rule_id} produced no finding"
    return matches[0]


# ---------------------------------------------------------------------------
# every semantic rule
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_positive_fixture_produces_a_complete_semantic_verdict(rule: RuleDefinition) -> None:
    findings: list[Finding] = []
    for relative in rule.tests.positive:
        findings.extend(_findings(relative))

    matches = _for_rule(findings, rule.rule_id)
    assert matches, f"{rule.rule_id}: no positive semantic finding"
    for finding in matches:
        assert finding.usage in set(UsageType)
        assert finding.operation in set(OperationType)
        # v1.1.5: the evaluator may refine usage/operation from parsed argument
        # evidence (e.g. a keyed BLAKE2 construction is a MAC, not a digest).
        # Any deviation from the rule's declared default must be documented in
        # the semantic basis beyond the base rule note, so a silent change fails.
        base_note = f"规则 {rule.rule_id}"
        extra_basis = [b for b in finding.semantic_basis if not b.startswith(base_note)]
        if finding.usage is not rule.semantic.usage:
            assert extra_basis, f"{rule.rule_id}: usage refinement must be documented"
        if finding.operation is not rule.semantic.operation_type:
            assert extra_basis, f"{rule.rule_id}: operation refinement must be documented"
        assert finding.semantic_basis, f"{rule.rule_id}: no stated reason for the verdict"
        assert STATIC_RUNTIME_LIMITATION in finding.limitations
        assert finding.evidence_type in finding.evidence_types
        if "unknown" in finding.unknown_fields or finding.operation is OperationType.UNKNOWN:
            assert finding.review_status is ReviewStatus.NEEDS_REVIEW


@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_negative_fixture_produces_no_semantic_finding(rule: RuleDefinition) -> None:
    for relative in rule.tests.negative:
        assert _findings(relative) == [], f"{rule.rule_id}: negative fixture {relative} fired"


@pytest.mark.parametrize("rule", RULES, ids=RULE_IDS)
def test_boundary_fixture_is_semantically_analysable(rule: RuleDefinition) -> None:
    for relative in rule.tests.boundary:
        findings = _findings(relative)
        for finding in findings:
            assert finding.semantic_basis
            assert finding.limitations


# ---------------------------------------------------------------------------
# key distinctions
# ---------------------------------------------------------------------------
def test_rsa_sign_and_encrypt_are_not_confused() -> None:
    findings = _findings("tests/fixtures/detection/python/cryptography_semantic_positive.py")

    sign = _one(findings, "crypto.api.python.cryptography.rsa_sign")
    assert sign.usage is UsageType.DIGITAL_SIGNATURE
    assert sign.operation is OperationType.SIGN
    assert sign.algorithm == "rsa"
    assert sign.confidence_level is ConfidenceLevel.C3
    assert sign.finding_status is FindingStatus.CONFIRMED_STATIC
    assert set(sign.evidence_types) == {EvidenceType.AST_CALL, EvidenceType.DATA_FLOW}
    assert {p.name: p.value for p in sign.parameters}.get("padding") == "pss"
    assert {p.name: p.value for p in sign.parameters}.get("key_size") == 3072

    encrypt = _one(findings, "crypto.api.python.cryptography.rsa_encrypt")
    assert encrypt.usage is UsageType.PUBLIC_KEY_ENCRYPTION
    assert encrypt.operation is OperationType.ENCRYPT
    assert encrypt.algorithm == "rsa"
    assert {p.name: p.value for p in encrypt.parameters}.get("padding") == "oaep"

    verify = _one(findings, "crypto.api.python.cryptography.rsa_verify")
    assert verify.usage is UsageType.SIGNATURE_VERIFICATION
    assert verify.operation is OperationType.VERIFY
    decrypt = _one(findings, "crypto.api.python.cryptography.rsa_decrypt")
    assert decrypt.usage is UsageType.PUBLIC_KEY_DECRYPTION
    assert decrypt.operation is OperationType.DECRYPT


def test_padding_constructors_do_not_claim_an_unproven_direction() -> None:
    findings = _findings("tests/fixtures/detection/python/cryptography_positive.py")

    pss = _one(findings, "crypto.api.python.cryptography.padding_pss")
    assert pss.usage is UsageType.DIGITAL_SIGNATURE
    assert pss.operation is OperationType.CONFIGURATION
    assert {p.name: p.value for p in pss.parameters}.get("salt_length") == 32
    assert pss.review_status is ReviewStatus.UNREVIEWED

    oaep = _one(findings, "crypto.api.python.cryptography.padding_oaep")
    assert oaep.usage is UsageType.PUBLIC_KEY_ENCRYPTION
    assert oaep.operation is OperationType.CONFIGURATION

    pkcs1 = _one(findings, "crypto.api.python.cryptography.padding_pkcs1v15")
    assert pkcs1.usage is UsageType.UNKNOWN
    assert pkcs1.operation is OperationType.CONFIGURATION
    assert pkcs1.review_status is ReviewStatus.NEEDS_REVIEW
    assert {"usage"} <= set(pkcs1.unknown_fields)
    assert "operation" not in pkcs1.unknown_fields


def test_ecdsa_and_ecdh_are_mutually_exclusive() -> None:
    findings = _findings("tests/fixtures/detection/python/cryptography_semantic_positive.py")

    signature = _one(findings, "crypto.api.python.cryptography.ecdsa_sign")
    assert signature.usage is UsageType.DIGITAL_SIGNATURE
    assert signature.operation is OperationType.SIGN
    assert signature.algorithm == "ec"

    exchange = _one(findings, "crypto.api.python.cryptography.ecdh_exchange")
    assert exchange.usage is UsageType.KEY_EXCHANGE
    assert exchange.operation is OperationType.KEY_EXCHANGE
    assert exchange.algorithm == "ec"
    assert {p.name: p.value for p in exchange.parameters}.get("curve") == "secp256r1"

    scheme = _one(findings, "crypto.api.python.cryptography.ecdsa")
    assert scheme.usage is UsageType.DIGITAL_SIGNATURE
    assert scheme.operation is OperationType.CONFIGURATION
    assert scheme.review_status is ReviewStatus.UNREVIEWED


def test_sm2_sign_encrypt_and_key_exchange_are_mutually_exclusive() -> None:
    findings = _findings("tests/fixtures/detection/c/gmssl_positive.c")
    exchange_findings = _findings("tests/fixtures/detection/c/gmssl_keyexchange_positive.c")

    usage_by_rule = {
        rule_id: _one(findings, rule_id).usage
        for rule_id in (
            "crypto.api.c.gmssl.sm2_sign",
            "crypto.api.c.gmssl.sm2_verify",
            "crypto.api.c.gmssl.sm2_encrypt",
            "crypto.api.c.gmssl.sm2_decrypt",
        )
    }
    assert usage_by_rule == {
        "crypto.api.c.gmssl.sm2_sign": UsageType.DIGITAL_SIGNATURE,
        "crypto.api.c.gmssl.sm2_verify": UsageType.SIGNATURE_VERIFICATION,
        "crypto.api.c.gmssl.sm2_encrypt": UsageType.PUBLIC_KEY_ENCRYPTION,
        "crypto.api.c.gmssl.sm2_decrypt": UsageType.PUBLIC_KEY_DECRYPTION,
    }
    assert all(_one(findings, rule_id).algorithm == "sm2" for rule_id in usage_by_rule)

    for rule_id in ("crypto.api.c.gmssl.sm2_ecdh", "crypto.api.c.gmssl.sm2_key_exchange"):
        finding = _one(exchange_findings, rule_id)
        assert finding.algorithm == "sm2"
        assert finding.usage is UsageType.KEY_EXCHANGE
        assert finding.operation is OperationType.KEY_EXCHANGE
        assert not _for_rule(findings, rule_id)


# ---------------------------------------------------------------------------
# parameters, unknowns and evidence
# ---------------------------------------------------------------------------
def test_random_and_tls_apis_use_not_applicable_not_unknown() -> None:
    findings = _findings("tests/fixtures/detection/python/stdlib_positive.py")

    for rule_id in ("crypto.api.python.random.source", "crypto.api.python.ssl.context"):
        for finding in _for_rule(findings, rule_id):
            assert finding.algorithm == NOT_APPLICABLE, rule_id
            assert "algorithm" not in finding.unknown_fields, rule_id
            assert finding.review_status is ReviewStatus.UNREVIEWED, rule_id

    c_findings = _findings("tests/fixtures/detection/c/openssl_modern_positive.c")
    tls = _one(c_findings, "crypto.api.c.openssl.tls_context")
    assert tls.algorithm == NOT_APPLICABLE
    assert "algorithm" not in tls.unknown_fields
    assert tls.operation is OperationType.CONFIGURATION


def test_modern_aead_and_key_constructors_are_configuration() -> None:
    findings = _findings("tests/fixtures/detection/python/cryptography_modern_positive.py")

    for rule_id, algorithm in (
        ("crypto.api.python.cryptography.aesgcm", "aes"),
        ("crypto.api.python.cryptography.chacha20poly1305", "chacha20"),
        ("crypto.api.python.cryptography.ed25519_key", "ed25519"),
        ("crypto.api.python.cryptography.x25519_key", "x25519"),
    ):
        for finding in _for_rule(findings, rule_id):
            assert finding.operation is OperationType.CONFIGURATION, rule_id
            assert finding.algorithm == algorithm, rule_id
            assert finding.review_status is ReviewStatus.UNREVIEWED, rule_id


def test_literal_algorithm_parameters_are_extracted() -> None:
    findings = _findings("tests/fixtures/detection/python/stdlib_positive.py")

    hash_by_name = _one(findings, "crypto.api.python.hashlib.new")
    assert hash_by_name.algorithm == "blake2b"
    assert "algorithm" not in hash_by_name.unknown_fields

    pbkdf2 = _one(findings, "crypto.api.python.hashlib.kdf")
    values = {parameter.name: parameter.value for parameter in pbkdf2.parameters}
    assert pbkdf2.algorithm == "pbkdf2"
    assert values.get("digest") == "sha256"
    assert values.get("iterations") == 600_000

    scrypt = next(
        hit
        for hit in _for_rule(findings, "crypto.api.python.hashlib.kdf")
        if "scrypt" in hit.symbol
    )
    assert scrypt.algorithm == "scrypt"
    scrypt_values = {parameter.name: parameter.value for parameter in scrypt.parameters}
    assert scrypt_values.get("r") == 8
    assert scrypt_values.get("p") == 1
    assert "n" in {parameter.name for parameter in scrypt.parameters if parameter.value is None}

    hmac_finding = _one(findings, "crypto.api.python.hmac.digest")
    assert hmac_finding.algorithm == "hmac-sha256"
    assert "algorithm" not in hmac_finding.unknown_fields


def test_libsodium_pwhash_algorithm_constant_is_extracted() -> None:
    findings = _findings("tests/fixtures/detection/c/libsodium_positive.c")
    generic = _for_rule(findings, "crypto.api.c.libsodium.pwhash_generic")

    direct = [hit for hit in generic if hit.symbol == "crypto_pwhash"]
    assert {hit.algorithm for hit in direct} == {"argon2id", "argon2i"}
    assert all("algorithm" not in hit.unknown_fields for hit in direct)

    verify = next(hit for hit in generic if hit.symbol == "crypto_pwhash_str_verify")
    assert verify.algorithm == "unknown"
    assert "algorithm" in verify.unknown_fields


def test_digest_argument_does_not_become_a_signature_algorithm() -> None:
    finding = _one(
        _findings("tests/fixtures/detection/c/openssl_sign_positive.c"),
        "crypto.api.c.openssl.digest_sign",
    )
    assert finding.usage is UsageType.DIGITAL_SIGNATURE
    assert finding.operation is OperationType.SIGN
    assert finding.algorithm == "unknown"
    assert "algorithm" in finding.unknown_fields
    assert finding.review_status is ReviewStatus.NEEDS_REVIEW
    assert {p.name: p.value for p in finding.parameters}.get("digest") == "sha256"


def test_dynamic_padding_stays_unknown_even_for_rsa() -> None:
    findings = _findings("tests/fixtures/detection/c/openssl_keyexchange_positive.c")
    finding = next(
        hit
        for hit in findings
        if hit.rule_id == "crypto.api.c.openssl.public_key_encrypt"
        and hit.symbol == "RSA_public_encrypt"
    )
    assert finding.algorithm == "rsa"
    assert finding.operation is OperationType.ENCRYPT
    padding = next(parameter for parameter in finding.parameters if parameter.name == "padding")
    assert padding.value is None
    assert padding.unknown_reason
    assert "padding" in finding.unknown_fields
    assert finding.review_status is ReviewStatus.NEEDS_REVIEW


def test_cipher_construction_does_not_guess_direction() -> None:
    finding = _one(
        _findings("tests/fixtures/detection/python/cryptography_positive.py"),
        "crypto.api.python.cryptography.cipher",
    )
    assert finding.usage is UsageType.UNKNOWN
    assert finding.operation is OperationType.CONFIGURATION
    assert finding.review_status is ReviewStatus.NEEDS_REVIEW
    values = {parameter.name: parameter.value for parameter in finding.parameters}
    assert values.get("algorithm") == "aes"
    assert values.get("mode") == "gcm"


def test_syntax_error_file_pins_semantics_to_c0_candidate() -> None:
    relative = "tests/fixtures/detection/python/stdlib_syntax_error.py"
    path = REPO_ROOT / relative
    entry = ScanEntry(
        path=relative,
        entry_type="source",
        language="python",
        size_bytes=path.stat().st_size,
    )
    report = ENGINE.run(REPO_ROOT, [entry], scan_id="scn_broken")
    assert report.files_parse_failed == 1
    assert report.findings
    for finding in report.findings:
        assert finding.confidence_level is ConfidenceLevel.C0
        assert finding.finding_status is FindingStatus.CANDIDATE
        assert set(finding.evidence_types) == {EvidenceType.SOURCE_TEXT}
        assert STATIC_RUNTIME_LIMITATION in finding.limitations


def test_semantic_fields_survive_sqlite_round_trip(tmp_path: Path) -> None:
    finding = _one(
        _findings("tests/fixtures/detection/python/cryptography_semantic_positive.py"),
        "crypto.api.python.cryptography.rsa_sign",
    )
    paths = AppPaths.resolve(tmp_path / "data")
    database = Database.for_paths(paths)
    database.migrate()
    now = datetime.now(UTC)
    project = Project(
        project_id=new_id("prj"),
        name="semantic fixture",
        root_path=str(REPO_ROOT),
        created_at=now,
        updated_at=now,
    )
    ProjectRepository(database).add(project)
    ScanRepository(database).create(
        ScanRun(
            scan_id=finding.scan_id,
            project_id=project.project_id,
            status=ScanStatus.COMPLETED,
            started_at=now,
            finished_at=now,
            scanner_version="0.3.0-test",
        )
    )
    repository = FindingRepository(database)
    repository.save_many([finding])

    loaded = repository.get(finding.finding_id)
    assert loaded.algorithm == finding.algorithm
    assert loaded.usage is finding.usage
    assert loaded.operation is finding.operation
    assert loaded.parameters == finding.parameters
    assert loaded.semantic_basis == finding.semantic_basis
    assert loaded.unknown_fields == finding.unknown_fields
    assert loaded.evidence_types == finding.evidence_types
    assert loaded.review_status is finding.review_status


def test_api_exposes_operation_vocabulary_and_semantic_findings(tmp_path: Path) -> None:
    paths = AppPaths.resolve(tmp_path / "api-data")
    app = create_app(paths, registry=REGISTRY)
    client = TestClient(app, base_url="http://127.0.0.1")

    rules = client.get("/api/rules").json()
    assert rules["items"]
    assert all("operation_type" in item for item in rules["items"])
    assert any(item["operation_type"] == "key_exchange" for item in rules["items"])

    health = client.get("/api/health").json()
    assert health["schema_version"] == LATEST_VERSION
