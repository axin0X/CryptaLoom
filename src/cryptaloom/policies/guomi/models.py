"""Data contracts for the independent, read-only Guomi policy profile.

The profile shares the asset model with other assessments but never reuses
PQC migration verdicts. A candidate is a reviewable engineering option, not a
replacement instruction, a parameter-set selection, or a compliance claim.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from functools import cached_property
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from cryptaloom.core.enums import UsageType
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import DomainModel, StandardReference

ShortText = Annotated[str, Field(min_length=1, max_length=500)]


class GuomiCategory(StrEnum):
    SIGNATURE = "signature"
    KEY_ESTABLISHMENT = "key_establishment"
    HASH = "hash"
    SYMMETRIC = "symmetric"
    CERTIFICATE = "certificate"
    PROTOCOL = "protocol"
    UNKNOWN = "unknown"


_USAGE_CATEGORY = {
    UsageType.DIGITAL_SIGNATURE: GuomiCategory.SIGNATURE,
    UsageType.SIGNATURE_VERIFICATION: GuomiCategory.SIGNATURE,
    UsageType.PUBLIC_KEY_ENCRYPTION: GuomiCategory.KEY_ESTABLISHMENT,
    UsageType.PUBLIC_KEY_DECRYPTION: GuomiCategory.KEY_ESTABLISHMENT,
    UsageType.KEY_EXCHANGE: GuomiCategory.KEY_ESTABLISHMENT,
    UsageType.KEY_ENCAPSULATION: GuomiCategory.KEY_ESTABLISHMENT,
    UsageType.SYMMETRIC_ENCRYPTION: GuomiCategory.SYMMETRIC,
    UsageType.SYMMETRIC_DECRYPTION: GuomiCategory.SYMMETRIC,
    UsageType.AEAD: GuomiCategory.SYMMETRIC,
    UsageType.MESSAGE_DIGEST: GuomiCategory.HASH,
    UsageType.MAC: GuomiCategory.HASH,
    UsageType.KDF: GuomiCategory.HASH,
    UsageType.RANDOM: GuomiCategory.UNKNOWN,
    UsageType.CERTIFICATE: GuomiCategory.CERTIFICATE,
    UsageType.PROTOCOL: GuomiCategory.PROTOCOL,
    UsageType.UNKNOWN: GuomiCategory.UNKNOWN,
}


class GuomiImpactScope(StrEnum):
    INTERFACE = "interface"
    CERTIFICATE = "certificate"
    PROTOCOL = "protocol"
    KEY_MANAGEMENT = "key_management"
    DATA_FORMAT = "data_format"


class GuomiCandidateRole(StrEnum):
    SIGNATURE = "signature"
    KEY_EXCHANGE = "key_exchange"
    KEY_ENCAPSULATION = "key_encapsulation"
    PUBLIC_KEY_ENCRYPTION = "public_key_encryption"
    CERTIFICATE = "certificate"
    HASH = "hash"
    MAC = "mac"
    SYMMETRIC = "symmetric"
    STREAM = "stream"
    PROTOCOL = "protocol"
    UNKNOWN = "unknown"


#: SM2 roles are usage-specific. Other candidate roles (hash/mac/symmetric/
#: stream/protocol/key_encapsulation/unknown) must never be exposed as
#: ``sm2_role`` merely because the asset or a rule mentions SM2.
_SM2_ROLES = frozenset(
    {
        GuomiCandidateRole.SIGNATURE,
        GuomiCandidateRole.KEY_EXCHANGE,
        GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION,
        GuomiCandidateRole.CERTIFICATE,
    }
)


class GuomiTestReferences(DomainModel):
    positive: tuple[ShortText, ...] = Field(min_length=1)
    negative: tuple[ShortText, ...] = Field(min_length=1)
    boundary: tuple[ShortText, ...] = Field(min_length=1)


class GuomiImpact(DomainModel):
    model_config = ConfigDict(frozen=True)

    scope: GuomiImpactScope
    description: ShortText


class GuomiAlgorithmDefinition(DomainModel):
    """A Guomi candidate family, not evidence that the asset already uses it."""

    algorithm_id: ShortText
    registry_version: int = Field(ge=1)
    name: ShortText
    family: ShortText
    usages: tuple[UsageType, ...] = Field(min_length=1)
    parameter_sets: tuple[ShortText, ...] = Field(min_length=1)
    rationale: ShortText
    preconditions: tuple[ShortText, ...] = Field(min_length=1)
    impacts: tuple[GuomiImpact, ...] = Field(min_length=1)
    tradeoffs: tuple[ShortText, ...] = Field(min_length=1)
    references: tuple[StandardReference, ...] = Field(min_length=1)
    tests: GuomiTestReferences


class GuomiAssessmentRule(DomainModel):
    rule_id: ShortText
    rule_version: int = Field(ge=1)
    category: GuomiCategory
    algorithms: tuple[ShortText, ...] = ()
    usages: tuple[UsageType, ...] = ()
    fallback: bool = False
    exposure: Literal["traditional_algorithm", "guomi_algorithm", "not_guomi_target", "unknown"]
    verdict: Literal["guomi_candidate", "already_guomi", "needs_review", "not_applicable"]
    rationale: ShortText
    risk_summary: ShortText
    candidate_ids: tuple[ShortText, ...] = ()
    preconditions: tuple[ShortText, ...] = ()
    impacts: tuple[GuomiImpact, ...] = ()
    limitations: tuple[ShortText, ...] = Field(min_length=1)
    references: tuple[StandardReference, ...] = Field(min_length=1)
    tests: GuomiTestReferences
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


class GuomiRulePack(DomainModel):
    rule_pack_id: ShortText
    rule_pack_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    min_engine_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    profile: Literal["guomi"]
    description: ShortText
    algorithms: tuple[GuomiAlgorithmDefinition, ...] = Field(min_length=1)
    rules: tuple[GuomiAssessmentRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique_and_coherent(self) -> Self:
        algorithm_ids = [item.algorithm_id for item in self.algorithms]
        rule_ids = [item.rule_id for item in self.rules]
        if len(set(algorithm_ids)) != len(algorithm_ids):
            raise ValueError("Guomi algorithm ids must be unique")
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("Guomi rule ids must be unique")
        if sum(rule.fallback for rule in self.rules) != 1:
            raise ValueError("Guomi pack must contain exactly one fallback rule")
        algorithms = {item.algorithm_id: item for item in self.algorithms}
        matchers: dict[tuple[str, UsageType], str] = {}
        for rule in self.rules:
            for candidate_id in rule.candidate_ids:
                candidate = algorithms.get(candidate_id)
                if candidate is None:
                    raise ValueError(f"unknown Guomi candidate {candidate_id!r}")
                if not set(rule.usages).issubset(candidate.usages):
                    used = sorted(usage.value for usage in rule.usages)
                    raise ValueError(
                        f"rule {rule.rule_id!r} uses {used} "
                        f"but candidate {candidate_id!r} does not declare every usage"
                    )
            if rule.fallback:
                if rule.category is not GuomiCategory.UNKNOWN:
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
                            f"ambiguous Guomi matchers for {algorithm_id}/{usage.value}: "
                            f"{matchers[key]!r} and {rule.rule_id!r}"
                        )
                    matchers[key] = rule.rule_id
            self._check_outcome(rule)
        return self

    @staticmethod
    def _check_outcome(rule: GuomiAssessmentRule) -> None:
        if rule.verdict == "guomi_candidate":
            if rule.exposure != "traditional_algorithm" or not rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: guomi_candidate requires "
                    "traditional_algorithm exposure and at least one candidate"
                )
        elif rule.verdict == "already_guomi":
            if rule.exposure != "guomi_algorithm" or rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: already_guomi requires guomi_algorithm "
                    "exposure and no candidates"
                )
        elif rule.verdict == "not_applicable":
            if rule.exposure != "not_guomi_target" or rule.candidate_ids:
                raise ValueError(
                    f"rule {rule.rule_id!r}: not_applicable cannot declare candidates "
                    "and must be not_guomi_target"
                )
        elif rule.verdict == "needs_review" and rule.candidate_ids:
            raise ValueError(f"rule {rule.rule_id!r}: needs_review cannot declare candidates")


class GuomiAssessmentContext(DomainModel):
    """Optional deployment facts; absence is preserved as unknown."""

    model_config = ConfigDict(frozen=True)

    deployment_protocol: ShortText | None = None
    target_runtime: Literal["gmssl", "tongsuo", "openssl", "other", "unknown"] | None = None
    key_management_constraints: tuple[ShortText, ...] = Field(default=(), max_length=16)
    data_format_constraints: tuple[ShortText, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def _normalise_constraints(self) -> Self:
        for field_name in ("key_management_constraints", "data_format_constraints"):
            values = tuple(sorted(set(getattr(self, field_name))))
            if values != getattr(self, field_name):
                object.__setattr__(self, field_name, values)
        return self

    @cached_property
    def digest(self) -> str:
        canonical = json.dumps(
            self.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


class GuomiCandidate(DomainModel):
    model_config = ConfigDict(frozen=True)

    algorithm_id: ShortText
    name: ShortText
    role: GuomiCandidateRole
    parameter_sets: tuple[ShortText, ...]
    rationale: ShortText
    preconditions: tuple[ShortText, ...]
    impacts: tuple[GuomiImpact, ...]
    tradeoffs: tuple[ShortText, ...]
    constraint_checks: tuple[ShortText, ...] = ()
    requires_manual_decision: Literal[True] = True
    references: tuple[StandardReference, ...]


class GuomiRuleTrace(DomainModel):
    model_config = ConfigDict(frozen=True)

    rule_id: ShortText
    rule_version: int
    rationale: ShortText
    references: tuple[StandardReference, ...]


class GuomiAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    assessment_id: ShortText
    asset_id: ShortText
    profile: Literal["guomi"] = "guomi"
    status: Literal["evaluated"] = "evaluated"
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: GuomiAssessmentContext
    context_digest: ShortText
    exposure: Literal["traditional_algorithm", "guomi_algorithm", "not_guomi_target", "unknown"]
    verdict: Literal["guomi_candidate", "already_guomi", "needs_review", "not_applicable"]
    compliance_claimed: Literal[False] = False
    sm2_role: GuomiCandidateRole | None = None
    rationale: tuple[ShortText, ...]
    candidates: tuple[GuomiCandidate, ...] = ()
    impacted_components: tuple[ShortText, ...] = ()
    unknowns: tuple[ShortText, ...] = ()
    manual_review: tuple[ShortText, ...] = ()
    limitations: tuple[ShortText, ...]
    rule: GuomiRuleTrace

    @model_validator(mode="after")
    def _check_audit_identity(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("Guomi context digest does not match the embedded context")
        expected = stable_id(
            "guomi",
            self.asset_id,
            self.rule_pack_version,
            self.context.digest,
            self.rule.rule_id,
        )
        if self.assessment_id != expected:
            raise ValueError("Guomi assessment id does not match its audit inputs")
        if self.sm2_role is not None and self.sm2_role not in _SM2_ROLES:
            raise ValueError(
                "sm2_role must be one of signature/key_exchange/public_key_encryption/certificate"
            )
        if self.verdict == "guomi_candidate" and not self.candidates:
            raise ValueError("guomi_candidate verdict requires at least one candidate")
        if self.verdict == "already_guomi" and self.candidates:
            raise ValueError("already_guomi must not carry replacement candidates")
        return self


class GuomiProjectAssessment(DomainModel):
    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: Literal["guomi"] = "guomi"
    status: Literal["evaluated"] = "evaluated"
    compliance_claimed: Literal[False] = False
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: GuomiAssessmentContext
    context_digest: ShortText
    #: Fingerprint of the asset snapshot this assessment was computed from.
    #: ``None`` only for legacy in-memory results built without a snapshot.
    snapshot_digest: ShortText | None = None
    total: int = Field(ge=0)
    items: tuple[GuomiAssessment, ...]
    verdict_counts: dict[str, int] = Field(default_factory=dict)
    exposure_counts: dict[str, int] = Field(default_factory=dict)
    limitation: ShortText

    @model_validator(mode="after")
    def _check_project_consistency(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("project Guomi context digest does not match the embedded context")
        if self.total != len(self.items):
            raise ValueError("project Guomi total does not match the number of items")
        if self.verdict_counts and sum(self.verdict_counts.values()) != self.total:
            raise ValueError("project Guomi verdict counts must sum to total")
        if self.exposure_counts and sum(self.exposure_counts.values()) != self.total:
            raise ValueError("project Guomi exposure counts must sum to total")
        asset_ids = [item.asset_id for item in self.items]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("project Guomi assessment contains duplicate assets")
        if any(item.context != self.context for item in self.items):
            raise ValueError("project Guomi items must share the project context")
        if any(item.context_digest != self.context_digest for item in self.items):
            raise ValueError("project Guomi items must share the context digest")
        return self

    def page(
        self,
        *,
        limit: int,
        offset: int,
        context_scope: Literal["default", "provided"] = "default",
    ) -> GuomiProjectAssessmentPage:
        """Slice items without re-serialising the whole project assessment.

        ``GuomiProjectAssessmentPage`` keeps the complete ``total`` and count
        dictionaries while only embedding the requested page. This avoids the
        previous API path that converted every item to JSON before slicing.
        """
        selected = self.items[offset : offset + limit]
        return GuomiProjectAssessmentPage(
            project_id=self.project_id,
            profile=self.profile,
            status=self.status,
            compliance_claimed=self.compliance_claimed,
            rule_pack_id=self.rule_pack_id,
            rule_pack_version=self.rule_pack_version,
            context=self.context,
            context_digest=self.context_digest,
            context_scope=context_scope,
            snapshot_digest=self.snapshot_digest,
            total=self.total,
            returned=len(selected),
            limit=limit,
            offset=offset,
            items=selected,
            verdict_counts=self.verdict_counts,
            exposure_counts=self.exposure_counts,
            limitation=self.limitation,
        )


class GuomiProjectAssessmentPage(DomainModel):
    model_config = ConfigDict(frozen=True)

    project_id: ShortText
    profile: Literal["guomi"] = "guomi"
    status: Literal["evaluated"] = "evaluated"
    compliance_claimed: Literal[False] = False
    rule_pack_id: ShortText
    rule_pack_version: ShortText
    context: GuomiAssessmentContext
    context_digest: ShortText
    context_scope: Literal["default", "provided"] = "default"
    #: Carried through from the full assessment so paginated clients can detect
    #: that the underlying asset snapshot changed between page requests.
    snapshot_digest: ShortText | None = None
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: tuple[GuomiAssessment, ...]
    verdict_counts: dict[str, int] = Field(default_factory=dict)
    exposure_counts: dict[str, int] = Field(default_factory=dict)
    limitation: ShortText

    @model_validator(mode="after")
    def _check_page_consistency(self) -> Self:
        if self.context_digest != self.context.digest:
            raise ValueError("page Guomi context digest does not match the embedded context")
        if self.returned != len(self.items):
            raise ValueError("page Guomi returned count does not match the item count")
        if self.total < self.returned:
            raise ValueError("page Guomi total cannot be smaller than the returned count")
        if sum(self.verdict_counts.values()) != self.total:
            raise ValueError("page Guomi verdict counts must sum to total")
        if sum(self.exposure_counts.values()) != self.total:
            raise ValueError("page Guomi exposure counts must sum to total")
        asset_ids = [item.asset_id for item in self.items]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("page Guomi assessment contains duplicate assets")
        if any(item.context != self.context for item in self.items):
            raise ValueError("page Guomi items must share the page context")
        if any(item.context_digest != self.context_digest for item in self.items):
            raise ValueError("page Guomi items must share the context digest")
        return self
