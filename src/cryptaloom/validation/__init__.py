"""Validation layer (v0.9).

Public surface for validation tasks, external tool adapters, scan comparison
and evidence-backed migration status. A passing test is always scoped to the
recorded environment and the explicit test cases; it is never a whole-system
security claim.
"""

from __future__ import annotations

from cryptaloom.core.enums import ValidationStatus
from cryptaloom.validation.models import (
    CommandOutcome,
    CommandRecord,
    NetworkTarget,
    ScanAssetRef,
    ScanComparison,
    ScanMigrationPair,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationCheck,
    ValidationEnvironment,
    ValidationInput,
    ValidationPlanSummary,
    ValidationPlanView,
    ValidationReport,
    ValidationRunRecord,
    ValidationScope,
    ValidationTarget,
    ValidationTaskDetail,
    ValidationTaskView,
    ValidationTestType,
)

__all__ = [
    "CommandOutcome",
    "CommandRecord",
    "NetworkTarget",
    "ScanAssetRef",
    "ScanComparison",
    "ScanMigrationPair",
    "ToolCapability",
    "ToolStatus",
    "ValidationAdapterId",
    "ValidationCheck",
    "ValidationEnvironment",
    "ValidationInput",
    "ValidationPlanSummary",
    "ValidationPlanView",
    "ValidationReport",
    "ValidationRunRecord",
    "ValidationScope",
    "ValidationStatus",
    "ValidationTarget",
    "ValidationTaskDetail",
    "ValidationTaskView",
    "ValidationTestType",
]
