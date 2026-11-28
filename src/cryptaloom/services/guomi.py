"""Read-only Guomi orchestration shared by CLI, API and reports."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from cryptaloom.adapters.guomi_tools import GuomiToolReport, probe_guomi_tools
from cryptaloom.adapters.tlcp import TlcpConfigReport, parse_tlcp_config
from cryptaloom.certificates import (
    CertificateChain,
    CertificateFileReport,
    CertificateSummary,
    build_chain,
    parse_certificates,
)
from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.guomi import (
    GuomiAssessment,
    GuomiAssessmentContext,
    GuomiEngine,
    GuomiProjectAssessment,
)
from cryptaloom.services.assets import AssetService, asset_snapshot_digest
from cryptaloom.storage.repositories import ProjectRepository

PROJECT_LIMITATION = (
    "Guomi 评估基于已发现资产、版本化规则包和可选上下文，是静态工程证据；"
    "不是国密合规认证、密码产品认证、协议安全证明或替换完成证明。"
    "证书解析只记录结构与名称链，不验证 SM2 签名、信任锚、吊销或主机名；"
    "TLCP 只做静态配置检查，网络探测必须由用户显式触发，本版本不发起网络连接。"
)

TOOL_LIMITATION = (
    "GmSSL/Tongsuo/OpenSSL 探测仅执行本机 --version；外部工具不可用时，"
    "Guomi 结论降级为规则、证书和配置静态证据，不执行运行时密码运算。"
)


class GuomiService:
    def __init__(
        self,
        projects: ProjectRepository,
        assets: AssetService,
        engine: GuomiEngine | None = None,
    ) -> None:
        self._projects = projects
        self._assets = assets
        self._engine = engine if engine is not None else GuomiEngine()

    @property
    def engine(self) -> GuomiEngine:
        return self._engine

    def evaluate(
        self, asset: CryptoAsset, context: GuomiAssessmentContext | None = None
    ) -> GuomiAssessment:
        return self._engine.evaluate(asset, context)

    def evaluate_asset(
        self, asset_id: str, context: GuomiAssessmentContext | None = None
    ) -> GuomiAssessment:
        return self._engine.evaluate(self._assets.get(asset_id), context)

    def assess_project(
        self, project_id: str, context: GuomiAssessmentContext | None = None
    ) -> GuomiProjectAssessment:
        self._projects.get(project_id)
        return self.assess_snapshot(project_id, self._assets.for_project(project_id), context)

    def assess_snapshot(
        self,
        project_id: str,
        assets: Iterable[CryptoAsset],
        context: GuomiAssessmentContext | None = None,
    ) -> GuomiProjectAssessment:
        effective = context if context is not None else GuomiAssessmentContext()
        snapshot = tuple(assets)
        items = self._engine.evaluate_many(snapshot, effective)
        verdict_counts: dict[str, int] = {}
        exposure_counts: dict[str, int] = {}
        for item in items:
            verdict_counts[item.verdict] = verdict_counts.get(item.verdict, 0) + 1
            exposure_counts[item.exposure] = exposure_counts.get(item.exposure, 0) + 1
        return GuomiProjectAssessment(
            project_id=project_id,
            rule_pack_id=self._engine.pack.rule_pack_id,
            rule_pack_version=self._engine.pack.rule_pack_version,
            context=effective,
            context_digest=effective.digest,
            snapshot_digest=asset_snapshot_digest(snapshot),
            total=len(items),
            items=items,
            verdict_counts=dict(sorted(verdict_counts.items())),
            exposure_counts=dict(sorted(exposure_counts.items())),
            limitation=PROJECT_LIMITATION,
        )

    def certificate_summary(self, paths: Iterable[str | Path] = ()) -> CertificateSummary:
        requested = tuple(str(path) for path in paths)
        if not requested:
            return CertificateSummary(
                status="not_requested",
                limitation="未提供证书路径；未解析任何 SM2 证书或证书链。",
            )
        files: list[CertificateFileReport] = []
        records_by_id: dict[str, Any] = {}
        chains: list[CertificateChain] = []
        errors: list[str] = []
        for raw_path in requested:
            path = Path(raw_path)
            try:
                data = path.read_bytes()
            except OSError as exc:
                message = f"{path}: 无法读取证书文件: {exc}"
                errors.append(message)
                files.append(CertificateFileReport(path=str(path), errors=(message,)))
                continue
            records, parse_errors = parse_certificates(data, source=str(path))
            for record in records:
                records_by_id[record.certificate_id] = record
            file_errors = tuple(parse_errors)
            files.append(
                CertificateFileReport(
                    path=str(path),
                    certificate_ids=tuple(record.certificate_id for record in records),
                    errors=file_errors,
                )
            )
            errors.extend(file_errors)
            if records:
                chain = build_chain(records)
                chains.append(chain)
                if not chain.linkage_complete:
                    errors.append(f"{path}: 证书链 linkage 不完整（仅按名称匹配）")
        parsed = tuple(records_by_id.values())
        status: str
        if errors or any(not chain.linkage_complete for chain in chains):
            status = "partial"
        elif parsed:
            status = "completed"
        else:
            status = "partial"
        return CertificateSummary(
            status=status,
            requested_paths=requested,
            files=tuple(files),
            certificates=parsed,
            chains=tuple(chains),
            errors=tuple(errors),
            limitation=(
                "证书结论仅来自 DER/PEM 结构与 issuer/subject 名称链；"
                "未验证 SM2 签名、信任锚、吊销、主机名或证书策略，不能作为合规或信任结论。"
            ),
        )

    def tlcp_reports(
        self, paths: Iterable[str | Path] = ()
    ) -> tuple[tuple[TlcpConfigReport, ...], tuple[str, ...]]:
        reports: list[TlcpConfigReport] = []
        errors: list[str] = []
        for raw_path in paths:
            path = Path(raw_path)
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                errors.append(f"{path}: 无法读取 TLCP 配置: {exc}")
                continue
            reports.append(parse_tlcp_config(content, source=str(path)))
        return tuple(reports), tuple(errors)

    def inspect_evidence(
        self,
        *,
        certificate_paths: Iterable[str | Path] = (),
        tlcp_paths: Iterable[str | Path] = (),
        probe_tools: bool = False,
    ) -> dict[str, Any]:
        certificates = self.certificate_summary(certificate_paths)
        tlcp_reports, tlcp_errors = self.tlcp_reports(tlcp_paths)
        tool_report: GuomiToolReport | None = probe_guomi_tools() if probe_tools else None
        return {
            "certificates": certificates.model_dump(mode="json"),
            "tlcp_configs": [
                {
                    **asdict(report),
                    "has_tlcp_evidence": report.has_tlcp_evidence,
                    "needs_review": report.needs_review,
                }
                for report in tlcp_reports
            ],
            "tlcp_errors": list(tlcp_errors),
            "tools": None if tool_report is None else asdict(tool_report),
            "limitation": PROJECT_LIMITATION,
            "tool_limitation": TOOL_LIMITATION,
        }
