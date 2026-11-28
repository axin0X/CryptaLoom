"""Data contracts for the independent, read-only PQC policy profile."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from cryptaloom.core.enums import UsageType
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import DomainModel, StandardReference

ShortText = Annotated[str, Field(min_length=1, max_length=500)]
PerformanceConstraint = Annotated[str, Field(min_length=1, max_length=200)]


class PQCCategory(StrEnum):
    SIGNATURE = "signature"
    KEY_ESTABLISHMENT = "key_establishment"
    HASH = "hash"
    SYMMETRIC = "symmetric"
    UNKNOWN = "unknown"


#: A rule may only route usages belonging to its own category. This prevents a
#: signature rule from silently claiming key exchange, or a hash rule from
#: producing signature candidates.
_USAGE_CATEGORY = {
    UsageType.DIGITAL_SIGNATURE: PQCCategory.SIGNATURE,
    UsageType.SIGNATURE_VERIFICATION: PQCCategory.SIGNATURE,
    UsageType.PUBLIC_KEY_ENCRYPTION: PQCCategory.KEY_ESTABLISHMENT,
    UsageType.PUBLIC_KEY_DECRYPTION: PQCCategory.KEY_ESTABLISHMENT,
    UsageType.KEY_EXCHANGE: PQCCategory.KEY_ESTABLISHMENT,
    UsageType.KEY_ENCAPSULATION: PQCCategory.KEY_ESTABLISHMENT,
    UsageType.SYMMETRIC_ENCRYPTION: PQCCategory.SYMMETRIC,
    UsageType.SYMMETRIC_DECRYPTION: PQCCategory.SYMMETRIC,
    UsageType.AEAD: PQCCategory.SYMMETRIC,
    UsageType.MESSAGE_DIGEST: PQCCategory.HASH,
    UsageType.MAC: PQCCategory.HASH,
    UsageType.KDF: PQCCategory.HASH,
    UsageType.RANDOM: PQCCategory.UNKNOWN,
    UsageType.CERTIFICATE: PQCCategory.UNKNOWN,
    UsageType.PROTOCOL: PQCCategory.UNKNOWN,
    UsageType.UNKNOWN: PQCCategory.UNKNOWN,
}


class PQCTestReferences(DomainModel):
    positive: tuple[ShortText, ...] = Field(min_length=1)
    negative: tuple[ShortText, ...] = Field(min_length=1)
    boundary: tuple[ShortText, ...] = Field(min_length=1)


class PQCAlgorithmDefinition(DomainModel):
    """A standardized candidate, not evidence that an asset already uses it."""

    algorithm_id: ShortText
    registry_version: int = Field(ge=1)
    name: ShortText
    category: PQCCategory
    usages: tuple[UsageType, ...] = Field(min_length=1)
    parameter_sets: tuple[ShortText, ...] = Field(min_length=1)
    rationale: ShortText
    preconditions: tuple[ShortText, ...] = Field(min_length=1)
    impacts: tuple[ShortText, ...] = Field(min_length=1)
    tradeoffs: tuple[ShortText, ...] = Field(min_length=1)
    references: tuple[StandardReference, ...] = Field(min_length=1)
    tests: PQCTestReferences


class PQCAssessmentRule(DomainModel):
    """A versioned mapping from proven asset semantics to assessment guidance."""

    rule_id: ShortText
    rule_version: int = Field(ge=1)
    category: PQCCategory
    algorithms: tuple[ShortText, ...] = ()
    usages: tuple[UsageType, ...] = ()
    fallback: bool = False
    exposure: Literal[
        "quantum_vulnerable", "not_primary_pqc_target", "already_standardized_pqc", "unknown"
    ]
    verdict: Literal[
        "migration_recommended", "context_review", "needs_review", "no_unconditional_replacement"
    ]
    rationale: ShortText
    risk_summary: ShortText
    candidate_ids: tuple[ShortText, ...] = ()
    preconditions: tuple[ShortText, ...] = ()
    impacts: tuple[ShortText, ...] = ()
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    references: tuple[StandardReference, ...] = Field(min_length=1)
    tests: PQCTestReferences
    enabled: bool = True

    @model_validator(mode="after")
    def _check_matcher(self) -> Self:
        if self.fallback:
            if self.algorithms or self.usages or self.candidate_ids:
                raise ValueError("fallback rules cannot declare matchers or candidates")
            return self
        if not self.algorithms:
            raise ValueError("non-fallback rules must name at least one algorithm")
        if not self.usages:
            raise ValueError("non-fallback rules must declare at least one usage")
        return self


class PQCRulePack(DomainModel):
    rule_pack_id: ShortText
    rule_pack_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    min_engine_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    profile: Literal["pqc"]
    description: ShortText
    algorithms: tuple[PQCAlgorithmDefinition, ...] = Field(min_length=1)
    rules: tuple[PQCAssessmentRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique_and_coherent(self) -> Self:
        algorithm_ids = [item.algorithm_id for item in self.algorithms]
        rule_ids = [item.rule_id for item in self.rules]
        if len(set(algorithm_ids)) != len(algorithm_ids):
            raise ValueError("PQC algorithm ids must be unique")
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("PQC rule ids must be unique")
        if sum(rule.fallback for rule in self.rules) != 1:
            raise ValueError("PQC pack must contain exactly one fallback rule")
        algorithms = {item.algorithm_id: item for item in self.algorithms}
        matchers: dict[tuple[str, UsageType], str] = {}
        for rule in self.rules:
            for candidate_id in rule.candidate_ids:
                candidate = algorithms.get(candidate_id)
                if candidate is None:
                    raise ValueError(f"unknown PQC candidate {candidate_id!r}")
                if candidate.category is not rule.category:
                    raise ValueError(
                        f"rule {rule.rule_id!r} cannot map {rule.category.value} "
                        f"to {candidate.category.value} candidate {candidate_id!r}"
                    )
            if rule.fallback:
                if rule.category is not PQCCategory.UNKNOWN:
                    raise ValueError("fallback rule category must be unknown")
                continue
            for usage in rule.usages:
                if _USAGE_CATEGORY[usage] is not rule.category:
                    raise ValueError(
                        f"rule {rule.rule_id!r} category {rule.category.value} "
                        f"cannot route usage {usage.value!r}"
                    )
                for algorithm_id in rule.algorithms:
                    key = (algorithm_id.lower(), usage)
                    if key in matchers:
                        raise ValueError(
                            f"ambiguous PQC matchers for {algorithm_id}/{usage.value}: "
                            f"{matchers[key]!r} and {rule.rule_id!r}"
                        )
                    matchers[key] = rule.rule_id
            self._check_outcome(rule)
        return self

    @staticmethod
    def _check_outcome(rule: PQCAssessmentRule) -> None:
        """Keep exposure, verdict and candidates from contradicting each other."""
        if rule.verdict == "migration_recommended":
            if rule.exposure != "quantum_vulnerable" or not rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: migration_recommended requires "
                    "quantum_vulnerable exposure and at least one candidate"
                )
        elif rule.verdict == "no_unconditional_replacement":
            if rule.exposure != "not_primary_pqc_target" or rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: no_unconditional_replacement cannot "
                    "declare candidates and must be not_primary_pqc_target"
                )
        elif rule.verdict == "context_review":
            if rule.exposure != "already_standardized_pqc" or rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: context_review requires "
                    "already_standardized_pqc and no candidates"
                )
        elif rule.verdict == "needs_review" and rule.candidate_ids:
            raise ValueError(f"rule {rule.rule_id!r}: needs_review cannot declare candidates")


class PQCAssessmentContext(DomainModel):
    """Optional business/deployment facts; missing values remain unknown."""

    model_config = ConfigDict(frozen=True)

    data_confidentiality_years: int | None = Field(default=None, ge=0, le=1000)
    migration_duration_years: int | None = Field(default=None, ge=0, le=1000)
    deployment_protocol: ShortText | None = None
    performance_constraints: tuple[PerformanceConstraint, ...] = Field(default=(), max_length=16)
    max_signature_bytes: int | None = Field(default=None, gt=0)
    max_public_key_bytes: int | None = Field(default=None, gt=0)
    max_ciphertext_bytes: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _normalise_constraints(self) -> Self:
        normalised = tuple(sorted(set(self.performance_constraints)))
        if normalised != self.performance_constraints:
            object.__setattr__(self, "performance_constraints", normalised)
        return self

    @property
    def digest(self) -> str:
        canonical = json.dumps(
            self.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


class PQCRiskFactor(DomainModel):
    model_config = ConfigDict(frozen=True)

    factor_id: ShortText
    description: ShortText


class PQCCandidate(DomainModel):
    model_config = ConfigDict(frozen=True)

    algorithm_id: ShortText
    parameter_sets: tuple[ShortText, ...]
    rationale: ShortText
    preconditions: tuple[ShortText, ...]
    impact_scope: tuple[ShortText, ...]
    tradeoffs: tuple[ShortText, ...]
    constraint_checks: tuple[ShortText, ...] = ()
    requires_manual_decision: Literal[True] = True
    references: tuple[StandardReference, ...]


class PQCRuleTrace(DomainModel):
    model_config = ConfigDict(frozen=True)

    rule_id: ShortText
    rule_version: int
    rationale: ShortText
    references: tuple[StandardReference, ...]


class PQCAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    assessment_id: ShortText
    asset_id: ShortText
    profile: Literal["pqc"] = "pqc"
    status: Literal["evaluated"] = "evaluated"
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: PQCAssessmentContext
    context_digest: ShortText
    exposure: Literal[
        "quantum_vulnerable", "not_primary_pqc_target", "already_standardized_pqc", "unknown"
    ]
    verdict: Literal[
        "migration_recommended", "context_review", "needs_review", "no_unconditional_replacement"
    ]
    migration_status: Literal["not_started"] = "not_started"
    current_compromise_asserted: Literal[False] = False
    rationale: tuple[ShortText, ...]
    risk_factors: tuple[PQCRiskFactor, ...] = ()
    candidates: tuple[PQCCandidate, ...] = ()
    impacted_components: tuple[ShortText, ...] = ()
    unknowns: tuple[ShortText, ...] = ()
    manual_review: tuple[ShortText, ...] = ()
    limitations: tuple[ShortText, ...]
    rule: PQCRuleTrace

    @model_validator(mode="after")
    def _check_audit_identity(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("PQC context digest does not match the embedded context")
        expected = stable_id(
            "pqc",
            self.asset_id,
            self.rule_pack_version,
            self.context.digest,
            self.rule.rule_id,
        )
        if self.assessment_id != expected:
            raise ValueError("PQC assessment id does not match its audit inputs")
        return self


class PQCProjectAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: Literal["pqc"] = "pqc"
    status: Literal["evaluated"] = "evaluated"
    migration_status: Literal["not_started"] = "not_started"
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: PQCAssessmentContext
    context_digest: ShortText
    #: Fingerprint of the asset snapshot this assessment was computed from.
    #: ``None`` only for legacy in-memory results built without a snapshot.
    snapshot_digest: ShortText | None = None
    total: int = Field(ge=0)
    items: tuple[PQCAssessment, ...]
    limitation: ShortText

    @model_validator(mode="after")
    def _check_project_consistency(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("project PQC context digest does not match the embedded context")
        if self.total != len(self.items):
            raise ValueError("project PQC total does not match the number of items")
        asset_ids = [item.asset_id for item in self.items]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("project PQC assessment contains duplicate assets")
        if any(item.context != self.context for item in self.items):
            raise ValueError("project PQC items must share the project context")
        if any(item.context_digest != self.context_digest for item in self.items):
            raise ValueError("project PQC items must share the project context digest")
        return self


class PQCProjectAssessmentPage(DomainModel):
    """A page of a project assessment; ``total`` remains the full count.

    The page is deliberately a separate model from
    :class:`PQCProjectAssessment`: the latter is the in-memory full result and
    keeps ``total == len(items)``, while an API page returns only a slice and
    therefore must not be revalidated as a full assessment.
    """

    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: Literal["pqc"] = "pqc"
    status: Literal["evaluated"] = "evaluated"
    migration_status: Literal["not_started"] = "not_started"
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: PQCAssessmentContext
    context_digest: ShortText
    context_scope: Literal["default", "provided"] = "default"
    #: Carried through from the full assessment so paginated clients can detect
    #: that the underlying asset snapshot changed between page requests.
    snapshot_digest: ShortText | None = None
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: tuple[PQCAssessment, ...]
    verdict_counts: dict[str, int] = Field(default_factory=dict)
    exposure_counts: dict[str, int] = Field(default_factory=dict)
    limitation: ShortText

    @model_validator(mode="after")
    def _check_page_consistency(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("page PQC context digest does not match the embedded context")
        if self.returned != len(self.items):
            raise ValueError("page PQC returned count does not match the item count")
        if self.total < self.returned:
            raise ValueError("page PQC total cannot be smaller than the returned count")
        if sum(self.verdict_counts.values()) != self.total:
            raise ValueError("page PQC verdict counts must sum to total")
        if sum(self.exposure_counts.values()) != self.total:
            raise ValueError("page PQC exposure counts must sum to total")
        asset_ids = [item.asset_id for item in self.items]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("page PQC assessment contains duplicate assets")
        if any(item.context != self.context for item in self.items):
            raise ValueError("page PQC items must share the page context")
        if any(item.context_digest != self.context_digest for item in self.items):
            raise ValueError("page PQC items must share the page context digest")
        return self
