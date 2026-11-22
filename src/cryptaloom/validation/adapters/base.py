"""Adapter interface shared by command tools and in-process libraries."""

from __future__ import annotations

from dataclasses import dataclass, field

from cryptaloom.core.enums import ValidationStatus
from cryptaloom.validation.models import (
    CommandRecord,
    NetworkTarget,
    ToolCapability,
    ValidationAdapterId,
    ValidationCheck,
    ValidationInput,
    ValidationTarget,
    ValidationTestType,
)
from cryptaloom.validation.templates import FunctionalTestTemplate


@dataclass(frozen=True, slots=True)
class AdapterRequest:
    template: FunctionalTestTemplate
    target: ValidationTarget
    input: ValidationInput
    network_target: NetworkTarget | None = None


@dataclass(frozen=True, slots=True)
class AdapterOutcome:
    adapter_id: ValidationAdapterId
    status: ValidationStatus
    capability: ToolCapability
    checks: tuple[ValidationCheck, ...] = ()
    commands: tuple[CommandRecord, ...] = ()
    result_summary: str = ""
    error: str | None = None
    limitations: tuple[str, ...] = ()
    log_digest: str | None = None
    covered_cases: tuple[str, ...] | None = None
    extra: dict[str, str] = field(default_factory=dict)


class ValidationAdapter:
    adapter_id: ValidationAdapterId
    capability: ToolCapability

    def run(self, request: AdapterRequest) -> AdapterOutcome:  # pragma: no cover - interface
        raise NotImplementedError

    def unsupported(self, reason: str) -> AdapterOutcome:
        return AdapterOutcome(
            adapter_id=self.adapter_id,
            status=ValidationStatus.NOT_APPLICABLE,
            capability=self.capability,
            result_summary=reason,
            limitations=(reason,),
        )

    def test_supported(self, test_type: ValidationTestType) -> bool:
        return test_type in self.capability.supported_tests
