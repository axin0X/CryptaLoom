"""Deterministic PQC assessment over semantic crypto assets.

The engine never inspects source text, chooses a parameter set, modifies code or
converts evidence strength into risk. All migration mappings live in the pack.
"""

from __future__ import annotations

from collections.abc import Iterable

from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.pqc.loader import PQCRulePackError, load_pqc_pack
from cryptaloom.policies.pqc.models import (
    PQCAlgorithmDefinition,
    PQCAssessment,
    PQCAssessmentContext,
    PQCAssessmentRule,
    PQCCandidate,
    PQCCategory,
    PQCRiskFactor,
    PQCRulePack,
    PQCRuleTrace,
)


def _unique(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in items if item))


class PQCEngine:
    def __init__(self, pack: PQCRulePack | None = None) -> None:
        self.pack = pack if pack is not None else load_pqc_pack()
        self._algorithms = {item.algorithm_id: item for item in self.pack.algorithms}

    def evaluate(
        self, asset: CryptoAsset, context: PQCAssessmentContext | None = None
    ) -> PQCAssessment:
        context = context if context is not None else PQCAssessmentContext()
        rule = self._select_rule(asset)
        algorithms = [self._algorithms[item] for item in rule.candidate_ids]
        risk_factors = self._risk_factors(rule, context)
        unknowns = self._unknowns(asset, rule, context)
        impacts = self._impacted_components(asset)
        candidates = tuple(
            self._candidate(rule, algorithm, context, impacts) for algorithm in algorithms
        )
        if any(candidate.constraint_checks for candidate in candidates):
            unknowns = _unique((*unknowns, "candidate_performance_and_size_fit"))
        manual_review = list(rule.preconditions)
        if unknowns:
            manual_review.append("人工补齐未知上下文并确认适用协议、参数集和迁移窗口")
        if rule.candidate_ids:
            manual_review.append("候选方案不是自动替换指令；须评审互操作、密钥管理与数据格式")
        rationale = [rule.rationale]
        if context.deployment_protocol:
            rationale.append(
                f"部署协议上下文：{context.deployment_protocol}；须确认对应 PQC 协议 profile"
            )
        return PQCAssessment(
            assessment_id=stable_id(
                "pqc",
                asset.asset_id,
                self.pack.rule_pack_version,
                context.digest,
                rule.rule_id,
            ),
            asset_id=asset.asset_id,
            rule_pack_id=self.pack.rule_pack_id,
            rule_pack_version=self.pack.rule_pack_version,
            context=context,
            context_digest=context.digest,
            exposure=rule.exposure,
            verdict=rule.verdict,
            rationale=tuple(rationale),
            risk_factors=tuple(risk_factors),
            candidates=candidates,
            impacted_components=impacts,
            unknowns=unknowns,
            manual_review=_unique(manual_review),
            limitations=rule.limitations,
            rule=PQCRuleTrace(
                rule_id=rule.rule_id,
                rule_version=rule.rule_version,
                rationale=rule.rationale,
                references=rule.references,
            ),
        )

    def evaluate_many(
        self, assets: Iterable[CryptoAsset], context: PQCAssessmentContext | None = None
    ) -> tuple[PQCAssessment, ...]:
        return tuple(
            self.evaluate(asset, context) for asset in sorted(assets, key=lambda x: x.asset_id)
        )

    def _select_rule(self, asset: CryptoAsset) -> PQCAssessmentRule:
        algorithm_id = asset.algorithm_id.lower()
        matches = [
            rule
            for rule in self.pack.rules
            if rule.enabled
            and not rule.fallback
            and algorithm_id in rule.algorithms
            and (not rule.usages or asset.usage_type in rule.usages)
        ]
        if len(matches) > 1:
            ids = ", ".join(rule.rule_id for rule in matches)
            raise PQCRulePackError(f"ambiguous PQC rules for {asset.asset_id}: {ids}")
        if matches:
            return matches[0]
        return next(rule for rule in self.pack.rules if rule.fallback)

    def _risk_factors(
        self, rule: PQCAssessmentRule, context: PQCAssessmentContext
    ) -> list[PQCRiskFactor]:
        factors = [PQCRiskFactor(factor_id="rule_basis", description=rule.risk_summary)]
        if rule.exposure != "quantum_vulnerable":
            return factors
        if rule.category is PQCCategory.KEY_ESTABLISHMENT:
            years = context.data_confidentiality_years
            if years is not None and years > 0:
                factors.append(
                    PQCRiskFactor(
                        factor_id="harvest_now_decrypt_later",
                        description=(
                            f"数据保密期限为 {years} 年；已采集密文可能面临未来解密风险，"
                            "这不表示当前数据已经被攻破"
                        ),
                    )
                )
        duration = context.migration_duration_years
        if duration is not None:
            factors.append(
                PQCRiskFactor(
                    factor_id="migration_duration",
                    description=f"预计迁移需要 {duration} 年；应与业务风险窗口及依赖方协调",
                )
            )
        if (
            rule.category is PQCCategory.KEY_ESTABLISHMENT
            and context.data_confidentiality_years is not None
            and duration is not None
            and duration > context.data_confidentiality_years
        ):
            factors.append(
                PQCRiskFactor(
                    factor_id="migration_window_exceeded",
                    description="预计迁移周期长于数据保密期限，需要提前处理或采取经评审的过渡措施",
                )
            )
        return factors

    def _unknowns(
        self,
        asset: CryptoAsset,
        rule: PQCAssessmentRule,
        context: PQCAssessmentContext,
    ) -> tuple[str, ...]:
        unknowns = list(asset.unknown_fields)
        if rule.exposure == "quantum_vulnerable":
            if context.migration_duration_years is None:
                unknowns.append("migration_duration_years")
            if not context.deployment_protocol:
                unknowns.append("deployment_protocol")
            if (
                rule.category is PQCCategory.KEY_ESTABLISHMENT
                and context.data_confidentiality_years is None
            ):
                unknowns.append("data_confidentiality_years")
        if rule.category is PQCCategory.SYMMETRIC and "key_size" not in asset.parameters:
            unknowns.append("key_size_or_security_target")
        return _unique(unknowns)

    def _candidate(
        self,
        rule: PQCAssessmentRule,
        algorithm: PQCAlgorithmDefinition,
        context: PQCAssessmentContext,
        impacts: tuple[str, ...],
    ) -> PQCCandidate:
        checks: list[str] = []
        if context.max_signature_bytes is not None and rule.category is PQCCategory.SIGNATURE:
            checks.append(
                f"验证所选参数集与编码后的签名尺寸是否不超过 "
                f"{context.max_signature_bytes} 字节；未实测不淘汰候选"
            )
        if context.max_public_key_bytes is not None:
            checks.append(
                f"验证所选参数集与编码后的公钥尺寸是否不超过 {context.max_public_key_bytes} 字节"
            )
        if (
            context.max_ciphertext_bytes is not None
            and rule.category is PQCCategory.KEY_ESTABLISHMENT
        ):
            checks.append(
                f"验证所选参数集与协议封装后的密文尺寸是否不超过 "
                f"{context.max_ciphertext_bytes} 字节"
            )
        if context.performance_constraints:
            constraints = ", ".join(context.performance_constraints)
            checks.append(f"在目标环境对 {constraints} 做基准与互操作验证；静态规则不提供实测性能")
        protocol_precondition = (
            f"确认 {context.deployment_protocol} 的标准化 PQC 接入方式和互操作要求"
            if context.deployment_protocol
            else "确认实际部署协议及其标准化 PQC 接入方式；禁止只替换 API 名称"
        )
        return PQCCandidate(
            algorithm_id=algorithm.algorithm_id,
            parameter_sets=algorithm.parameter_sets,
            rationale=algorithm.rationale,
            preconditions=_unique(
                (*rule.preconditions, *algorithm.preconditions, protocol_precondition)
            ),
            impact_scope=_unique((*rule.impacts, *algorithm.impacts, *impacts)),
            tradeoffs=algorithm.tradeoffs,
            constraint_checks=tuple(checks),
            references=algorithm.references,
        )

    @staticmethod
    def _impacted_components(asset: CryptoAsset) -> tuple[str, ...]:
        return _unique(
            (
                f"component:{asset.component_id}" if asset.component_id else "",
                f"library:{asset.library_id}" if asset.library_id else "",
                f"protocol:{asset.protocol_id}" if asset.protocol_id else "",
                *(f"source:{location.path}" for location in asset.source_locations),
            )
        )
