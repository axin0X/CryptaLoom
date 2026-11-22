"""Validation domain contracts: templates, tool gates and evidence shape."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.validation.models import (
    CommandOutcome,
    CommandRecord,
    NetworkTarget,
    ScanAssetRef,
    ScanMigrationPair,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationScope,
    ValidationTestType,
)
from cryptaloom.validation.templates import (
    ENCRYPTION_TEMPLATE,
    HANDSHAKE_TEMPLATE,
    KEM_TEMPLATE,
    SIGNATURE_TEMPLATE,
    target_family,
    template_for,
)

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def test_template_selection_covers_signature_encryption_kem_and_handshake() -> None:
    signature = template_for(
        task_kind="candidate_review",
        usage=UsageType.DIGITAL_SIGNATURE,
        candidate_families=("ml-dsa", "sm2"),
    )
    assert signature is SIGNATURE_TEMPLATE
    assert signature.supports("ml-dsa")
    assert signature.test_type is ValidationTestType.SIGNATURE
    assert signature.input_revision == "signature-message-v1"

    encryption = template_for(
        task_kind="candidate_review",
        usage=UsageType.PUBLIC_KEY_ENCRYPTION,
        candidate_families=("sm2",),
    )
    assert encryption is ENCRYPTION_TEMPLATE
    assert encryption.test_type is ValidationTestType.ENCRYPTION

    kem = template_for(
        task_kind="candidate_review",
        usage=UsageType.KEY_ENCAPSULATION,
        candidate_families=("ml-kem",),
    )
    assert kem is KEM_TEMPLATE
    assert kem.test_type is ValidationTestType.KEM

    handshake = template_for(
        task_kind="protocol_proof",
        usage=UsageType.PROTOCOL,
        candidate_families=(),
    )
    assert handshake is HANDSHAKE_TEMPLATE

    assert (
        template_for(
            task_kind="design",
            usage=UsageType.DIGITAL_SIGNATURE,
            candidate_families=("ml-dsa",),
        )
        is None
    )
    assert (
        template_for(
            task_kind="candidate_review",
            usage=UsageType.SYMMETRIC_ENCRYPTION,
            candidate_families=("ml-dsa",),
        )
        is None
    )


def test_template_scope_interpolates_parameter_set_and_discloses_non_coverage() -> None:
    scope = SIGNATURE_TEMPLATE.scope("ml-dsa", "ML-DSA-65")
    assert "ml-dsa/ML-DSA-65 签名生成" in scope.covered_cases
    assert scope.not_covered
    assert scope.system_security_claimed is False
    assert "不是全系统安全结论" in scope.statement
    assert (
        target_family(
            template=SIGNATURE_TEMPLATE,
            candidate_families=("SM2", "ML-DSA"),
        )
        == "ml-dsa"
    )


def test_network_target_is_only_constructed_with_explicit_authorization() -> None:
    target = NetworkTarget(host="127.0.0.1", port=443, server_name="localhost")
    assert target.authorization is True
    with pytest.raises(ValidationError, match="bare host"):
        NetworkTarget(host="https://example.com", port=443)
    with pytest.raises(ValidationError, match="bare host"):
        NetworkTarget(host="example.com/path", port=443)
    with pytest.raises(ValidationError):
        NetworkTarget(host="example.com", port=0)


def test_tool_capability_gates_unsupported_or_missing_tools() -> None:
    available = ToolCapability(
        adapter_id=ValidationAdapterId.OPENSSL,
        display_name="OpenSSL",
        executable="/usr/bin/openssl",
        version="OpenSSL 3.5.0",
        status=ToolStatus.AVAILABLE,
        signature_algorithms=("RSA",),
        supported_tests=(ValidationTestType.SIGNATURE,),
        detected_at=NOW,
    )
    assert available.status is ToolStatus.AVAILABLE

    missing = ToolCapability(
        adapter_id=ValidationAdapterId.GMSSL,
        display_name="GmSSL",
        status=ToolStatus.MISSING,
        limitations=("not installed",),
        detected_at=NOW,
    )
    assert missing.version is None

    with pytest.raises(ValidationError, match="cannot advertise supported tests"):
        ToolCapability(
            adapter_id=ValidationAdapterId.GMSSL,
            display_name="GmSSL",
            status=ToolStatus.MISSING,
            supported_tests=(ValidationTestType.SIGNATURE,),
            detected_at=NOW,
        )
    with pytest.raises(ValidationError, match="must record its detected version"):
        ToolCapability(
            adapter_id=ValidationAdapterId.OPENSSL,
            display_name="OpenSSL",
            status=ToolStatus.AVAILABLE,
            detected_at=NOW,
        )
    with pytest.raises(ValidationError, match="cannot carry an executable path"):
        ToolCapability(
            adapter_id=ValidationAdapterId.OPENSSL,
            display_name="OpenSSL",
            executable="/usr/bin/openssl",
            status=ToolStatus.MISSING,
            detected_at=NOW,
        )


def test_command_record_timeout_and_digest_contract() -> None:
    record = CommandRecord(
        purpose="probe",
        argv=("openssl", "version"),
        exit_code=0,
        expected_exit_code=0,
        outcome=CommandOutcome.SUCCESS,
        stdout_digest="sha256:" + "0" * 64,
    )
    assert record.timed_out is False
    with pytest.raises(ValidationError, match="requires timed_out"):
        CommandRecord(
            purpose="probe",
            argv=("openssl", "version"),
            outcome=CommandOutcome.TIMEOUT,
            timed_out=False,
        )
    with pytest.raises(ValidationError, match="sha256"):
        CommandRecord(
            purpose="probe",
            argv=("openssl", "version"),
            outcome=CommandOutcome.SUCCESS,
            stdout_digest="not-a-digest",
        )


def test_migration_pair_requires_different_algorithm_at_shared_path() -> None:
    source = ScanAssetRef(
        asset_id="a_rsa",
        algorithm_id="rsa",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        paths=("src/sign.py",),
    )
    target = ScanAssetRef(
        asset_id="b_mldsa",
        algorithm_id="ml-dsa",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        paths=("src/sign.py",),
    )
    pair = ScanMigrationPair(
        source=source,
        target=target,
        shared_paths=("src/sign.py",),
    )
    assert pair.source.asset_id != pair.target.asset_id
    with pytest.raises(ValidationError, match="different asset ids"):
        ScanMigrationPair(source=source, target=source, shared_paths=("src/sign.py",))
    with pytest.raises(ValidationError, match="must change the algorithm"):
        ScanMigrationPair(
            source=source,
            target=ScanAssetRef(
                asset_id="b_rsa",
                algorithm_id="rsa",
                usage_type=UsageType.DIGITAL_SIGNATURE,
                paths=("src/sign.py",),
            ),
            shared_paths=("src/sign.py",),
        )
    with pytest.raises(ValidationError, match="must exist in the source"):
        ScanMigrationPair(source=source, target=target, shared_paths=("src/other.py",))


def test_validation_scope_cannot_claim_system_security() -> None:
    scope = ValidationScope(
        covered_cases=("one fixed case",),
        not_covered=("all other environments",),
    )
    assert scope.system_security_claimed is False
    assert ValidationStatus.NOT_APPLICABLE.value == "not_applicable"
    assert {item.value for item in ValidationStatus} == {
        "not_started",
        "running",
        "passed",
        "failed",
        "partial",
        "not_applicable",
    }
