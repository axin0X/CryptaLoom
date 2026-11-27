"""Read-only mapping of Guomi technical evidence to selected standard controls."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from cryptaloom.certificates import CertificateSummary
from cryptaloom.core.enums import FindingStatus, ReviewStatus
from cryptaloom.core.models import CryptoAsset
from cryptaloom.guomi_evidence.catalog import (
    load_evidence_mapping,
    load_standard_catalog,
)
from cryptaloom.guomi_evidence.models import (
    ControlClause,
    EvidenceRole,
    EvidenceSelector,
    EvidenceStatus,
    GuomiControlEvidence,
    GuomiControlSpec,
    GuomiEvidenceContext,
    GuomiEvidenceMapping,
    GuomiEvidenceReference,
    GuomiEvidenceReport,
    GuomiEvidenceScope,
    GuomiStandardCatalog,
    canonical_digest,
    make_report_id,
)
from cryptaloom.policies.guomi.models import GuomiAssessment, GuomiProjectAssessment

REPORT_LIMITATION = (
    "本报告只把项目资产、证书和静态配置中的技术证据映射到 GB/T 39786-2021 "
    "第三级/第四级技术子集；不是 GB/T 43206-2023 或密评结论，"
    "未观察到的证据不等于控制项未实施。"
)


class GuomiEvidenceEngine:
    """Compose standard clauses with existing asset, certificate and TLCP evidence."""

    def __init__(
        self,
        catalog: GuomiStandardCatalog | None = None,
        mapping: GuomiEvidenceMapping | None = None,
    ) -> None:
        effective_catalog = catalog if catalog is not None else load_standard_catalog()
        self._catalog = effective_catalog
        self._mapping = (
            mapping if mapping is not None else load_evidence_mapping(catalog=effective_catalog)
        )

    @property
    def catalog(self) -> GuomiStandardCatalog:
        return self._catalog

    @property
    def mapping(self) -> GuomiEvidenceMapping:
        return self._mapping

    def evaluate(
        self,
        *,
        project_id: str,
        context: GuomiEvidenceContext,
        assets: Iterable[CryptoAsset],
        assessment: GuomiProjectAssessment,
        certificate_summary: CertificateSummary | None = None,
        tlcp_configs: Sequence[Mapping[str, Any]] = (),
        tlcp_errors: Sequence[str] = (),
        tools: Mapping[str, Any] | None = None,
    ) -> GuomiEvidenceReport:
        if context.system_level not in self._mapping.supported_levels:
            raise ValueError(
                f"系统等级 {context.system_level} 不在当前映射支持范围内；"
                f"支持 {self._mapping.supported_levels}"
            )
        if assessment.project_id != project_id:
            raise ValueError("project_id does not match the embedded Guomi assessment")

        asset_list = tuple(
            asset
            for asset in assets
            if asset.is_current
            and asset.review_status is not ReviewStatus.REJECTED
            and asset.finding_status is not FindingStatus.SUPPRESSED
        )
        assessment_by_asset = {item.asset_id: item for item in assessment.items}
        scope = self._build_scope(
            context=context,
            assets=asset_list,
            certificate_summary=certificate_summary,
            tlcp_configs=tlcp_configs,
            tlcp_errors=tlcp_errors,
            tools=tools,
        )
        input_digest = self._input_digest(
            context=context,
            assets=asset_list,
            assessment=assessment,
            certificate_summary=certificate_summary,
            tlcp_configs=tlcp_configs,
            tlcp_errors=tlcp_errors,
            tools=tools,
        )
        items = tuple(
            self._evaluate_control(
                control=control,
                context=context,
                assets=asset_list,
                assessment_by_asset=assessment_by_asset,
                certificate_summary=certificate_summary,
                tlcp_configs=tlcp_configs,
                tlcp_errors=tlcp_errors,
                tlcp_input=context.tlcp_input,
                source_asset_count=len(asset_list),
            )
            for control in self._mapping.controls
            for clause in (self._clause_for_level(control, context.system_level),)
            if clause is not None
        )
        status_counts: dict[str, int] = {}
        for item in items:
            status_counts[item.status] = status_counts.get(item.status, 0) + 1

        context_digest = context.digest
        report_id = make_report_id(
            project_id=project_id,
            catalog_id=self._catalog.catalog_id,
            catalog_version=self._catalog.catalog_version,
            mapping_id=self._mapping.mapping_id,
            mapping_version=self._mapping.mapping_version,
            context_digest=context_digest,
            input_digest=input_digest,
        )
        return GuomiEvidenceReport(
            report_id=report_id,
            project_id=project_id,
            catalog_id=self._catalog.catalog_id,
            catalog_version=self._catalog.catalog_version,
            mapping_id=self._mapping.mapping_id,
            mapping_version=self._mapping.mapping_version,
            requirements_standard_id=self._mapping.requirements_standard_id,
            assessment_standard_ids=self._mapping.assessment_standard_ids,
            process_standard_ids=self._mapping.process_standard_ids,
            context=context,
            context_digest=context_digest,
            input_digest=input_digest,
            scope=scope,
            total_controls=len(items),
            status_counts=dict(sorted(status_counts.items())),
            items=items,
            limitation=REPORT_LIMITATION,
        )

    @staticmethod
    def _clause_for_level(control: GuomiControlSpec, level: int) -> ControlClause | None:
        return next((clause for clause in control.clauses if clause.level == level), None)

    def _evaluate_control(
        self,
        *,
        control: GuomiControlSpec,
        context: GuomiEvidenceContext,
        assets: tuple[CryptoAsset, ...],
        assessment_by_asset: Mapping[str, GuomiAssessment],
        certificate_summary: CertificateSummary | None,
        tlcp_configs: Sequence[Mapping[str, Any]],
        tlcp_errors: Sequence[str],
        tlcp_input: bool,
        source_asset_count: int,
    ) -> GuomiControlEvidence:
        clause = self._clause_for_level(control, context.system_level)
        if clause is None:
            raise ValueError("control does not define a clause for the requested level")
        evidence: list[GuomiEvidenceReference] = []
        direct_ids: set[tuple[str, str]] = set()
        supporting_ids: set[tuple[str, str]] = set()
        ambiguous_ids: set[tuple[str, str]] = set()
        traditional_ids: set[tuple[str, str]] = set()
        scope_tokens: list[str] = []
        coverage_values: list[str] = []

        for selector in control.selectors:
            references, ambiguous, traditional, token, coverage = self._selector_evidence(
                selector=selector,
                assets=assets,
                assessment_by_asset=assessment_by_asset,
                certificate_summary=certificate_summary,
                tlcp_configs=tlcp_configs,
                tlcp_errors=tlcp_errors,
                tlcp_input=tlcp_input,
                source_asset_count=source_asset_count,
            )
            if token:
                scope_tokens.append(token)
            coverage_values.append(coverage)
            for reference in references:
                evidence.append(reference)
                key = (reference.kind, reference.ref_id)
                if reference.evidence_role == "direct":
                    direct_ids.add(key)
                else:
                    supporting_ids.add(key)
            for reference in ambiguous:
                evidence.append(reference)
                ambiguous_ids.add((reference.kind, reference.ref_id))
            for reference in traditional:
                evidence.append(reference)
                traditional_ids.add((reference.kind, reference.ref_id))

        unique_evidence = _dedupe_references(evidence)
        coverage = _combine_coverage(coverage_values)
        status, reason = self._status_for(
            control=control,
            coverage=coverage,
            direct_ids=direct_ids,
            supporting_ids=supporting_ids,
            ambiguous_ids=ambiguous_ids,
            traditional_ids=traditional_ids,
        )
        if status == "not_assessable":
            reason = reason or control.not_assessable_reason or "没有可用于该控制项的证据源"
        rationale = self._rationale(
            status=status,
            direct_count=len(direct_ids),
            supporting_count=len(supporting_ids),
            ambiguous_count=len(ambiguous_ids),
            traditional_count=len(traditional_ids),
        )

        return GuomiControlEvidence(
            control_id=control.control_id,
            title=control.title,
            layer=control.layer,
            requirement=control.requirement,
            standard_id=self._mapping.requirements_standard_id,
            clause=clause.clause,
            level=clause.level,
            strength=clause.strength,
            status=status,
            coverage=coverage,
            evidence=(
                tuple(unique_evidence)
                if status not in {"no_evidence_in_scope", "not_assessable"}
                else ()
            ),
            scope=tuple(_unique_strings(scope_tokens)),
            limitations=control.limitations,
            manual_review=control.manual_review,
            rationale=rationale,
            not_assessable_reason=reason if status == "not_assessable" else None,
        )

    def _selector_evidence(
        self,
        *,
        selector: EvidenceSelector,
        assets: tuple[CryptoAsset, ...],
        assessment_by_asset: Mapping[str, GuomiAssessment],
        certificate_summary: CertificateSummary | None,
        tlcp_configs: Sequence[Mapping[str, Any]],
        tlcp_errors: Sequence[str],
        tlcp_input: bool,
        source_asset_count: int,
    ) -> tuple[
        list[GuomiEvidenceReference],
        list[GuomiEvidenceReference],
        list[GuomiEvidenceReference],
        str,
        str,
    ]:
        references: list[GuomiEvidenceReference] = []
        ambiguous: list[GuomiEvidenceReference] = []
        traditional: list[GuomiEvidenceReference] = []

        if selector.kind == "asset":
            token = f"source_assets={source_asset_count}"
            coverage = "full" if source_asset_count else "none"
            for asset in assets:
                if asset.finding_status is FindingStatus.SUPPRESSED:
                    continue
                if asset.algorithm_id not in selector.algorithms:
                    continue
                if asset.usage_type.value not in selector.usages:
                    continue
                item = assessment_by_asset.get(asset.asset_id)
                if item is None or item.exposure != "guomi_algorithm":
                    continue
                reference = _asset_reference(asset, evidence_role=selector.directness)
                if asset.is_confirmed and item.verdict == "already_guomi":
                    references.append(reference)
                else:
                    ambiguous.append(_asset_reference(asset, evidence_role="ambiguous"))
            for asset in assets:
                if asset.finding_status is FindingStatus.SUPPRESSED:
                    continue
                if asset.algorithm_id in selector.algorithms:
                    continue
                if asset.usage_type.value not in selector.usages:
                    continue
                item = assessment_by_asset.get(asset.asset_id)
                if item is None or item.exposure != "traditional_algorithm":
                    continue
                traditional.append(_traditional_reference(asset))
            return references, ambiguous, traditional, token, coverage

        if selector.kind == "certificate":
            if certificate_summary is None or certificate_summary.status == "not_requested":
                return [], [], [], "certificates=not_requested", "none"
            sm2_certificates = [
                record for record in certificate_summary.certificates if record.is_sm2
            ]
            references.extend(
                GuomiEvidenceReference(
                    kind="certificate",
                    ref_id=record.certificate_id,
                    summary=(
                        f"SM2 证书 subject={record.subject} curve={record.curve_name}; "
                        "仅解析结构，未验证信任链"
                    ),
                    evidence_role=selector.directness,
                )
                for record in sm2_certificates
            )
            token = (
                f"certificates={certificate_summary.status}"
                f"({len(certificate_summary.certificates)})"
            )
            coverage = "partial" if certificate_summary.status == "partial" else "full"
            return references, [], [], token, coverage

        if selector.kind == "tlcp_config":
            if not tlcp_input:
                return [], [], [], "tlcp_configs=not_requested", "none"
            references.extend(
                GuomiEvidenceReference(
                    kind="tlcp_config",
                    ref_id=str(config.get("report_id", "unknown")),
                    summary="TLCP/TLS 静态配置证据；未建立网络连接，未验证运行时生效",
                    evidence_role=selector.directness,
                )
                for config in tlcp_configs
                if bool(config.get("has_tlcp_evidence"))
            )
            token = f"tlcp_configs={len(tlcp_configs)};errors={len(tlcp_errors)}"
            coverage = "partial" if tlcp_errors or not tlcp_configs else "full"
            return references, [], [], token, coverage

    def _status_for(
        self,
        *,
        control: GuomiControlSpec,
        coverage: str,
        direct_ids: set[tuple[str, str]],
        supporting_ids: set[tuple[str, str]],
        ambiguous_ids: set[tuple[str, str]],
        traditional_ids: set[tuple[str, str]],
    ) -> tuple[EvidenceStatus, str | None]:
        if control.status_ceiling == "not_assessable":
            return "not_assessable", control.not_assessable_reason
        if direct_ids and control.status_ceiling != "manual_review":
            return "evidence_observed", None
        if direct_ids or supporting_ids or ambiguous_ids or traditional_ids:
            return "manual_review", None
        if coverage in {"full", "partial"}:
            return "no_evidence_in_scope", None
        return "not_assessable", "没有提供该控制项所需的资产、证书或 TLCP 配置证据"

    @staticmethod
    def _rationale(
        *,
        status: str,
        direct_count: int,
        supporting_count: int,
        ambiguous_count: int,
        traditional_count: int,
    ) -> str:
        if status == "evidence_observed":
            other_count = supporting_count + ambiguous_count + traditional_count
            suffix = f"，另有 {other_count} 条支持性、候选或传统算法证据" if other_count else ""
            return (
                f"观察到 {direct_count} 条直接国密技术证据{suffix}；"
                "仅表示机制存在，不表示控制项已满足。"
            )
        if status == "manual_review":
            counts = (
                f"直接 {direct_count} 条、支持性/候选 {supporting_count + ambiguous_count} 条、"
                f"传统算法 {traditional_count} 条"
            )
            return f"证据计数：{counts}；需人工确认控制项实现。"
        if status == "no_evidence_in_scope":
            return "在已扫描/已提供的范围内未发现匹配证据；不能据此判定控制项缺失。"
        return "当前输入或静态分析能力不足以评估该控制项。"

    def _build_scope(
        self,
        *,
        context: GuomiEvidenceContext,
        assets: tuple[CryptoAsset, ...],
        certificate_summary: CertificateSummary | None,
        tlcp_configs: Sequence[Mapping[str, Any]],
        tlcp_errors: Sequence[str],
        tools: Mapping[str, Any] | None,
    ) -> GuomiEvidenceScope:
        certificate_status = (
            certificate_summary.status if certificate_summary is not None else "not_requested"
        )
        tlcp_status = _tlcp_status(context.tlcp_input, tlcp_configs, tlcp_errors)
        tool_available: list[str] = []
        if tools is not None:
            tool_available = sorted(
                str(tool["name"])
                for tool in tools.get("tools", [])
                if isinstance(tool, Mapping) and tool.get("status") == "available"
            )
        return GuomiEvidenceScope(
            source_asset_count=len(assets),
            certificate_status=certificate_status,
            certificate_count=(
                len(certificate_summary.certificates) if certificate_summary is not None else 0
            ),
            tlcp_status=tlcp_status,
            tlcp_config_count=len(tlcp_configs),
            tlcp_error_count=len(tlcp_errors),
            tools_probed=context.tools_probed,
            tool_available=tuple(tool_available),
            note=(
                "报告范围由项目资产和显式输入决定；未提供的证书/TLCP 配置对应控制项可能显示 "
                "no_evidence_in_scope 或 not_assessable，不能解释为控制项缺失。"
            ),
        )

    def _input_digest(
        self,
        *,
        context: GuomiEvidenceContext,
        assets: tuple[CryptoAsset, ...],
        assessment: GuomiProjectAssessment,
        certificate_summary: CertificateSummary | None,
        tlcp_configs: Sequence[Mapping[str, Any]],
        tlcp_errors: Sequence[str],
        tools: Mapping[str, Any] | None,
    ) -> str:
        eligible_asset_ids = {asset.asset_id for asset in assets}
        payload: dict[str, Any] = {
            "catalog_id": self._catalog.catalog_id,
            "catalog_version": self._catalog.catalog_version,
            "mapping_id": self._mapping.mapping_id,
            "mapping_version": self._mapping.mapping_version,
            "context": context.model_dump(mode="json"),
            "assets": sorted(
                (
                    asset.asset_id,
                    asset.algorithm_id,
                    asset.usage_type.value,
                    asset.finding_status.value,
                    asset.confidence_level.value,
                    asset.review_status.value,
                )
                for asset in assets
            ),
            "assessments": sorted(
                (item.asset_id, item.assessment_id)
                for item in assessment.items
                if item.asset_id in eligible_asset_ids
            ),
            "certificates": (
                []
                if certificate_summary is None
                else sorted(
                    (record.certificate_id, record.is_sm2)
                    for record in certificate_summary.certificates
                )
            ),
            "certificate_status": (
                certificate_summary.status if certificate_summary is not None else "not_requested"
            ),
            "certificate_errors": (
                [] if certificate_summary is None else sorted(certificate_summary.errors)
            ),
            "certificate_count": (
                0 if certificate_summary is None else len(certificate_summary.certificates)
            ),
            "tlcp": sorted(
                (str(config.get("report_id", "")), str(config.get("content_sha256", "")))
                for config in tlcp_configs
            ),
            "tlcp_errors": sorted(tlcp_errors),
            "tools": (
                []
                if tools is None
                else sorted(
                    (
                        str(tool.get("name", "")),
                        str(tool.get("status", "")),
                        str(tool.get("version", "")),
                    )
                    for tool in tools.get("tools", [])
                    if isinstance(tool, Mapping)
                )
            ),
        }
        return canonical_digest(payload)


def _asset_reference(asset: CryptoAsset, *, evidence_role: EvidenceRole) -> GuomiEvidenceReference:
    return GuomiEvidenceReference(
        kind="asset",
        ref_id=asset.asset_id,
        summary=(
            f"{asset.algorithm_id}/{asset.usage_type.value}；"
            f"{asset.finding_status.value}；review={asset.review_status.value}；"
            f"confidence={asset.confidence_level.value}"
        ),
        evidence_role=evidence_role,
        confidence=asset.confidence_level.value,
    )


def _traditional_reference(asset: CryptoAsset) -> GuomiEvidenceReference:
    return GuomiEvidenceReference(
        kind="asset",
        ref_id=asset.asset_id,
        summary=(
            f"传统算法 {asset.algorithm_id}/{asset.usage_type.value}；"
            "属于迁移候选，不是国密技术证据"
        ),
        evidence_role="traditional",
        confidence=asset.confidence_level.value,
    )


def _dedupe_references(
    references: Iterable[GuomiEvidenceReference],
) -> list[GuomiEvidenceReference]:
    role_priority: dict[EvidenceRole, int] = {
        "traditional": 0,
        "ambiguous": 1,
        "supporting": 2,
        "direct": 3,
    }
    seen: dict[tuple[str, str], GuomiEvidenceReference] = {}
    for reference in references:
        key = (reference.kind, reference.ref_id)
        previous = seen.get(key)
        if (
            previous is None
            or role_priority[reference.evidence_role] > role_priority[previous.evidence_role]
        ):
            seen[key] = reference
    return list(seen.values())


def _unique_strings(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _combine_coverage(values: Iterable[str]) -> str:
    rank = {"none": 0, "partial": 1, "full": 2}
    best = max(values, key=lambda value: rank[value], default="none")
    return best


def _tlcp_status(
    tlcp_input: bool,
    configs: Sequence[Mapping[str, Any]],
    errors: Sequence[str],
) -> str:
    if not tlcp_input and not configs and not errors:
        return "not_requested"
    if errors or not configs:
        return "partial"
    return "completed"
