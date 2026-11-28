"""JSON and self-contained HTML reports for one scan snapshot."""

# The standalone HTML template intentionally keeps related markup on one line.
# ruff: noqa: E501

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from typing import Any, Literal
from urllib.parse import quote

from cryptaloom.cbom import CbomExport, build_cbom, validate_cbom
from cryptaloom.core.enums import GraphNodeKind, ScanStatus
from cryptaloom.core.models import CryptoAsset, Finding
from cryptaloom.detection.benchmark import benchmark_status
from cryptaloom.discovery.walker import MAX_ENTRIES_PER_SCAN
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.inventory.validation import DEFAULT_MAX_EDGES, DEFAULT_MAX_NODES
from cryptaloom.policies.guomi import GuomiAssessmentContext
from cryptaloom.policies.pqc import PQCAssessmentContext
from cryptaloom.services.assets import AssetService
from cryptaloom.services.guomi import GuomiService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.pqc import PQCService
from cryptaloom.storage.repositories import (
    FindingRepository,
    ProjectRepository,
    ScanRepository,
)

ReportFormat = Literal["json", "html", "sarif", "cbom"]

#: Findings are capped for a standalone artifact, but the cap is now explicit in
#: the payload and HTML instead of silently changing the meaning of a count.
MAX_REPORT_FINDINGS = 100_000

_LIMITATIONS = [
    "静态命中不证明代码在运行时执行；confidence_level 只表示证据强度，不是风险或合规等级。",
    "依赖声明与链接线索不等于密码算法已经被使用。",
    "PQC 评估基于资产用途、规则包和报告默认上下文，不表示迁移已经开始或完成，也不自动选定参数集。",
    "Guomi 评估是独立静态工程 profile，不复用 PQC 迁移结论，也不构成国密合规认证、密码产品认证或协议安全证明；证书只做结构与名称链解析，TLCP 只做静态配置检查，未发起网络探测。",
    "资产清单在 completed/partial 扫描时是从项目起点到本报告扫描的 findings 重算出的时点快照；非权威扫描只展示项目当前权威基线，不代表该扫描结果。",
    "复核状态取报告生成时的项目级最新人工决定，不是所选扫描时点的历史值；同一扫描在不同时间导出可能不同。",
    "关系图是项目当前图；若图中 scan_id 与本报告不同，报告会明确标出，不能把该图当作本次扫描的独立图。",
    "函数调用图只包含静态解析到唯一目标的直接调用；C/C++ 跨翻译单元调用仅当项目提供"
    " `compile_commands.json` 且启用可选 libclang 后端时按 USR 唯一证明连边，其余情形不连边；"
    "动态分派、函数指针、反射不连边，不代表完整程序分析或运行时调用证明。",
    "证据只保留脱敏摘要，不包含密钥、口令或完整敏感源码。",
]


@dataclass(frozen=True, slots=True)
class RenderedReport:
    text: str
    media_type: str
    extension: str
    payload: dict[str, Any]
    #: Populated only for ``format="cbom"``: the derived BOM, its warnings and
    #: export summary. Other formats keep this ``None``.
    cbom: CbomExport | None = None


class ReportService:
    def __init__(
        self,
        projects: ProjectRepository,
        scans: ScanRepository,
        findings: FindingRepository,
        assets: AssetService,
        graph: GraphService,
        *,
        version: str,
        pqc: PQCService | None = None,
        guomi: GuomiService | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._projects = projects
        self._scans = scans
        self._findings = findings
        self._assets = assets
        self._graph = graph
        self._pqc = pqc if pqc is not None else PQCService(projects, assets)
        self._guomi = guomi if guomi is not None else GuomiService(projects, assets)
        self._version = version
        self._clock = clock or (lambda: datetime.now(UTC))

    def build(self, scan_id: str, *, finding_limit: int | None = None) -> dict[str, Any]:
        run = self._scans.get(scan_id)
        project = self._projects.get(run.project_id)
        if finding_limit is not None and finding_limit < 1:
            raise ValueError("finding_limit must be at least 1")
        exported_limit = (
            MAX_REPORT_FINDINGS
            if finding_limit is None
            else min(finding_limit, MAX_REPORT_FINDINGS)
        )
        findings = self._findings.for_scan(scan_id, limit=exported_limit)
        findings_total = self._findings.count_for_scan(scan_id)
        findings_truncated = findings_total > len(findings)
        authoritative_scan = run.status in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}
        if authoritative_scan:
            snapshot_findings = self._findings.for_project_through_scan(run.project_id, scan_id)
            asset_scope = "selected_scan"
            asset_snapshot = "findings through the selected scan"
            asset_as_of_scan_id: str | None = run.scan_id
        else:
            # Failed/cancelled scans never publish an authoritative asset
            # snapshot. Show the project's current authoritative baseline and
            # label it as such instead of attaching it to the failed scan.
            snapshot_findings = self._findings.for_project(run.project_id)
            asset_scope = "project_current"
            asset_snapshot = (
                "project current authoritative findings (selected scan did not publish assets)"
            )
            asset_as_of_scan_id = None
        aggregates = aggregate_assets(run.project_id, snapshot_findings)
        review_index = self._assets.review_index(run.project_id)
        finding_by_id = {finding.finding_id: finding for finding in snapshot_findings}
        asset_items: list[dict[str, Any]] = []
        snapshot_assets: list[CryptoAsset] = []
        for aggregate in aggregates:
            asset = aggregate.asset
            stored_review = review_index.get(asset.asset_id)
            if stored_review is not None:
                asset = asset.model_copy(update={"review_status": stored_review})
            snapshot_assets.append(asset)
            asset_items.append(
                _asset_entry(
                    asset,
                    [finding_by_id[finding_id] for finding_id in aggregate.finding_ids],
                )
            )
        pqc_assessment = self._pqc.assess_snapshot(
            run.project_id, snapshot_assets, PQCAssessmentContext()
        )
        pqc_by_asset = {item.asset_id: item for item in pqc_assessment.items}
        guomi_assessment = self._guomi.assess_snapshot(
            run.project_id, snapshot_assets, GuomiAssessmentContext()
        )
        guomi_by_asset = {item.asset_id: item for item in guomi_assessment.items}
        for item in asset_items:
            pqc_payload = pqc_by_asset[item["asset_id"]].model_dump(mode="json")
            pqc_payload["context_scope"] = "default"
            item["pqc_assessment"] = pqc_payload
            guomi_payload = guomi_by_asset[item["asset_id"]].model_dump(mode="json")
            guomi_payload["context_scope"] = "default"
            item["guomi_assessment"] = guomi_payload
        graph = self._graph.view(
            run.project_id, node_limit=DEFAULT_MAX_NODES, edge_limit=DEFAULT_MAX_EDGES
        )
        graph_scan_id = None if graph.build is None else graph.build.scan_id
        graph_from_report_scan = graph_scan_id == run.scan_id
        # The view's own flag only covers paging past the builder caps. A graph
        # stored under the builder's cap must still report truncation here,
        # otherwise a report silently drops the cap warning the scan recorded.
        graph_truncated = graph.truncated or bool(graph.build is not None and graph.build.truncated)
        graph_counts = {
            "nodes": graph.node_count,
            "edges": graph.edge_count,
            "matched_nodes": graph.matched_nodes,
            "matched_edges": graph.matched_edges,
            "by_kind": graph.by_kind,
            "by_relation": graph.by_relation,
        }
        project_node = next(
            (node for node in graph.nodes if node.kind is GraphNodeKind.PROJECT), None
        )
        project_graph_properties = {} if project_node is None else project_node.properties
        call_graph = {
            "symbols_total": run.summary.get("symbols_total", graph.by_kind.get("function", 0)),
            "functions": graph.by_kind.get("function", 0),
            "defines": graph.by_relation.get("defines", 0),
            "calls_function": graph.by_relation.get("calls_function", 0),
            "call_graph_edges": graph.by_relation.get("calls_function", 0),
            "propagates_crypto_context": graph.by_relation.get("propagates_crypto_context", 0),
            "uses_asset": graph.by_relation.get("uses_asset", 0),
            "call_sites_total": run.summary.get(
                "call_sites_total", project_graph_properties.get("call_sites_total")
            ),
            "call_sites_resolved": run.summary.get(
                "call_sites_resolved", project_graph_properties.get("call_sites_resolved")
            ),
            "call_sites_unresolved": run.summary.get(
                "call_sites_unresolved", project_graph_properties.get("call_sites_unresolved")
            ),
            "call_sites_ambiguous": run.summary.get(
                "call_sites_ambiguous", project_graph_properties.get("call_sites_ambiguous")
            ),
            "call_sites_external": run.summary.get(
                "call_sites_external", project_graph_properties.get("call_sites_external")
            ),
            "counts_may_be_page_limited": graph.truncated,
            "note": (
                "只包含静态解析到唯一目标的直接调用；C/C++ 跨翻译单元调用"
                + (
                    "本次已启用（compile_commands.json + libclang）。"
                    if run.summary.get("compile_commands_used")
                    else "在未提供编译数据库或未启用 libclang 时不连边。"
                )
                + "动态分派、函数指针、反射不连边。unresolved/ambiguous/external 是未连边的调用点"
                "计数，不是缺陷数。"
            ),
        }
        current_summary = self._assets.summary(run.project_id)
        detection_enabled = "findings_total" in run.summary
        return {
            "report_schema": "cryptaloom.report/v1",
            "generated_at": self._clock().isoformat(),
            "generator": {"name": "CryptaLoom", "version": self._version},
            "scan_id": run.scan_id,
            "project_id": run.project_id,
            "status": run.status.value,
            "started_at": run.started_at.isoformat(),
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "scanner_version": run.scanner_version,
            "rule_pack_versions": run.rule_pack_versions,
            "summary": run.summary,
            "scope": run.scope.model_dump(mode="json") if run.scope else None,
            "errors": list(run.errors),
            "warnings": list(run.warnings),
            "project": project.model_dump(mode="json"),
            "report_scope": {
                "asset_snapshot": asset_snapshot,
                "asset_as_of_scan_id": asset_as_of_scan_id,
                "asset_scope": asset_scope,
                "graph_snapshot": (
                    "selected scan" if graph_from_report_scan else "current project snapshot"
                ),
                "graph_from_scan_id": graph_scan_id,
                "graph_matches_selected_scan": graph_from_report_scan,
                "project_current_asset_total": current_summary["current_total"],
                "review_status_source": "latest project decision at report generation time",
            },
            "coverage": {
                "scope": run.scope.model_dump(mode="json") if run.scope else None,
                "entry_counts": self._scans.entry_counts(scan_id),
                "findings_total": findings_total,
                "findings_exported": len(findings),
                "findings_truncated": findings_truncated,
                # One unified statistics block, derived from the scan
                # summary (the single result source) so JSON/HTML/SARIF/Web UI
                # all present identical numbers. "Not found" never means "not
                # present": unsupported languages and parse failures are listed
                # separately from successful analysis.
                "statistics": {
                    "eligible": run.summary.get("files_scanned", 0),
                    # Manifests are part of eligible but never analysed; the
                    # split explains the eligible/scanned gap. Old scans did
                    # not record the counter, so the key is omitted (not 0).
                    **(
                        {"manifests": run.summary["files_manifest"]}
                        if "files_manifest" in run.summary
                        else {}
                    ),
                    "scanned": run.summary.get("files_analyzed", 0),
                    "parsed": run.summary.get("files_parsed", 0),
                    "parse_failed": run.summary.get("files_parse_failed", 0),
                    "unsupported": run.summary.get("files_unsupported", 0),
                    "skipped": run.summary.get("files_skipped", 0),
                    "excluded": (
                        run.summary.get("dirs_excluded", 0)
                        + run.summary.get("files_ignored", 0)
                        + run.summary.get("files_gitignored", 0)
                        + run.summary.get("dirs_gitignored", 0)
                    ),
                    # Unit-honest split of `excluded` (dirs vs files); the
                    # combined key above stays for backward compatibility.
                    "excluded_dirs": (
                        run.summary.get("dirs_excluded", 0) + run.summary.get("dirs_gitignored", 0)
                    ),
                    "excluded_files": (
                        run.summary.get("files_ignored", 0) + run.summary.get("files_gitignored", 0)
                    ),
                    "errors": run.summary.get("errors", 0),
                    "truncated": bool(
                        (run.scope and run.scope.truncated) or findings_truncated or graph.truncated
                    ),
                },
                # Per-source truncation breakdown. `statistics.truncated` is a
                # compatibility boolean; the honest file counts live here.
                # null means the scan predates the counter ("not recorded"),
                # never "confirmed zero".
                "truncation": {
                    "scope_truncated": bool(run.scope and run.scope.truncated),
                    "entry_limit": MAX_ENTRIES_PER_SCAN,
                    "entries_dropped_files": run.summary.get("entries_dropped_files"),
                    "entries_dropped_dirs": run.summary.get("entries_dropped_dirs"),
                    "source_files_dropped": run.summary.get("source_files_dropped"),
                    "depth_limited_dirs": run.summary.get("depth_limited_dirs"),
                    "findings_truncated": findings_truncated,
                    "findings_dropped": max(0, findings_total - len(findings)),
                    "graph_truncated": graph.truncated,
                    "note": (
                        "source_files_dropped 是计入 eligible 但因条目上限未存储/未解析的文件数；"
                        "depth_limited_dirs 是被 max_depth 剪枝的目录数（其内文件数未知）；"
                        "findings_dropped 是报告导出上限之外的命中数；null 表示旧扫描未记录该字段。"
                    ),
                },
                "findings_breakdown": {
                    "confirmed": run.summary.get("findings_confirmed", 0),
                    "candidate": run.summary.get("findings_candidate", 0),
                    "unknown": run.summary.get("findings_unknown", 0),
                    "degraded": run.summary.get("findings_degraded", 0),
                    "parse_failed_files": run.summary.get("files_parse_failed", 0),
                },
                "rule_coverage": {
                    "rules_loaded": run.summary.get("rules_loaded", 0),
                    "rules_evaluated": run.summary.get("rules_evaluated", 0),
                },
                # Benchmark coverage status: a labelled snapshot of the latest
                # archived benchmark run (synthetic corpus, single review),
                # not a per-scan measurement. Same block in JSON/HTML/SARIF/Web.
                "benchmark": benchmark_status(),
                "note": (
                    "eligible/scanned/parsed/parse_failed/unsupported/skipped/excluded/truncated "
                    "统一来自扫描 summary；candidate/unknown/confirmed/parse failure 分开统计"
                    "（四类命中状态不互斥，不可相加）；eligible 含依赖清单（manifests 单列）。"
                    "truncation 块按来源分解截断计数；benchmark 块是最新归档基准快照。"
                    "未发现密码调用不代表代码中不存在密码学。"
                ),
            },
            "assets": {
                "available": detection_enabled,
                "measured": {
                    "findings_total": findings_total,
                    "confirmed": run.summary.get("findings_confirmed", 0),
                    "candidate": run.summary.get("findings_candidate", 0),
                    "degraded": run.summary.get("findings_degraded", 0),
                }
                if detection_enabled
                else None,
                "note": "检测命中与去重资产分开统计；资产见 asset_inventory。",
            },
            "asset_inventory": {
                "total": len(snapshot_assets),
                "needs_review": sum(
                    asset.review_status.value == "needs_review" for asset in snapshot_assets
                ),
                "items": asset_items,
                "snapshot": asset_snapshot,
                "as_of_scan_id": asset_as_of_scan_id,
                "asset_scope": asset_scope,
                "authoritative": authoritative_scan,
                "project_current_total": current_summary["current_total"],
            },
            "findings": [finding.model_dump(mode="json") for finding in findings],
            "graph": {
                "available": graph.build is not None,
                "scan_id": graph_scan_id,
                "matches_selected_scan": graph_from_report_scan,
                "counts": graph_counts,
                "call_graph": call_graph,
                "nodes": [node.model_dump(mode="json") for node in graph.nodes],
                "edges": [edge.model_dump(mode="json") for edge in graph.edges],
                "truncated": graph_truncated,
            },
            "assessments": {
                "pqc": {
                    "status": pqc_assessment.status,
                    "rule_pack_id": pqc_assessment.rule_pack_id,
                    "rule_pack_version": pqc_assessment.rule_pack_version,
                    "migration_status": pqc_assessment.migration_status,
                    "context": pqc_assessment.context.model_dump(mode="json"),
                    "context_digest": pqc_assessment.context_digest,
                    "context_scope": "default",
                    "total": pqc_assessment.total,
                    "verdict_counts": _counts(item.verdict for item in pqc_assessment.items),
                    "exposure_counts": _counts(item.exposure for item in pqc_assessment.items),
                    "limitation": pqc_assessment.limitation,
                },
                "guomi": {
                    "status": guomi_assessment.status,
                    "rule_pack_id": guomi_assessment.rule_pack_id,
                    "rule_pack_version": guomi_assessment.rule_pack_version,
                    "context": guomi_assessment.context.model_dump(mode="json"),
                    "context_digest": guomi_assessment.context_digest,
                    "context_scope": "default",
                    "compliance_claimed": False,
                    "total": guomi_assessment.total,
                    "verdict_counts": guomi_assessment.verdict_counts,
                    "exposure_counts": guomi_assessment.exposure_counts,
                    "limitation": guomi_assessment.limitation,
                },
            },
            "limitations": list(_LIMITATIONS),
        }

    def render(
        self,
        scan_id: str,
        report_format: ReportFormat,
        *,
        finding_limit: int | None = None,
    ) -> RenderedReport:
        payload = self.build(scan_id, finding_limit=finding_limit)
        if report_format == "json":
            return RenderedReport(
                text=json.dumps(payload, ensure_ascii=False, indent=2),
                media_type="application/json; charset=utf-8",
                extension="json",
                payload=payload,
            )
        if report_format == "sarif":
            return RenderedReport(
                text=json.dumps(build_sarif(payload), ensure_ascii=False, indent=2),
                media_type="application/sarif+json; charset=utf-8",
                extension="sarif",
                payload=payload,
            )
        if report_format == "cbom":
            export = self._cbom_from_payload(payload)
            return RenderedReport(
                text=json.dumps(export.bom, ensure_ascii=False, indent=2),
                media_type="application/vnd.cyclonedx+json; charset=utf-8",
                extension="cbom.json",
                payload=payload,
                cbom=export,
            )
        return RenderedReport(
            text=render_html(payload),
            media_type="text/html; charset=utf-8",
            extension="html",
            payload=payload,
        )

    def cbom_export(self, scan_id: str, *, finding_limit: int | None = None) -> CbomExport:
        """Derive and schema-validate the CBOM for one scan (same adapter as CLI).

        Raises :class:`cryptaloom.cbom.CbomSchemaError` if the derived document
        does not conform to the pinned official CycloneDX 1.7 schema.
        """
        payload = self.build(scan_id, finding_limit=finding_limit)
        return self._cbom_from_payload(payload)

    @staticmethod
    def _cbom_from_payload(payload: dict[str, Any]) -> CbomExport:
        export = build_cbom(payload)
        validate_cbom(export.bom)
        return export


def build_sarif(payload: dict[str, Any]) -> dict[str, Any]:
    """Render the scan report as SARIF 2.1.0 without implying a vulnerability.

    Every result is a ``note``: the finding means "this cryptographic API was
    observed statically", not "this code is vulnerable". Consumers such as
    GitHub code scanning still get stable rule ids, locations, and the same
    limitations as the JSON/HTML report.
    """
    findings = payload.get("findings", [])
    rule_ids = sorted({str(item["rule_id"]) for item in findings})
    rule_index = {rule_id: index for index, rule_id in enumerate(rule_ids)}
    rules: list[dict[str, Any]] = []
    for rule_id in rule_ids:
        sample = next(item for item in findings if item["rule_id"] == rule_id)
        rules.append(
            {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {
                    "text": f"{sample['algorithm']} / {sample['usage']} / {sample['operation']}"
                },
                "fullDescription": {
                    "text": (
                        "CryptaLoom static detection rule. A result records a "
                        "cryptographic API occurrence and its evidence strength; it "
                        "does not assert runtime execution, risk, or compliance."
                    )
                },
                "defaultConfiguration": {"level": "note"},
                "properties": {
                    "rule_pack_id": sample["rule_pack_id"],
                    "rule_version": sample["rule_version"],
                    "algorithm": sample["algorithm"],
                    "usage": sample["usage"],
                    "operation": sample["operation"],
                    "evidence_type": sample["evidence_type"],
                    "confidence_level": sample["confidence_level"],
                },
            }
        )

    results: list[dict[str, Any]] = []
    for item in findings:
        location = item.get("location") or {}
        path = str(location.get("path") or "")
        region: dict[str, int] = {"startLine": int(location.get("line_start") or 1)}
        if location.get("line_end") is not None:
            region["endLine"] = int(location["line_end"])
        result: dict[str, Any] = {
            "ruleId": item["rule_id"],
            "ruleIndex": rule_index[str(item["rule_id"])],
            "level": "note",
            "message": {
                "text": (
                    f"检测到密码 API {item['symbol']}（{item['algorithm']} / "
                    f"{item['usage']} / {item['operation']}）；"
                    f"静态证据强度 {item['confidence_level']} / {item['finding_status']}，"
                    "不代表运行时执行、风险或合规结论。"
                )
            },
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {
                            "uri": quote(path.replace("\\", "/"), safe="/"),
                            "uriBaseId": "%SRCROOT%",
                        },
                        "region": region,
                    }
                }
            ],
            "partialFingerprints": {
                "cryptaloomFinding/v1": str(item["finding_id"]),
            },
            "properties": {
                "finding_id": str(item["finding_id"]),
                "scan_id": str(item["scan_id"]),
                "symbol": str(item["symbol"]),
                "algorithm": str(item["algorithm"]),
                "usage": str(item["usage"]),
                "operation": str(item["operation"]),
                "confidence_level": str(item["confidence_level"]),
                "finding_status": str(item["finding_status"]),
                "degraded": bool(item.get("degraded", False)),
            },
        }
        results.append(result)

    scan_status = str(payload.get("status", "unknown"))
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CryptaLoom",
                        "version": str(payload.get("generator", {}).get("version", "")),
                        "informationUri": "https://github.com/axin0X/CryptaLoom",
                        "rules": rules,
                    }
                },
                "originalUriBaseIds": {"%SRCROOT%": {"uri": "file:///"}},
                "automationDetails": {
                    "id": f"cryptaloom/{payload.get('project_id', '')}/{payload.get('scan_id', '')}"
                },
                "invocations": [
                    {
                        "executionSuccessful": scan_status in {"completed", "partial"},
                        "toolExecutionNotifications": [
                            {
                                "level": "warning" if scan_status == "partial" else "note",
                                "message": {"text": limitation},
                            }
                            for limitation in payload.get("limitations", [])
                        ],
                    }
                ],
                "results": results,
                "properties": {
                    "scan_id": str(payload.get("scan_id", "")),
                    "project_id": str(payload.get("project_id", "")),
                    "scan_status": scan_status,
                    "report_scope": payload.get("report_scope", {}),
                    "coverage": payload.get("coverage", {}),
                    "limitations": payload.get("limitations", []),
                },
            }
        ],
    }


def _counts(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def _asset_entry(asset: CryptoAsset, findings: list[Finding]) -> dict[str, Any]:
    return {
        **asset.model_dump(mode="json"),
        "pqc_assessment": None,
        "guomi_assessment": None,
        "evidence": [
            {
                "finding_id": finding.finding_id,
                "scan_id": finding.scan_id,
                "rule_id": finding.rule_id,
                "rule_pack_id": finding.rule_pack_id,
                "rule_version": finding.rule_version,
                "symbol": finding.symbol,
                "location": finding.location.model_dump(mode="json"),
                "evidence_types": list(finding.evidence_types or [finding.evidence_type]),
                "confidence_level": finding.confidence_level.value,
                "finding_status": finding.finding_status.value,
                "excerpt_digest": finding.excerpt_digest,
                "excerpt_length": finding.excerpt_length,
                "degraded": finding.degraded,
                "limitations": list(finding.limitations),
            }
            for finding in findings
        ],
    }


def _cell(value: object) -> str:
    if value is None:
        return "—"
    return escape(str(value))


def _ratio(metric: object) -> str:
    """Render a benchmark metric as numerator/denominator, never a bare float."""
    if not isinstance(metric, dict):
        return "—"
    numerator = metric.get("numerator")
    denominator = metric.get("denominator")
    if numerator is None or denominator is None:
        return "—"
    return escape(f"{numerator}/{denominator}")


def _location(asset: dict[str, Any]) -> str:
    locations = asset.get("source_locations") or []
    if not locations:
        return "—"
    first = locations[0]
    suffix = f"（另 {len(locations) - 1} 处）" if len(locations) > 1 else ""
    return f"{first['path']}:{first['line_start']}{suffix}"


def _group_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    for edge in edges:
        key = (edge["relation"], edge["source_id"], edge["target_id"])
        location = (
            f"{edge['path']}:{edge.get('line_start') or '—'}"
            if edge.get("path")
            else edge.get("source_uri", "")
        )
        group = groups.get(key)
        if group is None:
            groups[key] = {
                "relation": edge["relation"],
                "source_id": edge["source_id"],
                "target_id": edge["target_id"],
                "evidence_type": edge["evidence_type"],
                "count": 1,
                "locations": [location] if location else [],
            }
        else:
            group["count"] += 1
            if location and len(group["locations"]) < 3:
                group["locations"].append(location)
    return list(groups.values())


def render_html(payload: dict[str, Any]) -> str:
    """Render a standalone report without scripts, network calls or raw source."""
    inventory = payload["asset_inventory"]
    pqc_summary = payload["assessments"]["pqc"]
    pqc_verdicts = (
        "；".join(f"{_cell(name)} {count}" for name, count in pqc_summary["verdict_counts"].items())
        or "无资产"
    )
    pqc_exposures = (
        "；".join(
            f"{_cell(name)} {count}" for name, count in pqc_summary["exposure_counts"].items()
        )
        or "无资产"
    )
    guomi_summary = payload["assessments"]["guomi"]
    guomi_verdicts = (
        "；".join(
            f"{_cell(name)} {count}" for name, count in guomi_summary["verdict_counts"].items()
        )
        or "无资产"
    )
    guomi_exposures = (
        "；".join(
            f"{_cell(name)} {count}" for name, count in guomi_summary["exposure_counts"].items()
        )
        or "无资产"
    )
    rows: list[str] = []
    for asset in inventory["items"]:
        pqc = asset.get("pqc_assessment") or {}
        guomi = asset.get("guomi_assessment") or {}
        guomi_candidates = (
            ", ".join(
                f"{item['algorithm_id']}({item.get('role', 'unknown')})"
                for item in guomi.get("candidates", [])
            )
            or "无国密替换候选"
        )
        guomi_rule = guomi.get("rule") or {}
        guomi_impacts = (
            "".join(
                f"<li><strong>{_cell(item.get('scope'))}</strong>：{_cell(item.get('description'))}</li>"
                for candidate in guomi.get("candidates", [])
                for item in candidate.get("impacts", [])
            )
            or "<li>无替换候选影响项</li>"
        )
        guomi_unknowns = (
            "".join(f"<li>{_cell(item)}</li>" for item in guomi.get("unknowns", []))
            or "<li>无</li>"
        )
        guomi_manual = (
            "".join(f"<li>{_cell(item)}</li>" for item in guomi.get("manual_review", []))
            or "<li>无</li>"
        )
        guomi_limits = (
            "".join(f"<li>{_cell(item)}</li>" for item in guomi.get("limitations", []))
            or "<li>无</li>"
        )
        pqc_candidates = (
            ", ".join(item["algorithm_id"] for item in pqc.get("candidates", []))
            or "无 PQC 替换候选"
        )
        pqc_rule = pqc.get("rule") or {}
        pqc_rationale = (
            "".join(f"<li>{_cell(item)}</li>" for item in pqc.get("rationale", [])) or "<li>无</li>"
        )
        pqc_unknowns = (
            "".join(f"<li>{_cell(item)}</li>" for item in pqc.get("unknowns", [])) or "<li>无</li>"
        )
        pqc_manual_review = (
            "".join(f"<li>{_cell(item)}</li>" for item in pqc.get("manual_review", []))
            or "<li>无</li>"
        )
        pqc_limits = (
            "".join(f"<li>{_cell(item)}</li>" for item in pqc.get("limitations", []))
            or "<li>无</li>"
        )
        pqc_candidate_details = (
            "".join(
                "<li><strong>{algorithm}</strong>：{parameters}{checks}</li>".format(
                    algorithm=_cell(item["algorithm_id"]),
                    parameters=_cell(" / ".join(item.get("parameter_sets", [])) or "无参数集"),
                    checks=(
                        "<br><small>待验证："
                        + _cell("；".join(item.get("constraint_checks", [])))
                        + "</small>"
                        if item.get("constraint_checks")
                        else ""
                    ),
                )
                for item in pqc.get("candidates", [])
            )
            or "<li>无 PQC 替换候选</li>"
        )
        pqc_references = (
            "".join(
                f"<li>{_cell(item['identifier'])} {_cell(item.get('version'))}</li>"
                for item in pqc_rule.get("references", [])
            )
            or "<li>无</li>"
        )
        evidence = "".join(
            "<li>"
            f"<code>{_cell(item['rule_id'])}</code> · "
            f"{_cell(item['location']['path'])}:{_cell(item['location']['line_start'])} · "
            f"{_cell(item['confidence_level'])} / {_cell(item['finding_status'])}<br>"
            f"<small>digest {_cell(item['excerpt_digest'])}</small>"
            "</li>"
            for item in asset["evidence"]
        )
        parameters = escape(json.dumps(asset["parameters"], ensure_ascii=False, sort_keys=True))
        unknown = ", ".join(asset["unknown_fields"]) or "无"
        limitations = "".join(f"<li>{_cell(item)}</li>" for item in asset["limitations"])
        rows.append(
            "<tr>"
            f"<td><strong>{_cell(asset['algorithm_id'])}</strong><br><small>{parameters}</small></td>"
            f"<td>{_cell(asset['usage_type'])}<br><small>{_cell(asset['operation'])}</small></td>"
            f"<td class=path>{_cell(_location(asset))}</td>"
            f"<td>{_cell(asset['library_id'])}</td>"
            f"<td>{_cell(asset['confidence_level'])}<br><small>{_cell(asset['finding_status'])}</small></td>"
            f"<td><strong>{_cell(pqc.get('verdict'))}</strong><br><small>{_cell(pqc.get('exposure'))} · {_cell(pqc_candidates)}</small></td>"
            f"<td><strong>{_cell(guomi.get('verdict'))}</strong><br><small>{_cell(guomi.get('sm2_role'))} · {_cell(guomi_candidates)}</small></td>"
            f"<td>{_cell(asset['review_status'])}</td>"
            "</tr>"
            "<tr class=detail><td colspan=8>"
            f"<details><summary>证据、PQC/Guomi 评估、参数与限制 · {_cell(asset['asset_id'])}</summary>"
            f"<p>命中次数：{asset['finding_count']}；首次扫描：{_cell(asset['first_seen_scan_id'])}；"
            f"最近扫描：{_cell(asset['last_seen_scan_id'])}；未知字段：{_cell(unknown)}</p>"
            f"<p><strong>PQC</strong>：{_cell(pqc.get('verdict'))} / {_cell(pqc.get('exposure'))}；"
            f"迁移状态 {_cell(pqc.get('migration_status'))}；上下文 "
            f"{_cell(pqc.get('context_scope'))}；规则 "
            f"<code>{_cell(pqc_rule.get('rule_id'))}</code> v{_cell(pqc_rule.get('rule_version'))}；"
            f"当前已被攻破的断言：{_cell(pqc.get('current_compromise_asserted'))}</p>"
            f"<p>候选（不是替换指令）：</p><ul>{pqc_candidate_details}</ul>"
            f"<p>理由：</p><ul>{pqc_rationale}</ul>"
            f"<p>未知项：</p><ul>{pqc_unknowns}</ul>"
            f"<p>人工复核：</p><ul>{pqc_manual_review}</ul>"
            f"<p>PQC 规则限制：</p><ul>{pqc_limits}</ul>"
            f"<p>规则来源：</p><ul>{pqc_references}</ul>"
            f"<p><strong>Guomi</strong>：{_cell(guomi.get('verdict'))} / {_cell(guomi.get('exposure'))}；"
            f"SM2 用途 {_cell(guomi.get('sm2_role'))}；合规声明 {_cell(guomi.get('compliance_claimed'))}；"
            f"规则 <code>{_cell(guomi_rule.get('rule_id'))}</code> v{_cell(guomi_rule.get('rule_version'))}；"
            f"上下文 {_cell(guomi.get('context_scope'))}</p>"
            f"<p>国密候选（不是替换指令）：{_cell(guomi_candidates)}</p>"
            f"<p>接口/证书/协议/密钥管理/数据格式影响：</p><ul>{guomi_impacts}</ul>"
            f"<p>未知项：</p><ul>{guomi_unknowns}</ul>"
            f"<p>人工复核：</p><ul>{guomi_manual}</ul>"
            f"<p>Guomi 规则限制：</p><ul>{guomi_limits}</ul>"
            f"<p>关联证据：</p><ul>{evidence or '<li>无关联证据</li>'}</ul>"
            f"<p>资产级限制：</p><ul>{limitations or '<li>无额外资产级限制</li>'}</ul>"
            "</details></td></tr>"
        )

    graph = payload["graph"]
    call_graph = graph.get("call_graph") or {}
    graph_groups = _group_edges(graph["edges"])
    graph_nodes = "".join(
        f"<tr><td>{_cell(node['kind'])}</td><td class=path>{_cell(node['label'])}</td>"
        f"<td><code>{_cell(node['node_id'])}</code></td></tr>"
        for node in graph["nodes"]
    )
    graph_edges = "".join(
        f"<tr><td>{_cell(edge['relation'])}</td>"
        f"<td><code>{_cell(edge['source_id'])}</code></td>"
        f"<td><code>{_cell(edge['target_id'])}</code></td>"
        f"<td>{edge['count']}</td>"
        f"<td>{_cell(edge['evidence_type'])}<br><small>{_cell('；'.join(edge['locations']))}</small></td></tr>"
        for edge in graph_groups
    )
    limitations = "".join(f"<li>{_cell(item)}</li>" for item in payload["limitations"])
    packs = "".join(
        f"<li><code>{_cell(name)}</code> {_cell(version)}</li>"
        for name, version in sorted(payload["rule_pack_versions"].items())
    )
    errors = "".join(f"<li>{_cell(item)}</li>" for item in payload["errors"])
    warnings = "".join(f"<li>{_cell(item)}</li>" for item in payload["warnings"])
    scope = payload.get("scope") or {}
    languages = ", ".join(scope.get("languages") or []) or "无"
    generated = _cell(payload["generated_at"])
    coverage = payload["coverage"]
    entry_counts = "".join(
        f"<li>{_cell(name)}：{count}</li>"
        for name, count in sorted(coverage["entry_counts"].items())
    )
    excluded_paths = "".join(
        f"<li><code>{_cell(path)}</code></li>" for path in scope.get("excluded_paths") or []
    )
    scanned_paths = "".join(
        f"<li><code>{_cell(path)}</code></li>" for path in scope.get("scanned_paths") or []
    )
    report_scope = payload["report_scope"]
    asset_scope_label = (
        "截至本扫描" if report_scope["asset_scope"] == "selected_scan" else "项目当前权威基线"
    )
    asset_scope_note = (
        ""
        if report_scope["asset_scope"] == "selected_scan"
        else "本次扫描未发布资产快照，下面展示的是项目当前权威基线，不代表该扫描结果。"
    )
    graph_notice = (
        ""
        if graph["matches_selected_scan"]
        else (
            '<p class="warning"><strong>关系图不是本报告扫描的独立图。</strong> '
            f"本报告扫描为 <code>{_cell(payload['scan_id'])}</code>，关系图来自当前项目快照 "
            f"<code>{_cell(graph['scan_id'] or '无')}</code>。关系图中的资产或调用可能属于后续扫描；"
            "资产清单则只包含截至本报告扫描的 findings。</p>"
        )
    )
    coverage_truncated = (
        f"<li>报告只导出前 {coverage['findings_exported']} 条命中；计数仍来自数据库实际总数。</li>"
        if coverage["findings_truncated"]
        else ""
    )
    # Unified coverage statistics, identical numbers to JSON/SARIF/Web.
    stats = coverage.get("statistics", {})
    breakdown = coverage.get("findings_breakdown", {})
    rule_cov = coverage.get("rule_coverage", {})
    stat_labels = [
        ("eligible", " eligible（发现源文件，含依赖清单）"),
        ("manifests", "manifests（依赖清单，未解析）"),
        ("scanned", "scanned（已分析）"),
        ("parsed", "parsed（解析成功）"),
        ("parse_failed", "parse failed（解析失败）"),
        ("unsupported", "unsupported（不支持语言）"),
        ("skipped", "skipped（跳过）"),
        ("excluded", "excluded（排除/忽略，目录+文件）"),
        ("excluded_dirs", "excluded dirs（排除目录）"),
        ("excluded_files", "excluded files（忽略文件）"),
        ("errors", "errors（错误）"),
        ("truncated", "truncated（截断，布尔）"),
    ]
    coverage_stats_rows = "".join(
        f"<tr><td>{_cell(label)}</td><td>{_cell(stats.get(key, '—'))}</td></tr>"
        for key, label in stat_labels
    )
    breakdown_rows = "".join(
        f"<tr><td>{_cell(label)}</td><td>{_cell(breakdown.get(key, 0))}</td></tr>"
        for key, label in [
            ("confirmed", "confirmed（确认）"),
            ("candidate", "candidate（候选）"),
            ("unknown", "unknown（用途未知）"),
            ("degraded", "degraded（降级）"),
            ("parse_failed_files", "parse failure（文件数）"),
        ]
    )
    trunc = coverage.get("truncation", {})
    truncation_rows = "".join(
        f"<tr><td>{_cell(label)}</td><td>{_cell(trunc.get(key))}</td></tr>"
        for key, label in [
            ("source_files_dropped", "条目上限丢弃的源文件数（计入 eligible、未解析）"),
            ("entries_dropped_files", "条目上限丢弃的文件条目（含清单/跳过/错误）"),
            ("entries_dropped_dirs", "条目上限丢弃的目录条目"),
            ("depth_limited_dirs", "max_depth 剪枝目录数（其内文件数未知）"),
            ("findings_dropped", "报告导出上限之外的命中数"),
        ]
    )
    bench = coverage.get("benchmark", {})
    bench_splits = bench.get("splits", {})
    bench_rows = "".join(
        f"<tr><td>{_cell(name)}</td><td>{_cell(split.get('samples'))}</td><td>{_cell(split.get('annotated_sites'))}</td><td>{_cell(split.get('crypto_sites'))}</td>"
        f"<td>{_ratio(split.get('confirmed_recall'))}</td><td>{_ratio(split.get('confirmed_precision'))}</td><td>{_ratio(split.get('parse_coverage'))}</td></tr>"
        for name, split in bench_splits.items()
    )
    benchmark_html = (
        f"<h3>benchmark 覆盖状态（归档快照）</h3>"
        f"<table><thead><tr><th>分区</th><th>样本</th><th>标注调用点</th><th>crypto 调用点</th><th>confirmed recall</th><th>confirmed precision</th><th>parse coverage</th></tr></thead><tbody>{bench_rows}</tbody></table>"
        f'<p class="muted">语料：{_cell(bench.get("corpus", {}).get("kind"))}（{_cell(bench.get("corpus", {}).get("license"))}）；复核：{_cell(bench.get("review"))}；引擎：{_cell(bench.get("engine_version"))}；来源：<code>{_cell(bench.get("generated_from"))}</code>。{_cell(bench.get("note"))}</p>'
        if bench
        else '<p class="muted">benchmark 覆盖状态：未记录。</p>'
    )

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CryptaLoom 报告 {_cell(payload["scan_id"])}</title>
<style>
:root{{--bg:#f6f7f9;--surface:#fff;--text:#1d2430;--muted:#5d6673;--border:#d9dee7;--accent:#1f4e79}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif}}
main{{max-width:1400px;margin:auto;padding:28px}}section{{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px;margin:16px 0}}
h1{{font-size:25px;margin:0 0 6px}}h2{{font-size:19px;margin-top:0}}small,.muted{{color:var(--muted)}}code{{word-break:break-all}}
.stats{{display:flex;gap:12px;flex-wrap:wrap}}.stat{{border:1px solid var(--border);border-radius:8px;padding:10px 16px;min-width:130px}}
.stat strong{{display:block;font-size:24px;color:var(--accent)}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}}th{{background:#eef2f7}}.path{{word-break:break-all}}tr.detail td{{background:#fafbfc}}.warning{{border-left:4px solid #b7791f}}@media print{{body{{background:white}}main{{padding:0}}section{{break-inside:avoid}}}}
</style></head><body><main>
<header><h1>CryptaLoom 密码资产报告</h1>
<p class="muted">扫描 <code>{_cell(payload["scan_id"])}</code> · 项目 {_cell(payload["project"]["name"])} · 生成于 {generated}</p></header>
<section><h2>结论与范围</h2><div class="stats">
<div class="stat"><strong>{inventory["total"]}</strong>资产（{asset_scope_label}）</div>
<div class="stat"><strong>{inventory["needs_review"]}</strong>待复核</div>
<div class="stat"><strong>{coverage["findings_total"]}</strong>本次命中</div>
<div class="stat"><strong>{graph["counts"]["nodes"]}</strong>图节点</div>
<div class="stat"><strong>{graph["counts"]["edges"]}</strong>图边</div>
</div><p>状态：{_cell(payload["status"])}；扫描文件：{_cell(scope.get("file_count", 0))}；语言：{_cell(languages)}；截断：{_cell(scope.get("truncated", False))}</p>
<p>扫描范围：{_cell(payload["project"]["root_path"])}</p>
<p>资产快照：{asset_scope_label} <code>{_cell(report_scope["asset_as_of_scan_id"])}</code>；当前项目资产总数：{report_scope["project_current_asset_total"]}。{asset_scope_note}{graph_notice}</p></section>
<section><h2>扫描覆盖与未覆盖范围</h2>
<p>命中 {coverage["findings_total"]} 条，报告导出 {coverage["findings_exported"]} 条。</p>
<div class="stats"><div class="stat"><strong>{_cell(scope.get("file_count", 0))}</strong>文件</div>
<div class="stat"><strong>{_cell(scope.get("total_bytes", "—"))}</strong>字节</div>
<div class="stat"><strong>{_cell(len(scope.get("excluded_paths") or []))}</strong>排除路径（列表上限）</div></div>
<h3>统一覆盖统计（与 JSON/SARIF/Web 同源）</h3>
<table><thead><tr><th>类别</th><th>数量</th></tr></thead><tbody>{coverage_stats_rows}</tbody></table>
<h3>命中状态拆分</h3>
<table><thead><tr><th>状态</th><th>数量</th></tr></thead><tbody>{breakdown_rows}</tbody></table>
<p class="muted">confirmed/candidate 是发现状态，unknown/degraded 是用途/证据属性，四类不互斥，不可相加。</p>
<h3>截断分解（null = 旧扫描未记录）</h3>
<table><thead><tr><th>来源</th><th>数量</th></tr></thead><tbody>{truncation_rows}</tbody></table>
<p class="muted">{_cell(trunc.get("note"))}</p>
{benchmark_html}
<p class="muted">规则覆盖：加载 {_cell(rule_cov.get("rules_loaded", 0))} 条，实际评估 {_cell(rule_cov.get("rules_evaluated", 0))} 条。不支持的语言与解析失败单独列出，不计入扫描成功；<strong>未发现密码调用不代表代码中不存在密码学</strong>。</p>
<h3>条目类型计数</h3><ul>{entry_counts or "<li>无扫描条目记录</li>"}{coverage_truncated}</ul>
<details><summary>排除路径</summary><ul>{excluded_paths or "<li>无记录</li>"}</ul></details>
<details><summary>扫描路径</summary><ul>{scanned_paths or "<li>无记录</li>"}</ul></details></section>
<section class="warning"><h2>限制与未证明事项</h2><ul>{limitations}</ul></section>
<section><h2>PQC 迁移评估（规则包 {_cell(pqc_summary["rule_pack_version"])}）</h2>
<p>状态：{_cell(pqc_summary["status"])}；迁移状态：{_cell(pqc_summary["migration_status"])}；上下文：{_cell(pqc_summary.get("context_scope", "default"))}；评估资产：{pqc_summary["total"]}；上下文摘要：<code>{_cell(pqc_summary["context_digest"])}</code></p>
<p>评估结论分布：{pqc_verdicts}</p><p>量子暴露分类分布：{pqc_exposures}</p>
<p>上下文为报告默认值，缺失事实保留为未知项；候选算法不是自动替换指令，也不代表已选择参数集。{_cell(pqc_summary["limitation"])}</p></section>
<section><h2>Guomi 工程评估（规则包 {_cell(guomi_summary["rule_pack_version"])}）</h2>
<p>状态：{_cell(guomi_summary["status"])}；上下文：{_cell(guomi_summary.get("context_scope", "default"))}；评估资产：{guomi_summary["total"]}；上下文摘要：<code>{_cell(guomi_summary["context_digest"])}</code>；合规声明：{_cell(guomi_summary.get("compliance_claimed"))}</p>
<p>评估结论分布：{guomi_verdicts}</p><p>暴露分类分布：{guomi_exposures}</p>
<p>Guomi 与 PQC 使用同一资产模型但结论独立；SM2 签名、密钥交换、公钥加密和证书用途分开记录。本报告不认证合规、不选择参数集，证书/TLCP 专项证据需另行提供。{_cell(guomi_summary["limitation"])}</p></section>
<section><h2>资产清单</h2><table><thead><tr><th>算法/参数</th><th>用途/操作</th><th>文件/位置</th><th>密码库</th><th>证据/状态</th><th>PQC</th><th>Guomi</th><th>复核</th></tr></thead>
<tbody>{"".join(rows) or '<tr><td colspan="8">没有去重资产；这不等于项目不存在密码使用。</td></tr>'}</tbody></table></section>
<section><h2>依赖关系图</h2><p>{graph["counts"]["nodes"]} 节点 / {graph["counts"]["edges"]} 边；truncated={_cell(graph["truncated"])}；图来源扫描：<code>{_cell(graph["scan_id"] or "无")}</code>；与本报告一致：{_cell(graph["matches_selected_scan"])}</p>
<p>符号 {_cell(call_graph.get("symbols_total"))} 个；函数 {_cell(call_graph.get("functions", 0))} 个；defines {_cell(call_graph.get("defines", 0))} 条；直接调用 {_cell(call_graph.get("calls_function", 0))} 条；跨函数上下文传播 {_cell(call_graph.get("propagates_crypto_context", 0))} 条；函数到资产 {_cell(call_graph.get("uses_asset", 0))} 条；调用点 resolved {_cell(call_graph.get("call_sites_resolved"))} / unresolved {_cell(call_graph.get("call_sites_unresolved"))} / ambiguous {_cell(call_graph.get("call_sites_ambiguous"))} / external {_cell(call_graph.get("call_sites_external"))}。</p>
<p class="muted">{_cell(call_graph.get("note"))}{" 统计可能受页面截断影响。" if call_graph.get("counts_may_be_page_limited") else ""}</p>
<details><summary>节点</summary><table><thead><tr><th>类型</th><th>名称</th><th>ID</th></tr></thead><tbody>{graph_nodes}</tbody></table></details>
<details><summary>边（按关系/端点合并）</summary><table><thead><tr><th>关系</th><th>源</th><th>目标</th><th>条数</th><th>证据/位置</th></tr></thead><tbody>{graph_edges}</tbody></table></details></section>
<section><h2>规则版本与运行记录</h2><ul>{packs or "<li>无规则包记录</li>"}</ul>
<p>扫描器：{_cell(payload["scanner_version"])}；报告生成器：{_cell(payload["generator"]["version"])}</p>
<h3>错误</h3><ul>{errors or "<li>无</li>"}</ul><h3>提示</h3><ul>{warnings or "<li>无</li>"}</ul></section>
</main></body></html>"""
