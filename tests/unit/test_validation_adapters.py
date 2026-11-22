"""Adapters must refuse unsupported or missing tools, not run a fake test."""

from __future__ import annotations

from datetime import UTC, datetime

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.validation.adapters.base import AdapterRequest
from cryptaloom.validation.adapters.gmssl import GmSSLAdapter
from cryptaloom.validation.adapters.liboqs import LiboqsAdapter
from cryptaloom.validation.adapters.openssl import OpenSSLAdapter
from cryptaloom.validation.adapters.runner import digest_bytes
from cryptaloom.validation.models import (
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationInput,
    ValidationTarget,
)
from cryptaloom.validation.templates import KEM_TEMPLATE, SIGNATURE_TEMPLATE

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def _capability(
    adapter_id: ValidationAdapterId,
    *,
    status: ToolStatus = ToolStatus.AVAILABLE,
    signature: tuple[str, ...] = (),
    kem: tuple[str, ...] = (),
    supported: tuple = (),
) -> ToolCapability:
    return ToolCapability(
        adapter_id=adapter_id,
        display_name=adapter_id.value,
        executable="/fake/tool" if status is ToolStatus.AVAILABLE else None,
        version="test-1" if status is ToolStatus.AVAILABLE else None,
        status=status,
        signature_algorithms=signature,
        kem_algorithms=kem,
        supported_tests=supported,
        detected_at=NOW,
    )


def _request(*, family: str, parameter_set: str, template=SIGNATURE_TEMPLATE) -> AdapterRequest:
    return AdapterRequest(
        template=template,
        target=ValidationTarget(
            asset_id="ast_test",
            source_algorithm="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            target_family=family,
            parameter_set=parameter_set,
        ),
        input=ValidationInput(
            input_revision=template.input_revision,
            message_digest=digest_bytes(template.message),
            message_length=len(template.message),
        ),
    )


def test_missing_tool_returns_not_applicable_without_commands() -> None:
    capability = _capability(ValidationAdapterId.GMSSL, status=ToolStatus.MISSING)
    outcome = GmSSLAdapter(capability).run(_request(family="sm2", parameter_set="SM2"))
    assert outcome.status is ValidationStatus.NOT_APPLICABLE
    assert outcome.commands == ()
    assert outcome.limitations


def test_openssl_refuses_algorithm_not_detected() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        signature=("RSA",),
        supported=(SIGNATURE_TEMPLATE.test_type,),
    )
    adapter = OpenSSLAdapter(capability)
    outcome = adapter.run(_request(family="ml-dsa", parameter_set="ML-DSA-65"))
    assert outcome.status is ValidationStatus.NOT_APPLICABLE
    assert outcome.commands == ()
    assert "未检测到签名算法" in outcome.result_summary


def test_liboqs_refuses_non_kem_or_missing_mechanism() -> None:
    capability = _capability(
        ValidationAdapterId.LIBOQS,
        kem=("ML-KEM-768",),
        supported=(KEM_TEMPLATE.test_type,),
    )
    adapter = LiboqsAdapter(capability)
    signature = adapter.run(
        _request(family="ml-dsa", parameter_set="ML-DSA-65", template=SIGNATURE_TEMPLATE)
    )
    assert signature.status is ValidationStatus.NOT_APPLICABLE
    assert "只覆盖 KEM" in signature.result_summary
    missing_mechanism = adapter.run(
        _request(family="ml-kem", parameter_set="ML-KEM-1024", template=KEM_TEMPLATE)
    )
    assert missing_mechanism.status is ValidationStatus.NOT_APPLICABLE
    assert "未提供 KEM 机制" in missing_mechanism.result_summary
