"""Side-by-side comparison and mixed-scheme gating for PQC and Guomi.

This module consumes the *finished* independent assessments. It never re-runs a
rule, never changes a verdict and never invents a combined algorithm name.
"""

from __future__ import annotations

from collections.abc import Iterable

from cryptaloom.core.enums import UsageType
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset
from cryptaloom.migration.loader import load_migration_pack
from cryptaloom.migration.models import (
    AssessmentDifference,
    AssetComparison,
    ComparisonOutcome,
    ConflictKind,
    ConflictSeverity,
    DifferenceDimension,
    DualAssetAssessment,
    MigrationRulePack,
    MixedSchemeAnalysis,
    MixedSchemePattern,
    PlanConflict,
    SharedPrerequisite,
    TargetCandidateSummary,
    TargetOption,
)
from cryptaloom.policies.guomi import GuomiAssessment
from cryptaloom.policies.guomi.models import GuomiImpactScope
from cryptaloom.policies.pqc import PQCAssessment

_DIMENSION_LABELS = {
    DifferenceDimension.CANDIDATE: "候选方案",
    DifferenceDimension.INTERFACE: "接口",
    DifferenceDimension.CERTIFICATE: "证书",
    DifferenceDimension.PROTOCOL: "协议",
    DifferenceDimension.KEY_MANAGEMENT: "密钥管理",
    DifferenceDimension.DATA_FORMAT: "数据格式",
    DifferenceDimension.DEPLOYMENT: "部署",
}

#: Free-text PQC impacts are classified only for display. The strings remain
#: verbatim; this map never creates a new claim.
_PQC_DIMENSION_KEYWORDS = {
    DifferenceDimension.INTERFACE: ("接口", "api", "调用", "编码"),
    DifferenceDimension.CERTIFICATE: ("证书", "信任", "oid", "链"),
    DifferenceDimension.PROTOCOL: ("协议", "握手", "tls", "quic", "tlcp"),
    DifferenceDimension.KEY_MANAGEMENT: ("密钥", "kdf", "派生", "轮换", "撤销", "kgc"),
    DifferenceDimension.DATA_FORMAT: ("编码", "格式", "长度", "报文", "der", "密文", "签名"),
}

_GUOMI_DIMENSIONS = {
    DifferenceDimension.INTERFACE: GuomiImpactScope.INTERFACE,
    DifferenceDimension.CERTIFICATE: GuomiImpactScope.CERTIFICATE,
    DifferenceDimension.PROTOCOL: GuomiImpactScope.PROTOCOL,
    DifferenceDimension.KEY_MANAGEMENT: GuomiImpactScope.KEY_MANAGEMENT,
    DifferenceDimension.DATA_FORMAT: GuomiImpactScope.DATA_FORMAT,
}

_NO_PQC = "无 PQC 候选"
_NO_GUOMI = "无 Guomi 候选"
_NEEDS_HUMAN_REVIEW = "规则未提供结构化说明，需人工补齐"


def _unique(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in items if item))


def _dedupe_rule_ids(*groups: Iterable[str]) -> tuple[str, ...]:
    return _unique(item for group in groups for item in group)


class DualComparisonEngine:
    """Build one comparison from two independent assessment results."""

    def __init__(self, pack: MigrationRulePack | None = None) -> None:
        self.pack = pack if pack is not None else load_migration_pack()

    def compare(
        self,
        asset: CryptoAsset,
        pqc: PQCAssessment,
        guomi: GuomiAssessment,
    ) -> DualAssetAssessment:
        comparison = self._comparison(asset, pqc, guomi)
        dual_id = stable_id(
            "dual",
            asset.asset_id,
            "pqc+guomi",
            pqc.assessment_id,
            guomi.assessment_id,
            self.pack.rule_pack_version,
        )
        return DualAssetAssessment(
            dual_id=dual_id,
            asset_id=asset.asset_id,
            asset=asset,
            profile="pqc+guomi",
            pqc=pqc,
            guomi=guomi,
            comparison=comparison,
            limitations=(
                "两套评估并列保留：差异与共享前置是编排线索，不改变任一 profile 的 verdict。",
                "组合层不会因两个候选同时存在而推断安全、自动选择参数集或自动启用混合方案。",
            ),
        )

    def _comparison(
        self, asset: CryptoAsset, pqc: PQCAssessment, guomi: GuomiAssessment
    ) -> AssetComparison:
        options = (self._pqc_option(pqc), self._guomi_option(guomi))
        differences = self._differences(pqc, guomi)
        shared = self._shared_prerequisites(asset, pqc, guomi, differences)
        conflicts = self._conflicts(asset, pqc, guomi)
        mixed = self._mixed_schemes(asset, pqc, guomi)
        outcome = self._outcome(asset, pqc, guomi)
        unknowns = _unique((*pqc.unknowns, *guomi.unknowns))
        return AssetComparison(
            comparison_id=stable_id(
                "cmp",
                asset.asset_id,
                pqc.assessment_id,
                guomi.assessment_id,
                self.pack.rule_pack_version,
                outcome.value,
            ),
            asset_id=asset.asset_id,
            outcome=outcome,
            options=options,
            differences=differences,
            shared_prerequisites=shared,
            conflicts=conflicts,
            unknowns=unknowns,
            mixed_schemes=mixed,
            rationale=(
                "PQC 与 Guomi 结论分别来自各自规则包，不做词表合并；",
                "编排只看候选、影响、未知和部署事实，并显式标出替代、互补或需联合证明的关系。",
            ),
            limitations=(
                "差异文本来自两个规则包的候选影响声明，不表示任一方案已经可部署。",
                "混合方案分析仅生成评审要求；没有协议 profile 和组合器安全证据时禁止启用。",
            ),
        )

    @staticmethod
    def _pqc_option(pqc: PQCAssessment) -> TargetOption:
        return TargetOption(
            target="pqc",
            assessment_id=pqc.assessment_id,
            verdict=pqc.verdict,
            exposure=pqc.exposure,
            candidates=tuple(
                TargetCandidateSummary(
                    algorithm_id=candidate.algorithm_id,
                    parameter_sets=candidate.parameter_sets,
                )
                for candidate in pqc.candidates
            ),
            unknowns=pqc.unknowns,
        )

    @staticmethod
    def _guomi_option(guomi: GuomiAssessment) -> TargetOption:
        return TargetOption(
            target="guomi",
            assessment_id=guomi.assessment_id,
            verdict=guomi.verdict,
            exposure=guomi.exposure,
            candidates=tuple(
                TargetCandidateSummary(
                    algorithm_id=candidate.algorithm_id,
                    parameter_sets=candidate.parameter_sets,
                    role=candidate.role.value,
                )
                for candidate in guomi.candidates
            ),
            unknowns=guomi.unknowns,
        )

    def _differences(
        self, pqc: PQCAssessment, guomi: GuomiAssessment
    ) -> tuple[AssessmentDifference, ...]:
        items: list[AssessmentDifference] = []
        for dimension in DifferenceDimension:
            pqc_summary = self._pqc_summary(pqc, dimension)
            guomi_summary = self._guomi_summary(guomi, dimension)
            shared: tuple[str, ...] = ()
            if pqc_summary and guomi_summary:
                shared = (_DIMENSION_LABELS[dimension],)
            difference = self._difference_text(dimension, pqc_summary, guomi_summary)
            items.append(
                AssessmentDifference(
                    dimension=dimension,
                    pqc_summary=pqc_summary,
                    guomi_summary=guomi_summary,
                    shared=shared,
                    difference=difference,
                )
            )
        return tuple(items)

    @staticmethod
    def _pqc_summary(pqc: PQCAssessment, dimension: DifferenceDimension) -> tuple[str, ...]:
        candidates = pqc.candidates
        if dimension is DifferenceDimension.CANDIDATE:
            if not candidates:
                return (_NO_PQC,)
            values = [
                f"{candidate.algorithm_id} ({', '.join(candidate.parameter_sets)})"
                for candidate in candidates
            ]
            return _unique(values)
        if dimension is DifferenceDimension.DEPLOYMENT:
            context = pqc.context
            deployment_values: list[str] = []
            if context.deployment_protocol:
                deployment_values.append(f"部署协议：{context.deployment_protocol}")
            if context.data_confidentiality_years is not None:
                deployment_values.append(f"数据保密年限：{context.data_confidentiality_years} 年")
            if context.migration_duration_years is not None:
                deployment_values.append(f"迁移周期：{context.migration_duration_years} 年")
            if context.performance_constraints:
                deployment_values.append("性能约束：" + "；".join(context.performance_constraints))
            if context.max_signature_bytes is not None:
                deployment_values.append(f"签名上限：{context.max_signature_bytes} 字节")
            if context.max_public_key_bytes is not None:
                deployment_values.append(f"公钥上限：{context.max_public_key_bytes} 字节")
            if context.max_ciphertext_bytes is not None:
                deployment_values.append(f"密文上限：{context.max_ciphertext_bytes} 字节")
            return tuple(deployment_values)
        if not candidates:
            return (_NO_PQC,)
        keywords = _PQC_DIMENSION_KEYWORDS[dimension]
        values = [
            impact
            for candidate in candidates
            for impact in candidate.impact_scope
            if any(keyword in impact.casefold() for keyword in keywords)
        ]
        return _unique(values) or (_NEEDS_HUMAN_REVIEW,)

    @staticmethod
    def _guomi_summary(guomi: GuomiAssessment, dimension: DifferenceDimension) -> tuple[str, ...]:
        candidates = guomi.candidates
        if dimension is DifferenceDimension.CANDIDATE:
            if not candidates:
                return (_NO_GUOMI,)
            values = [
                f"{candidate.algorithm_id}/{candidate.role.value} "
                f"({', '.join(candidate.parameter_sets)})"
                for candidate in candidates
            ]
            return _unique(values)
        context = guomi.context
        if dimension is DifferenceDimension.DEPLOYMENT:
            deployment_values: list[str] = []
            if context.deployment_protocol:
                deployment_values.append(f"部署协议：{context.deployment_protocol}")
            if context.target_runtime is not None:
                deployment_values.append(f"目标运行时：{context.target_runtime}")
            if context.key_management_constraints:
                deployment_values.append(
                    "密钥管理约束：" + "；".join(context.key_management_constraints)
                )
            if context.data_format_constraints:
                deployment_values.append(
                    "数据格式约束：" + "；".join(context.data_format_constraints)
                )
            return tuple(deployment_values)
        if not candidates:
            return (_NO_GUOMI,)
        scope = _GUOMI_DIMENSIONS.get(dimension)
        if scope is None:
            return (_NEEDS_HUMAN_REVIEW,)
        values = [
            impact.description
            for candidate in candidates
            for impact in candidate.impacts
            if impact.scope is scope
        ]
        return _unique(values) or (_NEEDS_HUMAN_REVIEW,)

    @staticmethod
    def _difference_text(
        dimension: DifferenceDimension,
        pqc: tuple[str, ...],
        guomi: tuple[str, ...],
    ) -> str:
        label = _DIMENSION_LABELS[dimension]
        if pqc == (_NO_PQC,) and guomi == (_NO_GUOMI,):
            return f"{label}：双目标均无候选声明。"
        if not pqc or not guomi:
            return f"{label}：一侧无声明，不能推断等价或可替代。"
        return f"{label}：两侧声明分别保留；差异须由实际协议、实现和互操作证据裁决。"

    def _shared_prerequisites(
        self,
        asset: CryptoAsset,
        pqc: PQCAssessment,
        guomi: GuomiAssessment,
        differences: tuple[AssessmentDifference, ...],
    ) -> tuple[SharedPrerequisite, ...]:
        rule_ids = _dedupe_rule_ids([pqc.rule.rule_id], [guomi.rule.rule_id])
        prerequisites: list[SharedPrerequisite] = []
        for difference in differences:
            if difference.dimension is DifferenceDimension.CANDIDATE:
                continue
            if not difference.pqc_summary or not difference.guomi_summary:
                continue
            if difference.pqc_summary == (_NO_PQC,) or difference.guomi_summary == (_NO_GUOMI,):
                continue
            label = (
                difference.shared[0]
                if difference.shared
                else _DIMENSION_LABELS[difference.dimension]
            )
            description = f"共同评审{label}影响"
            prerequisites.append(
                SharedPrerequisite(
                    prerequisite_id=stable_id(
                        "prereq", asset.asset_id, difference.dimension.value, *rule_ids
                    ),
                    description=description,
                    dimensions=(difference.dimension,),
                    pqc_rule_ids=(pqc.rule.rule_id,),
                    guomi_rule_ids=(guomi.rule.rule_id,),
                )
            )
        if pqc.candidates and guomi.candidates:
            description = "共同确认实际部署协议、互操作边界与失败关闭策略"
            prerequisites.append(
                SharedPrerequisite(
                    prerequisite_id=stable_id(
                        "prereq", asset.asset_id, "deployment-gate", *rule_ids
                    ),
                    description=description,
                    dimensions=(DifferenceDimension.DEPLOYMENT,),
                    pqc_rule_ids=(pqc.rule.rule_id,),
                    guomi_rule_ids=(guomi.rule.rule_id,),
                )
            )
        return tuple(prerequisites)

    def _conflicts(
        self, asset: CryptoAsset, pqc: PQCAssessment, guomi: GuomiAssessment
    ) -> tuple[PlanConflict, ...]:
        conflicts: list[PlanConflict] = []
        usage = asset.usage_type
        both = bool(pqc.candidates and guomi.candidates)
        rule_ids = (pqc.rule.rule_id, guomi.rule.rule_id)
        if both and usage in {UsageType.DIGITAL_SIGNATURE, UsageType.SIGNATURE_VERIFICATION}:
            conflicts.append(
                self._conflict(
                    asset,
                    ConflictKind.EXCLUSIVE_CANDIDATES,
                    ConflictSeverity.REVIEW,
                    "PQC 与 Guomi 各自提出签名候选；两者默认是替代目标，"
                    "只有在明确双签名协议和组合安全证据后才可能并行。",
                    "人工选择目标或提交双签名协议与失败策略评审。",
                    *rule_ids,
                )
            )
        if both and usage in {
            UsageType.KEY_EXCHANGE,
            UsageType.KEY_ENCAPSULATION,
            UsageType.PUBLIC_KEY_ENCRYPTION,
            UsageType.PUBLIC_KEY_DECRYPTION,
        }:
            conflicts.append(
                self._conflict(
                    asset,
                    ConflictKind.HYBRID_PROOF_REQUIRED,
                    ConflictSeverity.BLOCKING,
                    "两侧均提出密钥建立候选；并列启用不是混合方案的安全证明。",
                    "补齐组合器定义、协议 profile、密钥派生、身份绑定、失败关闭与"
                    "互操作证据后再评审。",
                    *rule_ids,
                )
            )
        if both and usage is UsageType.CERTIFICATE:
            conflicts.append(
                self._conflict(
                    asset,
                    ConflictKind.DUAL_CERTIFICATE_CHAIN,
                    ConflictSeverity.BLOCKING,
                    "证书用途同时出现两个目标候选；双证书链的信任锚与路径验证尚未定义。",
                    "先评审双证书链、用途扩展、吊销和失败关闭策略。",
                    *rule_ids,
                )
            )
        pqc_protocol = pqc.context.deployment_protocol
        guomi_protocol = guomi.context.deployment_protocol
        if pqc_protocol and guomi_protocol and pqc_protocol.casefold() != guomi_protocol.casefold():
            conflicts.append(
                self._conflict(
                    asset,
                    ConflictKind.DEPLOYMENT_PROTOCOL_MISMATCH,
                    ConflictSeverity.BLOCKING,
                    f"PQC 上下文协议为 {pqc_protocol}，Guomi 上下文协议为 {guomi_protocol}；"
                    "没有证明二者可在同一部署路径中共存。",
                    "统一实际部署协议，或拆分为独立部署路径并分别验证。",
                    *rule_ids,
                )
            )
        unknowns = _unique((*pqc.unknowns, *guomi.unknowns))
        if unknowns:
            conflicts.append(
                self._conflict(
                    asset,
                    ConflictKind.UNKNOWN_CONTEXT,
                    ConflictSeverity.REVIEW,
                    "评估仍含未知事实：" + "、".join(unknowns),
                    "补齐未知事实并重新评估；不得用默认值填补。",
                    *rule_ids,
                )
            )
        return tuple(conflicts)

    @staticmethod
    def _conflict(
        asset: CryptoAsset,
        kind: ConflictKind,
        severity: ConflictSeverity,
        description: str,
        resolution: str,
        *rule_ids: str,
    ) -> PlanConflict:
        return PlanConflict(
            conflict_id=stable_id("conf", asset.asset_id, kind.value, *rule_ids),
            kind=kind,
            severity=severity,
            description=description,
            pqc_rule_ids=(rule_ids[0],),
            guomi_rule_ids=(rule_ids[1],),
            resolution=resolution,
        )

    def _mixed_schemes(
        self, asset: CryptoAsset, pqc: PQCAssessment, guomi: GuomiAssessment
    ) -> tuple[MixedSchemeAnalysis, ...]:
        if not pqc.candidates or not guomi.candidates:
            return ()
        pqc_ids = [candidate.algorithm_id for candidate in pqc.candidates]
        guomi_ids = [candidate.algorithm_id for candidate in guomi.candidates]
        analyses: list[MixedSchemeAnalysis] = []
        for scheme in self.pack.mixed_schemes:
            if not scheme.enabled or asset.usage_type not in scheme.usages:
                continue
            if not set(pqc_ids).issubset(set(scheme.pqc_algorithms)):
                continue
            if not set(guomi_ids).issubset(set(scheme.guomi_algorithms)):
                continue
            analyses.append(
                MixedSchemeAnalysis(
                    scheme_id=scheme.scheme_id,
                    pattern=scheme.pattern,
                    asset_id=asset.asset_id,
                    pqc_algorithm_ids=tuple(scheme.pqc_algorithms),
                    guomi_algorithm_ids=tuple(scheme.guomi_algorithms),
                    protocol_basis=scheme.references,
                    required_security_evidence=scheme.required_security_evidence,
                    protocol_requirements=scheme.protocol_requirements,
                    limitations=scheme.limitations,
                )
            )
        return tuple(analyses)

    @staticmethod
    def _outcome(
        asset: CryptoAsset, pqc: PQCAssessment, guomi: GuomiAssessment
    ) -> ComparisonOutcome:
        pqc_candidates = bool(pqc.candidates)
        guomi_candidates = bool(guomi.candidates)
        if pqc_candidates and guomi_candidates:
            if asset.usage_type in {
                UsageType.KEY_EXCHANGE,
                UsageType.KEY_ENCAPSULATION,
                UsageType.PUBLIC_KEY_ENCRYPTION,
                UsageType.PUBLIC_KEY_DECRYPTION,
            }:
                return ComparisonOutcome.HYBRID_REVIEW
            if asset.usage_type in {
                UsageType.DIGITAL_SIGNATURE,
                UsageType.SIGNATURE_VERIFICATION,
            }:
                return ComparisonOutcome.ALTERNATIVE
            return ComparisonOutcome.COMPLEMENTARY
        if pqc_candidates or guomi_candidates:
            return ComparisonOutcome.SINGLE_TARGET
        if pqc.exposure == "already_standardized_pqc" and guomi.exposure == "guomi_algorithm":
            return ComparisonOutcome.ALREADY_MULTI_TARGET
        if pqc.verdict == "no_unconditional_replacement" and guomi.verdict == "not_applicable":
            return ComparisonOutcome.NO_ACTION
        return ComparisonOutcome.UNKNOWN


def mixed_scheme_patterns() -> tuple[str, ...]:
    return tuple(pattern.value for pattern in MixedSchemePattern)
