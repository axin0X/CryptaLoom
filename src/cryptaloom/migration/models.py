"""Read-only dual-target assessment and migration-plan contracts.

The planner is deliberately an *orchestration* layer. It embeds the two
independent PQC and Guomi assessments unchanged, records why they differ and
organises human decisions into a DAG. It never merges verdict vocabularies,
never selects a parameter set, never turns a mixed construction into a safety
claim and never edits code or configuration.

``MigrationPlan`` is an immutable snapshot once stored. Human decisions live in
``migration_plan_decisions`` and are joined to the snapshot for display; a plan
version can therefore be audited later without silently changing its tasks.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from cryptaloom.core.enums import PolicyProfile, UsageType
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import (
    AwareDatetime,
    CryptoAsset,
    DomainModel,
    StandardReference,
)
from cryptaloom.policies.guomi import GuomiAssessment
from cryptaloom.policies.pqc import PQCAssessment

ShortText = Annotated[str, Field(min_length=1, max_length=500)]
PlanVersion = Annotated[int, Field(ge=1, le=1_000_000)]
ContextScope = Literal["default", "provided", "not_selected"]


class ComparisonOutcome(StrEnum):
    """How two independent recommendations relate for one asset."""

    COMPLEMENTARY = "complementary"
    ALTERNATIVE = "alternative"
    HYBRID_REVIEW = "hybrid_review"
    SINGLE_TARGET = "single_target"
    ALREADY_MULTI_TARGET = "already_multi_target"
    NO_ACTION = "no_action"
    UNKNOWN = "unknown"


class DifferenceDimension(StrEnum):
    CANDIDATE = "candidate"
    INTERFACE = "interface"
    CERTIFICATE = "certificate"
    PROTOCOL = "protocol"
    KEY_MANAGEMENT = "key_management"
    DATA_FORMAT = "data_format"
    DEPLOYMENT = "deployment"


class ConflictKind(StrEnum):
    EXCLUSIVE_CANDIDATES = "exclusive_candidates"
    HYBRID_PROOF_REQUIRED = "hybrid_proof_required"
    DUAL_CERTIFICATE_CHAIN = "dual_certificate_chain"
    DEPLOYMENT_PROTOCOL_MISMATCH = "deployment_protocol_mismatch"
    UNKNOWN_CONTEXT = "unknown_context"


class ConflictSeverity(StrEnum):
    BLOCKING = "blocking"
    REVIEW = "review"


class MixedSchemePattern(StrEnum):
    HYBRID_KEY_ESTABLISHMENT = "hybrid_key_establishment"
    PARALLEL_SIGNATURES = "parallel_signatures"
    DUAL_CERTIFICATE_CHAINS = "dual_certificate_chains"


class TaskTarget(StrEnum):
    PQC = "pqc"
    GUOMI = "guomi"
    SHARED = "shared"


class TaskPhase(StrEnum):
    CONTEXT = "context"
    REVIEW = "review"
    DESIGN = "design"
    HANDOFF = "handoff"


class TaskKind(StrEnum):
    SHARED_PREREQUISITE = "shared_prerequisite"
    CANDIDATE_REVIEW = "candidate_review"
    CONFLICT_GATE = "conflict_gate"
    PROTOCOL_PROOF = "protocol_proof"
    DESIGN = "design"
    HANDOFF = "handoff"
    COMBINED_REVIEW = "combined_review"


class TaskStatus(StrEnum):
    NOT_STARTED = "not_started"
    BLOCKED = "blocked"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    NOT_APPLICABLE = "not_applicable"


class DecisionOutcome(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class BlockerKind(StrEnum):
    UNKNOWN_FACT = "unknown_fact"
    CONFLICT = "conflict"
    PROTOCOL_PROOF = "protocol_proof"
    MANUAL_DECISION = "manual_decision"


class BlockerResolvedBy(StrEnum):
    """How a stored evidence blocker was cleared.

    ``VALIDATION_RUN`` references an existing passed validation run; ``MANUAL``
    is an explicit human statement with a note. Neither means the migration is
    complete, and neither clears a ``manual_decision`` blocker.
    """

    VALIDATION_RUN = "validation_run"
    MANUAL = "manual"


class PlanStatus(StrEnum):
    NEEDS_DECISION = "needs_decision"
    DECISION_IN_PROGRESS = "decision_in_progress"
    DECISIONS_RECORDED = "decisions_recorded"
    BLOCKED_BY_EVIDENCE = "blocked_by_evidence"


class TargetCandidateSummary(DomainModel):
    model_config = ConfigDict(frozen=True)

    algorithm_id: ShortText
    parameter_sets: tuple[ShortText, ...] = ()
    role: ShortText | None = None


class TargetOption(DomainModel):
    """One profile's own result, preserved without translation into the other."""

    model_config = ConfigDict(frozen=True)

    target: Literal["pqc", "guomi"]
    assessment_id: ShortText
    verdict: ShortText
    exposure: ShortText
    candidates: tuple[TargetCandidateSummary, ...] = ()
    unknowns: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_target(self) -> Self:
        if self.target == "pqc" and self.role_present():
            raise ValueError("PQC options cannot carry a Guomi role")
        return self

    def role_present(self) -> bool:
        return any(candidate.role is not None for candidate in self.candidates)


class AssessmentDifference(DomainModel):
    """A visible difference, not a recommendation to merge the profiles."""

    model_config = ConfigDict(frozen=True)

    dimension: DifferenceDimension
    pqc_summary: tuple[ShortText, ...] = ()
    guomi_summary: tuple[ShortText, ...] = ()
    shared: tuple[ShortText, ...] = ()
    difference: ShortText


class SharedPrerequisite(DomainModel):
    model_config = ConfigDict(frozen=True)

    prerequisite_id: ShortText
    description: ShortText
    dimensions: tuple[DifferenceDimension, ...] = Field(min_length=1)
    pqc_rule_ids: tuple[ShortText, ...] = ()
    guomi_rule_ids: tuple[ShortText, ...] = ()


class PlanConflict(DomainModel):
    model_config = ConfigDict(frozen=True)

    conflict_id: ShortText
    kind: ConflictKind
    severity: ConflictSeverity
    description: ShortText
    pqc_rule_ids: tuple[ShortText, ...] = ()
    guomi_rule_ids: tuple[ShortText, ...] = ()
    resolution: ShortText


class MixedSchemeAnalysis(DomainModel):
    """Analysis of a construction that is never automatically presumed safe.

    The model deliberately has no ``is_safe`` or ``may_enable`` field. The only
    permitted outcome is a joint protocol review: the cited standards define
    primitives and profiles, not the security of this particular combiner.
    """

    model_config = ConfigDict(frozen=True)

    scheme_id: ShortText
    pattern: MixedSchemePattern
    asset_id: ShortText
    status: Literal["review_required"] = "review_required"
    pqc_algorithm_ids: tuple[ShortText, ...] = Field(min_length=1)
    guomi_algorithm_ids: tuple[ShortText, ...] = Field(min_length=1)
    protocol_basis: tuple[StandardReference, ...] = Field(min_length=1)
    required_security_evidence: tuple[ShortText, ...] = Field(min_length=1)
    protocol_requirements: tuple[ShortText, ...] = Field(min_length=1)
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    automatic_activation: Literal[False] = False
    safe_to_enable: Literal[False] = False


class AssetComparison(DomainModel):
    """A side-by-side result plus explicit cross-target orchestration facts."""

    model_config = ConfigDict(frozen=True)

    comparison_id: ShortText
    asset_id: ShortText
    profile: Literal["pqc+guomi"] = "pqc+guomi"
    outcome: ComparisonOutcome
    options: tuple[TargetOption, ...] = Field(min_length=2, max_length=2)
    differences: tuple[AssessmentDifference, ...] = Field(min_length=1)
    shared_prerequisites: tuple[SharedPrerequisite, ...] = ()
    conflicts: tuple[PlanConflict, ...] = ()
    unknowns: tuple[ShortText, ...] = ()
    mixed_schemes: tuple[MixedSchemeAnalysis, ...] = ()
    requires_manual_decision: Literal[True] = True
    rationale: tuple[ShortText, ...] = Field(min_length=1)
    limitations: tuple[ShortText, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_side_by_side(self) -> Self:
        targets = [option.target for option in self.options]
        if sorted(targets) != ["guomi", "pqc"]:
            raise ValueError("a dual comparison must contain one PQC and one Guomi option")
        dimensions = [item.dimension for item in self.differences]
        if len(set(dimensions)) != len(dimensions):
            raise ValueError("comparison difference dimensions must be unique")
        if set(dimensions) != set(DifferenceDimension):
            raise ValueError("comparison must state every difference dimension explicitly")
        if len({item.conflict_id for item in self.conflicts}) != len(self.conflicts):
            raise ValueError("conflict ids must be unique within an asset comparison")
        if len({item.prerequisite_id for item in self.shared_prerequisites}) != len(
            self.shared_prerequisites
        ):
            raise ValueError("shared prerequisite ids must be unique within an asset comparison")
        return self


class DualAssetAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    dual_id: ShortText
    asset_id: ShortText
    asset: CryptoAsset
    profile: PolicyProfile
    pqc: PQCAssessment | None = None
    guomi: GuomiAssessment | None = None
    comparison: AssetComparison | None = None
    limitations: tuple[ShortText, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_profile_shape(self) -> Self:
        if self.asset.asset_id != self.asset_id:
            raise ValueError("embedded asset does not match asset id")
        if self.pqc is not None and self.pqc.asset_id != self.asset_id:
            raise ValueError("embedded PQC assessment belongs to another asset")
        if self.guomi is not None and self.guomi.asset_id != self.asset_id:
            raise ValueError("embedded Guomi assessment belongs to another asset")
        if self.profile is PolicyProfile.PQC:
            if self.pqc is None or self.guomi is not None or self.comparison is not None:
                raise ValueError("pqc profile requires only the PQC assessment")
        elif self.profile is PolicyProfile.GUOMI:
            if self.guomi is None or self.pqc is not None or self.comparison is not None:
                raise ValueError("guomi profile requires only the Guomi assessment")
        else:
            if self.pqc is None or self.guomi is None or self.comparison is None:
                raise ValueError("pqc+guomi requires both assessments and a comparison")
        return self


class DualProjectAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: PolicyProfile
    status: Literal["evaluated"] = "evaluated"
    pqc_rule_pack_id: ShortText | None = None
    pqc_rule_pack_version: ShortText | None = None
    guomi_rule_pack_id: ShortText | None = None
    guomi_rule_pack_version: ShortText | None = None
    pqc_context_scope: ContextScope = "not_selected"
    guomi_context_scope: ContextScope = "not_selected"
    total: int = Field(ge=0)
    items: tuple[DualAssetAssessment, ...]
    outcome_counts: dict[str, int] = Field(default_factory=dict)
    conflict_counts: dict[str, int] = Field(default_factory=dict)
    mixed_scheme_count: int = Field(default=0, ge=0)
    compliance_claimed: Literal[False] = False
    limitation: ShortText

    @model_validator(mode="after")
    def _check_project(self) -> Self:
        if self.total != len(self.items):
            raise ValueError("dual project total does not match the number of items")
        asset_ids = [item.asset_id for item in self.items]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("dual project assessment contains duplicate assets")
        if any(item.profile is not self.profile for item in self.items):
            raise ValueError("dual project items must share the requested profile")
        if self.profile is PolicyProfile.PQC:
            if self.pqc_rule_pack_id is None or self.guomi_rule_pack_id is not None:
                raise ValueError("pqc project assessment must expose only PQC pack metadata")
        elif self.profile is PolicyProfile.GUOMI:
            if self.guomi_rule_pack_id is None or self.pqc_rule_pack_id is not None:
                raise ValueError("guomi project assessment must expose only Guomi pack metadata")
        else:
            if self.pqc_rule_pack_id is None or self.guomi_rule_pack_id is None:
                raise ValueError("combined assessment must expose both rule pack identities")
        if sum(self.outcome_counts.values()) != (
            self.total if self.profile is PolicyProfile.PQC_AND_GUOMI else 0
        ):
            raise ValueError("dual outcome counts must sum to the comparable asset total")
        if sum(self.conflict_counts.values()) != sum(
            len(item.comparison.conflicts) for item in self.items if item.comparison is not None
        ):
            raise ValueError("dual conflict counts do not match embedded conflicts")
        return self


class DualProjectAssessmentPage(DomainModel):
    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: PolicyProfile
    status: Literal["evaluated"] = "evaluated"
    pqc_rule_pack_id: ShortText | None = None
    pqc_rule_pack_version: ShortText | None = None
    guomi_rule_pack_id: ShortText | None = None
    guomi_rule_pack_version: ShortText | None = None
    pqc_context_scope: ContextScope = "not_selected"
    guomi_context_scope: ContextScope = "not_selected"
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: tuple[DualAssetAssessment, ...]
    outcome_counts: dict[str, int] = Field(default_factory=dict)
    conflict_counts: dict[str, int] = Field(default_factory=dict)
    mixed_scheme_count: int = Field(default=0, ge=0)
    compliance_claimed: Literal[False] = False
    limitation: ShortText

    @model_validator(mode="after")
    def _check_page(self) -> Self:
        if self.returned != len(self.items):
            raise ValueError("dual page returned count does not match item count")
        if self.total < self.returned:
            raise ValueError("dual page total cannot be smaller than returned count")
        return self


class MixedSchemeRule(DomainModel):
    """A curated rule that permits analysis but never an automatic safety claim."""

    scheme_id: ShortText
    pattern: MixedSchemePattern
    usages: tuple[UsageType, ...] = Field(min_length=1)
    pqc_algorithms: tuple[ShortText, ...] = Field(min_length=1)
    guomi_algorithms: tuple[ShortText, ...] = Field(min_length=1)
    references: tuple[StandardReference, ...] = Field(min_length=1)
    required_security_evidence: tuple[ShortText, ...] = Field(min_length=1)
    protocol_requirements: tuple[ShortText, ...] = Field(min_length=1)
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    enabled: bool = True


class MigrationRulePack(DomainModel):
    rule_pack_id: ShortText
    rule_pack_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    min_engine_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    profile: Literal["pqc+guomi"]
    description: ShortText
    mixed_schemes: tuple[MixedSchemeRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique(self) -> Self:
        scheme_ids = [item.scheme_id for item in self.mixed_schemes]
        if len(set(scheme_ids)) != len(scheme_ids):
            raise ValueError("mixed scheme ids must be unique")
        return self


class TaskTrace(DomainModel):
    model_config = ConfigDict(frozen=True)

    profile: Literal["pqc", "guomi"]
    assessment_id: ShortText
    rule_id: ShortText
    rule_version: int = Field(ge=1)
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    candidate_ids: tuple[ShortText, ...] = ()


class PlanTaskSource(DomainModel):
    model_config = ConfigDict(frozen=True)

    asset_id: ShortText
    algorithm_id: ShortText
    usage_type: UsageType
    component_id: ShortText | None = None
    library_id: ShortText | None = None
    protocol_id: ShortText | None = None
    traces: tuple[TaskTrace, ...] = Field(min_length=1)
    impacted_components: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_traces(self) -> Self:
        identities = [
            (trace.profile, trace.assessment_id, trace.rule_id, trace.rule_pack_version)
            for trace in self.traces
        ]
        if len(set(identities)) != len(identities):
            raise ValueError("task source traces must be unique")
        return self


class TaskBlocker(DomainModel):
    model_config = ConfigDict(frozen=True)

    blocker_id: ShortText
    kind: BlockerKind
    description: ShortText
    rule_ids: tuple[ShortText, ...] = ()
    required_evidence: tuple[ShortText, ...] = ()


class PlanTask(DomainModel):
    model_config = ConfigDict(frozen=True)

    task_id: ShortText
    plan_version: PlanVersion
    asset_id: ShortText
    target: TaskTarget
    phase: TaskPhase
    kind: TaskKind
    title: ShortText
    description: ShortText
    source: PlanTaskSource
    depends_on: tuple[ShortText, ...] = ()
    blockers: tuple[TaskBlocker, ...] = ()
    requires_manual_decision: Literal[True] = True

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        if self.source.asset_id != self.asset_id:
            raise ValueError("task source asset does not match task asset")
        if self.target is not TaskTarget.SHARED:
            expected = self.target.value
            if any(trace.profile != expected for trace in self.source.traces):
                raise ValueError("targeted task can only trace the matching profile")
        if self.target is TaskTarget.SHARED and len(self.source.traces) < 2:
            raise ValueError("shared task must trace both profiles")
        if self.task_id in self.depends_on:
            raise ValueError("task cannot depend on itself")
        return self


class TaskDependencyEdge(DomainModel):
    model_config = ConfigDict(frozen=True)

    edge_id: ShortText
    source_task_id: ShortText
    target_task_id: ShortText
    relation: Literal["depends_on"] = "depends_on"


class ImpactNode(DomainModel):
    model_config = ConfigDict(frozen=True)

    node_id: ShortText
    kind: Literal["asset", "component", "library", "protocol", "source", "task"]
    label: ShortText
    asset_id: ShortText | None = None
    task_id: ShortText | None = None
    target: Literal["pqc", "guomi", "shared"] | None = None


class ImpactEdge(DomainModel):
    model_config = ConfigDict(frozen=True)

    edge_id: ShortText
    source_id: ShortText
    target_id: ShortText
    relation: Literal["affects", "has_task"]


class ImpactGraph(DomainModel):
    model_config = ConfigDict(frozen=True)

    nodes: tuple[ImpactNode, ...]
    edges: tuple[ImpactEdge, ...]
    truncated: bool = False
    asset_count: int = Field(ge=0)
    component_count: int = Field(ge=0)
    limitation: ShortText

    @model_validator(mode="after")
    def _check_edges(self) -> Self:
        node_ids = {node.node_id for node in self.nodes}
        if any(
            edge.source_id not in node_ids or edge.target_id not in node_ids for edge in self.edges
        ):
            raise ValueError("impact graph edge references a missing node")
        if len(node_ids) != len(self.nodes):
            raise ValueError("impact graph node ids must be unique")
        return self


class PlanSummary(DomainModel):
    model_config = ConfigDict(frozen=True)

    assets_total: int = Field(ge=0)
    comparable_assets: int = Field(ge=0)
    actionable_assets: int = Field(ge=0)
    tasks_total: int = Field(ge=0)
    tasks_by_target: dict[str, int] = Field(default_factory=dict)
    tasks_by_phase: dict[str, int] = Field(default_factory=dict)
    conflicts_blocking: int = Field(ge=0)
    conflicts_review: int = Field(ge=0)
    unknown_assets: int = Field(ge=0)
    mixed_schemes: int = Field(ge=0)
    impact_components: int = Field(ge=0)
    decisions_accepted: int = Field(default=0, ge=0)
    decisions_rejected: int = Field(default=0, ge=0)


class PlanDecision(DomainModel):
    """A human decision, not an automatic execution result."""

    model_config = ConfigDict(frozen=True)

    decision_id: ShortText
    project_id: ShortText
    plan_id: ShortText
    plan_version: PlanVersion
    task_id: ShortText
    decision: DecisionOutcome
    reason: Annotated[str, Field(min_length=3, max_length=1000)]
    owner: Annotated[str, Field(min_length=1, max_length=120)]
    status: TaskStatus
    decided_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _check_decision(self) -> Self:
        if self.decision_id != stable_id(
            "dec", self.project_id, str(self.plan_version), self.task_id
        ):
            raise ValueError("decision id does not match project, plan version and task")
        if self.plan_id != stable_id("mplan", self.project_id, str(self.plan_version)):
            raise ValueError("decision plan id does not match project and plan version")
        if self.updated_at < self.decided_at:
            raise ValueError("decision updated_at cannot predate decided_at")
        if self.decision is DecisionOutcome.ACCEPTED and self.status is TaskStatus.NOT_APPLICABLE:
            raise ValueError("accepted task cannot be not_applicable")
        if (
            self.decision is DecisionOutcome.REJECTED
            and self.status is not TaskStatus.NOT_APPLICABLE
        ):
            raise ValueError("rejected task must be not_applicable; rejection is not progress")
        return self


class BlockerClosure(DomainModel):
    """A stored statement that one evidence blocker has been cleared.

    Stored separately from the immutable plan snapshot. A closure never
    clears ``manual_decision`` blockers and never asserts migration completion.
    """

    model_config = ConfigDict(frozen=True)

    closure_id: ShortText
    project_id: ShortText
    plan_id: ShortText
    plan_version: PlanVersion
    task_id: ShortText
    blocker_id: ShortText
    resolved_by: BlockerResolvedBy
    run_id: ShortText | None = None
    run_digest: ShortText | None = None
    run_status: ShortText | None = None
    note: Annotated[str, Field(min_length=10, max_length=1000)]
    owner: Annotated[str, Field(min_length=1, max_length=120)]
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _check_closure(self) -> Self:
        if self.closure_id != stable_id(
            "bclose", self.project_id, str(self.plan_version), self.task_id, self.blocker_id
        ):
            raise ValueError("closure id does not match project, plan version, task and blocker")
        if self.plan_id != stable_id("mplan", self.project_id, str(self.plan_version)):
            raise ValueError("closure plan id does not match project and plan version")
        if self.resolved_by is BlockerResolvedBy.VALIDATION_RUN and self.run_id is None:
            raise ValueError("a validation-run closure requires run_id")
        if self.resolved_by is BlockerResolvedBy.MANUAL and self.run_id is not None:
            raise ValueError("a manual closure must not claim a validation run")
        if self.updated_at < self.created_at:
            raise ValueError("closure updated_at cannot predate created_at")
        return self


class TaskDecisionState(DomainModel):
    model_config = ConfigDict(frozen=True)

    task_id: ShortText
    decision: PlanDecision | None = None
    effective_status: TaskStatus
    unmet_dependencies: tuple[ShortText, ...] = ()
    rejected_ancestors: tuple[ShortText, ...] = ()
    active_blockers: tuple[TaskBlocker, ...] = ()
    resolved_blockers: tuple[TaskBlocker, ...] = ()
    blocker_closures: tuple[BlockerClosure, ...] = ()

    @model_validator(mode="after")
    def _check_state(self) -> Self:
        if self.decision is not None and self.decision.task_id != self.task_id:
            raise ValueError("decision belongs to another task")
        if (
            self.effective_status is not TaskStatus.NOT_APPLICABLE
            and self.decision is not None
            and self.decision.decision is DecisionOutcome.REJECTED
        ):
            raise ValueError("a rejected task cannot remain active")
        return self


class MigrationPlan(DomainModel):
    """Immutable plan snapshot; decisions are stored separately and joined."""

    model_config = ConfigDict(frozen=True)

    plan_id: ShortText
    project_id: ShortText
    plan_version: PlanVersion
    profile: PolicyProfile
    status: Literal["needs_decision"] = "needs_decision"
    migration_rule_pack_id: ShortText
    migration_rule_pack_version: ShortText
    pqc_context_scope: ContextScope = "not_selected"
    guomi_context_scope: ContextScope = "not_selected"
    generated_at: AwareDatetime
    input_digest: ShortText
    assessment: DualProjectAssessment
    tasks: tuple[PlanTask, ...]
    edges: tuple[TaskDependencyEdge, ...]
    topological_order: tuple[ShortText, ...]
    impact_graph: ImpactGraph
    summary: PlanSummary
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    decisions: tuple[PlanDecision, ...] = ()

    @model_validator(mode="after")
    def _check_plan(self) -> Self:
        if self.plan_id != stable_id("mplan", self.project_id, str(self.plan_version)):
            raise ValueError("plan id does not match project and plan version")
        if self.assessment.project_id != self.project_id:
            raise ValueError("plan assessment belongs to another project")
        if self.profile is not self.assessment.profile:
            raise ValueError("plan profile must match its assessment profile")
        if self.generated_at.tzinfo is None:
            raise ValueError("plan generated_at must be timezone-aware")
        task_ids = [task.task_id for task in self.tasks]
        if len(set(task_ids)) != len(task_ids):
            raise ValueError("plan task ids must be unique")
        task_set = set(task_ids)
        if set(self.topological_order) != task_set or len(self.topological_order) != len(task_ids):
            raise ValueError("topological order must contain every task exactly once")
        if any(
            task.plan_version != self.plan_version
            or task.asset_id not in {item.asset_id for item in self.assessment.items}
            for task in self.tasks
        ):
            raise ValueError("plan task version or asset does not belong to this plan")
        edges = {(edge.source_task_id, edge.target_task_id) for edge in self.edges}
        declared = {
            (dependency, task.task_id) for task in self.tasks for dependency in task.depends_on
        }
        if edges != declared:
            raise ValueError("DAG edges must exactly mirror task dependencies")
        for task in self.tasks:
            missing = set(task.depends_on) - task_set
            if missing:
                raise ValueError(
                    f"task {task.task_id!r} depends on unknown tasks: {sorted(missing)}"
                )
        positions = {task_id: index for index, task_id in enumerate(self.topological_order)}
        for task in self.tasks:
            if any(
                positions[dependency] >= positions[task.task_id] for dependency in task.depends_on
            ):
                raise ValueError("topological order violates task dependencies")
        impact_node_ids = {node.task_id for node in self.impact_graph.nodes if node.task_id}
        if not self.impact_graph.truncated and impact_node_ids != task_set:
            raise ValueError("untruncated impact graph must contain every task exactly once")
        if self.impact_graph.truncated and not impact_node_ids.issubset(task_set):
            raise ValueError("impact graph references a task outside the plan")
        if sum(self.summary.tasks_by_target.values()) != self.summary.tasks_total:
            raise ValueError("plan task target counts must sum to task total")
        if self.summary.tasks_total != len(self.tasks):
            raise ValueError("plan summary task total does not match tasks")
        return self

    @property
    def computed_input_digest(self) -> str:
        payload = self.model_dump(
            mode="json",
            exclude={"input_digest", "generated_at", "status", "decisions"},
        )
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


class MigrationPlanPage(DomainModel):
    model_config = ConfigDict(frozen=True)

    plan_id: ShortText
    project_id: ShortText
    plan_version: PlanVersion
    profile: PolicyProfile
    plan_status: PlanStatus
    generated_at: AwareDatetime
    input_digest: ShortText
    migration_rule_pack_id: ShortText
    migration_rule_pack_version: ShortText
    pqc_rule_pack_id: ShortText | None = None
    pqc_rule_pack_version: ShortText | None = None
    guomi_rule_pack_id: ShortText | None = None
    guomi_rule_pack_version: ShortText | None = None
    pqc_context_scope: ContextScope = "not_selected"
    guomi_context_scope: ContextScope = "not_selected"
    summary: PlanSummary
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: tuple[PlanTask, ...]
    task_states: tuple[TaskDecisionState, ...]
    decisions: tuple[PlanDecision, ...] = ()
    blockers_open: int = Field(default=0, ge=0)
    blockers_closed: int = Field(default=0, ge=0)
    limitations: tuple[ShortText, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_page(self) -> Self:
        if self.returned != len(self.items):
            raise ValueError("plan page returned count does not match item count")
        if self.total < self.returned:
            raise ValueError("plan page total cannot be smaller than returned count")
        if {state.task_id for state in self.task_states} != {task.task_id for task in self.items}:
            raise ValueError("plan page task states must match returned tasks")
        if sum(self.summary.tasks_by_target.values()) != self.summary.tasks_total:
            raise ValueError("plan page target counts must sum to task total")
        return self


class MigrationPlanView(DomainModel):
    """Full plan plus decisions and computed task states, used by reports."""

    model_config = ConfigDict(frozen=True)

    plan: MigrationPlan
    plan_status: PlanStatus
    task_states: tuple[TaskDecisionState, ...]
    decisions: tuple[PlanDecision, ...]

    @model_validator(mode="after")
    def _check_view(self) -> Self:
        if {state.task_id for state in self.task_states} != {
            task.task_id for task in self.plan.tasks
        }:
            raise ValueError("plan view states must cover every task")
        if {decision.decision_id for decision in self.decisions} != {
            decision.decision_id for decision in self.plan.decisions
        }:
            raise ValueError("plan view decisions must match the plan")
        return self


class DecisionUpdateResponse(DomainModel):
    model_config = ConfigDict(frozen=True)

    decision: PlanDecision
    task_state: TaskDecisionState
    plan_status: PlanStatus


class BatchDecisionResponse(DomainModel):
    """Result of recording the same decision for several plan tasks."""

    model_config = ConfigDict(frozen=True)

    applied: int = Field(ge=1)
    decisions_total: int = Field(ge=0)
    plan_status: PlanStatus


class BlockerUpdateResponse(DomainModel):
    """Result of closing or reopening one evidence blocker."""

    model_config = ConfigDict(frozen=True)

    closure: BlockerClosure | None = None
    task_state: TaskDecisionState
    plan_status: PlanStatus


__all__ = [
    "AssessmentDifference",
    "AssetComparison",
    "BatchDecisionResponse",
    "BlockerClosure",
    "BlockerKind",
    "BlockerResolvedBy",
    "BlockerUpdateResponse",
    "ComparisonOutcome",
    "ConflictKind",
    "ConflictSeverity",
    "ContextScope",
    "DecisionOutcome",
    "DecisionUpdateResponse",
    "DifferenceDimension",
    "DualAssetAssessment",
    "DualProjectAssessment",
    "DualProjectAssessmentPage",
    "ImpactEdge",
    "ImpactGraph",
    "ImpactNode",
    "MigrationPlan",
    "MigrationPlanPage",
    "MigrationPlanView",
    "MigrationRulePack",
    "MixedSchemeAnalysis",
    "MixedSchemePattern",
    "MixedSchemeRule",
    "PlanConflict",
    "PlanDecision",
    "PlanStatus",
    "PlanSummary",
    "PlanTask",
    "PlanTaskSource",
    "SharedPrerequisite",
    "TargetCandidateSummary",
    "TargetOption",
    "TaskBlocker",
    "TaskDecisionState",
    "TaskDependencyEdge",
    "TaskKind",
    "TaskPhase",
    "TaskStatus",
    "TaskTarget",
    "TaskTrace",
    "UsageType",
]
