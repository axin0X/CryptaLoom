"""Dual-target assessment and migration-plan orchestration (v0.8).

CryptaLoom compares PQC and Guomi recommendations side by side, constructs a
human-reviewable task DAG, stores immutable plan snapshots with human decisions
and renders a route report plus impact graph. It never edits production code or
configuration automatically.
"""

from __future__ import annotations

from cryptaloom.migration.comparison import DualComparisonEngine
from cryptaloom.migration.loader import (
    BUILTIN_MIGRATION_PACK,
    MigrationRulePackError,
    load_migration_pack,
    parse_migration_pack,
)
from cryptaloom.migration.models import (
    AssetComparison,
    DecisionOutcome,
    DecisionUpdateResponse,
    DualAssetAssessment,
    DualProjectAssessment,
    DualProjectAssessmentPage,
    MigrationPlan,
    MigrationPlanPage,
    MigrationPlanView,
    MigrationRulePack,
    PlanDecision,
    PlanStatus,
    PlanTask,
    TaskStatus,
)
from cryptaloom.migration.planner import MigrationPlanner

__all__ = [
    "BUILTIN_MIGRATION_PACK",
    "AssetComparison",
    "DecisionOutcome",
    "DecisionUpdateResponse",
    "DualAssetAssessment",
    "DualComparisonEngine",
    "DualProjectAssessment",
    "DualProjectAssessmentPage",
    "MigrationPlan",
    "MigrationPlanPage",
    "MigrationPlanView",
    "MigrationPlanner",
    "MigrationRulePack",
    "MigrationRulePackError",
    "PlanDecision",
    "PlanStatus",
    "PlanTask",
    "TaskStatus",
    "load_migration_pack",
    "parse_migration_pack",
]
