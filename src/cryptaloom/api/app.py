"""Local HTTP API.

Boundaries:

* loopback only by default - the CLI refuses a non-loopback host unless the
  user passes an explicit flag, and says so in the console;
* no authentication is implemented because there is no remote surface; if the
  bind address is changed the tool warns that anyone on the network can read
  the database;
* the API can only do what the CLI can do: no hidden capabilities.

The app object is created through :func:`create_app` so tests can point it at a
temporary data directory without touching the user's real database.
"""

from __future__ import annotations

import platform
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from cryptaloom import __version__
from cryptaloom.api.schemas import (
    ActionResponse,
    AssetReviewRequest,
    BatchTaskDecisionRequest,
    BlockerCloseRequest,
    ClearDataRequest,
    DualAssessmentRequest,
    HealthResponse,
    MigrationPlanCreateRequest,
    ProjectCreateRequest,
    ProjectScanConfigRequest,
    ProjectUpdateRequest,
    RestoreResponse,
    ScanComparisonRequest,
    SettingUpdateRequest,
    TaskDecisionRequest,
    ValidationRunRequest,
)
from cryptaloom.api.security import LocalRequestGuard
from cryptaloom.core.config import AppPaths
from cryptaloom.core.enums import (
    ConfidenceLevel,
    FindingStatus,
    GraphNodeKind,
    GraphRelation,
    OperationType,
    ReviewStatus,
    UsageType,
)
from cryptaloom.core.errors import (
    ConfigurationError,
    ConflictError,
    CryptaLoomError,
    NotFoundError,
)
from cryptaloom.core.models import Project, ScanRun
from cryptaloom.detection.benchmark import benchmark_status
from cryptaloom.migration.models import (
    BatchDecisionResponse,
    BlockerUpdateResponse,
    DecisionUpdateResponse,
    DualProjectAssessmentPage,
    MigrationPlanPage,
    MigrationPlanView,
)
from cryptaloom.migration.report import MigrationReportService
from cryptaloom.policies.guomi import GuomiAssessmentContext, GuomiProjectAssessmentPage
from cryptaloom.policies.pqc import PQCAssessmentContext, PQCProjectAssessmentPage
from cryptaloom.rules.registry import RuleRegistry, build_runtime_registry
from cryptaloom.services.assets import AssetService
from cryptaloom.services.guomi import GuomiService
from cryptaloom.services.guomi_evidence import GuomiEvidenceService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.migration import MigrationService
from cryptaloom.services.pqc import PQCService
from cryptaloom.services.projects import ProjectService
from cryptaloom.services.reports import MAX_REPORT_FINDINGS, ReportService
from cryptaloom.services.scans import ScanService
from cryptaloom.services.summary import build_summary
from cryptaloom.services.validation import ValidationService
from cryptaloom.storage.db import Database, StorageError
from cryptaloom.storage.repositories import (
    AssetRepository,
    FindingRepository,
    GraphRepository,
    MigrationPlanRepository,
    ProjectRepository,
    ScanRepository,
    SettingsRepository,
    ValidationRunRepository,
)
from cryptaloom.validation.adapters.base import ValidationAdapter
from cryptaloom.validation.models import (
    ScanComparison,
    ToolCapability,
    ValidationPlanView,
    ValidationReport,
    ValidationRunRecord,
    ValidationTaskDetail,
)
from cryptaloom.validation.tools import ToolDetector

DEFAULT_ENTRY_LIMIT = 200
MAX_ENTRY_LIMIT = 1000

#: A restore upload is a local SQLite snapshot. The cap stops a stray multi-GB
#: body from exhausting the API process before SQLite can reject it.
MAX_RESTORE_BYTES = 512 * 1024 * 1024


async def _read_limited_body(request: Request, limit: int) -> bytes:
    """Read a request body without buffering past ``limit``.

    Starlette's ``request.body()`` accumulates the whole upload before the
    route can check its size. Streaming here bounds memory even when the
    client omits ``Content-Length``.
    """
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise HTTPException(
                status_code=413,
                detail=f"backup upload exceeds {limit} bytes",
            )
    return bytes(body)


def create_app(
    paths: AppPaths,
    *,
    version: str = __version__,
    shutdown: Callable[[], None] | None = None,
    static_dir: Path | None = None,
    registry: RuleRegistry | None = None,
    validation_detector: ToolDetector | None = None,
    validation_adapter_factory: Callable[[Any], ValidationAdapter] | None = None,
) -> FastAPI:
    """Build the FastAPI application for a given data directory.

    ``registry`` is injectable so tests can run against a fixture pack instead
    of the shipped rule set; the default loads the built-in packs.
    """
    database = Database.for_paths(paths)
    database.migrate()

    projects_repo = ProjectRepository(database)
    scans_repo = ScanRepository(database)
    settings_repo = SettingsRepository(database)
    findings_repo = FindingRepository(database)
    graph_repo = GraphRepository(database)
    assets_repo = AssetRepository(database)
    rule_registry = registry if registry is not None else build_runtime_registry()

    project_service = ProjectService(projects_repo, settings_repo, paths)
    asset_service = AssetService(projects_repo, findings_repo, assets_repo)
    pqc_service = PQCService(projects_repo, asset_service)
    guomi_service = GuomiService(projects_repo, asset_service)
    guomi_evidence_service = GuomiEvidenceService(projects_repo, asset_service, guomi_service)
    plan_repo = MigrationPlanRepository(database)
    validation_runs_repo = ValidationRunRepository(database)
    migration_service = MigrationService(
        projects_repo,
        asset_service,
        pqc_service,
        guomi_service,
        plan_repo,
        runs=validation_runs_repo,
    )
    validation_service = ValidationService(
        projects_repo,
        plan_repo,
        scans_repo,
        findings_repo,
        validation_runs_repo,
        detector=validation_detector,
        adapter_factory=validation_adapter_factory,
        evidence_listener=migration_service.auto_close_for_validation_run,
    )
    migration_reports = MigrationReportService(version=version)
    graph_service = GraphService(projects_repo, graph_repo)
    scan_service = ScanService(
        projects_repo,
        scans_repo,
        version=version,
        findings=findings_repo,
        graph=graph_repo,
        assets=assets_repo,
        registry=rule_registry,
    )
    recovered = scan_service.recover_interrupted()
    report_service = ReportService(
        projects_repo,
        scans_repo,
        findings_repo,
        asset_service,
        graph_service,
        version=version,
        pqc=pqc_service,
        guomi=guomi_service,
    )

    app = FastAPI(
        title="CryptaLoom local API",
        version=version,
        description="Local-only API. No telemetry, no remote calls.",
    )
    # The Electron desktop shell loads the UI from this same loopback origin
    # (the CLI serves it). CORS does not protect against DNS rebinding or
    # simple cross-origin POSTs, so request Host/Origin are checked explicitly.
    app.add_middleware(LocalRequestGuard)
    app.state.paths = paths
    app.state.db = database
    app.state.recovered = recovered
    app.state.projects = project_service
    app.state.scans = scan_service
    app.state.scans_repo = scans_repo
    app.state.settings = settings_repo
    app.state.findings = findings_repo
    app.state.graph = graph_service
    app.state.assets = asset_service
    app.state.pqc = pqc_service
    app.state.guomi = guomi_service
    app.state.guomi_evidence = guomi_evidence_service
    app.state.migration = migration_service
    app.state.migration_reports = migration_reports
    app.state.plans = plan_repo
    app.state.validation = validation_service
    app.state.validation_runs = validation_runs_repo
    app.state.reports = report_service
    app.state.registry = rule_registry

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def _conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ConfigurationError)
    async def _bad_config(_: Request, exc: ConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(StorageError)
    async def _storage(_: Request, exc: StorageError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(CryptaLoomError)
    async def _domain(_: Request, exc: CryptaLoomError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    # -- health ---------------------------------------------------------
    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="cryptaloom",
            version=version,
            py_version=platform.python_version(),
            platform=f"{platform.system()} {platform.release()}",
            data_dir=str(paths.data_dir),
            db_path=str(paths.db_path),
            schema_version=database.current_version(),
        )

    # -- dashboard ------------------------------------------------------
    @app.get("/api/summary")
    def summary() -> dict[str, Any]:
        payload = build_summary(
            projects_repo,
            scans_repo,
            paths,
            findings=findings_repo,
            registry=rule_registry,
        )
        payload["asset_inventory"] = asset_service.summary()
        return payload

    # -- rules ----------------------------------------------------------
    @app.get("/api/rules")
    def list_rules(language: str | None = None) -> dict[str, Any]:
        rules = (
            rule_registry.rules
            if language is None
            else tuple(rule for rule in rule_registry.rules if rule.language.value == language)
        )
        return {
            "stats": rule_registry.stats(),
            "packs": [
                {
                    "rule_pack_id": item.rule_pack_id,
                    "rule_pack_version": item.rule_pack_version,
                    "description": item.description,
                    "rule_count": item.rule_count,
                    "languages": list(item.languages),
                }
                for item in rule_registry.summaries()
            ],
            "items": [
                {
                    "rule_id": rule.rule_id,
                    "rule_pack_id": rule_registry.pack_id_for(rule.rule_id),
                    "rule_version": rule.rule_version,
                    "rule_type": rule.rule_type.value,
                    "language": rule.language.value,
                    "library": rule.library,
                    "symbols": list(rule.symbols),
                    "match_kind": rule.effective_match_kind.value,
                    "algorithm": rule.semantic.algorithm,
                    "usage": rule.semantic.usage.value,
                    "operation_type": rule.semantic.operation_type.value,
                    "api_role": rule.semantic.operation,
                    "confidence_requirement": rule.confidence_requirement.value,
                    "limitations": list(rule.limitations),
                    "enabled": rule.enabled,
                }
                for rule in rules
            ],
        }

    @app.post("/api/rules/validate")
    def validate_rules() -> dict[str, Any]:
        """Re-run the registry-level consistency checks exposed to the UI.

        Schema validation already happened when the process loaded the packs; a
        pack that failed it could not start. This reports the runtime invariants
        that remain checkable after loading: duplicate ids are impossible by
        construction, so the meaningful check is unresolved algorithm/library
        references and the enabled rule count.
        """
        unresolved = rule_registry.unresolved_references()
        stats = rule_registry.stats()
        ok = not unresolved["algorithms"] and not unresolved["libraries"]
        return {
            "ok": ok,
            "checked_at": datetime.now(UTC).isoformat(),
            "stats": stats,
            "unresolved": unresolved,
            "packs": [
                {
                    "rule_pack_id": item.rule_pack_id,
                    "rule_pack_version": item.rule_pack_version,
                    "rule_count": item.rule_count,
                }
                for item in rule_registry.summaries()
            ],
            "limitation": (
                "校验的是当前进程已加载的规则注册表：YAML schema、重复 id 与引擎版本"
                "在加载时已强制；这里检查算法/库引用与启用数量。外部规则包不会因本检查"
                "自动启用或重新加载。"
            ),
        }

    @app.get("/api/standards/guomi")
    def list_guomi_standards() -> dict[str, Any]:
        """Return the traceable standard catalog and its verified date."""
        return guomi_evidence_service.catalog.model_dump(mode="json")

    # -- benchmark ------------------------------------------------------
    @app.get("/api/benchmark")
    def benchmark() -> dict[str, Any]:
        """Benchmark coverage status: the packaged snapshot of the latest
        archived benchmark run (same block as report ``coverage.benchmark``).
        """
        return benchmark_status()

    # -- projects -------------------------------------------------------
    @app.get("/api/projects", response_model=list[Project])
    def list_projects() -> list[Project]:
        return project_service.list()

    @app.post("/api/projects", response_model=Project, status_code=status.HTTP_201_CREATED)
    def create_project(payload: ProjectCreateRequest) -> Project:
        return project_service.add(
            payload.root_path, name=payload.name, scan_config=payload.scan_config
        )

    @app.get("/api/projects/{project_id}", response_model=Project)
    def get_project(project_id: str) -> Project:
        return project_service.get(project_id)

    @app.patch("/api/projects/{project_id}", response_model=Project)
    def update_project(project_id: str, payload: ProjectUpdateRequest) -> Project:
        """Rename a project, or move its root before any scan exists.

        The service refuses a root change once scans exist, because findings and
        assets are observations of the old directory and cannot be re-labelled.
        """
        if payload.name is None and payload.root_path is None:
            return project_service.get(project_id)
        return project_service.update(
            project_id,
            name=payload.name,
            root_path=payload.root_path,
        )

    @app.get("/api/projects/{project_id}/graph")
    def get_project_graph(
        project_id: str,
        kind: str | None = None,
        relation: str | None = None,
        focus: str | None = None,
        depth: int = Query(default=3, ge=1, le=8),
        node_limit: int = Query(default=500, ge=1, le=2000),
        edge_limit: int = Query(default=1000, ge=1, le=5000),
    ) -> dict[str, Any]:
        node_kind = None
        edge_relation = None
        try:
            if kind is not None:
                node_kind = GraphNodeKind(kind)
            if relation is not None:
                edge_relation = GraphRelation(relation)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if focus is not None and (node_kind is not None or edge_relation is not None):
            raise HTTPException(
                status_code=400, detail="focus cannot be combined with kind or relation"
            )
        if focus is None:
            view = graph_service.view(
                project_id,
                node_limit=node_limit,
                edge_limit=edge_limit,
                kind=node_kind,
                relation=edge_relation,
            )
        else:
            view = graph_service.trace(
                project_id,
                focus,
                depth=depth,
                node_limit=node_limit,
                edge_limit=edge_limit,
            )
        build = view.build
        return {
            "project_id": view.project_id,
            "built_from_scan": None if build is None else build.scan_id,
            "built_at": None if build is None else build.built_at.isoformat(),
            "focus_node_id": view.focus_node_id,
            "depth": view.depth,
            "counts": {
                "nodes": view.node_count,
                "edges": view.edge_count,
                "matched_nodes": view.matched_nodes,
                "matched_edges": view.matched_edges,
                "by_kind": view.by_kind,
                "by_relation": view.by_relation,
            },
            "nodes": [node.model_dump(mode="json") for node in view.nodes],
            "edges": [edge.model_dump(mode="json") for edge in view.edges],
            "truncated": view.truncated or (build is not None and build.truncated),
            "limitation": "依赖声明与链接线索不等于使用；算法节点只来自已确认调用",
        }

    @app.get("/api/projects/{project_id}/graph/impact/{node_id}")
    def get_graph_impact(
        project_id: str,
        node_id: str,
        direction: str = Query(default="both", pattern="^(callers|callees|both)$"),
        depth: int = Query(default=3, ge=1, le=8),
        node_limit: int = Query(default=500, ge=1, le=2000),
        edge_limit: int = Query(default=1000, ge=1, le=5000),
    ) -> dict[str, Any]:
        try:
            impact = graph_service.impact(
                project_id,
                node_id,
                direction=direction,
                depth=depth,
                node_limit=node_limit,
                edge_limit=edge_limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "project_id": impact.project_id,
            "focus_node_id": impact.focus_node_id,
            "direction": impact.direction,
            "requested_depth": impact.requested_depth,
            "actual_depth": impact.actual_depth,
            "counts": {
                "nodes": impact.node_count,
                "edges": impact.edge_count,
            },
            "unresolved_call_sites": impact.unresolved_call_sites,
            "ambiguous_call_sites": impact.ambiguous_call_sites,
            "nodes": [node.model_dump(mode="json") for node in impact.nodes],
            "edges": [edge.model_dump(mode="json") for edge in impact.edges],
            "truncated": impact.truncated,
            "limitation": "只沿已解析的 calls_function 边遍历；unresolved/ambiguous 仅作计数",
        }

    @app.post("/api/projects/{project_id}/assessments/pqc")
    def assess_project_pqc(
        project_id: str,
        payload: PQCAssessmentContext | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> PQCProjectAssessmentPage:
        context_provided = payload is not None
        assessment = pqc_service.assess_project(project_id, payload)
        result = assessment.model_dump(mode="json")
        all_items = result["items"]
        result["verdict_counts"] = dict(
            sorted(Counter(item["verdict"] for item in all_items).items())
        )
        result["exposure_counts"] = dict(
            sorted(Counter(item["exposure"] for item in all_items).items())
        )
        result["items"] = all_items[offset : offset + limit]
        result["returned"] = len(result["items"])
        result["limit"] = limit
        result["offset"] = offset
        result["context_scope"] = "provided" if context_provided else "default"
        return PQCProjectAssessmentPage.model_validate(result)

    @app.post("/api/projects/{project_id}/assessments/guomi")
    def assess_project_guomi(
        project_id: str,
        payload: GuomiAssessmentContext | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> GuomiProjectAssessmentPage:
        context_provided = payload is not None
        assessment = guomi_service.assess_project(project_id, payload)
        return assessment.page(
            limit=limit,
            offset=offset,
            context_scope="provided" if context_provided else "default",
        )

    @app.post("/api/projects/{project_id}/assessments/guomi-evidence")
    def assess_project_guomi_evidence(
        project_id: str,
        level: int = Query(default=3, ge=3, le=4),
        probe_tools: bool = False,
    ) -> dict[str, Any]:
        """Return a read-only technical evidence report; never a compliance verdict.

        Certificate and TLCP files are intentionally not accepted over HTTP: the
        service uses project assets only, so those scopes are reported as not
        requested unless a caller uses the CLI.
        """
        report = guomi_evidence_service.evaluate_project(
            project_id,
            system_level=level,
            probe_tools=probe_tools,
        )
        return report.model_dump(mode="json")

    @app.post("/api/projects/{project_id}/assessments/combined")
    def assess_project_combined(
        project_id: str,
        payload: DualAssessmentRequest | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> DualProjectAssessmentPage:
        request = payload or DualAssessmentRequest()
        assessment = migration_service.assess_project(
            project_id,
            profile=request.profile,
            pqc_context=request.pqc_context,
            guomi_context=request.guomi_context,
            pqc_context_provided=request.pqc_context is not None,
            guomi_context_provided=request.guomi_context is not None,
        )
        return migration_service.page_assessment(assessment, limit=limit, offset=offset)

    @app.post("/api/projects/{project_id}/migration-plans")
    def create_migration_plan(
        project_id: str,
        payload: MigrationPlanCreateRequest | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> MigrationPlanPage:
        request = payload or MigrationPlanCreateRequest()
        view = migration_service.create_plan(
            project_id,
            plan_version=request.plan_version,
            profile=request.profile,
            pqc_context=request.pqc_context,
            guomi_context=request.guomi_context,
            pqc_context_provided=request.pqc_context is not None,
            guomi_context_provided=request.guomi_context is not None,
        )
        return migration_service.page_plan(view, limit=limit, offset=offset)

    @app.get("/api/projects/{project_id}/migration-plans")
    def list_migration_plans(project_id: str) -> list[dict[str, object]]:
        return list(migration_service.list_plans(project_id))

    @app.get("/api/projects/{project_id}/migration-plans/{plan_version}")
    def get_migration_plan(
        project_id: str,
        plan_version: int,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> MigrationPlanPage:
        view = migration_service.get_plan(project_id, plan_version)
        return migration_service.page_plan(view, limit=limit, offset=offset)

    @app.get("/api/projects/{project_id}/migration-plans/{plan_version}/snapshot")
    def get_migration_plan_snapshot(
        project_id: str,
        plan_version: int,
    ) -> MigrationPlanView:
        return migration_service.get_plan(project_id, plan_version)

    @app.put(
        "/api/projects/{project_id}/migration-plans/{plan_version}/tasks/{task_id}/decision",
        response_model=DecisionUpdateResponse,
    )
    def decide_migration_task(
        project_id: str,
        plan_version: int,
        task_id: str,
        payload: TaskDecisionRequest,
    ) -> DecisionUpdateResponse:
        return migration_service.decide(
            project_id,
            plan_version,
            task_id,
            decision=payload.decision,
            reason=payload.reason,
            owner=payload.owner,
            status=payload.status,
        )

    @app.post(
        "/api/projects/{project_id}/migration-plans/{plan_version}/decisions/batch",
        response_model=BatchDecisionResponse,
    )
    def decide_migration_tasks(
        project_id: str,
        plan_version: int,
        payload: BatchTaskDecisionRequest,
    ) -> BatchDecisionResponse:
        return migration_service.decide_batch(
            project_id,
            plan_version,
            tuple(payload.task_ids),
            decision=payload.decision,
            reason=payload.reason,
            owner=payload.owner,
            status=payload.status,
        )

    @app.post(
        "/api/projects/{project_id}/migration-plans/{plan_version}/tasks/{task_id}"
        "/blockers/{blocker_id}/close",
        response_model=BlockerUpdateResponse,
    )
    def close_migration_blocker(
        project_id: str,
        plan_version: int,
        task_id: str,
        blocker_id: str,
        payload: BlockerCloseRequest,
    ) -> BlockerUpdateResponse:
        return migration_service.close_blocker(
            project_id,
            plan_version,
            task_id,
            blocker_id,
            resolved_by=payload.resolved_by,
            run_id=payload.run_id,
            note=payload.note,
            owner=payload.owner,
        )

    @app.delete(
        "/api/projects/{project_id}/migration-plans/{plan_version}/tasks/{task_id}"
        "/blockers/{blocker_id}/close",
        response_model=BlockerUpdateResponse,
    )
    def reopen_migration_blocker(
        project_id: str,
        plan_version: int,
        task_id: str,
        blocker_id: str,
    ) -> BlockerUpdateResponse:
        return migration_service.reopen_blocker(project_id, plan_version, task_id, blocker_id)

    @app.get("/api/projects/{project_id}/migration-plans/{plan_version}/report")
    def download_migration_plan_report(
        project_id: str,
        plan_version: int,
        format: Literal["json", "html"] = "json",
    ) -> Response:
        view = migration_service.get_plan(project_id, plan_version)
        report = migration_reports.render(view, format)
        filename = f"cryptaloom-{project_id}-plan-v{plan_version}.{report.extension}"
        return Response(
            content=report.text,
            media_type=report.media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.put("/api/projects/{project_id}/scan-config", response_model=Project)
    def update_scan_config(project_id: str, payload: ProjectScanConfigRequest) -> Project:
        return project_service.update_scan_config(project_id, payload.scan_config)

    # -- validation -----------------------------------------------------
    @app.get("/api/validation/tools", response_model=list[ToolCapability])
    def validation_tools(refresh: bool = False) -> list[ToolCapability]:
        return list(validation_service.tools(refresh=refresh))

    @app.get(
        "/api/projects/{project_id}/validation-plans/{plan_version}",
        response_model=ValidationPlanView,
    )
    def get_validation_plan(
        project_id: str,
        plan_version: int,
        refresh_tools: bool = False,
    ) -> ValidationPlanView:
        return validation_service.view(project_id, plan_version, refresh_tools=refresh_tools)

    @app.get(
        "/api/projects/{project_id}/validation-plans/{plan_version}/tasks/{task_id}",
        response_model=ValidationTaskDetail,
    )
    def get_validation_task(
        project_id: str,
        plan_version: int,
        task_id: str,
    ) -> ValidationTaskDetail:
        return validation_service.task_detail(project_id, plan_version, task_id)

    @app.post(
        "/api/projects/{project_id}/validation-plans/{plan_version}/tasks/{task_id}/run",
        response_model=ValidationRunRecord,
    )
    def run_validation_task(
        project_id: str,
        plan_version: int,
        task_id: str,
        payload: ValidationRunRequest | None = None,
    ) -> ValidationRunRecord:
        request = payload or ValidationRunRequest()
        return validation_service.run_task(
            project_id,
            plan_version,
            task_id,
            adapter=request.adapter,
            before_scan_id=request.before_scan_id,
            after_scan_id=request.after_scan_id,
            network_authorized=request.network_authorized,
            network_host=request.network_host,
            network_port=request.network_port,
            network_server_name=request.network_server_name,
            refresh_tools=request.refresh_tools,
        )

    @app.get(
        "/api/projects/{project_id}/validation-plans/{plan_version}/runs",
        response_model=list[ValidationRunRecord],
    )
    def list_validation_runs(project_id: str, plan_version: int) -> list[ValidationRunRecord]:
        return list(validation_service.runs_for_plan(project_id, plan_version))

    @app.get("/api/validation-runs/{run_id}", response_model=ValidationRunRecord)
    def get_validation_run(run_id: str) -> ValidationRunRecord:
        return validation_service.get_run(run_id)

    @app.get(
        "/api/projects/{project_id}/validation-plans/{plan_version}/report",
        response_model=ValidationReport,
    )
    def get_validation_report(project_id: str, plan_version: int) -> ValidationReport:
        return validation_service.report(project_id, plan_version)

    @app.post(
        "/api/projects/{project_id}/validation/compare",
        response_model=ScanComparison,
    )
    def compare_validation_scans(
        project_id: str,
        payload: ScanComparisonRequest,
    ) -> ScanComparison:
        return validation_service.compare_scans(
            project_id,
            payload.before_scan_id,
            payload.after_scan_id,
            plan_version=payload.plan_version,
        )

    @app.delete("/api/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_project(project_id: str) -> None:
        project_service.delete(project_id)

    # -- crypto assets ----------------------------------------------------
    @app.get("/api/assets/summary")
    def asset_summary(project_id: str | None = None) -> dict[str, Any]:
        return asset_service.summary(project_id)

    @app.get("/api/assets")
    def list_assets(
        project_id: str | None = None,
        q: str | None = Query(default=None, max_length=200),
        algorithm: str | None = None,
        usage: UsageType | None = None,
        operation: OperationType | None = None,
        library: str | None = None,
        confidence: ConfidenceLevel | None = None,
        finding_status: FindingStatus | None = None,
        review_status: ReviewStatus | None = None,
        include_stale: bool = False,
        sort: str = "algorithm",
        order: str = "asc",
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        view = asset_service.query(
            project_id=project_id,
            query=q,
            algorithm=algorithm,
            usage=None if usage is None else usage.value,
            operation=None if operation is None else operation.value,
            library=library,
            confidence=None if confidence is None else confidence.value,
            finding_status=None if finding_status is None else finding_status.value,
            review_status=None if review_status is None else review_status.value,
            include_stale=include_stale,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
        )
        return {
            "project_id": view.project_id,
            "total": view.total,
            "matched": view.matched,
            "items": [
                {
                    **asset.model_dump(mode="json"),
                    "pqc_assessment": {
                        **pqc_service.evaluate(asset).model_dump(mode="json"),
                        "context_scope": "default",
                    },
                    "guomi_assessment": {
                        **guomi_service.evaluate(asset).model_dump(mode="json"),
                        "context_scope": "default",
                    },
                }
                for asset in view.items
            ],
            "limit": view.limit,
            "offset": view.offset,
            "summary": view.summary,
            "limitation": (
                "默认只列出最新一次启用检测的扫描中仍存在的资产；历史资产保留证据和复核决定，"
                "需显式 include_stale=true 才返回。confidence 表示证据强度，不是风险等级。"
                "PQC 评估按资产用途生成迁移建议，不代表迁移完成；列表与详情使用默认空上下文，"
                "不会继承 PQC 页面填写的业务上下文；Guomi 评估是独立静态工程 profile，"
                "不继承 PQC 结论，也不构成国密合规认证；"
                "运行时执行与协议覆盖尚未证明。"
            ),
        }

    @app.put("/api/assets/review")
    def review_assets(payload: AssetReviewRequest) -> dict[str, Any]:
        assets = asset_service.review(payload.asset_ids, payload.review_status)
        return {
            "updated": len(assets),
            "items": [asset.model_dump(mode="json") for asset in assets],
        }

    @app.get("/api/assets/{asset_id}")
    def get_asset(asset_id: str) -> dict[str, Any]:
        asset, findings = asset_service.detail(asset_id)
        assessment = pqc_service.evaluate_asset(asset_id)
        guomi_assessment = guomi_service.evaluate_asset(asset_id)
        return {
            "asset": asset.model_dump(mode="json"),
            "findings": [finding.model_dump(mode="json") for finding in findings],
            "assessments": {
                "pqc": {
                    **assessment.model_dump(mode="json"),
                    "context_scope": "default",
                },
                "guomi": {
                    **guomi_assessment.model_dump(mode="json"),
                    "context_scope": "default",
                },
            },
            "limitation": (
                "PQC 评估使用默认空上下文，不继承 PQC 页面的业务上下文；"
                "Guomi 评估使用独立规则包和默认空上下文，不混用 PQC 迁移结论。"
                "证据只保留脱敏摘要，不含密钥或完整源码；静态命中不证明运行时执行。"
                "Guomi 评估不构成合规认证，证书/TLCP 证据需另行提供。"
                "资产身份按路径、作用域、同作用域内调用序号、符号、算法、用途、操作和库去重，"
                "源码文本与参数都是观察属性，不参与身份；因此行号漂移或参数从 unknown 变 known "
                "会更新同一资产。"
            ),
        }

    # -- scans ----------------------------------------------------------
    @app.post(
        "/api/projects/{project_id}/scans",
        response_model=ScanRun,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def start_scan(project_id: str) -> ScanRun:
        return scan_service.start(project_id)

    @app.get("/api/scans", response_model=list[ScanRun])
    def list_scans(
        project_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> list[ScanRun]:
        return scan_service.list_runs(project_id=project_id, limit=limit, offset=offset)

    @app.get("/api/scans/page")
    def list_scan_page(
        project_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        """Paginated scan history with per-row delete eligibility.

        ``total`` is every scan; ``matched`` is what the project filter left.
        A page client must use ``matched`` for navigation.
        """
        runs = scan_service.list_runs(project_id=project_id, limit=limit, offset=offset)
        items = []
        for run in runs:
            payload = run.model_dump(mode="json")
            reason = scan_service.deletion_block_reason(run)
            payload["deletable"] = reason is None
            payload["delete_block_reason"] = reason
            items.append(payload)
        return {
            "total": scan_service.count_runs(),
            "matched": scan_service.count_runs(project_id=project_id),
            "items": items,
            "limit": limit,
            "offset": offset,
        }

    @app.get("/api/scans/{scan_id}", response_model=ScanRun)
    def get_scan(scan_id: str) -> ScanRun:
        return scan_service.get(scan_id)

    @app.delete("/api/scans/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_scan(scan_id: str) -> None:
        scan_service.delete(scan_id)

    @app.post("/api/scans/{scan_id}/cancel", response_model=ScanRun)
    def cancel_scan(scan_id: str) -> ScanRun:
        return scan_service.cancel(scan_id)

    @app.get("/api/scans/{scan_id}/report")
    def download_report(
        scan_id: str,
        format: Literal["json", "html", "sarif", "cbom"] = "json",
        limit: int | None = Query(default=None, ge=1, le=MAX_REPORT_FINDINGS),
    ) -> Response:
        report = report_service.render(scan_id, format, finding_limit=limit)
        filename = f"cryptaloom-{scan_id}.{report.extension}"
        return Response(
            content=report.text,
            media_type=report.media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/scans/{scan_id}/cbom")
    def get_cbom(
        scan_id: str,
        limit: int | None = Query(default=None, ge=1, le=MAX_REPORT_FINDINGS),
    ) -> dict[str, Any]:
        """CBOM export envelope for the Web UI: BOM + warnings + summary + schema provenance.

        Uses the same read-only adapter and pinned-schema validation as the CLI
        ``report --format cbom`` download. The BOM itself is also available as a
        file via ``/api/scans/{scan_id}/report?format=cbom``.
        """
        from cryptaloom.cbom import CbomSchemaError, schema_provenance

        try:
            export = report_service.cbom_export(scan_id, finding_limit=limit)
        except CbomSchemaError as exc:
            raise HTTPException(
                status_code=500,
                detail={"message": str(exc), "schema_errors": exc.errors},
            ) from exc
        provenance = schema_provenance()
        return {
            "bom": export.bom,
            "warnings": [
                {"code": w.code, "message": w.message, "count": w.count} for w in export.warnings
            ],
            "summary": export.summary,
            "schema": {
                "spec_version": provenance.spec_version,
                "schema_tag": provenance.schema_tag,
                "source": provenance.source,
                "sha256": provenance.sha256,
            },
        }

    @app.get("/api/scans/{scan_id}/entries")
    def list_entries(
        scan_id: str,
        entry_type: str | None = None,
        limit: int = Query(default=DEFAULT_ENTRY_LIMIT, ge=1, le=MAX_ENTRY_LIMIT),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        scan_service.get(scan_id)  # 404 before querying entries
        entries = scans_repo.entries(scan_id, entry_type=entry_type, limit=limit, offset=offset)
        counts = scans_repo.entry_counts(scan_id)
        total = sum(counts.values())
        matched = counts.get(entry_type, 0) if entry_type is not None else total
        return {
            "scan_id": scan_id,
            "total": total,
            "matched": matched,
            "counts": counts,
            "items": [
                {
                    "path": entry.path,
                    "entry_type": entry.entry_type,
                    "language": entry.language,
                    "size_bytes": entry.size_bytes,
                    "reason": entry.reason,
                }
                for entry in entries
            ],
            "limit": limit,
            "offset": offset,
        }

    @app.get("/api/scans/{scan_id}/findings")
    def list_findings(
        scan_id: str,
        finding_status: str | None = None,
        language: str | None = None,
        rule_id: str | None = None,
        limit: int = Query(default=DEFAULT_ENTRY_LIMIT, ge=1, le=MAX_ENTRY_LIMIT),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        scan_service.get(scan_id)  # 404 before querying findings
        items = findings_repo.for_scan(
            scan_id,
            finding_status=finding_status,
            language=language,
            rule_id=rule_id,
            limit=limit,
            offset=offset,
        )
        # `total` is the whole scan; `matched` is what the filters left. A client
        # paging a filtered list must use `matched`, or `offset` runs past the end.
        matched = findings_repo.count_for_scan(
            scan_id,
            finding_status=finding_status,
            language=language,
            rule_id=rule_id,
        )
        return {
            "scan_id": scan_id,
            "total": findings_repo.count_for_scan(scan_id),
            "matched": matched,
            "counts": {
                "by_status": findings_repo.counts_by_status(scan_id),
                "by_rule": findings_repo.counts_by_rule(scan_id),
                "by_algorithm": findings_repo.counts_by_algorithm(scan_id),
                "by_operation": findings_repo.counts_by_operation(scan_id),
                "by_usage": findings_repo.counts_by_usage(scan_id),
            },
            "items": [finding.model_dump(mode="json") for finding in items],
            "limit": limit,
            "offset": offset,
            "limitation": (
                "命中是静态分析结果，不代表运行时执行；confidence_level 表示证据强度，"
                "不是风险等级；unknown 字段需要人工复核；degraded=True 的条目来自未能"
                "解析的文件，仅为候选线索"
            ),
        }

    # -- settings -------------------------------------------------------
    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return {"values": settings_repo.all()}

    @app.put("/api/settings")
    def put_setting(payload: SettingUpdateRequest) -> dict[str, Any]:
        # The repository validates the value shape, so an invalid
        # ``default_scan_config`` is a 400 rather than a stored time bomb.
        settings_repo.set(payload.key, payload.value)
        return {"values": settings_repo.all()}

    # -- maintenance ----------------------------------------------------
    @app.get("/api/admin/backup")
    def download_backup() -> FileResponse:
        """Return a consistent SQLite snapshot as a downloadable file.

        A temporary directory keeps concurrent downloads isolated. The response
        background task removes it after the streaming response finishes.
        """
        directory = Path(tempfile.mkdtemp(prefix="cryptaloom-backup-"))
        snapshot = directory / "cryptaloom.sqlite3"
        try:
            database.backup_to(snapshot)
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        filename = f"cryptaloom-backup-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.sqlite3"
        return FileResponse(
            snapshot,
            media_type="application/vnd.sqlite3",
            filename=filename,
            background=BackgroundTask(shutil.rmtree, directory, ignore_errors=True),
        )

    @app.post("/api/admin/restore", response_model=RestoreResponse)
    async def restore_backup(
        request: Request,
        confirm: bool = Query(default=False),
    ) -> RestoreResponse:
        """Replace local data from an uploaded SQLite backup.

        The body is the raw database file (``application/octet-stream``), not a
        server path: letting a caller name an arbitrary path on the host would
        turn a local HTTP endpoint into an arbitrary-file reader. The CLI keeps
        its path-based restore; this is the browser-safe equivalent.

        A pre-restore snapshot is written before replacement, and active scans
        are refused so two writers cannot interleave with the swap.
        """
        if not confirm:
            raise HTTPException(
                status_code=400,
                detail="restore requires ?confirm=true",
            )
        if scan_service.active_count() > 0:
            raise HTTPException(
                status_code=409,
                detail="cannot restore while a scan is queued or running; cancel it first",
            )
        declared = request.headers.get("content-length")
        if declared is not None:
            try:
                declared_size = int(declared)
            except ValueError:
                declared_size = 0
            if declared_size > MAX_RESTORE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"backup upload exceeds {MAX_RESTORE_BYTES} bytes",
                )
        body = await _read_limited_body(request, MAX_RESTORE_BYTES)
        if not body:
            raise HTTPException(status_code=400, detail="empty backup upload")

        directory = Path(tempfile.mkdtemp(prefix="cryptaloom-restore-"))
        upload = directory / "upload.sqlite3"
        try:
            upload.write_bytes(body)
            backups_dir = paths.data_dir / "backups"
            backups_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
            pre_restore = backups_dir / f"pre-restore-{stamp}.db"
            try:
                database.backup_to(pre_restore)
            except StorageError as exc:
                raise HTTPException(
                    status_code=500,
                    detail=f"cannot snapshot the current database before restore: {exc}",
                ) from exc
            try:
                database.restore_from(upload)
            except StorageError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"restore failed: {exc}. The previous database was snapshotted at "
                        f"{pre_restore}"
                    ),
                ) from exc
            recovered = scan_service.recover_interrupted()
            return RestoreResponse(
                ok=True,
                detail=(
                    "database restored from uploaded backup; the pre-restore snapshot "
                    f"is kept at {pre_restore}"
                ),
                pre_restore_path=str(pre_restore),
                schema_version=database.current_version(),
                recovered_scans=recovered,
            )
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    @app.post("/api/admin/clear-data", response_model=ActionResponse)
    def clear_data(payload: ClearDataRequest) -> ActionResponse:
        if not payload.confirm:
            raise HTTPException(
                status_code=400,
                detail='clear-data requires {"confirm": true}',
            )
        # Same guard as restore: deleting every row under a live worker would
        # cascade its scan away mid-run and leave the worker writing against
        # rows that no longer exist.
        if scan_service.active_count() > 0:
            raise HTTPException(
                status_code=409,
                detail="cannot clear data while a scan is queued or running; cancel it first",
            )
        database.delete_all_data()
        return ActionResponse(ok=True, detail="projects, scans and settings were deleted")

    @app.post("/api/admin/shutdown", response_model=ActionResponse)
    def shutdown_server() -> ActionResponse:
        if shutdown is None:
            raise HTTPException(status_code=501, detail="shutdown is not wired in this process")
        shutdown()
        return ActionResponse(ok=True, detail="shutdown requested")

    if static_dir is not None and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")

    return app


def default_static_dir() -> Path | None:
    """Locate the built Web UI in a source checkout or an installed wheel.

    Source checkouts serve ``apps/web/dist`` directly. Release wheels bundle
    that directory as ``cryptaloom/web`` through ``hatch_build.py``; the
    packaged fallback is what makes a plain ``pip install`` serve the UI.
    """
    package_root = Path(__file__).resolve().parent.parent
    candidates = (
        Path(__file__).resolve().parents[3] / "apps" / "web" / "dist",
        package_root / "web",
    )
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "index.html").is_file():
            return candidate
    return None


def is_loopback(host: str) -> bool:
    """Return whether ``host`` binds only to this machine."""
    normalised = host.strip().lower()
    if normalised in {"localhost", "::1", "[::1]"}:
        return True
    return normalised.startswith("127.") or normalised == "0:0:0:0:0:0:0:1"


def warn_if_public(host: str) -> str | None:
    """Return a warning message when the bind address is not loopback."""
    if is_loopback(host):
        return None
    return (
        f"WARNING: binding to {host} exposes project metadata and scan results to the network. "
        "CryptaLoom has no authentication. Use 127.0.0.1 unless you understand the risk."
    )
