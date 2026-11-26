from __future__ import annotations

from pathlib import Path

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    MatchKind,
    OperationType,
    RuleType,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.models import (
    Finding,
    RuleDefinition,
    RulePack,
    RuleSemantic,
    RuleTests,
    StandardReference,
)
from cryptaloom.detection.engine import ANALYZED_LANGUAGES, DetectionEngine
from cryptaloom.detection.java_detector import detect_java, parse_java_source
from cryptaloom.detection.models import DetectionReport
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry
from cryptaloom.rules.registry import RuleRegistry, build_builtin_registry

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "detection" / "java"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_java_structure_fixture_is_parsed_with_locations_and_types() -> None:
    source, _root, _bytes = parse_java_source(_read("Structure.java"))

    assert source.parse_ok is True
    assert source.package == "com.example.crypto"
    assert "java.security.SecureRandom" in source.imports
    assert "Structure" in source.classes
    assert "Pair" in source.classes
    assert "Nested" in source.classes
    assert "Structure.describe" in source.methods
    assert "Structure.randomBytes" in source.methods
    assert "SecureRandom" in source.object_creations or "ArrayList" in source.object_creations
    assert "SecureRandom.nextBytes" in source.calls
    assert "StringBuilder.append" in source.calls
    assert ("builder", "StringBuilder") in source.local_variables
    assert source.syntax_errors == ()


def test_java_parse_failure_is_explicit_and_does_not_emit_hits() -> None:
    text = _read("Broken.java")
    source, _root, _bytes = parse_java_source(text)
    result = detect_java(text, ())

    assert source.parse_ok is False
    assert source.parse_error
    assert result.parse_ok is False
    assert result.hits == []
    assert result.error_count > 0
    assert any("语法错误" in note for note in result.notes)


def test_java_fixture_path_with_spaces_and_unicode_is_readable() -> None:
    source, _root, _bytes = parse_java_source(_read("路径 测试/SpacePath.java"))

    assert source.parse_ok is True
    assert "SpacePath" in source.classes
    assert "MessageDigest.getInstance" in source.calls


def test_engine_parses_java_without_any_rules(tmp_path: Path) -> None:
    (tmp_path / "App.java").write_text(
        "package demo;\npublic class App { int value = 1; }\n",
        encoding="utf-8",
    )
    engine = DetectionEngine(RuleRegistry(()), version="1.4.1")
    report = engine.run(
        tmp_path,
        [
            ScanEntry(
                path="App.java",
                entry_type=ENTRY_SOURCE,
                language="java",
                size_bytes=48,
            )
        ],
        scan_id="scan_java_structure",
    )

    assert report.findings == []
    assert report.files_analyzed == 1
    assert report.files_parsed == 1
    assert report.files_parse_failed == 0
    assert report.rules_loaded == 0
    assert report.rules_evaluated == 0
    assert report.errors == []
    assert "java" in {language.value for language in ANALYZED_LANGUAGES}


def test_java_hit_uses_the_unified_finding_contract(tmp_path: Path) -> None:
    source_text = """package demo;
import java.security.Signature;
public class Demo {
    byte[] sign(byte[] data) throws Exception {
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(null);
        return signature.sign();
    }
}
"""
    (tmp_path / "Demo.java").write_text(source_text, encoding="utf-8")
    rule = RuleDefinition(
        rule_id="test.java.signature_factory",
        rule_version=1,
        rule_type=RuleType.API_DETECTION,
        language=SourceLanguage.JAVA,
        library="java.jca",
        symbols=("Signature.getInstance",),
        match_kind=MatchKind.JAVA_METHOD,
        semantic=RuleSemantic(usage=UsageType.DIGITAL_SIGNATURE),
        confidence_requirement=ConfidenceLevel.C2,
        evidence_requirements=(EvidenceType.AST_CALL,),
        limitations=("测试规则只证明解析契约，不代表产品规则",),
        references=(
            StandardReference(
                identifier="Java SE Signature",
                title="Signature (Java SE)",
                url="https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/security/Signature.html",
            ),
        ),
        tests=RuleTests(
            positive=("tests/fixtures/detection/java/Structure.java",),
            negative=("tests/fixtures/detection/java/Structure.java",),
            boundary=("tests/fixtures/detection/java/Broken.java",),
        ),
    )
    registry = RuleRegistry(
        [RulePack(rule_pack_id="test.java", rule_pack_version="1.4.1", rules=(rule,))]
    )
    engine = DetectionEngine(registry, version="1.4.1")
    report = engine.run(
        tmp_path,
        [ScanEntry(path="Demo.java", entry_type=ENTRY_SOURCE, language="java", size_bytes=200)],
        scan_id="scan_java_contract",
    )

    assert report.files_parsed == 1
    assert len(report.findings) == 1
    finding = report.findings[0]
    assert finding.language is SourceLanguage.JAVA
    assert finding.symbol == "Signature.getInstance"
    assert finding.library == "java.jca"
    assert finding.scope == "Demo.sign"
    assert finding.location.path == "Demo.java"
    assert finding.location.line_start == 5
    assert finding.evidence_type is EvidenceType.AST_CALL


def _scan_java(name: str, family: str = "jca") -> DetectionReport:
    path = FIXTURES / family / name
    entries = [
        ScanEntry(
            path=path.name, entry_type=ENTRY_SOURCE, language="java", size_bytes=path.stat().st_size
        )
    ]
    return DetectionEngine(build_builtin_registry(), version="1.4.3").run(
        path.parent, entries, scan_id=f"scan_{path.stem}"
    )


def test_builtin_jca_rules_cover_core_classes_with_semantics() -> None:
    report = _scan_java("JcaPositive.java")
    high_frequency = _scan_java("JavaHighFrequencyPositive.java")
    assert report.files_parsed == 1
    assert report.files_parse_failed == 0
    java_rules = {
        rule.rule_id
        for pack in build_builtin_registry().packs
        if pack.rule_pack_id == "crypto.api.java.jca"
        for rule in pack.rules
        if rule.language is SourceLanguage.JAVA
    }
    assert len(java_rules) == 47
    observed = {item.rule_id for item in (*report.findings, *high_frequency.findings)}
    assert observed == java_rules

    findings = {(item.symbol, item.scope): item for item in report.findings}

    signer = findings[("Signature.sign", "JcaPositive.sign")]
    assert signer.algorithm == "rsa"
    assert signer.usage is UsageType.DIGITAL_SIGNATURE
    assert signer.operation.value == "sign"

    verifier = findings[("Signature.verify", "JcaPositive.verify")]
    assert verifier.algorithm == "ec"
    assert verifier.usage is UsageType.SIGNATURE_VERIFICATION
    assert verifier.operation.value == "verify"

    encryptor = findings[("Cipher.doFinal", "JcaPositive.encrypt")]
    assert encryptor.algorithm == "aes"
    assert encryptor.usage is UsageType.SYMMETRIC_ENCRYPTION
    assert encryptor.operation.value == "encrypt"
    assert any(
        parameter.name == "direction" and parameter.value == "encrypt"
        for parameter in encryptor.parameters
    )
    assert not any(
        parameter.name == "mode" and parameter.value == "encrypt"
        for parameter in encryptor.parameters
    )

    decryptor = findings[("Cipher.doFinal", "JcaPositive.decryptRsa")]
    assert decryptor.algorithm == "rsa"
    assert decryptor.usage is UsageType.PUBLIC_KEY_DECRYPTION
    assert decryptor.operation.value == "decrypt"

    rsa_factory = findings[("Cipher.getInstance", "JcaPositive.decryptRsa")]
    assert any(
        parameter.name == "padding" and parameter.value == "oaep"
        for parameter in rsa_factory.parameters
    )

    digest = findings[("MessageDigest.digest", "JcaPositive.digest")]
    assert digest.algorithm == "sha256"
    assert digest.usage is UsageType.MESSAGE_DIGEST
    assert digest.operation.value == "hash"

    mac = findings[("Mac.doFinal", "JcaPositive.mac")]
    assert mac.algorithm == "hmac-sha256"
    assert mac.usage is UsageType.MAC
    assert mac.operation.value == "mac"

    agreement = findings[("KeyAgreement.generateSecret", "JcaPositive.agree")]
    assert agreement.algorithm == "ecdh"
    assert agreement.usage is UsageType.KEY_EXCHANGE
    assert agreement.operation.value == "key_exchange"

    generated = findings[("KeyPairGenerator.generateKeyPair", "JcaPositive.generate")]
    assert generated.algorithm == "ec"
    assert generated.usage is UsageType.KEY_GENERATION

    derived = findings[("SecretKeyFactory.generateSecret", "JcaPositive.derive")]
    assert derived.algorithm == "pbkdf2"
    assert derived.usage is UsageType.KDF

    random_bytes = findings[("SecureRandom.nextBytes", "JcaPositive.random")]
    assert random_bytes.usage is UsageType.RANDOM
    assert random_bytes.operation.value == "random"

    dynamic = findings[("Signature.getInstance", "JcaPositive.dynamicSignature")]
    assert dynamic.algorithm == "unknown"
    assert "algorithm" in dynamic.unknown_fields


def test_jca_rules_do_not_match_project_local_classes_with_same_names() -> None:
    report = _scan_java("JcaNegative.java")
    assert report.files_parsed == 1
    assert report.findings == []


def test_jca_boundary_keeps_direction_and_dynamic_algorithms_unknown() -> None:
    report = _scan_java("JcaBoundary.java")
    findings = {(item.symbol, item.scope): item for item in report.findings}

    dynamic = findings[("Signature.getInstance", "JcaBoundary.dynamicAlgorithm")]
    assert dynamic.algorithm == "unknown"
    assert "algorithm" in dynamic.unknown_fields

    no_init = findings[("Cipher.doFinal", "JcaBoundary.noInit")]
    assert no_init.algorithm == "aes"
    assert no_init.operation.value == "unknown"
    assert "operation" in no_init.unknown_fields


def test_java_constant_propagation_resolves_static_final_strings_and_provider() -> None:
    report = _scan_java("JcaConstants.java")
    findings = {(item.symbol, item.scope): item for item in report.findings}

    cipher = findings[("Cipher.doFinal", "JcaConstants.encrypt")]
    assert cipher.algorithm == "aes"
    assert cipher.usage is UsageType.SYMMETRIC_ENCRYPTION
    assert cipher.operation.value == "encrypt"

    signature = findings[("Signature.getInstance", "JcaConstants.sign")]
    assert signature.algorithm == "rsa"
    assert any(
        parameter.name == "provider" and parameter.value == "BC"
        for parameter in signature.parameters
    )


def test_wildcard_import_does_not_override_a_project_local_class() -> None:
    report = _scan_java("WildcardShadow.java")
    assert report.findings == []


def test_high_frequency_jca_and_bc_rules_have_semantics() -> None:
    jca = _scan_java("JavaHighFrequencyPositive.java")
    findings = {(item.symbol, item.scope): item for item in jca.findings}

    keygen = findings[("KeyGenerator.getInstance", "JavaHighFrequencyPositive.use")]
    assert keygen.algorithm == "aes"
    assert keygen.usage is UsageType.KEY_GENERATION

    generated = findings[("KeyGenerator.generateKey", "JavaHighFrequencyPositive.use")]
    assert generated.algorithm == "aes"
    assert generated.operation.value == "key_generation"

    secret = findings[("SecretKeySpec.<init>", "JavaHighFrequencyPositive.use")]
    assert secret.algorithm == "aes"
    assert secret.operation.value == "configuration"

    context = findings[("SSLContext.getInstance", "JavaHighFrequencyPositive.use")]
    assert context.usage is UsageType.PROTOCOL
    assert any(
        parameter.name == "protocol" and parameter.value == "TLSv1.3"
        for parameter in context.parameters
    )

    bc = _scan_java("JavaHighFrequencyBcPositive.java", "provider")
    bc_findings = {(item.symbol, item.scope): item for item in bc.findings}
    sm2 = bc_findings[("SM2Engine.processBlock", "JavaHighFrequencyBcPositive.use")]
    assert sm2.algorithm == "sm2"
    assert sm2.usage is UsageType.PUBLIC_KEY_ENCRYPTION
    assert sm2.operation.value == "encrypt"
    sm2_init = bc_findings[("SM2Engine.init", "JavaHighFrequencyBcPositive.use")]
    assert any(
        parameter.name == "direction" and parameter.value == "encrypt"
        for parameter in sm2_init.parameters
    )

    gcm = bc_findings[("GCMBlockCipher.processBlock", "JavaHighFrequencyBcPositive.use")]
    assert gcm.usage is UsageType.AEAD
    assert gcm.operation.value == "encrypt"

    ed25519 = bc_findings[("Ed25519Signer.generateSignature", "JavaHighFrequencyBcPositive.use")]
    assert ed25519.algorithm == "ed25519"
    assert ed25519.operation.value == "sign"

    oaep = bc_findings[("OAEPEncoding.<init>", "JavaHighFrequencyBcPositive.use")]
    assert any(
        parameter.name == "padding" and parameter.value == "oaep" for parameter in oaep.parameters
    )


def _by_rule(report: DetectionReport, rule_id: str) -> list[Finding]:
    return [item for item in report.findings if item.rule_id == rule_id]


def test_provider_and_bouncy_castle_rules_are_layered_and_tested() -> None:
    report = _scan_java("ProviderPositive.java", "provider")
    high_frequency = _scan_java("JavaHighFrequencyBcPositive.java", "provider")
    assert report.files_parsed == 1
    assert high_frequency.files_parsed == 1
    provider_rules = {
        rule.rule_id
        for pack in build_builtin_registry().packs
        for rule in pack.rules
        if rule.rule_id.startswith("crypto.api.java.provider.")
        or rule.rule_id.startswith("crypto.api.java.bouncycastle.")
    }
    assert len(provider_rules) == 21
    observed = {
        item.rule_id
        for item in (*report.findings, *high_frequency.findings)
        if item.rule_id.startswith("crypto.api.java.provider.")
        or item.rule_id.startswith("crypto.api.java.bouncycastle.")
    }
    assert provider_rules == observed
    assert {
        item.rule_id for item in report.findings if item.rule_id.startswith("crypto.api.java.jca.")
    } == {
        "crypto.api.java.jca.signature.get_instance",
        "crypto.api.java.jca.cipher.get_instance",
        "crypto.api.java.jca.message_digest.get_instance",
    }

    registration = _by_rule(report, "crypto.api.java.provider.security_add_provider")[0]
    assert registration.algorithm == "not_applicable"
    assert registration.usage is UsageType.UNKNOWN
    assert registration.operation is OperationType.CONFIGURATION
    provider_parameter = next(
        parameter for parameter in registration.parameters if parameter.name == "provider"
    )
    assert provider_parameter.value == "BC"
    assert "不证明" in " ".join(registration.limitations)

    provider_object = _by_rule(report, "crypto.api.java.bouncycastle.provider.constructor")[0]
    assert provider_object.algorithm == "not_applicable"
    assert any(
        parameter.name == "provider" and parameter.value == "BC"
        for parameter in provider_object.parameters
    )

    sm2_get = next(item for item in report.findings if item.symbol == "Signature.getInstance")
    assert sm2_get.algorithm == "sm2"
    assert any(
        parameter.name == "provider" and parameter.value == "BC" for parameter in sm2_get.parameters
    )

    sm4_get = next(item for item in report.findings if item.symbol == "Cipher.getInstance")
    assert sm4_get.algorithm == "sm4"

    signature = _by_rule(report, "crypto.api.java.bouncycastle.sm2_signer.generate_signature")[0]
    assert signature.algorithm == "sm2"
    assert signature.usage is UsageType.DIGITAL_SIGNATURE
    assert signature.operation is OperationType.SIGN

    digest = _by_rule(report, "crypto.api.java.bouncycastle.sm3_digest.do_final")[0]
    assert digest.algorithm == "sm3"
    assert digest.operation is OperationType.HASH

    sm4_engine = _by_rule(report, "crypto.api.java.bouncycastle.sm4_engine.constructor")[0]
    assert sm4_engine.algorithm == "sm4"


def test_provider_rules_do_not_match_project_local_classes() -> None:
    report = _scan_java("ProviderNegative.java", "provider")
    assert report.files_parsed == 1
    assert report.findings == []


def test_provider_boundary_keeps_custom_and_dynamic_provider_unknown() -> None:
    report = _scan_java("ProviderBoundary.java", "provider")
    registrations = [
        item
        for item in report.findings
        if item.rule_id == "crypto.api.java.provider.security_add_provider"
    ]
    assert len(registrations) == 2
    custom = next(
        item
        for item in registrations
        if any(
            parameter.name == "provider" and parameter.unknown_reason
            for parameter in item.parameters
        )
    )
    assert "provider" in custom.unknown_fields

    lookup = _by_rule(report, "crypto.api.java.provider.security_get_provider")[0]
    assert "provider" in lookup.unknown_fields

    dynamic = next(
        item
        for item in report.findings
        if item.symbol == "Signature.getInstance"
        and item.scope == "ProviderBoundary.dynamicProvider"
    )
    assert "provider" in dynamic.unknown_fields

    alias = next(
        item
        for item in report.findings
        if item.symbol == "Signature.getInstance" and item.scope == "ProviderBoundary.aliasProvider"
    )
    assert any(
        parameter.name == "provider" and parameter.value == "BC" for parameter in alias.parameters
    )
