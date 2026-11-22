"""Live OpenSSL functional test, skipped when the local build lacks ML-DSA.

This is an environment-dependent integration test; it does not imply that every
machine has the same capability. The recorded test result remains scoped to the
detected OpenSSL version.
"""

from __future__ import annotations

import pytest

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.validation.adapters.base import AdapterRequest
from cryptaloom.validation.adapters.openssl import OpenSSLAdapter
from cryptaloom.validation.adapters.runner import digest_bytes
from cryptaloom.validation.models import (
    CommandOutcome,
    ToolStatus,
    ValidationAdapterId,
    ValidationInput,
    ValidationTarget,
)
from cryptaloom.validation.templates import SIGNATURE_TEMPLATE
from cryptaloom.validation.tools import ToolDetector


def test_live_openssl_ml_dsa_signature_roundtrip() -> None:
    capability = ToolDetector().get(ValidationAdapterId.OPENSSL)
    if capability.status is not ToolStatus.AVAILABLE:
        pytest.skip("OpenSSL is not available in this environment")
    if "ML-DSA-65" not in capability.signature_algorithms:
        pytest.skip("OpenSSL build does not advertise ML-DSA-65")
    request = AdapterRequest(
        template=SIGNATURE_TEMPLATE,
        target=ValidationTarget(
            asset_id="ast_live",
            source_algorithm="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            target_family="ml-dsa",
            parameter_set="ML-DSA-65",
        ),
        input=ValidationInput(
            input_revision=SIGNATURE_TEMPLATE.input_revision,
            message_digest=digest_bytes(SIGNATURE_TEMPLATE.message),
            message_length=len(SIGNATURE_TEMPLATE.message),
        ),
    )
    outcome = OpenSSLAdapter(capability).run(request)
    assert outcome.status is ValidationStatus.PASSED, outcome.error
    assert len(outcome.checks) == 5
    assert all(check.passed for check in outcome.checks)
    assert all(
        command.outcome in {CommandOutcome.SUCCESS, CommandOutcome.EXPECTED_FAILURE}
        for command in outcome.commands
    )
    assert any(command.outcome is CommandOutcome.EXPECTED_FAILURE for command in outcome.commands)
    assert outcome.log_digest is not None
    assert outcome.log_digest.startswith("sha256:")
