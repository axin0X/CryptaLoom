"""Typed models for the v1.6 Guomi evidence layer.

The layer is deliberately separate from the asset inventory and the Guomi
replacement policy. It records what a standard *requires* and what technical
evidence was observed; it never turns either into a compliance verdict.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import Digest, DomainModel, Identifier, ShortText

StandardId = Annotated[str, Field(min_length=1, max_length=64)]
ControlId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]*$", max_length=80)]
Version = Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
ClauseId = Annotated[str, Field(pattern=r"^[89]\.[0-9]\.[a-z]$")]

StandardKind = Literal["national", "industry"]
StandardRole = Literal["requirements", "testing", "process", "protocol", "algorithm", "certificate"]
StandardStatus = Literal["current", "superseded", "draft", "withdrawn"]
EvidenceStatus = Literal[
    "evidence_observed",
    "no_evidence_in_scope",
    "manual_review",
    "not_assessable",
]
Coverage = Literal["full", "partial", "none"]
EvidenceKind = Literal["asset", "certificate", "tlcp_config"]
Directness = Literal["direct", "supporting"]
EvidenceRole = Literal["direct", "supporting", "ambiguous", "traditional"]
ControlLayer = Literal["application_data", "network_communication", "device_compute"]


class GuomiEvidenceError(ValueError):
    """Invalid evidence input or mapping state."""


class GuomiStandardEntry(DomainModel):
    model_config = ConfigDict(frozen=True)

    standard_id: StandardId
    title: ShortText
    kind: StandardKind
    role: StandardRole
    status: StandardStatus
    published_at: date | None = None
    effective_at: date | None = None
    replaces: tuple[StandardId, ...] = ()
    scope: ShortText
    source_url: str
    verified_at: date
    notes: tuple[ShortText, ...] = ()

    @field_validator("source_url")
    @classmethod
    def _check_source_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")):
            raise ValueError("standard source_url must be http(s)")
        if any(marker in value for marker in ("searchText=", "gbQuery", "stdHBQuery")):
            raise ValueError(
                "standard source_url must reference a stable detail page, not a search query"
            )
        return value

    @model_validator(mode="after")
    def _check_dates(self) -> Self:
        if self.published_at and self.effective_at and self.effective_at < self.published_at:
            raise ValueError("standard effective_at must not be earlier than published_at")
        return self


class GuomiStandardCatalog(DomainModel):
    model_config = ConfigDict(frozen=True)

    catalog_id: ShortText
    catalog_version: Version
    verification_date: date
    description: ShortText
    standards: tuple[GuomiStandardEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_catalog(self) -> Self:
        ids = [entry.standard_id for entry in self.standards]
        if len(set(ids)) != len(ids):
            raise ValueError("standard ids must be unique")
        if any(entry.verified_at > self.verification_date for entry in self.standards):
            raise ValueError(
                "standard verified_at must not be later than catalog verification_date"
            )
        current_without_effective = [
            entry.standard_id
            for entry in self.standards
            if entry.status == "current"
            and (entry.effective_at is None or entry.effective_at > self.verification_date)
        ]
        if current_without_effective:
            raise ValueError(
                "current standards must have effective_at on or before verification_date: "
                + ", ".join(sorted(current_without_effective))
            )
        return self

    def entry(self, standard_id: str) -> GuomiStandardEntry:
        for entry in self.standards:
            if entry.standard_id == standard_id:
                return entry
        raise GuomiEvidenceError(f"unknown standard {standard_id!r}")

    @property
    def ids(self) -> frozenset[str]:
        return frozenset(entry.standard_id for entry in self.standards)


class ControlClause(DomainModel):
    model_config = ConfigDict(frozen=True)

    level: int = Field(ge=3, le=4)
    clause: ClauseId
    strength: Literal["应", "宜", "可"]

    @model_validator(mode="after")
    def _check_clause_level(self) -> Self:
        expected = "8" if self.level == 3 else "9"
        if not self.clause.startswith(f"{expected}."):
            raise ValueError(f"clause {self.clause!r} does not belong to level {self.level}")
        return self


class EvidenceSelector(DomainModel):
    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind
    algorithms: tuple[str, ...] = ()
    usages: tuple[str, ...] = ()
    directness: Directness
    description: ShortText

    @model_validator(mode="after")
    def _check_selector(self) -> Self:
        if self.kind == "asset":
            if not self.algorithms:
                raise ValueError("asset selector must name algorithms")
            if not self.usages:
                raise ValueError("asset selector must name usages")
        elif self.algorithms or self.usages:
            raise ValueError(f"{self.kind} selector cannot name algorithms or usages")
        return self


class GuomiControlSpec(DomainModel):
    model_config = ConfigDict(frozen=True)

    control_id: ControlId
    title: ShortText
    layer: ControlLayer
    requirement: ShortText
    clauses: tuple[ControlClause, ...] = Field(min_length=1)
    status_ceiling: Literal["evidence_observed", "manual_review", "not_assessable"]
    selectors: tuple[EvidenceSelector, ...] = ()
    not_assessable_reason: ShortText | None = None
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    manual_review: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_control(self) -> Self:
        levels = [clause.level for clause in self.clauses]
        if len(set(levels)) != len(levels):
            raise ValueError("a control must not repeat a level")
        if not self.selectors and not self.not_assessable_reason:
            raise ValueError("a control without selectors must explain why it is not assessable")
        if self.selectors and self.not_assessable_reason:
            raise ValueError("an assessable control must not carry not_assessable_reason")
        if self.status_ceiling == "not_assessable" and self.selectors:
            raise ValueError("a not_assessable control must not carry selectors")
        return self


class GuomiEvidenceMapping(DomainModel):
    model_config = ConfigDict(frozen=True)

    mapping_id: ShortText
    mapping_version: Version
    requirements_standard_id: StandardId
    assessment_standard_ids: tuple[StandardId, ...] = Field(min_length=1)
    process_standard_ids: tuple[StandardId, ...] = ()
    supported_levels: tuple[int, ...] = Field(min_length=1)
    description: ShortText
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    controls: tuple[GuomiControlSpec, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_mapping(self) -> Self:
        if tuple(sorted(set(self.supported_levels))) != self.supported_levels:
            raise ValueError("supported_levels must be sorted and unique")
        if not set(self.supported_levels).issubset({3, 4}):
            raise ValueError("v1.6 only supports levels 3 and 4")
        control_ids = [control.control_id for control in self.controls]
        if len(set(control_ids)) != len(control_ids):
            raise ValueError("control ids must be unique")
        for control in self.controls:
            for clause in control.clauses:
                if clause.level not in self.supported_levels:
                    raise ValueError(
                        f"control {control.control_id!r} uses unsupported level {clause.level}"
                    )
        return self

    def controls_for_level(self, level: int) -> tuple[GuomiControlSpec, ...]:
        return tuple(
            control
            for control in self.controls
            if any(clause.level == level for clause in control.clauses)
        )


class GuomiEvidenceContext(DomainModel):
    """Inputs that affect the scope of an evidence report."""

    model_config = ConfigDict(frozen=True)

    system_level: int = Field(default=3, ge=3, le=4)
    source_assets: Literal["project_assets"] = "project_assets"
    certificate_input: bool = False
    tlcp_input: bool = False
    tools_probed: bool = False

    @property
    def digest(self) -> str:
        canonical = json.dumps(
            self.model_dump(mode="json", exclude={"generated_at"}),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


class GuomiEvidenceScope(DomainModel):
    model_config = ConfigDict(frozen=True)

    source_asset_count: int = Field(ge=0)
    certificate_status: Literal["not_requested", "completed", "partial"]
    certificate_count: int = Field(ge=0)
    tlcp_status: Literal["not_requested", "completed", "partial"]
    tlcp_config_count: int = Field(ge=0)
    tlcp_error_count: int = Field(ge=0)
    tools_probed: bool
    tool_available: tuple[ShortText, ...] = ()
    note: ShortText


class GuomiEvidenceReference(DomainModel):
    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind
    ref_id: ShortText
    summary: ShortText
    evidence_role: EvidenceRole
    confidence: str | None = None


class GuomiControlEvidence(DomainModel):
    model_config = ConfigDict(frozen=True)

    control_id: ControlId
    title: ShortText
    layer: ControlLayer
    requirement: ShortText
    standard_id: StandardId
    clause: ClauseId
    level: int = Field(ge=3, le=4)
    strength: Literal["应", "宜", "可"]
    status: EvidenceStatus
    coverage: Coverage
    evidence: tuple[GuomiEvidenceReference, ...] = ()
    scope: tuple[ShortText, ...] = ()
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    manual_review: tuple[ShortText, ...] = ()
    rationale: ShortText
    not_assessable_reason: ShortText | None = None

    @model_validator(mode="after")
    def _check_status_evidence(self) -> Self:
        if self.status == "evidence_observed" and not self.evidence:
            raise ValueError("evidence_observed requires at least one evidence reference")
        if self.status == "evidence_observed" and not any(
            reference.evidence_role == "direct" for reference in self.evidence
        ):
            raise ValueError("evidence_observed requires at least one direct evidence reference")
        if self.status in {"no_evidence_in_scope", "not_assessable"} and self.evidence:
            raise ValueError(f"{self.status} must not carry evidence references")
        if self.status == "not_assessable" and not self.not_assessable_reason:
            raise ValueError("not_assessable requires a reason")
        if self.status != "not_assessable" and self.not_assessable_reason:
            raise ValueError("only not_assessable may carry a reason")
        return self


class GuomiEvidenceReport(DomainModel):
    model_config = ConfigDict(frozen=True)

    report_id: Identifier
    project_id: Identifier
    profile: Literal["guomi_evidence"] = "guomi_evidence"
    status: Literal["evaluated"] = "evaluated"
    compliance_claimed: Literal[False] = False
    catalog_id: ShortText
    catalog_version: Version
    mapping_id: ShortText
    mapping_version: Version
    requirements_standard_id: StandardId
    assessment_standard_ids: tuple[StandardId, ...] = ()
    process_standard_ids: tuple[StandardId, ...] = ()
    context: GuomiEvidenceContext
    context_digest: Digest
    input_digest: Digest
    scope: GuomiEvidenceScope
    total_controls: int = Field(ge=0)
    status_counts: dict[str, int] = Field(default_factory=dict)
    items: tuple[GuomiControlEvidence, ...] = ()
    limitation: ShortText

    @model_validator(mode="after")
    def _check_audit_identity(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("Guomi evidence context digest does not match the embedded context")
        if self.total_controls != len(self.items):
            raise ValueError("total_controls must match the number of items")
        if self.status_counts and sum(self.status_counts.values()) != self.total_controls:
            raise ValueError("status counts must sum to total_controls")
        allowed = {
            "evidence_observed",
            "no_evidence_in_scope",
            "manual_review",
            "not_assessable",
        }
        if set(self.status_counts) - allowed:
            raise ValueError("status counts contain an unknown status")
        observed = Counter(item.status for item in self.items)
        if dict(sorted(observed.items())) != dict(sorted(self.status_counts.items())):
            raise ValueError("status counts do not match the item statuses")
        control_ids = [item.control_id for item in self.items]
        if len(set(control_ids)) != len(control_ids):
            raise ValueError("control ids must be unique")
        expected = stable_id(
            "gmev",
            self.project_id,
            self.catalog_id,
            self.catalog_version,
            self.mapping_id,
            self.mapping_version,
            self.context.digest,
            self.input_digest,
        )
        if self.report_id != expected:
            raise ValueError("Guomi evidence report id does not match its inputs")
        return self


def make_report_id(
    *,
    project_id: str,
    catalog_id: str,
    catalog_version: str,
    mapping_id: str,
    mapping_version: str,
    context_digest: str,
    input_digest: str,
) -> str:
    return stable_id(
        "gmev",
        project_id,
        catalog_id,
        catalog_version,
        mapping_id,
        mapping_version,
        context_digest,
        input_digest,
    )


def canonical_digest(payload: object) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"
