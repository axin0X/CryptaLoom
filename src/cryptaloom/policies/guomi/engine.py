"""Deterministic Guomi engineering assessment over semantic crypto assets.

Guomi and PQC share assets but not conclusions: this engine never emits PQC
migration verdicts, never selects a parameter set, never rewrites code, and
never treats a Guomi candidate as proof of compliance.
"""

from __future__ import annotations

from collections.abc import Iterable

from cryptaloom.core.enums import UsageType
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.guomi.loader import GuomiRulePackError, load_guomi_pack
from cryptaloom.policies.guomi.models import (
    GuomiAlgorithmDefinition,
    GuomiAssessment,
    GuomiAssessmentContext,
    GuomiAssessmentRule,
    GuomiCandidate,
    GuomiCandidateRole,
    GuomiImpact,
    GuomiRulePack,
    GuomiRuleTrace,
)


def _unique(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in items if item))


def _unique_impacts(items: Iterable[GuomiImpact]) -> tuple[GuomiImpact, ...]:
    seen: dict[tuple[str, str], GuomiImpact] = {}
    for item in items:
        seen.setdefault((item.scope.value, item.description), item)
    return tuple(seen.values())


def _role_for_usage(usage: UsageType) -> GuomiCandidateRole:
    if usage in {UsageType.DIGITAL_SIGNATURE, UsageType.SIGNATURE_VERIFICATION}:
        return GuomiCandidateRole.SIGNATURE
    if usage is UsageType.KEY_EXCHANGE:
        return GuomiCandidateRole.KEY_EXCHANGE
    if usage is UsageType.KEY_ENCAPSULATION:
        return GuomiCandidateRole.KEY_ENCAPSULATION
    if usage in {UsageType.PUBLIC_KEY_ENCRYPTION, UsageType.PUBLIC_KEY_DECRYPTION}:
        return GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION
    if usage is UsageType.CERTIFICATE:
        return GuomiCandidateRole.CERTIFICATE
    if usage in {UsageType.MESSAGE_DIGEST, UsageType.KDF}:
        return GuomiCandidateRole.HASH
    if usage is UsageType.MAC:
        return GuomiCandidateRole.MAC
    if usage in {UsageType.SYMMETRIC_ENCRYPTION, UsageType.SYMMETRIC_DECRYPTION, UsageType.AEAD}:
        return GuomiCandidateRole.SYMMETRIC
    if usage is UsageType.PROTOCOL:
        return GuomiCandidateRole.PROTOCOL
    return GuomiCandidateRole.UNKNOWN


class GuomiEngine:
    def __init__(self, pack: GuomiRulePack | None = None) -> None:
        self.pack = pack if pack is not None else load_guomi_pack()
        self._algorithms = {item.algorithm_id: item for item in self.pack.algorithms}

    def evaluate(
        self, asset: CryptoAsset, context: GuomiAssessmentContext | None = None
    ) -> GuomiAssessment:
        context = context if context is not None else GuomiAssessmentContext()
        rule = self._select_rule(asset)
        definitions = [self._algorithms[item] for item in rule.candidate_ids]
        unknowns = self._unknowns(asset, rule, context)
        impacts = self._impacted_components(asset)
        candidates = tuple(
            self._candidate(rule, algorithm, asset, context) for algorithm in definitions
        )
        manual_review: list[str] = list(rule.preconditions)
        if unknowns:
            manual_review.append("人工补齐未知上下文并确认实际协议、证书与参数集")
        if rule.candidate_ids:
            manual_review.append(
                "候选方案不是自动替换指令；须评审接口、证书、协议、密钥管理和数据格式影响"
            )
        rationale = [rule.rationale]
        if context.deployment_protocol:
            rationale.append(
                f"部署协议上下文：{context.deployment_protocol}；须确认对应 TLCP/TLS profile"
            )
        if rule.verdict == "already_guomi":
            rationale.append("资产已标识为国密算法/协议；本规则只复核上下文，不生成替换候选")
        sm2_role = None
        if not rule.fallback and (
            "sm2" in rule.candidate_ids or asset.algorithm_id.casefold() == "sm2"
        ):
            role = _role_for_usage(asset.usage_type)
            if role in {
                GuomiCandidateRole.SIGNATURE,
                GuomiCandidateRole.KEY_EXCHANGE,
                GuomiCandidateRole.PUBLIC_KEY_ENCRYPTION,
                GuomiCandidateRole.CERTIFICATE,
            }:
                sm2_role = role
        return GuomiAssessment(
            assessment_id=stable_id(
                "guomi",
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
            sm2_role=sm2_role,
            rationale=tuple(rationale),
            candidates=candidates,
            impacted_components=impacts,
            unknowns=_unique(unknowns),
            manual_review=_unique(manual_review),
            limitations=(
                *rule.limitations,
                "本评估是静态工程证据，不构成国密合规认证、密码产品认证或协议安全证明。",
            ),
            rule=GuomiRuleTrace(
                rule_id=rule.rule_id,
                rule_version=rule.rule_version,
                rationale=rule.rationale,
                references=rule.references,
            ),
        )

    def evaluate_many(
        self, assets: Iterable[CryptoAsset], context: GuomiAssessmentContext | None = None
    ) -> tuple[GuomiAssessment, ...]:
        return tuple(
            self.evaluate(asset, context) for asset in sorted(assets, key=lambda x: x.asset_id)
        )

    def _select_rule(self, asset: CryptoAsset) -> GuomiAssessmentRule:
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
            raise GuomiRulePackError(f"ambiguous Guomi rules for {asset.asset_id}: {ids}")
        if matches:
            return matches[0]
        return next(rule for rule in self.pack.rules if rule.fallback)

    def _unknowns(
        self, asset: CryptoAsset, rule: GuomiAssessmentRule, context: GuomiAssessmentContext
    ) -> tuple[str, ...]:
        unknowns = list(asset.unknown_fields)
        if rule.fallback:
            unknowns.append("unsupported_algorithm_or_usage")
        if rule.verdict == "guomi_candidate":
            if context.target_runtime is None:
                unknowns.append("target_runtime")
            if not context.deployment_protocol:
                unknowns.append("deployment_protocol")
        if (
            not rule.fallback
            and asset.algorithm_id.casefold() in {"sm2", "sm9"}
            and asset.usage_type
            in {
                UsageType.DIGITAL_SIGNATURE,
                UsageType.SIGNATURE_VERIFICATION,
            }
            and "user_id" not in asset.parameters
        ):
            unknowns.append("sm2_or_sm9_user_id")
        if not rule.fallback and asset.algorithm_id.casefold() == "sm4":
            if "mode" not in asset.parameters:
                unknowns.append("sm4_mode")
            if "key_size" not in asset.parameters:
                unknowns.append("sm4_key_size")
            if asset.usage_type is UsageType.AEAD and "authentication" not in asset.parameters:
                unknowns.append("sm4_authentication")
        if not rule.fallback and asset.algorithm_id.casefold() in {"zuc", "zuc256"}:
            if "mode" not in asset.parameters:
                unknowns.append("zuc_mode")
            if "iv_size" not in asset.parameters and "iv_required" not in asset.parameters:
                unknowns.append("zuc_iv_size")
        return _unique(unknowns)

    def _candidate(
        self,
        rule: GuomiAssessmentRule,
        algorithm: GuomiAlgorithmDefinition,
        asset: CryptoAsset,
        context: GuomiAssessmentContext,
    ) -> GuomiCandidate:
        role = self._candidate_role(algorithm, asset.usage_type)
        protocol_note = (
            f"确认 {context.deployment_protocol} 对 {algorithm.name} 的 profile、互操作和降级策略"
            if context.deployment_protocol
            else "确认实际部署协议及国密 profile；禁止只替换 API 名称"
        )
        runtime_note = (
            f"在目标运行时 {context.target_runtime} 验证 {algorithm.name} 的版本、API 和证书支持"
            if context.target_runtime
            else "确认目标运行时（GmSSL/Tongsuo/其他）的版本、API 与证书支持"
        )
        preconditions = _unique(
            (*rule.preconditions, *algorithm.preconditions, protocol_note, runtime_note)
        )
        impacts = _unique_impacts((*rule.impacts, *algorithm.impacts))
        checks: list[str] = []
        if context.key_management_constraints:
            checks.append(
                "核对密钥管理约束："
                + "；".join(context.key_management_constraints)
                + "；本规则不生成密钥生命周期方案"
            )
        if context.data_format_constraints:
            checks.append(
                "核对数据格式约束："
                + "；".join(context.data_format_constraints)
                + "；须验证编码、长度与历史数据兼容性"
            )
        return GuomiCandidate(
            algorithm_id=algorithm.algorithm_id,
            name=algorithm.name,
            role=role,
            parameter_sets=algorithm.parameter_sets,
            rationale=algorithm.rationale,
            preconditions=preconditions,
            impacts=impacts,
            tradeoffs=algorithm.tradeoffs,
            constraint_checks=tuple(checks),
            references=algorithm.references,
        )

    @staticmethod
    def _candidate_role(
        algorithm: GuomiAlgorithmDefinition, usage: UsageType
    ) -> GuomiCandidateRole:
        family = algorithm.family.casefold()
        if "stream" in family:
            return GuomiCandidateRole.STREAM
        if "block" in family:
            return GuomiCandidateRole.SYMMETRIC
        if "protocol" in family:
            return GuomiCandidateRole.PROTOCOL
        if "mac" in family:
            return GuomiCandidateRole.MAC
        if "hash" in family:
            return GuomiCandidateRole.HASH
        return _role_for_usage(usage)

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
