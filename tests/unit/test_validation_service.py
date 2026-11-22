"""Evidence rules: passing a functional test never implies migration completion."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.core.errors import ConfigurationError
from cryptaloom.services.validation import ValidationService
from cryptaloom.validation.adapters.base import AdapterOutcome
from cryptaloom.validation.adapters.runner import digest_text
from cryptaloom.validation.models import (
    ScanAssetRef,
    ScanComparison,
    ScanMigrationPair,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationCheck,
    ValidationScope,
    ValidationTarget,
    ValidationTaskView,
    ValidationTestType,
)

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def _task(
    *,
    test_type: ValidationTestType = ValidationTestType.SIGNATURE,
    target_asset: str = "a_rsa",
    family: str = "ml-dsa",
) -> ValidationTaskView:
    return ValidationTaskView(
        validation_task_id="vtask_test",
        plan_task_id="task_test",
        asset_id=target_asset,
        plan_target="pqc",
        plan_task_kind="candidate_review",
        template_id="signature-roundtrip-v1",
        test_type=test_type,
        target=ValidationTarget(
            asset_id=target_asset,
            source_algorithm="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            target_family=family,
            parameter_set="ML-DSA-65",
        ),
        status=ValidationStatus.NOT_STARTED,
        evidence_status=ValidationStatus.NOT_STARTED,
        run_count=0,
        scope=ValidationScope(covered_cases=("one",)),
    )


def _capability() -> ToolCapability:
    return ToolCapability(
        adapter_id=ValidationAdapterId.OPENSSL,
        display_name="OpenSSL",
        executable="/fake/openssl",
        version="3.5.0",
        status=ToolStatus.AVAILABLE,
        signature_algorithms=("ML-DSA-65",),
        supported_tests=(ValidationTestType.SIGNATURE, ValidationTestType.PROTOCOL_HANDSHAKE),
        detected_at=NOW,
    )


def _passed_outcome() -> AdapterOutcome:
    return AdapterOutcome(
        adapter_id=ValidationAdapterId.OPENSSL,
        status=ValidationStatus.PASSED,
        capability=_capability(),
        checks=(
            ValidationCheck(
                check_id="key_generated",
                description="key generated",
                passed=True,
                observed="key exists",
            ),
            ValidationCheck(
                check_id="signature_verified",
                description="signature verified",
                passed=True,
                observed="verify ok",
            ),
        ),
        result_summary="passed in recorded environment",
        log_digest=digest_text("log"),
    )


def _comparison(*, complete: bool = True, target: str = "b_mldsa") -> ScanComparison:
    source = ScanAssetRef(
        asset_id="a_rsa",
        algorithm_id="rsa",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        paths=("src/sign.py",),
    )
    target_ref = ScanAssetRef(
        asset_id=target,
        algorithm_id="ml-dsa",
        usage_type=UsageType.DIGITAL_SIGNATURE,
        paths=("src/sign.py",),
    )
    return ScanComparison(
        before_scan_id="scan_before",
        after_scan_id="scan_after",
        before_status="completed",
        after_status="completed" if complete else "partial",
        migrated=(
            ScanMigrationPair(source=source, target=target_ref, shared_paths=("src/sign.py",)),
        ),
        coverage_complete=complete,
        computed_at=NOW,
    )


def _service() -> ValidationService:
    return object.__new__(ValidationService)


def test_passed_test_with_complete_scan_and_migrated_target_is_passed() -> None:
    task = _task()
    outcome = _passed_outcome()
    comparison = _comparison()
    assert _service()._evidence_status(task, outcome, comparison) is ValidationStatus.PASSED


def test_passed_test_without_comparison_is_partial() -> None:
    task = _task()
    assert _service()._evidence_status(task, _passed_outcome(), None) is ValidationStatus.PARTIAL


def test_passed_test_with_incomplete_scan_is_partial() -> None:
    task = _task()
    assert (
        _service()._evidence_status(task, _passed_outcome(), _comparison(complete=False))
        is ValidationStatus.PARTIAL
    )


def test_passed_test_with_target_still_remaining_is_partial() -> None:
    task = _task()
    comparison = _comparison()
    comparison = comparison.model_copy(
        update={
            "remaining": (
                ScanAssetRef(
                    asset_id="a_rsa",
                    algorithm_id="rsa",
                    usage_type=UsageType.DIGITAL_SIGNATURE,
                    paths=("src/sign.py",),
                ),
            )
        }
    )
    assert (
        _service()._evidence_status(task, _passed_outcome(), comparison) is ValidationStatus.PARTIAL
    )


def test_handshake_pass_is_only_partial_even_with_migrated_target() -> None:
    task = _task(test_type=ValidationTestType.PROTOCOL_HANDSHAKE, family="tls")
    assert (
        _service()._evidence_status(task, _passed_outcome(), _comparison())
        is ValidationStatus.PARTIAL
    )


def test_failed_adapters_remain_failed_and_not_applicable_stays_not_applicable() -> None:
    task = _task()
    failed = AdapterOutcome(
        adapter_id=ValidationAdapterId.OPENSSL,
        status=ValidationStatus.FAILED,
        capability=_capability(),
        checks=(
            ValidationCheck(
                check_id="failed",
                description="fail",
                passed=False,
                observed="command failed",
            ),
        ),
        result_summary="failed",
        error="command failed",
        log_digest=digest_text("failed"),
    )
    assert _service()._evidence_status(task, failed, _comparison()) is ValidationStatus.FAILED
    unavailable = AdapterOutcome(
        adapter_id=ValidationAdapterId.GMSSL,
        status=ValidationStatus.NOT_APPLICABLE,
        capability=_capability(),
        result_summary="tool missing",
        limitations=("tool missing",),
    )
    assert _service()._evidence_status(task, unavailable, None) is ValidationStatus.NOT_APPLICABLE


def test_network_target_requires_explicit_host_and_authorization() -> None:
    task = _task(test_type=ValidationTestType.PROTOCOL_HANDSHAKE, family="tls")
    service = _service()
    assert (
        service._network_target(
            task,
            network_authorized=False,
            host="example.com",
            port=443,
            server_name=None,
        )
        is None
    )
    authorized = service._network_target(
        task,
        network_authorized=True,
        host="example.com",
        port=443,
        server_name="example.com",
    )
    assert authorized is not None
    assert authorized.host == "example.com"
    with pytest.raises(ConfigurationError):
        service._network_target(
            task,
            network_authorized=True,
            host=None,
            port=443,
            server_name=None,
        )
