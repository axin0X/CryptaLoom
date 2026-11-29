"""Command line interface.

Commands exist to make the product usable from a terminal without the Web UI:
register a project, run a scan, read its coverage, serve the UI.

Exit codes are stable so scripts can depend on them:

====  ==================================================================
0     success
1     unexpected failure
2     usage error (argparse also uses 2)
3     the scan did not complete (failed, partial or cancelled)
4     the requested project or scan does not exist, or conflicts
====  ==================================================================
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from cryptaloom import __version__
from cryptaloom.api.app import create_app, default_static_dir, is_loopback
from cryptaloom.cbom import CbomSchemaError
from cryptaloom.core.config import AppPaths, default_data_dir
from cryptaloom.core.enums import (
    GraphNodeKind,
    GraphRelation,
    PolicyProfile,
    RuleType,
    ScanStatus,
    ValidationStatus,
)
from cryptaloom.core.errors import (
    ConfigurationError,
    ConflictError,
    CryptaLoomError,
    NotFoundError,
)
from cryptaloom.core.models import Finding, Project, RulePack, ScanConfig, ScanRun
from cryptaloom.core.processes import process_is_alive
from cryptaloom.detection.engine import ANALYZED_LANGUAGES
from cryptaloom.discovery.walker import SOURCE_EXTENSIONS, effective_exclusions
from cryptaloom.guomi_evidence import (
    GuomiEvidenceError,
    load_standard_catalog,
)
from cryptaloom.migration.models import BlockerResolvedBy, DecisionOutcome, TaskStatus
from cryptaloom.migration.report import MigrationReportService
from cryptaloom.policies.guomi import GuomiAssessmentContext
from cryptaloom.policies.pqc import PQCAssessmentContext
from cryptaloom.rules.loader import (
    BUILTIN_PACK_DIR,
    RulePackError,
    load_builtin_packs,
    load_rule_pack,
)
from cryptaloom.rules.registry import RuleRegistry, build_runtime_registry
from cryptaloom.services.assets import AssetService
from cryptaloom.services.guomi import GuomiService
from cryptaloom.services.guomi_evidence import GuomiEvidenceService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.migration import MigrationService
from cryptaloom.services.pqc import PQCService
from cryptaloom.services.projects import ProjectService
from cryptaloom.services.reports import ReportService
from cryptaloom.services.scans import INTERRUPTED_MESSAGE, ScanService
from cryptaloom.services.summary import FINDINGS_NOT_ASSETS_NOTE, STATIC_ONLY_NOTE
from cryptaloom.services.validation import ValidationService
from cryptaloom.storage.db import Database
from cryptaloom.storage.repositories import (
    AssetRepository,
    FindingRepository,
    GraphRepository,
    GraphView,
    MigrationPlanRepository,
    ProjectRepository,
    ScanRepository,
    SettingsRepository,
    ValidationRunRepository,
)
from cryptaloom.validation.models import (
    ScanComparison,
    ToolCapability,
    ValidationPlanView,
    ValidationRunRecord,
)
from cryptaloom.validation.tools import ToolDetector

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_SCAN_INCOMPLETE = 3
EXIT_NOT_FOUND = 4
EXIT_VALIDATION_FAILED = 5
EXIT_VALIDATION_PARTIAL = 6

#: How many findings the text report prints before pointing at ``--format json``.
REPORT_FINDING_LIMIT = 50
#: Default row cap for the human-readable report; JSON/HTML export all findings
#: unless the caller passes an explicit ``--limit``.
TEXT_REPORT_DEFAULT_LIMIT = 500


def _exit_code(code: object) -> int:
    """Translate an ``argparse`` ``SystemExit.code`` into an exit code.

    ``--help`` and ``--version`` exit with ``None``/``0``, a usage error with
    ``2``. Anything non-integer (argparse allows a message string) is a usage
    error.
    """
    if code is None:
        return EXIT_OK
    if isinstance(code, int):
        return code
    return EXIT_USAGE


def _configure_output() -> None:
    """Make stdout/stderr UTF-8 so non-ASCII output can never crash a command.

    On Windows a stream that is redirected to a file or a pipe is encoded with
    the ANSI code page (cp1252, cp936, ...), not UTF-8. Printing the Chinese
    asset-disclosure reason then raises ``UnicodeEncodeError`` - including in
    the documented workflow ``cryptaloom scan --json > scan.json``, which
    would fail with a traceback instead of producing JSON.

    ``backslashreplace`` is the last-resort guard: escaping a character is
    undesirable, but killing the command over a console code page is worse.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:  # pragma: no cover - exotic stream replacements
            continue
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding == "utf8":
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except OSError, ValueError:  # pragma: no cover - exotic streams
            continue


def _paths(args: argparse.Namespace) -> AppPaths:
    return AppPaths.resolve(getattr(args, "data_dir", None))


def _services(
    paths: AppPaths, *, registry: RuleRegistry | None = None
) -> tuple[ProjectService, ScanService, Database]:
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    scans = ScanRepository(db)
    settings = SettingsRepository(db)
    findings = FindingRepository(db)
    graph = GraphRepository(db)
    assets = AssetRepository(db)
    rule_registry = registry if registry is not None else build_runtime_registry()
    scan_service = ScanService(
        projects,
        scans,
        version=__version__,
        findings=findings,
        graph=graph,
        assets=assets,
        registry=rule_registry,
    )
    # A previous CLI process that was killed mid-scan leaves a ``running`` row.
    # Mark it failed here, exactly like the API does at start-up; the check
    # skips runs whose worker PID is still alive.
    scan_service.recover_interrupted()
    return (
        ProjectService(projects, settings, paths),
        scan_service,
        db,
    )


def _migration_service(
    paths: AppPaths,
) -> MigrationService:
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    findings = FindingRepository(db)
    assets = AssetService(projects, findings, AssetRepository(db))
    pqc = PQCService(projects, assets)
    guomi = GuomiService(projects, assets)
    return MigrationService(
        projects,
        assets,
        pqc,
        guomi,
        MigrationPlanRepository(db),
        runs=ValidationRunRepository(db),
    )


def _validation_service(paths: AppPaths) -> ValidationService:
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    plans = MigrationPlanRepository(db)
    scans = ScanRepository(db)
    findings = FindingRepository(db)
    runs = ValidationRunRepository(db)
    migration = _migration_service(paths)
    return ValidationService(
        projects,
        plans,
        scans,
        findings,
        runs,
        detector=ToolDetector(),
        evidence_listener=migration.auto_close_for_validation_run,
    )


def _print_project(project: Project) -> None:
    print(f"{project.project_id}  {project.name}")
    print(f"  root      {project.root_path}")
    print(f"  added     {project.created_at.isoformat()}")
    print(f"  exclusions {', '.join(project.scan_config.excluded_dirs) or '(defaults only)'}")


def _graph_payload(view: GraphView) -> dict[str, Any]:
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
        },
        "by_kind": view.by_kind,
        "by_relation": view.by_relation,
        "nodes": [node.model_dump(mode="json") for node in view.nodes],
        "edges": [edge.model_dump(mode="json") for edge in view.edges],
        "truncated": view.truncated,
    }


def _scan_payload(run: ScanRun, findings: list[Finding] | None = None) -> dict[str, Any]:
    detection_enabled = "findings_total" in run.summary
    payload: dict[str, Any] = {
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
        "assets": {
            "available": detection_enabled,
            "reason": None if detection_enabled else "该扫描未启用规则检测",
            "measured": {
                "findings_total": run.summary.get("findings_total", 0),
                "confirmed": run.summary.get("findings_confirmed", 0),
                "candidate": run.summary.get("findings_candidate", 0),
                "degraded": run.summary.get("findings_degraded", 0),
            }
            if detection_enabled
            else None,
            "note": FINDINGS_NOT_ASSETS_NOTE if detection_enabled else None,
            "limitation": STATIC_ONLY_NOTE if detection_enabled else None,
        },
        "graph": {
            "available": "graph_nodes" in run.summary,
            "scan_id": run.scan_id,
            "counts": {
                "nodes": run.summary.get("graph_nodes", 0),
                "edges": run.summary.get("graph_edges", 0),
                "dependencies": run.summary.get("graph_dependencies", 0),
                "direct_dependencies": run.summary.get("graph_direct_dependencies", 0),
                "transitive_dependencies": run.summary.get("graph_transitive_dependencies", 0),
                "link_hints": run.summary.get("graph_link_hints", 0),
            },
            "note": "依赖存在不等于算法已使用；图边分别记录清单、链接线索和已确认调用",
        },
    }
    if findings is not None:
        payload["findings"] = [finding.model_dump(mode="json") for finding in findings]
    return payload


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------
def cmd_doctor(args: argparse.Namespace) -> int:
    paths = _paths(args)
    problems: list[str] = []
    notes: list[str] = []

    print(f"CryptaLoom {__version__}")
    print(f"  python        {sys.version.split()[0]} ({sys.executable})")
    print(f"  platform      {sys.platform}")
    print(f"  data dir      {paths.data_dir}")

    try:
        paths.ensure()
        print("  data dir      writable")
    except ConfigurationError as exc:
        problems.append(str(exc))
        print("  data dir      NOT writable")

    scan_config = ScanConfig()
    try:
        db = Database.for_paths(paths)
        applied = db.migrate()
        version = db.current_version()
        print(f"  database      {paths.db_path}")
        print(f"  schema        v{version}" + (f" (applied {applied})" if applied else ""))
        raw = SettingsRepository(db).all().get("default_scan_config", {})
        scan_config = ScanConfig.model_validate(raw)
    except (CryptaLoomError, ValidationError) as exc:
        # Fall back to built-in defaults so the remaining checks still run: a
        # broken database is exactly what `doctor` exists to report.
        problems.append(str(exc))
        print("  database      ERROR")

    static = default_static_dir()
    if static is None:
        notes.append(
            "Web UI bundle not found; if using a source checkout, install Node.js 26 LTS, "
            "run `npm ci` and `npm run build` in apps/web, then restart `cryptaloom serve`"
        )
        print("  web ui        not built")
    else:
        print(f"  web ui        {static}")

    print("  optional tools")
    for label, executable, purpose in (
        ("node", "node", "Web UI build; not needed for CLI scanning"),
        ("java", "java", "not needed for static Java/JAR scanning"),
        ("openssl", "openssl", "optional migration validation adapter"),
    ):
        found = shutil.which(executable)
        if found:
            print(f"    {label:<10} found: {found}")
        else:
            print(f"    {label:<10} not found (optional; {purpose})")

    print(
        f"  languages     discovered: "
        f"{', '.join(sorted({lang.value for lang in SOURCE_EXTENSIONS.values()}))}; "
        f"analysed: {', '.join(lang.value for lang in ANALYZED_LANGUAGES)}"
    )
    print(f"  excluded dirs {len(effective_exclusions(scan_config))}")

    try:
        registry = build_runtime_registry()
        stats = registry.stats()
        print(
            f"  rule packs    {stats['packs']} ({stats['rules']} rules, {stats['symbols']} symbols)"
        )
        if getattr(args, "verbose", False):
            for pack_id, pack_version in sorted(registry.version_map().items()):
                print(f"    {pack_id} {pack_version}")
    except CryptaLoomError as exc:
        problems.append(f"rule packs: {exc}")
        print("  rule packs    ERROR")

    if problems:
        print("\nproblems:")
        for problem in problems:
            print(f"  - {problem}")
        return EXIT_FAILURE
    if notes:
        print("\nnotes:")
        for note in notes:
            print(f"  - {note}")
    print("\nno blocking problems detected")
    print("next: cryptaloom project add <path> --name <name>")
    print("      cryptaloom scan <project_id>")
    print("      cryptaloom report <scan_id>")
    return EXIT_OK


def cmd_project_add(args: argparse.Namespace) -> int:
    paths = _paths(args)
    projects, _, _ = _services(paths)
    config = ScanConfig(excluded_dirs=tuple(args.exclude or ()))
    project = projects.add(args.path, name=args.name, scan_config=config)
    if args.json:
        print(json.dumps(project.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        print("project added")
        _print_project(project)
    return EXIT_OK


def cmd_project_list(args: argparse.Namespace) -> int:
    paths = _paths(args)
    projects, _, _ = _services(paths)
    items = projects.list()
    if args.json:
        print(json.dumps([p.model_dump(mode="json") for p in items], indent=2, ensure_ascii=False))
        return EXIT_OK
    if not items:
        print("no projects yet. add one with: cryptaloom project add <path>")
        return EXIT_OK
    for project in items:
        print(f"{project.project_id}  {project.name}")
        print(f"    {project.root_path}")
    return EXIT_OK


def cmd_project_remove(args: argparse.Namespace) -> int:
    paths = _paths(args)
    projects, _, _ = _services(paths)
    projects.delete(args.project_id)
    print(f"removed project {args.project_id} (scans were deleted with it)")
    return EXIT_OK


def cmd_scan(args: argparse.Namespace) -> int:
    paths = _paths(args)
    _, scans, db = _services(paths)
    findings_repo = FindingRepository(db)

    def progress(count: int) -> None:
        if not args.quiet and count % 200 == 0:
            print(f"  ... {count} files", file=sys.stderr)

    run = scans.run_sync(args.project_id, on_progress=progress, workers=args.workers)
    findings = findings_repo.for_scan(run.scan_id, limit=REPORT_FINDING_LIMIT)

    if args.json:
        print(json.dumps(_scan_payload(run, findings), indent=2, ensure_ascii=False))
    else:
        print(f"scan {run.scan_id}  status={run.status.value}")
        print(f"  files scanned  {run.summary.get('files_scanned', 0)}")
        print(f"  bytes scanned  {run.summary.get('bytes_scanned', 0)}")
        print(f"  skipped        {run.summary.get('files_skipped', 0)}")
        print(f"  dirs excluded  {run.summary.get('dirs_excluded', 0)}")
        gitignored_files = run.summary.get("files_gitignored", 0)
        gitignored_dirs = run.summary.get("dirs_gitignored", 0)
        if gitignored_files or gitignored_dirs:
            print(
                f"  gitignored     {gitignored_files} files, {gitignored_dirs} dirs "
                "(from .gitignore)"
            )
        if run.scope and run.scope.languages:
            print(f"  languages      {', '.join(lang.value for lang in run.scope.languages)}")
        if "findings_total" in run.summary:
            print(f"  files analysed {run.summary.get('files_analyzed', 0)}")
            print(
                f"  findings       {run.summary.get('findings_confirmed', 0)} confirmed, "
                f"{run.summary.get('findings_candidate', 0)} candidate "
                f"({run.summary.get('findings_degraded', 0)} degraded)"
            )
            print(f"  rules          {run.summary.get('rules_evaluated', 0)} evaluated")
        if "graph_nodes" in run.summary:
            print(
                f"  graph          {run.summary.get('graph_nodes', 0)} nodes, "
                f"{run.summary.get('graph_edges', 0)} edges"
            )
            print(
                f"  dependencies   {run.summary.get('graph_direct_dependencies', 0)} direct, "
                f"{run.summary.get('graph_transitive_dependencies', 0)} transitive, "
                f"{run.summary.get('graph_link_hints', 0)} link hints"
            )
        if "symbols_total" in run.summary:
            print(
                f"  symbols        {run.summary.get('symbols_total', 0)} total "
                f"(py {run.summary.get('symbols_python', 0)}, "
                f"c {run.summary.get('symbols_c', 0)}, "
                f"cpp {run.summary.get('symbols_cpp', 0)}, "
                f"java {run.summary.get('symbols_java', 0)})"
            )
            print(
                f"  call sites     {run.summary.get('call_sites_total', 0)} total, "
                f"{run.summary.get('call_sites_resolved', 0)} resolved, "
                f"{run.summary.get('call_sites_ambiguous', 0)} ambiguous, "
                f"{run.summary.get('call_sites_unresolved', 0)} unresolved, "
                f"{run.summary.get('call_sites_external', 0)} external"
            )
            print(f"  call graph     {run.summary.get('call_graph_edges', 0)} edges")
        if run.warnings:
            print("  warnings:")
            for warning in run.warnings[:10]:
                print(f"    - {warning}")
        if run.errors:
            print("  errors:")
            for error in run.errors[:10]:
                print(f"    - {error}")
        for finding in findings[:20]:
            state = "confirmed" if finding.is_confirmed else "candidate"
            print(
                f"    {finding.location.path}:{finding.location.line_start}  "
                f"{finding.algorithm}/{finding.usage.value}  {state}  {finding.rule_id}"
            )
        if len(findings) > 20:
            print("    ... (run `cryptaloom report` for the full list)")

    return EXIT_OK if run.status is ScanStatus.COMPLETED else EXIT_SCAN_INCOMPLETE


def cmd_assess_pqc(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    findings = FindingRepository(db)
    assets = AssetService(projects, findings, AssetRepository(db))
    context = PQCAssessmentContext(
        data_confidentiality_years=args.data_years,
        migration_duration_years=args.migration_years,
        deployment_protocol=args.protocol,
        performance_constraints=tuple(args.performance or ()),
        max_signature_bytes=args.max_signature_bytes,
        max_public_key_bytes=args.max_public_key_bytes,
        max_ciphertext_bytes=args.max_ciphertext_bytes,
    )
    assessment = PQCService(projects, assets).assess_project(args.project_id, context)
    context_scope = (
        "provided"
        if any(
            (
                args.data_years is not None,
                args.migration_years is not None,
                args.protocol is not None,
                bool(args.performance),
                args.max_signature_bytes is not None,
                args.max_public_key_bytes is not None,
                args.max_ciphertext_bytes is not None,
            )
        )
        else "default"
    )

    if args.json:
        payload = assessment.model_dump(mode="json")
        payload["context_scope"] = context_scope
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK

    print(f"PQC assessment  {assessment.project_id}")
    print(f"  rule pack     {assessment.rule_pack_id} {assessment.rule_pack_version}")
    print(f"  status        {assessment.status}; migration={assessment.migration_status}")
    print(f"  context       {context_scope}; {assessment.context_digest}")
    print(f"  assets        {assessment.total}")
    verdicts: dict[str, int] = {}
    exposures: dict[str, int] = {}
    for item in assessment.items:
        verdicts[item.verdict] = verdicts.get(item.verdict, 0) + 1
        exposures[item.exposure] = exposures.get(item.exposure, 0) + 1
    for name, count in sorted(verdicts.items()):
        print(f"    verdict     {name}: {count}")
    for name, count in sorted(exposures.items()):
        print(f"    exposure    {name}: {count}")
    for item in assessment.items:
        candidates = ", ".join(candidate.algorithm_id for candidate in item.candidates) or "-"
        print(
            f"  {item.asset_id}  rule={item.rule.rule_id}  {item.verdict}  candidates={candidates}"
        )
        if item.unknowns:
            print(f"    unknowns    {', '.join(item.unknowns)}")
    print(f"  limitation    {assessment.limitation}")
    return EXIT_OK


def _plan_contexts(
    args: argparse.Namespace,
) -> tuple[PQCAssessmentContext, GuomiAssessmentContext, bool, bool]:
    pqc_context = PQCAssessmentContext(
        data_confidentiality_years=getattr(args, "pqc_data_years", None),
        migration_duration_years=getattr(args, "pqc_migration_years", None),
        deployment_protocol=getattr(args, "pqc_protocol", None),
        performance_constraints=tuple(getattr(args, "pqc_performance", None) or ()),
        max_signature_bytes=getattr(args, "pqc_max_signature_bytes", None),
        max_public_key_bytes=getattr(args, "pqc_max_public_key_bytes", None),
        max_ciphertext_bytes=getattr(args, "pqc_max_ciphertext_bytes", None),
    )
    guomi_context = GuomiAssessmentContext(
        deployment_protocol=getattr(args, "guomi_protocol", None),
        target_runtime=getattr(args, "target_runtime", None),
        key_management_constraints=tuple(getattr(args, "key_constraint", None) or ()),
        data_format_constraints=tuple(getattr(args, "data_format", None) or ()),
    )
    pqc_provided = any(
        (
            getattr(args, "pqc_data_years", None) is not None,
            getattr(args, "pqc_migration_years", None) is not None,
            getattr(args, "pqc_protocol", None) is not None,
            bool(getattr(args, "pqc_performance", None)),
            getattr(args, "pqc_max_signature_bytes", None) is not None,
            getattr(args, "pqc_max_public_key_bytes", None) is not None,
            getattr(args, "pqc_max_ciphertext_bytes", None) is not None,
        )
    )
    guomi_provided = any(
        (
            getattr(args, "guomi_protocol", None) is not None,
            getattr(args, "target_runtime", None) is not None,
            bool(getattr(args, "key_constraint", None)),
            bool(getattr(args, "data_format", None)),
        )
    )
    return pqc_context, guomi_context, pqc_provided, guomi_provided


def _print_plan(view: object, limit: int, offset: int) -> None:
    from cryptaloom.migration.models import MigrationPlanView

    if not isinstance(view, MigrationPlanView):
        raise TypeError(f"expected MigrationPlanView, got {type(view).__name__}")
    plan = view.plan
    print(f"Migration plan   {plan.project_id} · v{plan.plan_version}")
    print(f"  plan id       {plan.plan_id}")
    print(f"  profile       {plan.profile.value}; status={view.plan_status.value}")
    print(f"  rule pack     {plan.migration_rule_pack_id} {plan.migration_rule_pack_version}")
    print(f"  input digest  {plan.input_digest}")
    print(f"  generated     {plan.generated_at.isoformat()}")
    print(
        "  assets        "
        f"total={plan.summary.assets_total} actionable={plan.summary.actionable_assets} "
        f"unknown={plan.summary.unknown_assets}"
    )
    print(
        "  tasks         "
        f"total={plan.summary.tasks_total} "
        + " ".join(f"{key}={value}" for key, value in plan.summary.tasks_by_target.items())
    )
    print(
        "  conflicts     "
        f"blocking={plan.summary.conflicts_blocking} review={plan.summary.conflicts_review}; "
        f"mixed={plan.summary.mixed_schemes}"
    )
    decisions = {decision.task_id: decision for decision in view.decisions}
    selected = plan.tasks[offset : offset + limit]
    for task in selected:
        decision = decisions.get(task.task_id)
        decision_text = (
            "-"
            if decision is None
            else f"{decision.decision.value}/{decision.status.value} owner={decision.owner}"
        )
        blockers = len(
            [blocker for blocker in task.blockers if blocker.kind.value != "manual_decision"]
        )
        print(
            f"  {task.task_id}  {task.target.value:6s} {task.phase.value:7s} "
            f"{task.kind.value:20s} blockers={blockers} decision={decision_text}"
        )
        print(f"    {task.title}")
    if len(plan.tasks) > offset + len(selected):
        print(f"  ... {len(plan.tasks) - offset - len(selected)} more tasks")
    print(f"  limitation    {plan.limitations[0]}")


def cmd_plan_create(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    pqc_context, guomi_context, pqc_provided, guomi_provided = _plan_contexts(args)
    view = service.create_plan(
        args.project_id,
        plan_version=args.plan_version,
        profile=PolicyProfile(args.profile),
        pqc_context=pqc_context,
        guomi_context=guomi_context,
        pqc_context_provided=pqc_provided,
        guomi_context_provided=guomi_provided,
    )
    if args.json:
        payload = view.plan.model_dump(mode="json")
        payload["plan_status"] = view.plan_status.value
        payload["task_states"] = [state.model_dump(mode="json") for state in view.task_states]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK
    _print_plan(view, args.limit, args.offset)
    return EXIT_OK


def cmd_plan_show(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    view = service.get_plan(args.project_id, args.plan_version)
    if args.json:
        payload = view.plan.model_dump(mode="json")
        payload["plan_status"] = view.plan_status.value
        payload["task_states"] = [state.model_dump(mode="json") for state in view.task_states]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK
    _print_plan(view, args.limit, args.offset)
    return EXIT_OK


def cmd_plan_decide(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    decision = DecisionOutcome.ACCEPTED if args.decision == "accept" else DecisionOutcome.REJECTED
    status = (
        TaskStatus(args.status)
        if args.status is not None
        else TaskStatus.NOT_STARTED
        if decision is DecisionOutcome.ACCEPTED
        else TaskStatus.NOT_APPLICABLE
    )
    response = service.decide(
        args.project_id,
        args.plan_version,
        args.task_id,
        decision=decision,
        reason=args.reason,
        owner=args.owner,
        status=status,
    )
    if args.json:
        print(json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"decision         {response.decision.task_id}")
    print(f"  decision       {response.decision.decision.value}")
    print(f"  status         {response.decision.status.value}")
    print(f"  owner          {response.decision.owner}")
    print(f"  reason         {response.decision.reason}")
    print(f"  task state     {response.task_state.effective_status.value}")
    print(f"  plan status    {response.plan_status.value}")
    return EXIT_OK


def cmd_plan_decide_batch(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    decision = DecisionOutcome.ACCEPTED if args.decision == "accept" else DecisionOutcome.REJECTED
    status = (
        TaskStatus(args.status)
        if args.status is not None
        else TaskStatus.NOT_STARTED
        if decision is DecisionOutcome.ACCEPTED
        else TaskStatus.NOT_APPLICABLE
    )
    response = service.decide_batch(
        args.project_id,
        args.plan_version,
        tuple(args.task_ids),
        decision=decision,
        reason=args.reason,
        owner=args.owner,
        status=status,
    )
    if args.json:
        print(json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"batch decision   applied={response.applied} total={response.decisions_total}")
    print(f"  decision       {decision.value}")
    print(f"  status         {status.value}")
    print(f"  owner          {args.owner}")
    print(f"  plan status    {response.plan_status.value}")
    return EXIT_OK


def cmd_plan_report(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    view = service.get_plan(args.project_id, args.plan_version)
    report = MigrationReportService(version=__version__).render(view, args.format)
    if args.output:
        path = Path(args.output)
        path.write_text(report.text, encoding="utf-8")
        print(f"wrote {path} ({len(report.text)} bytes)")
    else:
        print(report.text)
    return EXIT_OK


def cmd_plan_list(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    plans = service.list_plans(args.project_id)
    if args.json:
        print(json.dumps(plans, ensure_ascii=False, indent=2))
        return EXIT_OK
    if not plans:
        print("no migration plans")
        return EXIT_OK
    for plan in plans:
        print(
            f"{plan['plan_id']}  v{plan['plan_version']}  {plan['profile']}  "
            f"{plan['generated_at']}  {plan['input_digest']}"
        )
    return EXIT_OK


def cmd_plan_blockers(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    view = service.get_plan(args.project_id, args.plan_version)
    rows: list[dict[str, object]] = []
    for state in view.task_states:
        if args.task is not None and state.task_id != args.task:
            continue
        closures = {closure.blocker_id: closure for closure in state.blocker_closures}
        for blocker in state.active_blockers:
            rows.append(
                {
                    "task_id": state.task_id,
                    "blocker_id": blocker.blocker_id,
                    "kind": blocker.kind.value,
                    "description": blocker.description,
                    "state": "open",
                    "resolved_by": None,
                    "owner": None,
                    "note": None,
                }
            )
        for blocker in state.resolved_blockers:
            closure = closures.get(blocker.blocker_id)
            rows.append(
                {
                    "task_id": state.task_id,
                    "blocker_id": blocker.blocker_id,
                    "kind": blocker.kind.value,
                    "description": blocker.description,
                    "state": "closed",
                    "resolved_by": None if closure is None else closure.resolved_by.value,
                    "owner": None if closure is None else closure.owner,
                    "note": None if closure is None else closure.note,
                }
            )
    if args.json:
        print(
            json.dumps(
                {"plan_status": view.plan_status.value, "blockers": rows},
                ensure_ascii=False,
                indent=2,
            )
        )
        return EXIT_OK
    if not rows:
        print("no evidence blockers")
        return EXIT_OK
    print(f"plan status    {view.plan_status.value}")
    for row in rows:
        print(f"{row['task_id']}  {row['blocker_id']}  {row['kind']}  {row['state']}")
        print(f"  {row['description']}")
        if row["state"] == "closed":
            print(f"  resolved_by={row['resolved_by']} owner={row['owner']}")
            print(f"  note={row['note']}")
    return EXIT_OK


def cmd_plan_blocker_close(args: argparse.Namespace) -> int:
    if (args.run is None) == (args.note is None):
        raise ConflictError(
            "give exactly one of --run (a passed protocol-handshake run) "
            "or --note (a manual statement)"
        )
    service = _migration_service(_paths(args))
    resolved_by = BlockerResolvedBy.VALIDATION_RUN if args.run else BlockerResolvedBy.MANUAL
    response = service.close_blocker(
        args.project_id,
        args.plan_version,
        args.task_id,
        args.blocker_id,
        resolved_by=resolved_by,
        run_id=args.run,
        note=args.note,
        owner=args.owner,
    )
    if args.json:
        print(json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    closure = response.closure
    if closure is not None:
        print(f"closure        {closure.task_id} / {closure.blocker_id}")
        print(f"  resolved_by  {closure.resolved_by.value}")
        print(f"  owner        {closure.owner}")
        print(f"  note         {closure.note}")
    print(f"  task state   {response.task_state.effective_status.value}")
    print(f"  plan status  {response.plan_status.value}")
    return EXIT_OK


def cmd_plan_blocker_reopen(args: argparse.Namespace) -> int:
    service = _migration_service(_paths(args))
    response = service.reopen_blocker(
        args.project_id,
        args.plan_version,
        args.task_id,
        args.blocker_id,
    )
    if args.json:
        print(json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"reopened       {args.task_id} / {args.blocker_id}")
    print(f"  task state   {response.task_state.effective_status.value}")
    print(f"  plan status  {response.plan_status.value}")
    return EXIT_OK


def cmd_assess_guomi(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    findings = FindingRepository(db)
    assets = AssetService(projects, findings, AssetRepository(db))
    context = GuomiAssessmentContext(
        deployment_protocol=args.protocol,
        target_runtime=args.target_runtime,
        key_management_constraints=tuple(args.key_constraint or ()),
        data_format_constraints=tuple(args.data_format or ()),
    )
    service = GuomiService(projects, assets)
    assessment = service.assess_project(args.project_id, context)
    evidence = service.inspect_evidence(
        certificate_paths=args.certificate or (),
        tlcp_paths=args.tlcp_config or (),
        probe_tools=args.probe_tools,
    )
    context_scope = (
        "provided"
        if any(
            (
                args.protocol is not None,
                args.target_runtime is not None,
                bool(args.key_constraint),
                bool(args.data_format),
            )
        )
        else "default"
    )

    if args.json:
        payload = assessment.model_dump(mode="json")
        payload["context_scope"] = context_scope
        payload["evidence"] = evidence
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK

    print(f"Guomi assessment  {assessment.project_id}")
    print(f"  rule pack     {assessment.rule_pack_id} {assessment.rule_pack_version}")
    print(
        f"  status        {assessment.status}; compliance_claimed={assessment.compliance_claimed}"
    )
    print(f"  context       {context_scope}; {assessment.context_digest}")
    print(f"  assets        {assessment.total}")
    for name, count in assessment.verdict_counts.items():
        print(f"    verdict     {name}: {count}")
    for name, count in assessment.exposure_counts.items():
        print(f"    exposure    {name}: {count}")
    for item in assessment.items:
        candidates = (
            ", ".join(
                f"{candidate.algorithm_id}/{candidate.role.value}" for candidate in item.candidates
            )
            or "-"
        )
        print(
            f"  {item.asset_id}  rule={item.rule.rule_id}  {item.verdict}  "
            f"sm2_role={item.sm2_role or '-'}  candidates={candidates}"
        )
        if item.unknowns:
            print(f"    unknowns    {', '.join(item.unknowns)}")
        if item.manual_review:
            print(f"    review      {', '.join(item.manual_review)}")

    certificates = evidence["certificates"]
    print(
        f"  certificates  {certificates['status']}; "
        f"{len(certificates['certificates'])} parsed, {len(certificates['errors'])} errors"
    )
    print(
        f"  tlcp configs  {len(evidence['tlcp_configs'])} parsed, "
        f"{len(evidence['tlcp_errors'])} errors (static only, no network)"
    )
    tools = evidence["tools"]
    if tools is None:
        print("  tools         not probed; Guomi conclusions use static evidence only")
    else:
        tool_rows = tools["tools"]
        available = ", ".join(
            f"{tool['name']}={tool['version'] or 'unknown'}"
            for tool in tool_rows
            if tool["status"] == "available"
        )
        unknown = ", ".join(
            tool["name"] for tool in tool_rows if tool["status"] == "version_unknown"
        )
        missing = ", ".join(tool["name"] for tool in tool_rows if tool["status"] == "absent")
        print(
            f"  tools         available={available or '-'}; "
            f"version_unknown={unknown or '-'}; missing={missing or '-'}"
        )
        print(f"    note        {evidence['tool_limitation']}")
    print(f"  limitation    {assessment.limitation}")
    return EXIT_OK


def cmd_standards_guomi(args: argparse.Namespace) -> int:
    catalog = load_standard_catalog()
    entries = catalog.standards
    if getattr(args, "role", None):
        entries = tuple(entry for entry in entries if entry.role == args.role)
    if args.json:
        payload = catalog.model_dump(mode="json")
        payload["standards"] = [entry.model_dump(mode="json") for entry in entries]
        payload["count"] = len(entries)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"Guomi standards  {catalog.catalog_id} v{catalog.catalog_version}")
    print(f"  verified       {catalog.verification_date}; entries={len(entries)}")
    for entry in entries:
        published = entry.published_at.isoformat() if entry.published_at else "-"
        print(
            f"  {entry.standard_id}  {entry.kind}/{entry.role}  {entry.status}  "
            f"published={published}"
        )
        print(f"    {entry.title}")
    return EXIT_OK


def cmd_assess_guomi_evidence(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    projects = ProjectRepository(db)
    findings = FindingRepository(db)
    assets = AssetService(projects, findings, AssetRepository(db))
    service = GuomiEvidenceService(projects, assets, GuomiService(projects, assets))
    try:
        report = service.evaluate_project(
            args.project_id,
            system_level=args.level,
            certificate_paths=tuple(args.certificate or ()),
            tlcp_paths=tuple(args.tlcp_config or ()),
            probe_tools=args.probe_tools,
        )
    except GuomiEvidenceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"Guomi evidence  {report.project_id}")
    print(
        f"  mapping        {report.mapping_id} v{report.mapping_version}; "
        f"level={report.context.system_level}; controls={report.total_controls}"
    )
    print(f"  compliance     claimed={report.compliance_claimed}; no score/pass/fail")
    print(
        "  statuses       "
        + ", ".join(f"{name}={count}" for name, count in report.status_counts.items())
    )
    for item in report.items:
        print(f"  {item.control_id}  {item.status}  coverage={item.coverage}  level={item.level}")
        if item.evidence:
            print(
                "    evidence    " + "; ".join(f"{ref.kind}:{ref.ref_id}" for ref in item.evidence)
            )
        if item.not_assessable_reason:
            print(f"    reason      {item.not_assessable_reason}")
        print(f"    limits      {'; '.join(item.limitations)}")
    return EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    paths = _paths(args)
    _, scans, db = _services(paths)
    findings_repo = FindingRepository(db)
    run = scans.get(args.scan_id)

    if args.format in {"json", "html", "sarif", "cbom"}:
        projects_repo = ProjectRepository(db)
        assets_repo = AssetRepository(db)
        report = ReportService(
            projects_repo,
            ScanRepository(db),
            findings_repo,
            AssetService(projects_repo, findings_repo, assets_repo),
            GraphService(projects_repo, GraphRepository(db)),
            version=__version__,
        ).render(args.scan_id, args.format, finding_limit=args.limit)
        text = report.text
        if args.format == "cbom" and report.cbom is not None:
            summary = report.cbom.summary
            note = (
                f"CBOM {summary['spec_version']} (schema tag 1.7.2, validated): "
                f"{summary['cryptographic_assets']} cryptographic assets, "
                f"{summary['library_components']} library components, "
                f"completeness={summary['completeness']}, "
                f"{summary['warnings_total']} warnings, "
                f"{summary.get('ambiguous_algorithm_families', 0)} "
                "ambiguous algorithm-family omissions"
            )
            if args.output:
                print(note)
                for warning in report.cbom.warnings:
                    print(f"  warning [{warning.code}] x{warning.count}: {warning.message}")
            else:
                # Keep stdout pure JSON; the summary goes to stderr.
                print(note, file=sys.stderr)
    else:
        text_limit = args.limit if args.limit is not None else TEXT_REPORT_DEFAULT_LIMIT
        findings = findings_repo.for_scan(run.scan_id, limit=text_limit)
        lines = [
            f"CryptaLoom coverage report  ({__version__})",
            f"scan      {run.scan_id}",
            f"project   {run.project_id}",
            f"status    {run.status.value}",
            f"started   {run.started_at.isoformat()}",
            f"finished  {run.finished_at.isoformat() if run.finished_at else '-'}",
            "",
            f"files scanned  {run.summary.get('files_scanned', 0)}",
            f"bytes scanned  {run.summary.get('bytes_scanned', 0)}",
            f"files skipped  {run.summary.get('files_skipped', 0)}",
            f"dirs excluded  {run.summary.get('dirs_excluded', 0)}",
        ]
        if run.scope and run.scope.languages:
            lines.append(f"languages      {', '.join(lang.value for lang in run.scope.languages)}")

        if "findings_total" in run.summary:
            lines.extend(
                [
                    "",
                    "detection:",
                    f"  files analysed  {run.summary.get('files_analyzed', 0)}",
                    f"  parse failures  {run.summary.get('files_parse_failed', 0)}",
                    f"  rules evaluated {run.summary.get('rules_evaluated', 0)}",
                    f"  findings total  {run.summary.get('findings_total', 0)}",
                    f"    confirmed     {run.summary.get('findings_confirmed', 0)}",
                    f"    candidate     {run.summary.get('findings_candidate', 0)}",
                    f"    degraded      {run.summary.get('findings_degraded', 0)}",
                ]
            )
            for pack_id, pack_version in sorted(run.rule_pack_versions.items()):
                lines.append(f"  rule pack       {pack_id} {pack_version}")
            lines.append("")
            lines.append("findings:")
            if not findings:
                lines.append("  (none)")
            for finding in findings:
                state = "confirmed" if finding.is_confirmed else "candidate"
                level = finding.confidence_level.value
                lines.append(
                    f"  {finding.location.path}:{finding.location.line_start}"
                    f"  {finding.algorithm}/{finding.usage.value}"
                    f"  {state}/{level}  {finding.rule_id}"
                )
            if len(findings) < int(run.summary.get("findings_total", len(findings))):
                lines.append(
                    f"  ... truncated at {text_limit} rows; use --format json --limit for more"
                )
            lines.extend(
                [
                    "",
                    "限值说明：命中来自静态分析，不代表运行时执行；"
                    "confidence 只表示证据强度，不是风险等级；candidate 未被解析为调用。",
                    "检测命中与去重资产分开统计；去重资产见 JSON/HTML 报告或资产页面；"
                    "unknown 字段进入 needs_review。",
                ]
            )
            if "graph_nodes" in run.summary:
                lines.extend(
                    [
                        "",
                        "graph:",
                        f"  nodes          {run.summary.get('graph_nodes', 0)}",
                        f"  edges          {run.summary.get('graph_edges', 0)}",
                        f"  dependencies   {run.summary.get('graph_dependencies', 0)} "
                        f"(direct {run.summary.get('graph_direct_dependencies', 0)}, "
                        f"transitive {run.summary.get('graph_transitive_dependencies', 0)})",
                        f"  link hints     {run.summary.get('graph_link_hints', 0)}",
                        "  limitation     清单声明/链接线索不等于已使用；算法节点只来自已确认调用",
                    ]
                )
        else:
            lines.append("")
            lines.append("detection: not enabled in this scan")

        if run.errors:
            lines.append("")
            lines.append("errors:")
            lines.extend(f"  - {error}" for error in run.errors)
        text = "\n".join(lines)

    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
        print(f"report written to {args.output}")
    else:
        print(text)
    return EXIT_OK


def _print_graph(view: GraphView) -> None:
    print(f"graph {view.project_id}")
    if view.focus_node_id is not None:
        print(f"  focus       {view.focus_node_id} (depth {view.depth})")
    if view.build is None:
        print("  built from  (none yet; run a scan)")
    else:
        print(f"  built from  {view.build.scan_id}  {view.build.built_at.isoformat()}")
    print(f"  nodes       {view.node_count} total, {view.matched_nodes} matched")
    print(f"  edges       {view.edge_count} total, {view.matched_edges} matched")
    for key, value in sorted(view.by_kind.items()):
        print(f"    kind      {key}: {value}")
    for key, value in sorted(view.by_relation.items()):
        print(f"    relation  {key}: {value}")
    if view.build is not None:
        print(
            "  deps        "
            f"{view.build.direct_dependencies} direct, "
            f"{view.build.transitive_dependencies} transitive"
        )
    if view.nodes:
        print("\nnodes:")
        for node in view.nodes:
            print(f"  {node.kind.value:<12} {node.label}  ({node.node_id})")
    if view.edges:
        print("\nedges:")
        for edge in view.edges:
            location = (
                ""
                if edge.location is None
                else f"  {edge.location.path}:{edge.location.line_start}"
            )
            print(f"  {edge.relation.value:<20}  {edge.source_id} -> {edge.target_id}{location}")
    if view.truncated:
        print("\n(page truncated; use --json or narrower filters for more rows)")


def cmd_graph_show(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    service = GraphService(ProjectRepository(db), GraphRepository(db))
    kind = None if args.kind is None else GraphNodeKind(args.kind)
    relation = None if args.relation is None else GraphRelation(args.relation)
    view = service.view(
        args.project_id,
        node_limit=args.nodes,
        edge_limit=args.edges,
        kind=kind,
        relation=relation,
    )
    if args.json:
        print(json.dumps(_graph_payload(view), indent=2, ensure_ascii=False))
    else:
        _print_graph(view)
    return EXIT_OK


def cmd_graph_trace(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    service = GraphService(ProjectRepository(db), GraphRepository(db))
    view = service.trace(
        args.project_id,
        args.node_id,
        depth=args.depth,
        node_limit=args.nodes,
        edge_limit=args.edges,
    )
    if args.json:
        print(json.dumps(_graph_payload(view), indent=2, ensure_ascii=False))
    else:
        _print_graph(view)
    return EXIT_OK


def cmd_graph_impact(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    service = GraphService(ProjectRepository(db), GraphRepository(db))
    impact = service.impact(
        args.project_id,
        args.node_id,
        direction=args.direction,
        depth=args.depth,
        node_limit=args.nodes,
        edge_limit=args.edges,
    )
    if args.json:
        print(
            json.dumps(
                {
                    "project_id": impact.project_id,
                    "focus_node_id": impact.focus_node_id,
                    "direction": impact.direction,
                    "requested_depth": impact.requested_depth,
                    "actual_depth": impact.actual_depth,
                    "counts": {"nodes": impact.node_count, "edges": impact.edge_count},
                    "unresolved_call_sites": impact.unresolved_call_sites,
                    "ambiguous_call_sites": impact.ambiguous_call_sites,
                    "nodes": [node.model_dump(mode="json") for node in impact.nodes],
                    "edges": [edge.model_dump(mode="json") for edge in impact.edges],
                    "truncated": impact.truncated,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return EXIT_OK
    print(f"impact {impact.focus_node_id} ({impact.direction}, depth {impact.actual_depth})")
    print(f"  nodes       {impact.node_count}")
    print(f"  edges       {impact.edge_count}")
    print(f"  unresolved  {impact.unresolved_call_sites}")
    print(f"  ambiguous   {impact.ambiguous_call_sites}")
    for node in impact.nodes:
        print(f"  {node.kind.value:<12} {node.label}  ({node.node_id})")
    for edge in impact.edges:
        location = (
            "" if edge.location is None else f"  {edge.location.path}:{edge.location.line_start}"
        )
        print(f"  {edge.relation.value:<20} {edge.source_id} -> {edge.target_id}{location}")
    if impact.truncated:
        print("  (truncated; narrow the direction or depth)")
    return EXIT_OK


def cmd_jar_inspect(args: argparse.Namespace) -> int:
    """Inspect one JAR as data; never load, execute or extract it."""
    from dataclasses import asdict

    from cryptaloom.inventory.jar import analyze_jar

    analysis = analyze_jar(args.path)
    payload = {
        "metadata": asdict(analysis.metadata),
        "classes_parsed": analysis.classes_parsed,
        "class_parse_failures": analysis.class_parse_failures,
        "parse_coverage": analysis.parse_coverage,
        "bytecode_calls": analysis.bytecode_calls,
        "errors": analysis.errors,
        "warnings": analysis.warnings,
        "skipped_entries": analysis.skipped_entries,
        "findings": [finding.model_dump(mode="json") for finding in analysis.findings],
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        metadata = analysis.metadata
        print(f"JAR: {metadata.archive_path}")
        print(
            f"sha256={metadata.archive_sha256} bytes={metadata.archive_bytes} "
            f"classes={metadata.class_count} resources={metadata.resource_count}"
        )
        if metadata.module_name:
            print(f"module={metadata.module_name}")
        if metadata.manifest.get("Implementation-Version"):
            print(f"version={metadata.manifest['Implementation-Version']}")
        if metadata.maven_coordinates:
            first = metadata.maven_coordinates[0]
            print(
                "maven="
                f"{first.get('groupId', '?')}:{first.get('artifactId', '?')}:"
                f"{first.get('version', '?')}"
            )
        print(
            f"parse_coverage={analysis.parse_coverage:.4f} "
            f"({analysis.classes_parsed}/{metadata.class_count}) "
            f"bytecode_calls={analysis.bytecode_calls} findings={len(analysis.findings)}"
        )
        for finding in analysis.findings:
            print(
                f"  {finding.location.path} {finding.symbol} "
                f"{finding.algorithm}/{finding.operation.value} "
                f"{finding.usage.value} [{finding.confidence_level.value}]"
            )
        for warning in analysis.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        for error in analysis.errors:
            print(f"error: {error}", file=sys.stderr)
    return EXIT_OK if not analysis.errors else EXIT_FAILURE


def cmd_rules_list(args: argparse.Namespace) -> int:
    registry = build_runtime_registry()
    stats = registry.stats()

    if args.json:
        print(
            json.dumps(
                {
                    "stats": stats,
                    "packs": [
                        {
                            "rule_pack_id": item.rule_pack_id,
                            "rule_pack_version": item.rule_pack_version,
                            "description": item.description,
                            "rule_count": item.rule_count,
                            "languages": list(item.languages),
                        }
                        for item in registry.summaries()
                    ],
                    "items": [
                        {
                            "rule_id": rule.rule_id,
                            "rule_pack_id": registry.pack_id_for(rule.rule_id),
                            "rule_version": rule.rule_version,
                            "rule_type": rule.rule_type.value,
                            "language": rule.language.value,
                            "library": rule.library,
                            "match_kind": rule.effective_match_kind.value,
                            "symbols": list(rule.symbols),
                            "algorithm": rule.semantic.algorithm,
                            "usage": rule.semantic.usage.value,
                            "confidence_requirement": rule.confidence_requirement.value,
                            "limitations": list(rule.limitations),
                            "tests": {
                                "positive": list(rule.tests.positive),
                                "negative": list(rule.tests.negative),
                                "boundary": list(rule.tests.boundary),
                            },
                            "algorithm_entry": (
                                None
                                if rule.algorithm_entry is None
                                else rule.algorithm_entry.model_dump(mode="json")
                            ),
                            "library_entry": (
                                None
                                if rule.library_entry is None
                                else rule.library_entry.model_dump(mode="json")
                            ),
                        }
                        for rule in registry.rules
                    ],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return EXIT_OK

    print(
        f"rule packs: {stats['packs']}   rules: {stats['rules']} "
        f"(enabled {stats['enabled_rules']})   symbols: {stats['symbols']}"
    )
    print(
        f"  api_detection {stats['api_detection_rules']}   "
        f"algorithms {stats['algorithm_registry_rules']}   "
        f"libraries {stats['library_rules']}"
    )
    for summary in registry.summaries():
        print("")
        print(f"{summary.rule_pack_id}  {summary.rule_pack_version}")
        if summary.description:
            print(f"  {summary.description}")
        languages = ", ".join(summary.languages) if summary.languages else "—（语言无关）"
        print(f"  rules {summary.rule_count}   languages {languages}")

    if args.verbose:
        print("")
        for rule in registry.rules:
            print(f"{rule.rule_id}")
            if rule.algorithm_entry is not None:
                entry = rule.algorithm_entry
                print(f"  algorithm_registry  {entry.algorithm_id}  {entry.family}")
                print(f"  name: {entry.name}")
                if entry.usages:
                    print(f"  usages: {', '.join(item.value for item in entry.usages)}")
                if entry.notes:
                    print(f"  notes: {entry.notes}")
                continue
            if rule.library_entry is not None:
                library = rule.library_entry
                print(f"  library  {library.library_id}  {library.ecosystem}")
                print(f"  name: {library.name}")
                if library.usages:
                    print(f"  usages: {', '.join(item.value for item in library.usages)}")
                if library.notes:
                    print(f"  notes: {library.notes}")
                continue
            symbols = ", ".join(rule.symbols)
            print(
                f"  {rule.language.value}  {rule.library or '-'}  "
                f"{rule.semantic.algorithm}/{rule.semantic.usage.value}  "
                f"max {rule.confidence_requirement.value}"
            )
            print(f"  match_kind: {rule.effective_match_kind.value}")
            print(f"  symbols: {symbols}")
            # Fixtures are printed because a rule without visible evidence is
            # indistinguishable from an unverified guess.
            print(f"  positive: {', '.join(rule.tests.positive)}")
            print(f"  negative: {', '.join(rule.tests.negative)}")
            print(f"  boundary: {', '.join(rule.tests.boundary)}")
    return EXIT_OK


_RULE_PACK_SUFFIXES = frozenset({".yaml", ".yml", ".json"})


def _collect_rule_pack_files(paths: Sequence[Path]) -> tuple[list[Path], list[str]]:
    """Resolve CLI arguments to pack files, keeping every problem visible."""
    if not paths:
        return (
            sorted(
                path
                for path in BUILTIN_PACK_DIR.iterdir()
                if path.suffix.lower() in _RULE_PACK_SUFFIXES
            ),
            [],
        )

    files: list[Path] = []
    errors: list[str] = []
    for path in paths:
        if path.is_dir():
            discovered = sorted(
                item for item in path.iterdir() if item.suffix.lower() in _RULE_PACK_SUFFIXES
            )
            if not discovered:
                errors.append(
                    f"{path}: no .yaml/.yml/.json rule packs found; check the path or use --help"
                )
            files.extend(discovered)
        elif path.is_file():
            if path.suffix.lower() not in _RULE_PACK_SUFFIXES:
                errors.append(
                    f"{path}: unsupported extension {path.suffix!r}; expected .yaml, .yml or .json"
                )
            else:
                files.append(path)
        else:
            errors.append(f"{path}: rule pack or directory not found")
    return files, errors


def _is_builtin_pack_path(path: Path) -> bool:
    try:
        path.resolve().relative_to(BUILTIN_PACK_DIR.resolve())
    except ValueError:
        return False
    return True


def _check_rule_fixtures(packs: Sequence[RulePack], root: Path) -> list[str]:
    """Verify that every declared fixture exists under the supplied root."""
    errors: list[str] = []
    for pack in packs:
        for rule in pack.rules:
            if rule.rule_type is not RuleType.API_DETECTION:
                continue
            for kind, values in (
                ("positive", rule.tests.positive),
                ("negative", rule.tests.negative),
                ("boundary", rule.tests.boundary),
            ):
                for value in values:
                    fixture = Path(value)
                    resolved = fixture if fixture.is_absolute() else root / fixture
                    if not resolved.is_file():
                        errors.append(
                            f"{pack.rule_pack_id}/{rule.rule_id}: {kind} fixture "
                            f"not found: {value} (looked under {root})"
                        )
    return errors


def cmd_rules_validate(args: argparse.Namespace) -> int:
    paths: Sequence[Path] = args.paths
    files, errors = _collect_rule_pack_files(paths)

    loaded: list[tuple[Path, RulePack]] = []
    for path in files:
        try:
            loaded.append((path, load_rule_pack(path)))
        except RulePackError as exc:
            errors.append(f"{path}: {exc}")

    registry: RuleRegistry | None = None
    if loaded:
        try:
            builtin_packs = load_builtin_packs()
            # A pack file inside the built-in directory is being edited, not
            # added twice; replace the shipped copy before checking collisions.
            replaced_ids = {
                pack.rule_pack_id for path, pack in loaded if _is_builtin_pack_path(path)
            }
            registry = RuleRegistry(
                [
                    *[pack for pack in builtin_packs if pack.rule_pack_id not in replaced_ids],
                    *[pack for _, pack in loaded],
                ]
            )
        except RulePackError as exc:
            errors.append(str(exc))

    if args.fixtures_root is not None and loaded:
        errors.extend(_check_rule_fixtures([pack for _, pack in loaded], args.fixtures_root))

    stats = registry.stats() if registry is not None else None
    loaded_rules = [rule for _, pack in loaded for rule in pack.rules]
    api_rules = sum(rule.rule_type is RuleType.API_DETECTION for rule in loaded_rules)
    algorithm_rules = sum(rule.rule_type is RuleType.ALGORITHM_REGISTRY for rule in loaded_rules)
    library_rules = sum(rule.rule_type is RuleType.LIBRARY for rule in loaded_rules)
    valid = not errors
    if args.json:
        print(
            json.dumps(
                {
                    "valid": valid,
                    "packs": len(loaded),
                    "rules": len(loaded_rules),
                    "api_detection_rules": api_rules,
                    "algorithm_registry_rules": algorithm_rules,
                    "library_rules": library_rules,
                    "files": [str(path) for path in files],
                    "errors": errors,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif valid and stats is not None:
        print(
            f"validated {len(loaded)} rule packs ({len(loaded_rules)} rules: "
            f"{api_rules} api_detection, {algorithm_rules} algorithms, "
            f"{library_rules} libraries)"
        )
        for path, pack in loaded:
            print(f"  ok  {pack.rule_pack_id} {pack.rule_pack_version}  ({path})")
    elif not valid:
        for message in errors:
            print(f"error: {message}", file=sys.stderr)
    return EXIT_OK if valid else EXIT_USAGE


def _print_validation_tools(tools: tuple[ToolCapability, ...]) -> None:
    for tool in tools:
        print(f"{tool.adapter_id.value:<8} {tool.status.value:<10} {tool.version or '-'}")
        print(f"  executable  {tool.executable or '-'}")
        print(f"  tests       {', '.join(item.value for item in tool.supported_tests) or '-'}")
        if tool.signature_algorithms:
            print(f"  signatures  {', '.join(tool.signature_algorithms[:8])}")
        if tool.kem_algorithms:
            print(f"  kem         {', '.join(tool.kem_algorithms[:8])}")
        for limitation in tool.limitations:
            print(f"  limitation  {limitation}")


def _format_scan_counts(counts: dict[str, int]) -> str:
    keys = ("migrated", "remaining", "uncovered", "new", "removed")
    return " ".join(f"{key}={counts[key]}" for key in keys)


def _print_validation_view(view: ValidationPlanView) -> None:
    summary = view.summary
    print(f"plan         {view.plan_id} v{view.plan_version}")
    print(
        "tasks        "
        + " | ".join(
            f"{status.value}={summary.status_counts.get(status.value, 0)}"
            for status in ValidationStatus
        )
    )
    print(
        "evidence     "
        + " | ".join(
            f"{status.value}={summary.evidence_counts.get(status.value, 0)}"
            for status in ValidationStatus
        )
    )
    for task in view.tasks:
        target = (
            f"{task.target.target_family}/{task.target.parameter_set}"
            if task.target is not None
            else "-"
        )
        print(
            f"{task.plan_task_id}  {task.plan_task_kind:<18} {task.template_id:<28} "
            f"{target:<20} {task.status.value:<14} evidence={task.evidence_status.value}"
        )
        if task.reason:
            print(f"  reason      {task.reason}")
        if task.latest_run_id:
            print(f"  latest      {task.latest_run_id} (runs={task.run_count})")
    print(f"scope: {view.scope.statement}")
    for limitation in view.limitations:
        print(f"limitation   {limitation}")


def _print_validation_run(run: ValidationRunRecord) -> None:
    print(f"run          {run.run_id}")
    print(f"  task       {run.task_id} -> {run.validation_task_id}")
    print(f"  template   {run.template_id} ({run.test_type.value if run.test_type else '-'})")
    print(f"  adapter    {run.adapter_id.value}")
    if run.target:
        print(f"  target     {run.target.target_family}/{run.target.parameter_set}")
    print(f"  status     {run.status.value}")
    print(f"  evidence   {run.evidence_status.value}")
    print(f"  result     {run.result_summary}")
    if run.error:
        print(f"  error      {run.error}")
    if run.input is not None:
        print(
            f"  input      {run.input.input_revision} "
            f"({run.input.message_length} bytes, {run.input.message_digest})"
        )
    for command in run.commands:
        print(
            f"  command    {command.purpose}: exit={command.exit_code} "
            f"outcome={command.outcome.value}"
        )
    for check in run.checks:
        print(
            f"  check      {check.check_id}: {'pass' if check.passed else 'FAIL'} "
            f"({check.observed})"
        )
    if run.comparison:
        counts = run.comparison.counts
        print("  comparison " + _format_scan_counts(counts))
        print(f"  coverage   complete={run.comparison.coverage_complete}")
    print(f"  scope      {run.scope.statement}")
    for limitation in run.limitations:
        print(f"  limitation {limitation}")


def _print_scan_comparison(comparison: ScanComparison) -> None:
    counts = comparison.counts
    print(f"before       {comparison.before_scan_id} ({comparison.before_status})")
    print(f"after        {comparison.after_scan_id} ({comparison.after_status})")
    print(f"coverage     complete={comparison.coverage_complete}")
    print("counts       " + _format_scan_counts(counts))
    for pair in comparison.migrated:
        print(
            f"  migrated   {pair.source.algorithm_id} -> {pair.target.algorithm_id} "
            f"at {', '.join(pair.shared_paths)}"
        )
    for category in ("remaining", "uncovered", "new", "removed"):
        for item in getattr(comparison, category):
            print(f"  {category:<10} {item.algorithm_id} {item.asset_id} {', '.join(item.paths)}")
    for limitation in comparison.limitations:
        print(f"limitation   {limitation}")


def cmd_validation_tools(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    tools = service.tools(refresh=args.refresh)
    if args.json:
        print(
            json.dumps(
                [tool.model_dump(mode="json") for tool in tools],
                ensure_ascii=False,
                indent=2,
            )
        )
        return EXIT_OK
    _print_validation_tools(tools)
    return EXIT_OK


def cmd_validation_tasks(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    view = service.view(args.project_id, args.plan_version, refresh_tools=args.refresh)
    if args.json:
        print(json.dumps(view.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    _print_validation_view(view)
    return EXIT_OK


def cmd_validation_run(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    host: str | None = None
    port: int | None = None
    if args.authorize_network:
        host, port = _parse_network_target(args.authorize_network)
    run = service.run_task(
        args.project_id,
        args.plan_version,
        args.task_id,
        adapter=args.adapter,
        before_scan_id=args.before_scan,
        after_scan_id=args.after_scan,
        network_authorized=args.authorize_network is not None,
        network_host=host,
        network_port=port,
        network_server_name=args.server_name,
        refresh_tools=args.refresh,
    )
    if args.json:
        print(json.dumps(run.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_validation_run(run)
    if run.status.value == "failed":
        return EXIT_VALIDATION_FAILED
    if run.evidence_status.value == "partial":
        return EXIT_VALIDATION_PARTIAL
    return EXIT_OK


def cmd_validation_runs(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    runs = service.runs_for_plan(args.project_id, args.plan_version)
    if args.json:
        print(
            json.dumps([run.model_dump(mode="json") for run in runs], ensure_ascii=False, indent=2)
        )
        return EXIT_OK
    if not runs:
        print("no validation runs")
        return EXIT_OK
    for run in runs:
        if args.detail:
            _print_validation_run(run)
        else:
            print(
                f"{run.run_id}  {run.task_id}  {run.template_id}  "
                f"{run.status.value}/{run.evidence_status.value}  {run.result_summary}"
            )
    return EXIT_OK


def cmd_validation_compare(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    comparison = service.compare_scans(
        args.project_id,
        args.before_scan,
        args.after_scan,
        plan_version=args.plan_version,
    )
    if args.json:
        print(json.dumps(comparison.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return EXIT_OK
    _print_scan_comparison(comparison)
    return EXIT_OK


def cmd_validation_report(args: argparse.Namespace) -> int:
    service = _validation_service(_paths(args))
    report = service.report(args.project_id, args.plan_version)
    text = json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2)
    if args.output:
        path = Path(args.output)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path} ({len(text)} bytes)")
    else:
        print(text)
    return EXIT_OK


def _parse_network_target(value: str) -> tuple[str, int]:
    if value.startswith("["):
        end = value.find("]")
        if end < 0 or end + 2 > len(value) or value[end + 1] != ":":
            raise ConfigurationError(f"invalid network target {value!r}; use [host]:port")
        host = value[1:end]
        port_text = value[end + 2 :]
    else:
        host, separator, port_text = value.rpartition(":")
        if not separator:
            raise ConfigurationError(f"invalid network target {value!r}; use host:port")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ConfigurationError(f"invalid network port {port_text!r}") from exc
    if not host or not 1 <= port <= 65535:
        raise ConfigurationError(f"invalid network target {value!r}")
    return host, port


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    paths = _paths(args)
    if not is_loopback(args.host):
        raise ConfigurationError(
            f"refusing --host {args.host}: the HTTP API has no authentication and only accepts "
            "loopback requests (127.0.0.1, localhost, ::1 or another 127.0.0.0/8 address). "
            "Bind 127.0.0.1 and reach it through an SSH tunnel, or through a reverse proxy "
            "that connects to a loopback address and rewrites Host to 127.0.0.1."
        )

    class _Control:
        server: uvicorn.Server | None = None

        def request_shutdown(self) -> None:
            if self.server is not None:
                self.server.should_exit = True

    control = _Control()
    static = None if args.no_ui else default_static_dir()
    app = create_app(paths, shutdown=control.request_shutdown, static_dir=static)

    print(f"CryptaLoom {__version__}")
    print(f"  api   http://{args.host}:{args.port}/api/health")
    if static is not None:
        print(f"  ui    http://{args.host}:{args.port}/")
    else:
        print("  ui    not bundled; run `npm run build` in apps/web (dev: `npm run dev`)")
    print(f"  data  {paths.data_dir}")
    print("  press Ctrl+C to stop")

    config = uvicorn.Config(app, host=args.host, port=args.port, log_level=args.log_level)
    server = uvicorn.Server(config)
    control.server = server
    try:
        server.run()
    except KeyboardInterrupt:  # pragma: no cover - interactive only
        print("\nstopped")
    return EXIT_OK


def cmd_data_path(args: argparse.Namespace) -> int:
    paths = _paths(args)
    print(paths.data_dir)
    print(paths.db_path)
    return EXIT_OK


def cmd_data_backup(args: argparse.Namespace) -> int:
    paths = _paths(args)
    db = Database.for_paths(paths)
    db.migrate()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    destination = (
        Path(args.output) if args.output else paths.data_dir / "backups" / f"cryptaloom-{stamp}.db"
    )
    backup = db.backup_to(destination)
    print(f"backup written to {backup}")
    return EXIT_OK


def _active_scan_guard(db: Database) -> bool:
    """True when a live scan still owns the database.

    Recovery runs first so a zombie ``running`` row left by a crashed process
    does not block maintenance forever; a run whose worker PID is still alive
    belongs to another process and must block the destructive operation.
    """
    scans = ScanRepository(db)
    scans.mark_interrupted(datetime.now(UTC), INTERRUPTED_MESSAGE, is_alive=process_is_alive)
    return scans.active_count() > 0


def cmd_data_restore(args: argparse.Namespace) -> int:
    paths = _paths(args)
    if not args.yes:
        print("refusing to restore data without --yes", file=sys.stderr)
        return EXIT_USAGE
    db = Database.for_paths(paths)
    source = Path(args.source)
    if not source.is_file():
        print(f"backup file not found: {source}", file=sys.stderr)
        return EXIT_NOT_FOUND
    pre_restore = None
    if db.path.exists():
        db.migrate()
        if _active_scan_guard(db):
            print(
                "refusing to restore while a scan is queued or running; cancel it first",
                file=sys.stderr,
            )
            return EXIT_FAILURE
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        pre_restore = paths.data_dir / "backups" / f"pre-restore-{stamp}.db"
        try:
            db.backup_to(pre_restore)
        except (CryptaLoomError, OSError) as exc:
            print(f"cannot snapshot current database before restore: {exc}", file=sys.stderr)
            return EXIT_FAILURE
    try:
        db.restore_from(source)
    except CryptaLoomError as exc:
        print(f"restore failed: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    if pre_restore is not None:
        print(f"previous database backed up to {pre_restore}")
    print(f"restored database from {source.resolve()}")
    return EXIT_OK


def cmd_data_clear(args: argparse.Namespace) -> int:
    paths = _paths(args)
    if not args.yes:
        print("refusing to delete data without --yes", file=sys.stderr)
        return EXIT_USAGE

    db = Database.for_paths(paths)
    db.migrate()
    if _active_scan_guard(db):
        print(
            "refusing to delete data while a scan is queued or running; cancel it first",
            file=sys.stderr,
        )
        return EXIT_FAILURE
    db.delete_all_data()
    print(f"deleted projects, scans and settings from {paths.db_path}")

    if args.purge_file:
        db.delete_file()
        print(f"removed database file {paths.db_path}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------
def _worker_count(text: str) -> int:
    """Validate ``--workers`` before it reaches Pydantic's 0..64 bound."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--workers must be an integer") from exc
    if not 0 <= value <= 64:
        raise argparse.ArgumentTypeError("--workers must be between 0 and 64")
    return value


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def _non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cryptaloom",
        description=(
            "CryptaLoom: cryptographic discovery, assessment and migration. "
            "Scans a codebase for cryptographic API usage in Python, C, C++ and "
            "Java and produces an evidence-backed inventory with usage, "
            "parameters and evidence strength. It assigns no risk level and "
            "issues no compliance verdict. "
        ),
    )
    parser.add_argument("--version", action="version", version=f"cryptaloom {__version__}")
    parser.add_argument(
        "--data-dir",
        default=None,
        help=f"override the data directory (default: {default_data_dir()})",
    )

    sub = parser.add_subparsers(dest="command")

    doctor = sub.add_parser("doctor", help="check the local environment and database")
    doctor.add_argument(
        "--verbose",
        action="store_true",
        help="list every loaded rule pack with its version",
    )
    doctor.set_defaults(handler=cmd_doctor)

    project = sub.add_parser("project", help="manage scanned projects")
    project_sub = project.add_subparsers(dest="project_command", required=True)

    add = project_sub.add_parser("add", help="register a directory as a project")
    add.add_argument("path", help="absolute or relative path to the project root")
    add.add_argument("--name", default=None, help="display name (defaults to folder name)")
    add.add_argument(
        "--exclude",
        action="append",
        default=None,
        metavar="DIR",
        help="extra directory name to exclude (repeatable)",
    )
    add.add_argument("--json", action="store_true", help="print machine-readable output")
    add.set_defaults(handler=cmd_project_add)

    listing = project_sub.add_parser("list", help="list registered projects")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(handler=cmd_project_list)

    remove = project_sub.add_parser("remove", help="remove a project and its scans")
    remove.add_argument("project_id")
    remove.set_defaults(handler=cmd_project_remove)

    scan = sub.add_parser("scan", help="scan a project and record its coverage")
    scan.add_argument("project_id")
    scan.add_argument("--json", action="store_true")
    scan.add_argument("--quiet", action="store_true", help="suppress progress output")
    scan.add_argument(
        "--workers",
        type=_worker_count,
        default=None,
        metavar="N",
        help=(
            "analysis worker processes for this run: 0 = auto, 1 = in-process, "
            "2..64 = explicit (default: the project's scan_config.workers). "
            "The optional libclang cross-TU stage uses at most 4 of these "
            "processes and stays serial with --workers 1."
        ),
    )
    scan.set_defaults(handler=cmd_scan)

    assess = sub.add_parser("assess", help="run an independent policy assessment")
    assess_sub = assess.add_subparsers(dest="assessment_profile", required=True)
    pqc = assess_sub.add_parser("pqc", help="assess PQC migration context and candidates")
    pqc.add_argument("project_id")
    pqc.add_argument("--json", action="store_true", help="print the full JSON assessment")
    pqc.add_argument(
        "--data-years",
        type=_non_negative_int,
        default=None,
        help="years the protected data must remain confidential",
    )
    pqc.add_argument(
        "--migration-years",
        type=_non_negative_int,
        default=None,
        help="planned migration duration in years",
    )
    pqc.add_argument("--protocol", default=None, help="deployment protocol, e.g. TLS 1.3")
    pqc.add_argument(
        "--performance",
        action="append",
        default=None,
        help="performance constraint; repeat for multiple constraints",
    )
    pqc.add_argument("--max-signature-bytes", type=_positive_int, default=None)
    pqc.add_argument("--max-public-key-bytes", type=_positive_int, default=None)
    pqc.add_argument("--max-ciphertext-bytes", type=_positive_int, default=None)
    pqc.set_defaults(handler=cmd_assess_pqc)

    guomi = assess_sub.add_parser(
        "guomi", help="assess Guomi candidates and static certificate/TLCP evidence"
    )
    guomi.add_argument("project_id")
    guomi.add_argument("--json", action="store_true", help="print the full JSON assessment")
    guomi.add_argument("--protocol", default=None, help="deployment protocol, e.g. TLCP 1.1")
    guomi.add_argument(
        "--target-runtime",
        choices=("gmssl", "tongsuo", "openssl", "other", "unknown"),
        default=None,
        help="expected crypto runtime; absence is preserved as unknown",
    )
    guomi.add_argument(
        "--key-constraint",
        action="append",
        default=None,
        metavar="TEXT",
        help="key-management constraint; repeat for multiple constraints",
    )
    guomi.add_argument(
        "--data-format",
        action="append",
        default=None,
        metavar="TEXT",
        help="data-format constraint; repeat for multiple constraints",
    )
    guomi.add_argument(
        "--certificate",
        action="append",
        default=None,
        metavar="PATH",
        help="SM2 certificate file or PEM bundle to parse; repeatable",
    )
    guomi.add_argument(
        "--tlcp-config",
        action="append",
        default=None,
        metavar="PATH",
        help="TLCP/TLS static configuration file to inspect; repeatable, no network",
    )
    guomi.add_argument(
        "--probe-tools",
        action="store_true",
        help="explicitly probe local GmSSL/Tongsuo/OpenSSL --version",
    )
    guomi.set_defaults(handler=cmd_assess_guomi)

    guomi_evidence = assess_sub.add_parser(
        "guomi-evidence",
        help="map Guomi controls to read-only technical evidence; never compliance",
    )
    guomi_evidence.add_argument("project_id")
    guomi_evidence.add_argument("--json", action="store_true", help="print the JSON report")
    guomi_evidence.add_argument(
        "--level",
        type=int,
        choices=(3, 4),
        default=3,
        help="GB/T 39786 system level (3 or 4; default: 3)",
    )
    guomi_evidence.add_argument(
        "--certificate",
        action="append",
        default=None,
        metavar="PATH",
        help="SM2 certificate file or PEM bundle to parse; repeatable",
    )
    guomi_evidence.add_argument(
        "--tlcp-config",
        action="append",
        default=None,
        metavar="PATH",
        help="TLCP/TLS static configuration file to inspect; repeatable, no network",
    )
    guomi_evidence.add_argument(
        "--probe-tools",
        action="store_true",
        help="explicitly probe local GmSSL/Tongsuo/OpenSSL --version",
    )
    guomi_evidence.set_defaults(handler=cmd_assess_guomi_evidence)

    standards = sub.add_parser("standards", help="inspect the traceable Guomi standard catalog")
    standards_sub = standards.add_subparsers(dest="standards_command", required=True)
    standards_guomi = standards_sub.add_parser("guomi", help="list Guomi standards and roles")
    standards_guomi.add_argument("--json", action="store_true")
    standards_guomi.add_argument(
        "--role",
        choices=("requirements", "testing", "process", "protocol", "certificate", "algorithm"),
        default=None,
        help="only list entries with this role",
    )
    standards_guomi.set_defaults(handler=cmd_standards_guomi)

    plan = sub.add_parser("plan", help="run dual-target migration planning")
    plan_sub = plan.add_subparsers(dest="plan_command", required=True)
    plan_create = plan_sub.add_parser(
        "create", help="assess PQC and Guomi side by side and generate a migration plan"
    )
    plan_create.add_argument("project_id")
    plan_create.add_argument("--plan-version", type=_positive_int, default=1)
    plan_create.add_argument(
        "--profile",
        choices=[profile.value for profile in PolicyProfile],
        default=PolicyProfile.PQC_AND_GUOMI.value,
        help="target profile (default: pqc+guomi)",
    )
    plan_create.add_argument("--json", action="store_true")
    plan_create.add_argument("--limit", type=_positive_int, default=20)
    plan_create.add_argument("--offset", type=_non_negative_int, default=0)
    plan_create.add_argument("--pqc-data-years", type=_non_negative_int, default=None)
    plan_create.add_argument("--pqc-migration-years", type=_non_negative_int, default=None)
    plan_create.add_argument("--pqc-protocol", default=None)
    plan_create.add_argument(
        "--pqc-performance",
        action="append",
        default=None,
        help="PQC performance constraint; repeatable",
    )
    plan_create.add_argument("--pqc-max-signature-bytes", type=_positive_int, default=None)
    plan_create.add_argument("--pqc-max-public-key-bytes", type=_positive_int, default=None)
    plan_create.add_argument("--pqc-max-ciphertext-bytes", type=_positive_int, default=None)
    plan_create.add_argument("--guomi-protocol", default=None)
    plan_create.add_argument(
        "--target-runtime",
        choices=("gmssl", "tongsuo", "openssl", "other", "unknown"),
        default=None,
    )
    plan_create.add_argument(
        "--key-constraint",
        action="append",
        default=None,
        metavar="TEXT",
        help="Guomi key-management constraint; repeatable",
    )
    plan_create.add_argument(
        "--data-format",
        action="append",
        default=None,
        metavar="TEXT",
        help="Guomi data-format constraint; repeatable",
    )
    plan_create.set_defaults(handler=cmd_plan_create)

    plan_show = plan_sub.add_parser("show", help="show a stored migration plan")
    plan_show.add_argument("project_id")
    plan_show.add_argument("plan_version", type=_positive_int)
    plan_show.add_argument("--json", action="store_true")
    plan_show.add_argument("--limit", type=_positive_int, default=20)
    plan_show.add_argument("--offset", type=_non_negative_int, default=0)
    plan_show.set_defaults(handler=cmd_plan_show)

    plan_decide = plan_sub.add_parser(
        "decide", help="record an owner decision for one migration task"
    )
    plan_decide.add_argument("project_id")
    plan_decide.add_argument("plan_version", type=_positive_int)
    plan_decide.add_argument("task_id")
    plan_decide.add_argument("--decision", choices=("accept", "reject"), required=True)
    plan_decide.add_argument("--reason", required=True)
    plan_decide.add_argument("--owner", required=True)
    plan_decide.add_argument(
        "--status",
        choices=[status.value for status in TaskStatus],
        default=None,
        help=(
            "task status after the decision; reject defaults to not_applicable, "
            "accept defaults to not_started"
        ),
    )
    plan_decide.add_argument("--json", action="store_true")
    plan_decide.set_defaults(handler=cmd_plan_decide)

    plan_decide_batch = plan_sub.add_parser(
        "decide-batch", help="record one decision for several migration tasks"
    )
    plan_decide_batch.add_argument("project_id")
    plan_decide_batch.add_argument("plan_version", type=_positive_int)
    plan_decide_batch.add_argument(
        "--task",
        dest="task_ids",
        action="append",
        required=True,
        metavar="TASK_ID",
        help="task id to decide; repeat the flag for each task",
    )
    plan_decide_batch.add_argument("--decision", choices=("accept", "reject"), required=True)
    plan_decide_batch.add_argument("--reason", required=True)
    plan_decide_batch.add_argument("--owner", required=True)
    plan_decide_batch.add_argument(
        "--status",
        choices=[status.value for status in TaskStatus],
        default=None,
        help=(
            "task status after the decision; reject defaults to not_applicable, "
            "accept defaults to not_started"
        ),
    )
    plan_decide_batch.add_argument("--json", action="store_true")
    plan_decide_batch.set_defaults(handler=cmd_plan_decide_batch)

    plan_report = plan_sub.add_parser("report", help="render a migration route report")
    plan_report.add_argument("project_id")
    plan_report.add_argument("plan_version", type=_positive_int)
    plan_report.add_argument("--format", choices=("json", "html"), default="json")
    plan_report.add_argument("--output", default=None, help="write the report to a file")
    plan_report.set_defaults(handler=cmd_plan_report)

    plan_list = plan_sub.add_parser("list", help="list stored migration plan versions")
    plan_list.add_argument("project_id")
    plan_list.add_argument("--json", action="store_true")
    plan_list.set_defaults(handler=cmd_plan_list)

    plan_blockers = plan_sub.add_parser(
        "blockers", help="list evidence blockers and their closures"
    )
    plan_blockers.add_argument("project_id")
    plan_blockers.add_argument("plan_version", type=_positive_int)
    plan_blockers.add_argument("--task", default=None, help="only this plan task id")
    plan_blockers.add_argument("--json", action="store_true")
    plan_blockers.set_defaults(handler=cmd_plan_blockers)

    plan_blocker_close = plan_sub.add_parser(
        "close-blocker", help="clear one evidence blocker with a run or a manual statement"
    )
    plan_blocker_close.add_argument("project_id")
    plan_blocker_close.add_argument("plan_version", type=_positive_int)
    plan_blocker_close.add_argument("task_id")
    plan_blocker_close.add_argument("blocker_id")
    plan_blocker_close.add_argument(
        "--run", default=None, help="passed protocol-handshake validation run id"
    )
    plan_blocker_close.add_argument(
        "--note", default=None, help="manual statement of at least 10 characters"
    )
    plan_blocker_close.add_argument("--owner", required=True)
    plan_blocker_close.add_argument("--json", action="store_true")
    plan_blocker_close.set_defaults(handler=cmd_plan_blocker_close)

    plan_blocker_reopen = plan_sub.add_parser(
        "reopen-blocker", help="remove a stored blocker closure"
    )
    plan_blocker_reopen.add_argument("project_id")
    plan_blocker_reopen.add_argument("plan_version", type=_positive_int)
    plan_blocker_reopen.add_argument("task_id")
    plan_blocker_reopen.add_argument("blocker_id")
    plan_blocker_reopen.add_argument("--json", action="store_true")
    plan_blocker_reopen.set_defaults(handler=cmd_plan_blocker_reopen)

    report = sub.add_parser("report", help="print a detection report for a scan")
    report.add_argument("scan_id")
    report.add_argument(
        "--format", choices=("text", "json", "html", "sarif", "cbom"), default="text"
    )
    report.add_argument("--output", default=None, help="write the report to a file")
    report.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        help=(
            "maximum findings to export (text default: 500; JSON/HTML default: all, "
            "up to the 100000 safety cap)"
        ),
    )
    report.set_defaults(handler=cmd_report)

    graph = sub.add_parser("graph", help="inspect the Crypto Asset Graph")
    graph_sub = graph.add_subparsers(dest="graph_command", required=True)
    graph_show = graph_sub.add_parser("show", help="show graph counts and typed edges")
    graph_show.add_argument("project_id")
    graph_show.add_argument("--json", action="store_true")
    graph_show.add_argument(
        "--nodes", type=_positive_int, default=100, help="maximum nodes (default 100)"
    )
    graph_show.add_argument(
        "--edges", type=_positive_int, default=200, help="maximum edges (default 200)"
    )
    graph_show.add_argument(
        "--kind",
        choices=[kind.value for kind in GraphNodeKind],
        default=None,
        help="only list nodes of this kind",
    )
    graph_show.add_argument(
        "--relation",
        choices=[relation.value for relation in GraphRelation],
        default=None,
        help="only list edges with this relation",
    )
    graph_show.set_defaults(handler=cmd_graph_show)

    graph_trace = graph_sub.add_parser("trace", help="show the connected neighborhood of one node")
    graph_trace.add_argument("project_id")
    graph_trace.add_argument("node_id", help="starting node id, e.g. nod_...")
    graph_trace.add_argument("--json", action="store_true")
    graph_trace.add_argument(
        "--depth",
        type=_positive_int,
        default=3,
        help="maximum hops in either direction (default: 3)",
    )
    graph_trace.add_argument(
        "--nodes", type=_positive_int, default=100, help="maximum nodes (default: 100)"
    )
    graph_trace.add_argument(
        "--edges", type=_positive_int, default=200, help="maximum edges (default: 200)"
    )
    graph_trace.set_defaults(handler=cmd_graph_trace)

    graph_impact = graph_sub.add_parser(
        "impact", help="show callers/callees and downstream assets of one function"
    )
    graph_impact.add_argument("project_id")
    graph_impact.add_argument("node_id", help="function node id, e.g. nod_...")
    graph_impact.add_argument(
        "--direction",
        choices=["callers", "callees", "both"],
        default="both",
    )
    graph_impact.add_argument("--depth", type=_positive_int, default=3)
    graph_impact.add_argument("--nodes", type=_positive_int, default=100)
    graph_impact.add_argument("--edges", type=_positive_int, default=200)
    graph_impact.add_argument("--json", action="store_true")
    graph_impact.set_defaults(handler=cmd_graph_impact)

    rules = sub.add_parser("rules", help="inspect and validate rule packs")
    rules_sub = rules.add_subparsers(dest="rules_command", required=True)
    rules_list = rules_sub.add_parser("list", help="list built-in rule packs and rules")
    rules_list.add_argument("--json", action="store_true")
    rules_list.add_argument(
        "--verbose", action="store_true", help="print every rule with its symbols"
    )
    rules_list.set_defaults(handler=cmd_rules_list)

    rules_validate = rules_sub.add_parser(
        "validate", help="validate built-in packs or one/more candidate pack files"
    )
    rules_validate.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="pack files/directories; omit to validate the built-in packs",
    )
    rules_validate.add_argument("--json", action="store_true")
    rules_validate.add_argument(
        "--fixtures-root",
        type=Path,
        default=None,
        help="also require every declared fixture to exist under this root",
    )
    rules_validate.set_defaults(handler=cmd_rules_validate)

    jar = sub.add_parser("jar", help="inspect a JAR without loading or executing it")
    jar_sub = jar.add_subparsers(dest="jar_command", required=True)
    jar_inspect = jar_sub.add_parser(
        "inspect", help="read JAR metadata and decode common JCA/JCE bytecode calls"
    )
    jar_inspect.add_argument("path", type=Path, help="path to a .jar/.war ZIP archive")
    jar_inspect.add_argument("--json", action="store_true", help="print machine-readable output")
    jar_inspect.add_argument(
        "--output", type=Path, default=None, help="also write the JSON result to this file"
    )
    jar_inspect.set_defaults(handler=cmd_jar_inspect)

    validation = sub.add_parser(
        "validation", help="run functional tests, tool probes and scan comparisons"
    )
    validation_sub = validation.add_subparsers(dest="validation_command", required=True)

    validation_tools = validation_sub.add_parser("tools", help="detect optional crypto tools")
    validation_tools.add_argument("--refresh", action="store_true")
    validation_tools.add_argument("--json", action="store_true")
    validation_tools.set_defaults(handler=cmd_validation_tools)

    validation_tasks = validation_sub.add_parser(
        "tasks", help="list validation tasks derived from a migration plan"
    )
    validation_tasks.add_argument("project_id")
    validation_tasks.add_argument("--plan-version", type=_positive_int, default=1)
    validation_tasks.add_argument("--refresh", action="store_true")
    validation_tasks.add_argument("--json", action="store_true")
    validation_tasks.set_defaults(handler=cmd_validation_tasks)

    validation_run = validation_sub.add_parser("run", help="execute one validation task")
    validation_run.add_argument("project_id")
    validation_run.add_argument("--plan-version", type=_positive_int, default=1)
    validation_run.add_argument("--task", dest="task_id", required=True)
    validation_run.add_argument(
        "--adapter",
        choices=("auto", "openssl", "gmssl", "tongsuo", "liboqs"),
        default="auto",
    )
    validation_run.add_argument("--before-scan", default=None, help="pre-migration scan id")
    validation_run.add_argument("--after-scan", default=None, help="post-migration scan id")
    validation_run.add_argument(
        "--authorize-network",
        default=None,
        metavar="HOST:PORT",
        help="explicitly authorize one TLS handshake target",
    )
    validation_run.add_argument("--server-name", default=None, help="TLS SNI for the target")
    validation_run.add_argument("--refresh", action="store_true", help="re-probe tools first")
    validation_run.add_argument("--json", action="store_true")
    validation_run.set_defaults(handler=cmd_validation_run)

    validation_runs = validation_sub.add_parser("runs", help="list stored validation runs")
    validation_runs.add_argument("project_id")
    validation_runs.add_argument("--plan-version", type=_positive_int, default=1)
    validation_runs.add_argument("--detail", action="store_true")
    validation_runs.add_argument("--json", action="store_true")
    validation_runs.set_defaults(handler=cmd_validation_runs)

    validation_compare = validation_sub.add_parser(
        "compare", help="compare before/after scan assets"
    )
    validation_compare.add_argument("project_id")
    validation_compare.add_argument("--before-scan", required=True)
    validation_compare.add_argument("--after-scan", required=True)
    validation_compare.add_argument("--plan-version", type=_positive_int, default=None)
    validation_compare.add_argument("--json", action="store_true")
    validation_compare.set_defaults(handler=cmd_validation_compare)

    validation_report = validation_sub.add_parser(
        "report", help="export the JSON validation report"
    )
    validation_report.add_argument("project_id")
    validation_report.add_argument("--plan-version", type=_positive_int, default=1)
    validation_report.add_argument("--output", default=None, help="write JSON to a file")
    validation_report.set_defaults(handler=cmd_validation_report)

    serve = sub.add_parser("serve", help="run the local API and (if built) the Web UI")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument(
        "--log-level",
        default="info",
        choices=("critical", "error", "warning", "info", "debug"),
    )
    serve.add_argument("--no-ui", action="store_true", help="serve the API only")
    serve.set_defaults(handler=cmd_serve)

    data = sub.add_parser("data", help="inspect, back up, restore or remove local data")
    data_sub = data.add_subparsers(dest="data_command", required=True)
    data_path = data_sub.add_parser("path", help="print the data directory and database path")
    data_path.set_defaults(handler=cmd_data_path)
    data_backup = data_sub.add_parser("backup", help="write a consistent SQLite backup")
    data_backup.add_argument(
        "--output",
        default=None,
        help="destination .db path (default: <data>/backups/cryptaloom-<timestamp>.db)",
    )
    data_backup.set_defaults(handler=cmd_data_backup)
    data_restore = data_sub.add_parser(
        "restore", help="replace local data with a validated database backup"
    )
    data_restore.add_argument("source", help="backup .db path")
    data_restore.add_argument("--yes", action="store_true", help="confirm replacement")
    data_restore.set_defaults(handler=cmd_data_restore)
    data_clear = data_sub.add_parser("clear", help="delete projects, scans and settings")
    data_clear.add_argument("--yes", action="store_true", help="confirm deletion")
    data_clear.add_argument(
        "--purge-file", action="store_true", help="also delete the database file"
    )
    data_clear.set_defaults(handler=cmd_data_clear)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code.

    ``argparse`` raises :class:`SystemExit` for ``--help``, ``--version`` and
    usage errors. Those are translated into the documented exit codes above so
    callers see one contract - a returned integer - instead of a mixture of
    returns and exceptions.
    """
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return _exit_code(exc.code)

    _configure_output()
    handler: Any = getattr(args, "handler", None)
    if handler is None:
        # Bare invocation: show what the tool can do instead of an error.
        parser.print_help()
        return EXIT_OK
    try:
        result: int = handler(args)
    except NotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_NOT_FOUND
    except ConflictError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_NOT_FOUND
    except ConfigurationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except CbomSchemaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    except CryptaLoomError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    except KeyboardInterrupt:  # pragma: no cover - interactive only
        print("\ninterrupted", file=sys.stderr)
        return EXIT_SCAN_INCOMPLETE
    return result
