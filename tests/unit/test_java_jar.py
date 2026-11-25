from __future__ import annotations

import json
import stat
import warnings
import zipfile
from pathlib import Path

import pytest

from cryptaloom.cli.main import main
from cryptaloom.core.enums import ConfidenceLevel, EvidenceType, FindingStatus
from cryptaloom.inventory.jar import JarScanLimits, analyze_jar
from cryptaloom.rules.registry import build_builtin_registry

FIXTURE = (
    Path(__file__).parents[1] / "fixtures" / "detection" / "java" / "jar" / "cryptaloom-jca.jar"
)


def _class_bytes(entry: str = "com/example/cryptaloom/jarfixture/JcaDynamic.class") -> bytes:
    with zipfile.ZipFile(FIXTURE) as archive:
        return archive.read(entry)


def _write_jar(path: Path, entries: list[tuple[str, bytes]]) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return path


def test_fixture_metadata_and_bytecode_findings_stay_separate_from_ast() -> None:
    analysis = analyze_jar(FIXTURE, build_builtin_registry())

    assert analysis.errors == []
    assert analysis.class_parse_failures == 0
    assert analysis.parse_coverage == 1.0
    assert analysis.metadata.class_count == 5
    assert analysis.metadata.module_name == "com.example.cryptaloom.jarfixture"
    assert analysis.metadata.manifest["Implementation-Title"] == "CryptaLoom Java Bytecode Fixture"
    assert analysis.metadata.maven_coordinates == (
        {
            "groupId": "com.example",
            "artifactId": "cryptaloom-jca-fixture",
            "version": "1.0.0",
        },
    )
    assert "org.bouncycastle.crypto.signers" in analysis.metadata.packages

    findings = {
        finding.rule_id: finding
        for finding in analysis.findings
        if finding.scope != "com.example.cryptaloom.jarfixture.JcaDynamic.create"
    }
    signature = findings["crypto.api.java.jca.signature.get_instance"]
    assert signature.algorithm == "rsa"
    assert signature.scope == "com.example.cryptaloom.jarfixture.JcaPositive.sign"
    assert findings["crypto.api.java.jca.signature.sign"].operation.value == "sign"
    cipher = findings["crypto.api.java.jca.cipher.do_final"]
    assert cipher.algorithm == "aes"
    assert cipher.operation.value == "encrypt"
    assert findings["crypto.api.java.jca.message_digest.digest"].algorithm == "sha256"
    assert findings["crypto.api.java.jca.mac.do_final"].algorithm == "hmac-sha256"
    assert findings["crypto.api.java.jca.key_agreement.generate_secret"].algorithm == "ecdh"
    assert findings["crypto.api.java.jca.key_pair_generator.generate_key_pair"].algorithm == "ec"
    assert findings["crypto.api.java.bouncycastle.sm2_signer.generate_signature"].library == (
        "java.bouncycastle"
    )

    dynamic = findings["crypto.api.java.jca.signature.get_instance"]
    assert dynamic.algorithm == "rsa"  # there is one positive literal in the fixture
    dynamic_only = [
        finding
        for finding in analysis.findings
        if finding.scope == "com.example.cryptaloom.jarfixture.JcaDynamic.create"
    ]
    assert dynamic_only
    assert all(finding.algorithm == "unknown" for finding in dynamic_only)

    assert not any(
        (finding.scope or "").startswith("com.example.cryptaloom.jarfixture.CustomSignature")
        for finding in analysis.findings
    )
    assert all(finding.evidence_type is EvidenceType.BYTECODE_CALL for finding in analysis.findings)
    assert all(EvidenceType.AST_CALL not in finding.evidence_types for finding in analysis.findings)
    assert all(finding.confidence_level is ConfidenceLevel.C1 for finding in analysis.findings)
    assert all(finding.finding_status is FindingStatus.CANDIDATE for finding in analysis.findings)
    assert "not-a-real-key-store" not in str(analysis.metadata)


def test_zip_slip_duplicate_symlink_and_oversized_entries_are_rejected(tmp_path: Path) -> None:
    valid = _class_bytes()
    unsafe = _write_jar(tmp_path / "unsafe.jar", [("../evil.class", valid)])
    unsafe_result = analyze_jar(unsafe)
    assert any("unsafe archive path" in warning for warning in unsafe_result.warnings)
    assert unsafe_result.findings == []

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        duplicate = _write_jar(
            tmp_path / "duplicate.jar",
            [("Dup.class", valid), ("Dup.class", valid)],
        )
    assert caught
    duplicate_result = analyze_jar(duplicate)
    assert any("duplicate archive entry" in warning for warning in duplicate_result.warnings)
    assert duplicate_result.metadata.class_count == 1

    with zipfile.ZipFile(tmp_path / "symlink.jar", "w") as archive:
        info = zipfile.ZipInfo("Link.class")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, valid)
        archive.writestr("Real.class", valid)
    symlink_result = analyze_jar(tmp_path / "symlink.jar")
    assert any("symlink archive entry" in warning for warning in symlink_result.warnings)
    assert symlink_result.metadata.class_count == 1


def test_zip_bomb_archive_and_class_limits(tmp_path: Path) -> None:
    bomb = _write_jar(tmp_path / "bomb.jar", [("big.bin", b"0" * 2_000_000)])
    bomb_result = analyze_jar(bomb, limits=JarScanLimits(max_total_uncompressed=1024 * 1024))
    assert bomb_result.errors
    assert "compression ratio" in bomb_result.errors[0]
    assert bomb_result.findings == []

    small_archive = analyze_jar(FIXTURE, limits=JarScanLimits(max_archive_bytes=100))
    assert small_archive.errors
    assert small_archive.metadata.class_count == 0

    too_many = analyze_jar(FIXTURE, limits=JarScanLimits(max_entries=2))
    assert too_many.errors
    assert "entries" in too_many.errors[0]

    class_cap = analyze_jar(FIXTURE, limits=JarScanLimits(max_class_bytes=64))
    assert class_cap.class_parse_failures == class_cap.metadata.class_count
    assert class_cap.classes_parsed == 0
    assert class_cap.findings == []


def test_invalid_class_is_reported_without_aborting_other_entries(tmp_path: Path) -> None:
    valid = _class_bytes()
    mixed = _write_jar(
        tmp_path / "mixed.jar",
        [("Bad.class", b"not a class file"), ("Good.class", valid)],
    )
    result = analyze_jar(mixed)
    assert result.class_parse_failures == 1
    assert result.classes_parsed == 1
    assert any("Bad.class" in error for error in result.errors)
    assert result.findings


def test_non_archive_and_missing_file_are_errors(tmp_path: Path) -> None:
    text = tmp_path / "not-a.jar"
    text.write_text("not a zip", encoding="utf-8")
    result = analyze_jar(text)
    assert result.errors
    assert "not a readable ZIP/JAR" in result.errors[0]

    missing = analyze_jar(tmp_path / "missing.jar")
    assert missing.errors
    assert "cannot stat archive" in missing.errors[0]


def test_class_parse_failure_keeps_class_count_for_coverage(tmp_path: Path) -> None:
    result = analyze_jar(_write_jar(tmp_path / "bad.jar", [("Bad.class", b"\xca\xfe")]))
    assert result.metadata.class_count == 1
    assert result.classes_parsed == 0
    assert result.parse_coverage == 0.0


def test_cli_jar_inspect_emits_json_and_nonzero_on_bad_archive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["jar", "inspect", str(FIXTURE), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["metadata"]["module_name"] == "com.example.cryptaloom.jarfixture"
    assert payload["classes_parsed"] == 5
    assert payload["bytecode_calls"] == 24
    assert any(item["evidence_type"] == "BYTECODE_CALL" for item in payload["findings"])

    bad = tmp_path / "bad.jar"
    bad.write_text("not a zip", encoding="utf-8")
    assert main(["jar", "inspect", str(bad), "--json"]) == 1
    assert "not a readable ZIP/JAR" in capsys.readouterr().out


def test_manifest_continuation_and_maven_properties_are_parsed(tmp_path: Path) -> None:
    manifest = (
        "Manifest-Version: 1.0\n"
        "Implementation-Title: A very long \n"
        " title that continues\n"
        "Implementation-Version: 9.1\n\n"
        "Name: per-entry\n"
        "Implementation-Title: ignored\n"
    )
    jar = _write_jar(
        tmp_path / "meta.jar",
        [
            ("META-INF/MANIFEST.MF", manifest.encode()),
            (
                "META-INF/maven/g/a/pom.properties",
                b"groupId=g\nartifactId=a\nversion=1.0\n",
            ),
        ],
    )
    result = analyze_jar(jar)
    assert result.metadata.manifest["Implementation-Title"] == ("A very long title that continues")
    assert result.metadata.manifest["Implementation-Version"] == "9.1"
    assert "per-entry" not in result.metadata.manifest
    assert result.metadata.maven_coordinates[0]["artifactId"] == "a"
