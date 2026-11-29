"""Domain model for the CryptaLoom asset inventory.

This module is the field-level contract: it defines the types, defaults and
invariants the rest of the code builds on. It defines *data contracts only*:
no scanning, no persistence and no policy evaluation lives here. The models
exist so that the layers (discovery, inventory, policies, reporting) share one
vocabulary and so that the evidence/status invariants can be enforced and
tested.

Design rules:

* evidence strength (:class:`ConfidenceLevel`), finding status
  (:class:`FindingStatus`) and review workflow (:class:`ReviewStatus`) are
  three independent axes;
* no model stores raw secrets or raw source snippets - evidence stores a
  normalised digest instead;
* every cross-field rule raises ``ValueError`` so Pydantic surfaces it as a
  validation error at construction time.
"""

from __future__ import annotations

import platform as _platform
import re
from datetime import datetime
from pathlib import PurePosixPath
from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from cryptaloom.core.enums import (
    ArgumentKind,
    ConfidenceLevel,
    DependencyKind,
    EvidenceType,
    FindingStatus,
    GraphNodeKind,
    GraphRelation,
    MatchKind,
    OperationType,
    PolicyProfile,
    ReviewStatus,
    RuleType,
    ScanStatus,
    SourceLanguage,
    UsageType,
    ValidationStatus,
)
from cryptaloom.core.hashing import DIGEST_PREFIX, is_digest

__all__ = [
    "AlgorithmDefinition",
    "ApiDefinition",
    "Component",
    "CryptoAsset",
    "Evidence",
    "ExtractedParameter",
    "Finding",
    "GraphEdge",
    "GraphNode",
    "LibraryDefinition",
    "LibraryDependency",
    "MigrationAssessment",
    "MigrationRecommendation",
    "PlatformInfo",
    "Project",
    "ProtocolEndpoint",
    "RuleDefinition",
    "RulePack",
    "RuleSemantic",
    "RuleTests",
    "ScanConfig",
    "ScanRun",
    "ScanScope",
    "SemanticEvidence",
    "SourceLocation",
    "StandardReference",
    "ValidationRun",
]

_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError("timestamp must be timezone-aware (store UTC)")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(_require_timezone)]
Identifier = Annotated[str, Field(min_length=1, max_length=128)]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]
Digest = Annotated[str, Field(pattern=rf"^{DIGEST_PREFIX}[0-9a-f]{{64}}$")]


def _validate_relative_posix_path(value: str) -> str:
    """Reject absolute paths and parent references in stored locations.

    Stored locations are always root-relative and POSIX-style so a report can
    be compared across Windows and Linux. Raw absolute
    paths belong in the project record, not in findings.
    """
    if not value:
        raise ValueError("path must not be empty")
    if value.startswith(("/", "\\")) or _DRIVE_PREFIX.match(value):
        raise ValueError(f"path must be relative to the project root, got {value!r}")
    parts = PurePosixPath(value.replace("\\", "/")).parts
    if ".." in parts:
        raise ValueError(f"path must not contain '..', got {value!r}")
    return value


RelativePath = Annotated[str, AfterValidator(_validate_relative_posix_path)]


class DomainModel(BaseModel):
    """Base model: rejects unknown fields and strips surrounding whitespace."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class PlatformInfo(DomainModel):
    """Host information captured with a scan."""

    system: ShortText
    release: ShortText
    machine: ShortText
    python_version: ShortText

    @classmethod
    def current(cls) -> Self:
        return cls(
            system=_platform.system() or "unknown",
            release=_platform.release() or "unknown",
            machine=_platform.machine() or "unknown",
            python_version=_platform.python_version(),
        )

    @property
    def is_windows(self) -> bool:
        return self.system.lower() == "windows"

    @property
    def is_posix(self) -> bool:
        return not self.is_windows


class ScanConfig(DomainModel):
    """User-controlled scan scope and safety limits.

    ``workers`` controls the file-analysis process count. When a project has
    a compilation database and libclang is available, it also caps the
    cross-translation-unit parse pool (the libclang stage is capped at four
    processes because ASTs are memory-heavy). ``0`` means "decide at run time":
    the file stage uses up to eight CPUs for a large enough project, while the
    libclang stage stays serial below 32 selected translation units. ``1``
    forces both stages onto the in-process path, the documented deterministic
    mode.
    """

    excluded_dirs: tuple[str, ...] = ()
    enabled_languages: tuple[SourceLanguage, ...] = ()
    analyzers: dict[str, bool] = Field(default_factory=dict)
    max_file_size_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    max_depth: int = Field(default=64, ge=1)
    workers: int = Field(default=0, ge=0, le=64)
    follow_symlinks: bool = False
    #: Honour ``.gitignore`` files found inside the project root. On by default
    #: because generated and vendored code is the main source of noise in a
    #: static scan; turning it off must be a deliberate choice.
    respect_gitignore: bool = True


class Project(DomainModel):
    """A scanned code base.

    ``root_path`` is stored as an absolute path because that is what the user
    authorised. Everything recorded about findings is relative to it.
    """

    project_id: Identifier
    name: ShortText
    root_path: ShortText
    created_at: AwareDatetime
    updated_at: AwareDatetime
    scan_config: ScanConfig = Field(default_factory=ScanConfig)
    platform_info: PlatformInfo | None = None
    #: Demo/test project created by a fixture runner. The UI must show this
    #: instead of letting sample data look like a user's real project.
    is_fixture: bool = False
    #: Which asset aggregation identity produced ``crypto_assets``. Rows
    #: migrated from an older schema carry 0, so the first read rebuilds them
    #: from findings instead of serving ids computed with the old key.
    asset_identity_version: int = Field(default=2, ge=0)

    @model_validator(mode="after")
    def _check_timestamps(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at must not be earlier than created_at")
        return self


class ScanScope(DomainModel):
    """What a scan actually covered, not what it was asked to cover (§7.2)."""

    scanned_paths: tuple[str, ...] = ()
    excluded_paths: tuple[str, ...] = ()
    languages: tuple[SourceLanguage, ...] = ()
    file_count: int = Field(default=0, ge=0)
    total_bytes: int | None = Field(default=None, ge=0)
    truncated: bool = Field(
        default=False, description="True when a safety limit stopped the traversal"
    )


class ScanRun(DomainModel):
    """One execution of the discovery pipeline."""

    scan_id: Identifier
    project_id: Identifier
    status: ScanStatus
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    scanner_version: ShortText
    rule_pack_versions: dict[str, str] = Field(default_factory=dict)
    worker_pid: int | None = Field(
        default=None,
        description="Process that owns this run, so recovery can tell a crash from a live worker",
    )
    scope: ScanScope | None = None
    summary: dict[str, int] = Field(default_factory=dict)
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_lifecycle(self) -> Self:
        if self.status.is_terminal and self.finished_at is None:
            raise ValueError(f"scan status {self.status.value!r} requires finished_at")
        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("finished_at must not be earlier than started_at")
        for key, value in self.summary.items():
            if value < 0:
                raise ValueError(f"summary counter {key!r} must not be negative")
        return self

    @property
    def is_terminal(self) -> bool:
        return self.status.is_terminal


class SourceLocation(DomainModel):
    """A root-relative code location (1-based line numbers)."""

    path: RelativePath
    line_start: int = Field(ge=1)
    line_end: int | None = Field(default=None, ge=1)
    symbol: str | None = None

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        if self.line_end is not None and self.line_end < self.line_start:
            raise ValueError("line_end must not be smaller than line_start")
        return self


class GraphNode(DomainModel):
    """One node in the Crypto Asset Graph.

    ``key`` is the stable natural key (a relative path, package name, symbol or
    algorithm id); ``node_id`` is derived from ``project_id`` + ``kind`` +
    ``key``. Scans of the same project therefore address the same node even if
    the graph is rebuilt.
    """

    node_id: Identifier
    project_id: Identifier
    kind: GraphNodeKind
    key: ShortText
    label: ShortText
    properties: dict[str, str | int | float | bool] = Field(default_factory=dict)
    first_seen_scan_id: Identifier
    last_seen_scan_id: Identifier


class GraphEdge(DomainModel):
    """A typed, evidence-backed relation between two graph nodes.

    Every edge carries its own provenance. A dependency manifest edge says
    "declared here"; an API edge says "this rule matched this call at this
    line". Downstream consumers must not collapse the two into "used".
    """

    edge_id: Identifier
    project_id: Identifier
    source_id: Identifier
    target_id: Identifier
    relation: GraphRelation
    evidence_type: EvidenceType
    source_uri: RelativePath
    location: SourceLocation | None = None
    rule_id: str | None = None
    limitations: tuple[str, ...] = ()
    properties: dict[str, str | int | float | bool] = Field(default_factory=dict)
    first_seen_scan_id: Identifier
    last_seen_scan_id: Identifier

    @model_validator(mode="after")
    def _check_relation_evidence(self) -> Self:
        if self.source_id == self.target_id and self.relation not in {
            GraphRelation.CALLS_FUNCTION,
            GraphRelation.PROPAGATES_CRYPTO_CONTEXT,
        }:
            raise ValueError("a graph edge must connect two different nodes")
        if self.relation is GraphRelation.CONTAINS:
            if self.evidence_type is not EvidenceType.SOURCE_TEXT:
                raise ValueError("containment is backed by the scanned path (SOURCE_TEXT)")
        elif self.relation in {GraphRelation.DEPENDS_ON, GraphRelation.LINK_HINT}:
            if self.evidence_type is not EvidenceType.DEPENDENCY_MANIFEST:
                raise ValueError("dependency and link edges must be backed by DEPENDENCY_MANIFEST")
        elif self.relation is GraphRelation.DEFINES:
            if self.evidence_type is not EvidenceType.AST_DECLARATION:
                raise ValueError("defines must be backed by a parsed declaration")
            if self.rule_id:
                raise ValueError("defines is not a rule match")
        elif self.relation is GraphRelation.CALLS_FUNCTION:
            if self.evidence_type is not EvidenceType.CALL_GRAPH:
                raise ValueError("function calls must be backed by CALL_GRAPH")
            if self.rule_id:
                raise ValueError("function calls are not a rule match")
        elif self.relation is GraphRelation.PROPAGATES_CRYPTO_CONTEXT:
            if self.evidence_type is not EvidenceType.DATA_FLOW:
                raise ValueError("crypto context propagation must be backed by DATA_FLOW")
            if self.rule_id:
                raise ValueError("crypto context propagation is not a rule match")
        elif self.relation is GraphRelation.USES_ASSET:
            if self.evidence_type is not EvidenceType.AST_CALL:
                raise ValueError("function asset use must be backed by AST_CALL")
            if self.rule_id:
                raise ValueError("uses_asset stays rule-agnostic")
        elif self.relation in {
            GraphRelation.CALLS_API,
            GraphRelation.USES_LIBRARY,
            GraphRelation.IMPLEMENTS_ALGORITHM,
        }:
            if self.evidence_type is not EvidenceType.AST_CALL:
                raise ValueError("API/algorithm edges must be backed by a parsed AST call")
            if not self.rule_id:
                raise ValueError("API/algorithm edges must name the rule that produced them")
        elif (
            self.relation is GraphRelation.PROVIDES_LIBRARY
            and self.evidence_type is not EvidenceType.DEPENDENCY_MANIFEST
        ):
            raise ValueError("library attribution must be backed by a dependency manifest")
        if self.rule_id and self.relation not in {
            GraphRelation.CALLS_API,
            GraphRelation.USES_LIBRARY,
            GraphRelation.IMPLEMENTS_ALGORITHM,
        }:
            raise ValueError("only API/algorithm edges may carry a rule_id")
        return self


class Evidence(DomainModel):
    """A single auditable observation supporting a finding.

    The raw excerpt is intentionally absent: only a normalised digest and its
    length are stored, which is enough for correlation without retaining
    secrets or proprietary source text.
    """

    evidence_id: Identifier
    evidence_type: EvidenceType
    source_uri: ShortText
    scope: ShortText
    collected_at: AwareDatetime
    scanner_version: ShortText
    excerpt_digest: Digest
    excerpt_length: int = Field(default=0, ge=0)
    location: SourceLocation | None = None
    rule_id: str | None = None
    limitations: tuple[str, ...] = ()
    redacted: bool = Field(
        default=True,
        description="Whether secret-like content was stripped before storage",
    )

    @model_validator(mode="after")
    def _check_digest(self) -> Self:
        if not is_digest(self.excerpt_digest):
            raise ValueError("excerpt_digest must be a sha256 digest")
        return self


class CryptoAsset(DomainModel):
    """A normalised cryptographic asset instance.

    An asset is *not* an algorithm name: the same algorithm used for signing
    and for key transport yields different assets because the migration
    consequences differ.
    """

    asset_id: Identifier
    algorithm_id: Identifier
    usage_type: UsageType
    operation: OperationType = OperationType.UNKNOWN
    parameters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    component_id: str | None = None
    library_id: str | None = None
    protocol_id: str | None = None
    project_id: str | None = None
    source_locations: tuple[SourceLocation, ...] = ()
    confidence_level: ConfidenceLevel
    finding_status: FindingStatus
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    first_seen_scan_id: str | None = None
    last_seen_scan_id: str | None = None
    finding_count: int = Field(default=1, ge=1)
    unknown_fields: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    #: True when the asset was observed by the project's latest completed
    #: detection scan. Historical rows stay in storage so evidence and review
    #: decisions are not destroyed, but the default inventory only shows this
    #: current set.
    is_current: bool = True

    @model_validator(mode="after")
    def _check_confidence_matches_status(self) -> Self:
        allowed = self.finding_status.allowed_confidence
        if self.confidence_level not in allowed:
            allowed_values = ", ".join(sorted(level.value for level in allowed))
            raise ValueError(
                f"finding_status {self.finding_status.value!r} requires confidence "
                f"in ({allowed_values}), got {self.confidence_level.value!r}"
            )
        return self

    @property
    def is_confirmed(self) -> bool:
        """True only for statuses backed by code-level evidence."""
        return self.finding_status in {
            FindingStatus.CONFIRMED_STATIC,
            FindingStatus.CONFIGURED,
            FindingStatus.RUNTIME_OBSERVED,
            FindingStatus.TEST_VALIDATED,
        }


class ExtractedParameter(DomainModel):
    """One algorithm parameter with its provenance and uncertainty.

    The raw value of a secret-like argument is never stored. A literal that is
    too long, or a parameter explicitly marked sensitive, is represented by its
    kind and length instead. ``unknown_reason`` is mandatory whenever no value
    could be established, so "missing" and "not knowable" stay different.
    """

    name: ShortText
    value: str | int | float | bool | None = None
    kind: ArgumentKind
    expression: str | None = None
    unknown_reason: str | None = None
    sensitive: bool = False

    @model_validator(mode="after")
    def _check_value_provenance(self) -> Self:
        if self.kind in {ArgumentKind.OMITTED, ArgumentKind.UNKNOWN}:
            if self.value is not None:
                raise ValueError(f"{self.kind.value} parameters cannot carry a value")
            if not self.unknown_reason:
                raise ValueError("an unknown parameter must record why it is unknown")
        elif self.value is None and not self.unknown_reason:
            raise ValueError("a parameter without a value must record why it is unknown")
        if self.sensitive and self.expression is not None:
            raise ValueError("sensitive parameters must not retain a source expression")
        return self


class SemanticEvidence(DomainModel):
    """Separate semantic verdict, evidence strength and review state.

    Confidence is how strongly collected evidence supports the verdict. It is
    not a risk grade and not a compliance grade. ``C4`` may only be claimed by
    runtime or test evidence; a static scanner must never manufacture it.
    """

    algorithm: ShortText
    usage: UsageType
    operation: OperationType
    parameters: tuple[ExtractedParameter, ...] = ()
    basis: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    unknown_fields: tuple[str, ...] = ()
    confidence_level: ConfidenceLevel
    finding_status: FindingStatus
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    evidence_types: tuple[EvidenceType, ...]

    @model_validator(mode="after")
    def _check_evidence_contract(self) -> Self:
        if not self.evidence_types:
            raise ValueError("semantic evidence must name at least one evidence type")
        allowed = self.finding_status.allowed_confidence
        if self.confidence_level not in allowed:
            raise ValueError(
                f"finding_status {self.finding_status.value!r} cannot carry "
                f"{self.confidence_level.value!r}"
            )
        evidence = set(self.evidence_types)
        if self.confidence_level is ConfidenceLevel.C0 and evidence != {EvidenceType.SOURCE_TEXT}:
            raise ValueError("C0 evidence can only be SOURCE_TEXT")
        if self.confidence_level is ConfidenceLevel.C2 and EvidenceType.AST_CALL not in evidence:
            raise ValueError("C2 evidence must include AST_CALL")
        if self.confidence_level is ConfidenceLevel.C3 and not (
            evidence & {EvidenceType.DATA_FLOW, EvidenceType.CALL_GRAPH}
        ):
            raise ValueError("C3 evidence must include DATA_FLOW or CALL_GRAPH")
        if self.confidence_level is ConfidenceLevel.C4 and not (
            evidence & {EvidenceType.RUNTIME_TRACE, EvidenceType.TEST_RESULT}
        ):
            raise ValueError("C4 evidence must include RUNTIME_TRACE or TEST_RESULT")
        risky = bool(self.unknown_fields) or self.usage is UsageType.UNKNOWN
        if risky and self.review_status is not ReviewStatus.NEEDS_REVIEW:
            raise ValueError("an unknown semantic field requires needs_review")
        if not risky and self.review_status is ReviewStatus.NEEDS_REVIEW:
            raise ValueError("needs_review requires at least one unknown semantic field")
        return self


class Finding(DomainModel):
    """One rule match at one code location.

    A finding is evidence, not an asset. It records *what the parser saw* and
    adds a normalised operation, algorithm parameters, the semantic basis and
    explicit unknowns. Aggregating several
    findings into one :class:`CryptoAsset` remains separate work: different
    call sites may legitimately describe different operations.

    ``degraded`` marks a match that could not be backed by a parsed call - the
    source file failed to parse and only identifier text was found. A degraded
    finding is pinned to ``candidate`` / ``C0`` / ``SOURCE_TEXT`` by
    :meth:`_check_evidence_consistency` so it can never be presented as a
    confirmed API call.
    """

    finding_id: Identifier
    scan_id: Identifier
    rule_id: Identifier
    rule_pack_id: Identifier
    rule_version: int = Field(ge=1)
    language: SourceLanguage
    library: str | None = None
    symbol: ShortText
    #: Innermost parsed function/class containing the call. This is the
    #: line-shift-stable part of a call-site identity; it is optional because
    #: not every detector can derive it.
    scope: str | None = None
    algorithm: ShortText
    usage: UsageType
    operation: OperationType = OperationType.UNKNOWN
    parameters: tuple[ExtractedParameter, ...] = ()
    semantic_basis: tuple[str, ...] = ()
    unknown_fields: tuple[str, ...] = ()
    location: SourceLocation
    confidence_level: ConfidenceLevel
    finding_status: FindingStatus
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    evidence_type: EvidenceType
    evidence_types: tuple[EvidenceType, ...] = ()
    excerpt_digest: Digest
    excerpt_length: int = Field(default=0, ge=0)
    degraded: bool = False
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_evidence_consistency(self) -> Self:
        allowed = self.finding_status.allowed_confidence
        if self.confidence_level not in allowed:
            allowed_values = ", ".join(sorted(level.value for level in allowed))
            raise ValueError(
                f"finding_status {self.finding_status.value!r} requires confidence "
                f"in ({allowed_values}), got {self.confidence_level.value!r}"
            )
        if self.evidence_types and self.evidence_type not in self.evidence_types:
            raise ValueError("evidence_type must also appear in evidence_types")
        if self.degraded:
            if self.evidence_type is not EvidenceType.SOURCE_TEXT:
                raise ValueError("a degraded finding must be backed by SOURCE_TEXT evidence")
            if self.finding_status is not FindingStatus.CANDIDATE:
                raise ValueError("a degraded finding can only be a candidate")
            if self.confidence_level is not ConfidenceLevel.C0:
                raise ValueError("a degraded finding is C0 by definition")
        return self

    @property
    def is_confirmed(self) -> bool:
        return self.finding_status is FindingStatus.CONFIRMED_STATIC


class StandardReference(DomainModel):
    """A versioned, checkable source for an algorithm or rule claim (§8)."""

    identifier: ShortText = Field(description="e.g. FIPS 203, RFC 8446, GB/T 32918.2")
    title: ShortText
    version: str | None = None
    url: str | None = None

    @model_validator(mode="after")
    def _check_url(self) -> Self:
        if self.url is not None and not self.url.startswith(("https://", "http://")):
            raise ValueError("reference url must be http(s)")
        return self


class AlgorithmDefinition(DomainModel):
    """Registry entry for an algorithm or algorithm family (§7.5)."""

    algorithm_id: Identifier
    name: ShortText
    family: ShortText = Field(description="e.g. rsa, ecc, hash, block_cipher, kem")
    usages: tuple[UsageType, ...] = ()
    references: tuple[StandardReference, ...] = ()
    notes: str | None = None


class ApiDefinition(DomainModel):
    """Registry entry for a library API that performs a crypto operation."""

    api_id: Identifier
    library_id: Identifier
    symbol: ShortText
    language: SourceLanguage = SourceLanguage.UNKNOWN
    usage_type: UsageType = UsageType.UNKNOWN
    supported_versions: str | None = None
    references: tuple[StandardReference, ...] = ()


class LibraryDefinition(DomainModel):
    """Registry entry for a crypto-capable library or module (§7.5, §8).

    Exists so a detection rule never has to invent a library name: the value in
    ``RuleDefinition.library`` must resolve to one of these entries, which keeps
    "which providers do we actually know about" a queryable fact rather than a
    free-text field scattered across rule files.
    """

    library_id: Identifier
    name: ShortText
    ecosystem: ShortText = Field(description="python_stdlib, python_package, system_library")
    usages: tuple[UsageType, ...] = ()
    version_range: str | None = Field(
        default=None,
        description=(
            "Human-readable applicability range for the detected API family. "
            "It is rule metadata, not proof of the linked implementation version."
        ),
    )
    references: tuple[StandardReference, ...] = ()
    notes: str | None = None


class LibraryDependency(DomainModel):
    """A package or library the project depends on (§7.5).

    ``kind`` separates "declared direct dependency", "transitive dependency"
    and "static link evidence": they are not interchangeable findings.
    """

    dependency_id: Identifier
    name: ShortText
    kind: DependencyKind = DependencyKind.UNKNOWN
    version: str | None = None
    manifest_path: RelativePath | None = None
    evidence_ids: tuple[str, ...] = ()


class Component(DomainModel):
    """A business module or directory grouping of code."""

    component_id: Identifier
    project_id: Identifier
    name: ShortText
    relative_path: RelativePath


class ProtocolEndpoint(DomainModel):
    """A configured or probed protocol endpoint."""

    endpoint_id: Identifier
    protocol: ShortText
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    scope: ShortText
    evidence_ids: tuple[str, ...] = ()


class MigrationAssessment(DomainModel):
    """One profile's judgement about one asset.

    ``verdict`` stays a policy-defined string: the model must not invent a
    verdict vocabulary; the policy rule packs define it.
    """

    assessment_id: Identifier
    asset_id: Identifier
    profile: PolicyProfile
    rule_pack_version: ShortText
    verdict: ShortText
    rationale: tuple[str, ...] = ()
    unknowns: tuple[str, ...] = ()
    created_at: AwareDatetime


class MigrationRecommendation(DomainModel):
    """A candidate migration option, never an automatic code change (§4.4)."""

    recommendation_id: Identifier
    assessment_id: Identifier
    target_algorithm_id: Identifier
    preconditions: tuple[str, ...] = ()
    impact_scope: tuple[str, ...] = ()
    requires_manual_decision: bool = True
    created_at: AwareDatetime


class ValidationRun(DomainModel):
    """A validation or interoperability test execution."""

    validation_id: Identifier
    test_type: ShortText
    status: ValidationStatus
    environment: ShortText
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    asset_id: str | None = None
    input_revision: str | None = None
    result_summary: str | None = None
    log_digest: Digest | None = None

    @model_validator(mode="after")
    def _check_lifecycle(self) -> Self:
        if (
            self.status in {ValidationStatus.PASSED, ValidationStatus.FAILED}
            and self.finished_at is None
        ):
            raise ValueError(f"validation status {self.status.value!r} requires finished_at")
        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("finished_at must not be earlier than started_at")
        return self


class RuleSemantic(DomainModel):
    """The semantics a rule asserts when it matches.

    ``operation`` is the rule author's fine-grained API role (for example
    ``rsassa_pss_padding``). ``operation_type`` is the normalised category
    used for grouping and cross-language comparison; unless a rule explicitly
    narrows it to ``unknown``, it follows :attr:`usage`.
    """

    algorithm: str = Field(default="unknown")
    usage: UsageType = UsageType.UNKNOWN
    operation: str | None = None
    operation_type: OperationType = OperationType.UNKNOWN

    @model_validator(mode="after")
    def _default_operation_type(self) -> Self:
        if "operation_type" not in self.model_fields_set:
            self.__dict__["operation_type"] = self.usage.operation_type
        return self


class RuleTests(DomainModel):
    """Fixture references proving a rule fires and stays quiet (§8, §13.2)."""

    positive: tuple[str, ...] = ()
    negative: tuple[str, ...] = ()
    boundary: tuple[str, ...] = ()


class RuleDefinition(DomainModel):
    """A versioned detection or policy rule (§8).

    Quality gate: an ``api_detection`` rule without at least one positive and
    one negative fixture is rejected at load time. A rule that cannot show its
    false-positive boundary is not allowed into the rule pack.

    ``match_kind`` decides how ``symbols`` are compared. It defaults to
    ``qualified_call`` for Python and ``call`` for C/C++. A Python rule may not
    use ``call``: a bare method name such as ``sign`` would match any object in
    any project, which is exactly the "wide match to raise the hit count"
    behaviour the rule format forbids. The restriction is enforced here so a pack
    cannot reintroduce it.
    """

    rule_id: Identifier
    rule_version: int = Field(ge=1)
    rule_type: RuleType
    language: SourceLanguage = SourceLanguage.UNKNOWN
    library: str | None = None
    symbols: tuple[str, ...] = ()
    match_kind: MatchKind | None = None
    semantic: RuleSemantic = Field(default_factory=RuleSemantic)
    confidence_requirement: ConfidenceLevel = ConfidenceLevel.C0
    evidence_requirements: tuple[EvidenceType, ...] = ()
    #: C/C++ only: if set, a hit is kept only when one of the file's crypto
    #: includes contains at least one of these substrings. Generic C names
    #: (``sha256_init``, ``curve25519_mul``) otherwise collide with other
    #: libraries that implement the same primitive under the same name.
    include_hints: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    references: tuple[StandardReference, ...] = ()
    tests: RuleTests = Field(default_factory=RuleTests)
    enabled: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
    #: Payload of an ``algorithm_registry`` rule: what the algorithm is.
    algorithm_entry: AlgorithmDefinition | None = None
    #: Payload of a ``library`` rule: which provider the symbol belongs to.
    library_entry: LibraryDefinition | None = None

    @model_validator(mode="after")
    def _check_rule_type_payload(self) -> Self:
        """A rule must carry the payload its type promises, and nothing else.

        Without this, ``rule_type: algorithm_registry`` loaded as an empty
        object: the registry accepted it, detection ignored it, and ``rules
        list`` counted it. A rule that cannot do what its type says is a bug,
        not a placeholder.
        """
        if self.rule_type is RuleType.ALGORITHM_REGISTRY:
            if self.algorithm_entry is None:
                raise ValueError("algorithm_registry rules must carry algorithm_entry")
            if self.symbols:
                raise ValueError(
                    "algorithm_registry rules are not matchers: declare the API "
                    "that implements the algorithm as an api_detection rule"
                )
        elif self.rule_type is RuleType.LIBRARY:
            if self.library_entry is None:
                raise ValueError("library rules must carry library_entry")
            if self.symbols:
                raise ValueError("library rules are not matchers: declare symbols in api_detection")
        elif self.rule_type is RuleType.API_DETECTION:
            if self.algorithm_entry is not None or self.library_entry is not None:
                raise ValueError("api_detection rules must not carry a registry payload")
        elif self.rule_type in {RuleType.PROTOCOL, RuleType.POLICY}:
            raise ValueError(
                f"{self.rule_type.value} rules are not supported by this engine version: "
                "a rule that no code evaluates may not be loaded"
            )
        return self

    @model_validator(mode="after")
    def _check_quality_gate(self) -> Self:
        if self.rule_type is RuleType.API_DETECTION:
            if not self.symbols:
                raise ValueError("api_detection rules must declare at least one symbol")
            if not self.tests.positive:
                raise ValueError("api_detection rules must reference a positive fixture")
            if not self.tests.negative:
                raise ValueError("api_detection rules must reference a negative fixture")
            if not self.tests.boundary:
                raise ValueError(
                    "api_detection rules must reference a boundary fixture: "
                    "a rule that cannot name its edge case has not been tested at one"
                )
            if not self.evidence_requirements:
                raise ValueError("api_detection rules must declare evidence requirements")
            if not self.limitations:
                raise ValueError("api_detection rules must state what they cannot prove")
            if not self.references:
                raise ValueError(
                    "api_detection rules must cite at least one reference: "
                    "a rule without a checkable source may not claim authority"
                )
            if self.match_kind is None:
                raise ValueError(
                    "api_detection rules must declare match_kind: the matching "
                    "contract decides whether an import alias is resolved"
                )
        return self

    @model_validator(mode="after")
    def _check_match_kind(self) -> Self:
        if self.match_kind is None:
            return self
        if self.language is SourceLanguage.PYTHON and self.match_kind is MatchKind.CALL:
            raise ValueError(
                "python rules must use qualified_call: a bare method name cannot "
                "distinguish a library call from an unrelated object's method"
            )
        if self.language in {SourceLanguage.C, SourceLanguage.CPP} and (
            self.match_kind is MatchKind.QUALIFIED_CALL
        ):
            raise ValueError("c/c++ rules must use call matching; those APIs have no namespace")
        if self.match_kind is MatchKind.TYPE_REFERENCE and self.language is not SourceLanguage.CPP:
            raise ValueError(
                "type_reference matching is C++ only: C has no qualified type usage "
                "that could be attributed to a library"
            )
        if self.match_kind is MatchKind.JAVA_METHOD and self.language is not SourceLanguage.JAVA:
            raise ValueError("java_method matching is Java only")
        if self.language is SourceLanguage.JAVA and self.match_kind is not MatchKind.JAVA_METHOD:
            raise ValueError(
                "Java rules must use java_method: bare method names cannot "
                "distinguish a JCA class from an unrelated object"
            )
        return self

    @property
    def effective_match_kind(self) -> MatchKind:
        """The comparer to use, applying the per-language default."""
        if self.match_kind is not None:
            return self.match_kind
        if self.language is SourceLanguage.PYTHON:
            return MatchKind.QUALIFIED_CALL
        if self.language is SourceLanguage.JAVA:
            return MatchKind.JAVA_METHOD
        return MatchKind.CALL

    @property
    def max_confidence(self) -> ConfidenceLevel:
        """Highest confidence a match of this rule may claim."""
        return self.confidence_requirement


class RulePack(DomainModel):
    """A versioned bundle of rules loaded from YAML or JSON (§8)."""

    rule_pack_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")]
    rule_pack_version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    description: ShortText | None = None
    min_engine_version: Annotated[str | None, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")] = None
    rules: tuple[RuleDefinition, ...] = ()

    @model_validator(mode="after")
    def _check_unique_rule_ids(self) -> Self:
        seen: set[str] = set()
        for rule in self.rules:
            if rule.rule_id in seen:
                raise ValueError(
                    f"rule {rule.rule_id!r} is defined twice in pack {self.rule_pack_id!r}"
                )
            seen.add(rule.rule_id)
        return self
