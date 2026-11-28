"""Scan orchestration: lifecycle, cancellation, detection and crash recovery.

The lifecycle has to be observable and honest:

* a run moves ``queued -> running -> completed | partial | failed | cancelled``
  and never skips a terminal state;
* ``partial`` means "the traversal finished but some coverage was lost", which
  is different from ``completed`` and must stay distinguishable in the UI;
* cancelling stops the worker cooperatively, and the scope already collected is
  still persisted so the user sees what was looked at;
* a process killed mid-scan leaves no zombie ``running`` row - the next start
  marks it failed with an explicit reason, but only when its ``worker_pid`` is
  no longer running.

Detection runs after discovery. A file that fails to parse makes
the run ``partial``: some source was read but not analysed, and reporting
``completed`` would overstate coverage.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from cryptaloom.core.enums import ScanStatus, UsageType
from cryptaloom.core.errors import ConflictError, NotFoundError, ScanCancelledError
from cryptaloom.core.ids import new_id
from cryptaloom.core.models import Project, ScanRun, ScanScope
from cryptaloom.core.processes import process_is_alive
from cryptaloom.detection.engine import ANALYZED_LANGUAGES, DetectionEngine
from cryptaloom.detection.models import DetectionReport
from cryptaloom.discovery.walker import (
    ENTRY_EXCLUDED_DIR,
    ENTRY_MANIFEST,
    ENTRY_SOURCE,
    DiscoveryResult,
    discover,
)
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.inventory.graph import GraphBuilder, GraphBuildResult
from cryptaloom.rules.registry import RuleRegistry
from cryptaloom.storage.repositories import (
    AssetRepository,
    FindingRepository,
    GraphRepository,
    ProjectRepository,
    ScanRepository,
)

#: Cap on excluded directory paths copied into ``ScanScope``; the entry table
#: keeps the full list, this field is for quick display.
_MAX_SCOPE_EXCLUSIONS = 200

#: Cap on analysed file paths recorded in ``ScanScope.scanned_paths``. The full
#: list stays in ``scan_entries``; this is the answer to "what did it look at?"
#: without loading twenty thousand rows.
_MAX_SCOPE_PATHS = 200

INTERRUPTED_MESSAGE = "interrupted: the process exited before the scan finished"


class ScanService:
    """Owns scan execution inside one process."""

    def __init__(
        self,
        projects: ProjectRepository,
        scans: ScanRepository,
        *,
        version: str,
        clock: Callable[[], datetime] | None = None,
        findings: FindingRepository | None = None,
        graph: GraphRepository | None = None,
        assets: AssetRepository | None = None,
        registry: RuleRegistry | None = None,
    ) -> None:
        self._projects = projects
        self._scans = scans
        self._version = version
        self._clock = clock or (lambda: datetime.now(UTC))
        self._findings = findings
        self._graph = graph
        self._assets = assets
        self._registry = registry
        self._engine = DetectionEngine(registry, version=version) if registry is not None else None
        self._graph_builder = (
            GraphBuilder(registry) if registry is not None and graph is not None else None
        )
        self._events: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    # -- queries ---------------------------------------------------------
    def list_runs(
        self,
        project_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ScanRun]:
        return self._scans.recent(project_id=project_id, limit=limit, offset=offset)

    def count_runs(self, project_id: str | None = None) -> int:
        return self._scans.count(project_id=project_id)

    def deletion_block_reason(self, scan: ScanRun) -> str | None:
        """Why a scan may not be deleted, or ``None`` when it may be.

        The latest completed/partial scan is the project-level asset baseline;
        deleting it would leave assets and graph rows whose source scan no
        longer exists. Older terminal scans are safe to prune.
        """
        if not scan.status.is_terminal:
            return "扫描仍在排队或运行中；请先取消并等待结束"
        latest = self._scans.latest_completed(scan.project_id)
        if latest is not None and latest.scan_id == scan.scan_id:
            return "这是项目最新一次产生资产基线的扫描；先重新扫描，再删除旧记录"
        return None

    def delete(self, scan_id: str) -> None:
        scan = self._scans.get(scan_id)
        reason = self.deletion_block_reason(scan)
        if reason is not None:
            raise ConflictError(reason)
        if not self._scans.delete(scan_id):
            raise NotFoundError(f"scan {scan_id!r} not found")

    def active_count(self) -> int:
        return self._scans.active_count()

    def get(self, scan_id: str) -> ScanRun:
        return self._scans.get(scan_id)

    @property
    def detection_enabled(self) -> bool:
        return self._engine is not None

    @property
    def rules_evaluated(self) -> int:
        return 0 if self._engine is None else self._engine.rules_evaluated

    # -- lifecycle -------------------------------------------------------
    def create(self, project_id: str) -> ScanRun:
        """Persist a queued run for ``project_id`` without executing it."""
        self._projects.get(project_id)  # raises NotFoundError for unknown ids
        run = ScanRun(
            scan_id=new_id("scn"),
            project_id=project_id,
            status=ScanStatus.QUEUED,
            started_at=self._clock(),
            scanner_version=self._version,
            rule_pack_versions={} if self._registry is None else self._registry.version_map(),
        )
        return self._scans.create(run)

    def start(self, project_id: str) -> ScanRun:
        """Create a run and execute it on a background thread."""
        run = self.create(project_id)
        event = threading.Event()
        with self._lock:
            self._events[run.scan_id] = event
        thread = threading.Thread(
            target=self._execute,
            args=(run.scan_id, event, None, None),
            name=f"cryptaloom-scan-{run.scan_id}",
            daemon=True,
        )
        thread.start()
        return run

    def run_sync(
        self,
        project_id: str,
        *,
        cancel_event: threading.Event | None = None,
        on_progress: Callable[[int], None] | None = None,
        workers: int | None = None,
    ) -> ScanRun:
        """Create and execute a run in the calling thread (used by the CLI).

        ``workers`` overrides the project's stored scan configuration for this
        run only; the value is not persisted.
        """
        run = self.create(project_id)
        event = cancel_event if cancel_event is not None else threading.Event()
        with self._lock:
            self._events[run.scan_id] = event
        try:
            return self._execute(run.scan_id, event, on_progress, workers)
        finally:
            with self._lock:
                self._events.pop(run.scan_id, None)

    def cancel(self, scan_id: str) -> ScanRun:
        """Request cancellation, or mark a worker-less run cancelled.

        Raises:
            ConflictError: when the run already reached a terminal state, or
                when a *different* live process owns it - cancelling that run
                here would only write a state the owner will overwrite.
        """
        run = self._scans.get(scan_id)
        if run.status.is_terminal:
            raise ConflictError(f"scan {scan_id!r} already finished as {run.status.value}")
        with self._lock:
            event = self._events.get(scan_id)
        if event is not None:
            event.set()
            return self._scans.get(scan_id)
        if (
            run.worker_pid is not None
            and run.worker_pid != os.getpid()
            and process_is_alive(run.worker_pid)
        ):
            raise ConflictError(
                f"scan {scan_id!r} is owned by running process {run.worker_pid}; "
                "stop that process first"
            )
        # No worker anywhere (e.g. a scan started before a restart).
        run.errors = (*run.errors, "cancelled before a worker picked it up")
        run.finished_at = self._clock()
        run.status = ScanStatus.CANCELLED
        return self._scans.update(run)

    def recover_interrupted(self) -> list[str]:
        """Fail runs left non-terminal by a previous process.

        A run whose ``worker_pid`` is still alive belongs to another process
        that is legitimately working, so it is skipped instead of being failed
        behind that process's back.
        """
        return self._scans.mark_interrupted(
            self._clock(), INTERRUPTED_MESSAGE, is_alive=process_is_alive
        )

    # -- execution -------------------------------------------------------
    def _execute(
        self,
        scan_id: str,
        cancel_event: threading.Event,
        on_progress: Callable[[int], None] | None,
        workers: int | None = None,
    ) -> ScanRun:
        run = self._scans.get(scan_id)
        project = self._projects.get(run.project_id)

        run.status = ScanStatus.RUNNING
        run.worker_pid = os.getpid()
        self._scans.update(run)

        result = DiscoveryResult()
        detection: DetectionReport | None = None
        graph_result: GraphBuildResult | None = None
        status: ScanStatus | None = None
        fatal: str | None = None
        try:
            discover(
                Path(project.root_path),
                project.scan_config,
                cancel_event=cancel_event,
                progress=on_progress,
                result=result,
            )
            if self._engine is not None:
                detection = self._engine.run(
                    Path(project.root_path),
                    result.entries,
                    scan_id=run.scan_id,
                    cancel_event=cancel_event,
                    config=project.scan_config,
                    workers=workers,
                )
            if self._graph_builder is not None:
                graph_result = self._graph_builder.build(
                    project,
                    scan_id=run.scan_id,
                    source_paths=[
                        entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE
                    ],
                    manifest_paths=[
                        entry.path for entry in result.entries if entry.entry_type == ENTRY_MANIFEST
                    ],
                    findings=[] if detection is None else detection.findings,
                    symbol_files=[] if detection is None else detection.symbol_files,
                    callsites=[] if detection is None else detection.callsites,
                    flow_facts=[] if detection is None else detection.flow_facts,
                    propagation_edges=([] if detection is None else detection.propagation_edges),
                )
        except ScanCancelledError:
            status = ScanStatus.CANCELLED
        except (FileNotFoundError, NotADirectoryError) as exc:
            status = ScanStatus.FAILED
            fatal = str(exc)
        except OSError as exc:
            status = ScanStatus.FAILED
            fatal = f"scan aborted: {exc}"
        except Exception as exc:
            # Any unexpected failure is a failed scan, never a green tick with
            # partial data. The type is retained for diagnosis; no source or
            # credential material is included.
            status = ScanStatus.FAILED
            fatal = f"scan aborted by unexpected {type(exc).__name__}: {exc}"
        else:
            status = ScanStatus.COMPLETED
            if result.errors or result.truncated:
                status = ScanStatus.PARTIAL
            if detection is not None and (
                detection.errors or detection.files_parse_failed or detection.warnings
            ):
                # Some source was read but not analysed: honesty beats a green tick.
                status = ScanStatus.PARTIAL
            if graph_result is not None and (graph_result.errors or graph_result.truncated):
                status = ScanStatus.PARTIAL
        finally:
            terminal_status = status if status is not None else ScanStatus.FAILED
            if status is None and fatal is None:
                fatal = "scan aborted before reaching a terminal state"
            try:
                self._finalise(
                    run, project, result, detection, graph_result, terminal_status, fatal
                )
            except Exception as exc:
                # A failure before _finalise's own try block (for example its
                # metadata checkpoint) must still leave a visible failed run,
                # not a forever-running scan in the same live process.
                message = f"finalisation aborted: {type(exc).__name__}: {exc}"
                if message not in run.errors:
                    run.errors = (*run.errors, message)
                run.finished_at = self._clock()
                run.status = ScanStatus.FAILED
                # If the database itself is unavailable there is no durable
                # fallback; recovery will handle a later restart.
                with suppress(Exception):
                    self._scans.update(run)
            finally:
                with self._lock:
                    self._events.pop(scan_id, None)
        return run

    def _finalise(
        self,
        run: ScanRun,
        project: Project,
        result: DiscoveryResult,
        detection: DetectionReport | None,
        graph: GraphBuildResult | None,
        status: ScanStatus,
        fatal: str | None,
    ) -> None:
        finished = self._clock()
        errors = list(result.errors)
        warnings = list(result.warnings)
        if detection is not None:
            errors.extend(detection.errors)
            for warning in detection.warnings:
                if warning not in warnings:
                    warnings.append(warning)
        if graph is not None:
            for error in graph.errors:
                if error not in errors:
                    errors.append(error)
            for warning in graph.warnings:
                if warning not in warnings:
                    warnings.append(warning)
        if fatal is not None and fatal not in errors:
            errors.append(fatal)
        if status is ScanStatus.CANCELLED:
            errors.append("cancelled by user; scope below reflects the files reached before stop")

        exclusions = tuple(
            entry.path for entry in result.entries if entry.entry_type == ENTRY_EXCLUDED_DIR
        )[:_MAX_SCOPE_EXCLUSIONS]
        scanned = tuple(
            entry.path
            for entry in result.entries
            if entry.entry_type in {ENTRY_SOURCE, ENTRY_MANIFEST}
        )[:_MAX_SCOPE_PATHS]

        # Source files in a recognised but unanalysed language (JS/TS/Go/Rust)
        # are surfaced as unsupported rather than silently counted
        # as scanned-success. Derived from the same discovery result as the rest
        # of the summary so every report format reads one source of truth.
        supported = {language.value for language in ANALYZED_LANGUAGES}
        files_unsupported = sum(
            1
            for entry in result.entries
            if entry.entry_type == ENTRY_SOURCE
            and entry.language is not None
            and entry.language not in supported
        )
        summary: dict[str, int] = {
            "files_scanned": result.files_scanned,
            "bytes_scanned": result.bytes_scanned,
            "files_skipped": result.files_skipped,
            "files_unsupported": files_unsupported,
            "files_manifest": result.manifests_scanned,
            "dirs_excluded": result.dirs_excluded,
            "files_ignored": result.files_ignored,
            "files_gitignored": result.files_gitignored,
            "dirs_gitignored": result.dirs_gitignored,
            "entries_dropped_files": result.entries_dropped_files,
            "entries_dropped_dirs": result.entries_dropped_dirs,
            "source_files_dropped": result.source_files_dropped,
            "depth_limited_dirs": result.depth_limited_dirs,
            "errors": len(errors),
        }
        if detection is not None:
            status_counts = detection.counts_by_status()
            summary.update(
                {
                    "files_analyzed": detection.files_analyzed,
                    "files_parsed": detection.files_parsed,
                    "files_parse_failed": detection.files_parse_failed,
                    "findings_total": len(detection.findings),
                    "findings_confirmed": status_counts.get("confirmed_static", 0),
                    "findings_candidate": status_counts.get("candidate", 0),
                    "findings_unknown": sum(
                        finding.usage is UsageType.UNKNOWN for finding in detection.findings
                    ),
                    "findings_degraded": detection.degraded_findings,
                    "rules_evaluated": detection.rules_evaluated,
                    "rules_loaded": detection.rules_loaded,
                    "symbols_total": detection.symbols_total,
                    "symbols_python": detection.symbols_python,
                    "symbols_c": detection.symbols_c,
                    "symbols_cpp": detection.symbols_cpp,
                    "symbols_java": detection.symbols_java,
                    "call_sites_total": detection.call_sites_total,
                    "call_sites_resolved": detection.call_sites_resolved,
                    "call_sites_ambiguous": detection.call_sites_ambiguous,
                    "call_sites_unresolved": detection.call_sites_unresolved,
                    "call_sites_external": detection.call_sites_external,
                    "calls_python_resolved": detection.calls_python_resolved,
                    "calls_c_resolved": detection.calls_c_resolved,
                    "calls_cpp_resolved": detection.calls_cpp_resolved,
                    "calls_java_resolved": detection.calls_java_resolved,
                    "flow_facts_unique": detection.flow_facts_unique,
                    "flow_facts_conflict": detection.flow_facts_conflict,
                    "clang_cross_tu_resolved": detection.clang_cross_tu_resolved,
                    "compile_commands_used": detection.compile_commands_used,
                }
            )
        if graph is not None:
            summary.update(graph.counts())

        run.summary = summary
        run.errors = tuple(errors)
        run.warnings = tuple(warnings)
        run.scope = ScanScope(
            scanned_paths=scanned,
            excluded_paths=exclusions,
            languages=tuple(sorted(result.languages, key=lambda item: item.value)),
            file_count=result.files_scanned,
            total_bytes=result.bytes_scanned,
            truncated=result.truncated,
        )
        run.finished_at = finished

        # Persist the finalisation metadata while keeping the run non-terminal.
        # A status poller must never observe ``completed`` before entries,
        # findings, graph and the asset projection are durable. If the process
        # dies here, recovery still owns a ``running`` run and marks it failed;
        # if any write below fails, the exception handler writes a failed state.
        run.status = ScanStatus.RUNNING
        self._scans.update(run)

        try:
            self._scans.save_entries(
                run.scan_id,
                [
                    (
                        entry.path,
                        entry.entry_type,
                        entry.language,
                        entry.size_bytes,
                        entry.reason,
                    )
                    for entry in result.entries
                ],
            )
            if detection is not None and self._findings is not None:
                self._findings.save_many(detection.findings)
            if graph is not None and self._graph is not None:
                self._graph.save(
                    project_id=project.project_id,
                    scan_id=run.scan_id,
                    nodes=graph.nodes,
                    edges=graph.edges,
                    built_at=finished,
                    warnings=tuple(graph.warnings),
                    errors=tuple(graph.errors),
                    truncated=graph.truncated,
                    dependency_count=graph.dependency_count,
                    direct_dependencies=graph.direct_dependencies,
                    transitive_dependencies=graph.transitive_dependencies,
                )

            # Build and publish the asset projection while the scan is still
            # non-terminal. A failure here leaves the old authoritative assets
            # in place, because the transaction rolls back; the final successful
            # status is the last durable write, so a status reader never sees
            # ``completed`` before its projection is ready.
            if (
                detection is not None
                and self._findings is not None
                and self._assets is not None
                and status in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}
            ):
                aggregates = aggregate_assets(
                    project.project_id,
                    self._findings.for_project(project.project_id, include_scan_id=run.scan_id),
                )
                run.summary["assets_total"] = self._assets.replace_project(
                    project.project_id, aggregates
                )

            run.status = status
            self._scans.update(run)
        except Exception as exc:
            message = f"finalisation failed: {type(exc).__name__}: {exc}"
            if message not in errors:
                errors.append(message)
            run.errors = tuple(errors)
            run.summary["errors"] = len(errors)
            run.finished_at = finished
            run.status = ScanStatus.FAILED
            self._scans.update(run)
            return

        self._projects.touch(project.project_id, finished)
