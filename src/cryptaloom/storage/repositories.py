"""SQLite repositories: the only place that knows SQL.

Each repository takes an explicit :class:`~cryptaloom.storage.db.Database`
and opens one short-lived connection per call, so callers cannot accidentally
share a connection across threads. Domain objects stay Pydantic models; the
repositories own the (de)serialisation to rows.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, ClassVar

from pydantic import ValidationError

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    GraphNodeKind,
    GraphRelation,
    OperationType,
    ReviewStatus,
    ScanStatus,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.errors import ConfigurationError, ConflictError, NotFoundError
from cryptaloom.core.models import (
    CryptoAsset,
    ExtractedParameter,
    Finding,
    GraphEdge,
    GraphNode,
    PlatformInfo,
    Project,
    ScanConfig,
    ScanRun,
    ScanScope,
    SourceLocation,
)
from cryptaloom.inventory.assets import AssetAggregate
from cryptaloom.migration.models import BlockerClosure, MigrationPlan, PlanDecision
from cryptaloom.storage.db import Database, StorageError
from cryptaloom.validation.models import ValidationRunRecord

#: Settings keys and their defaults. Only keys listed here are accepted by the
#: API, so a typo cannot silently create a setting nobody reads.
DEFAULT_SETTINGS: dict[str, Any] = {
    "default_scan_config": ScanConfig().model_dump(mode="json"),
}

#: Hard caps enforced before persistence by ``inventory.validation``. The
#: repository uses them to fetch a complete graph for neighborhood traversal.
_GRAPH_MAX_NODES = 8000
_GRAPH_MAX_EDGES = 12000


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"stored timestamp without timezone: {value!r}")
    return parsed


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _row_text(row: sqlite3.Row, key: str) -> str:
    return str(row[key])


def _row_text_or_none(row: sqlite3.Row, key: str) -> str | None:
    value = row[key]
    return None if value is None else str(value)


def _row_int(row: sqlite3.Row, key: str) -> int:
    return int(row[key])


def _row_int_or_none(row: sqlite3.Row, key: str) -> int | None:
    value = row[key]
    return None if value is None else int(value)


def _count_by_kind(nodes: list[GraphNode]) -> dict[str, int]:
    return dict(Counter(node.kind.value for node in nodes))


def _count_by_relation(edges: list[GraphEdge]) -> dict[str, int]:
    return dict(Counter(edge.relation.value for edge in edges))


def _finding_filters(
    scan_id: str,
    *,
    finding_status: str | None,
    language: str | None,
    rule_id: str | None,
) -> tuple[str, list[Any]]:
    """Build the shared WHERE clause for finding listings and their counts.

    Listing and counting must go through this one builder: when they diverge,
    a filtered page reports a total it cannot reach.
    """
    where = "scan_id = ?"
    params: list[Any] = [scan_id]
    for column, value in (
        ("finding_status", finding_status),
        ("language", language),
        ("rule_id", rule_id),
    ):
        if value is not None:
            where += f" AND {column} = ?"
            params.append(value)
    return where, params


def _load_json_list(value: str) -> tuple[str, ...]:
    parsed = json.loads(value)
    return tuple(str(item) for item in parsed)


def _load_parameters(value: str) -> tuple[ExtractedParameter, ...]:
    parsed = json.loads(value)
    return tuple(ExtractedParameter.model_validate(item) for item in parsed)


def _row_dt_or_none(row: sqlite3.Row, key: str) -> datetime | None:
    value = _row_text_or_none(row, key)
    return None if value is None else _parse_dt(value)


def _validate_setting(key: str, value: Any) -> None:
    """Reject a setting value that its owning model cannot accept.

    Storing an invalid shape would only move the failure to the next reader,
    where it would surface as apparent database corruption instead of a bad
    request. Validation lives here rather than in the API so every caller -
    including a future CLI - gets the same guarantee.
    """
    if key != "default_scan_config":
        return
    try:
        ScanConfig.model_validate(value)
    except ValidationError as exc:
        detail = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'value'}: {error['msg']}"
            for error in exc.errors()
        )
        raise ConfigurationError(f"invalid {key}: {detail}") from exc


@dataclass(frozen=True, slots=True)
class StoredEntry:
    """A single row from ``scan_entries`` as returned to callers."""

    path: str
    entry_type: str
    language: str | None
    size_bytes: int | None
    reason: str | None


@dataclass(frozen=True, slots=True)
class StoredGraphBuild:
    """Metadata for the scan that last rebuilt a project's graph."""

    scan_id: str
    project_id: str
    built_at: datetime
    node_count: int
    edge_count: int
    dependency_count: int
    direct_dependencies: int
    transitive_dependencies: int
    truncated: bool
    warnings: tuple[str, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GraphView:
    """A project graph page plus the totals it came from."""

    project_id: str
    build: StoredGraphBuild | None
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    node_count: int
    edge_count: int
    matched_nodes: int
    matched_edges: int
    by_kind: dict[str, int]
    by_relation: dict[str, int]
    truncated: bool
    focus_node_id: str | None = None
    depth: int | None = None


@dataclass(frozen=True, slots=True)
class GraphImpactView:
    """Directed function impact result with explicit uncertainty counters."""

    project_id: str
    focus_node_id: str
    direction: str
    requested_depth: int
    actual_depth: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    node_count: int
    edge_count: int
    truncated: bool
    unresolved_call_sites: int
    ambiguous_call_sites: int


@dataclass(frozen=True, slots=True)
class AssetListView:
    """A filtered asset page plus unfiltered inventory totals/facets."""

    project_id: str | None
    items: list[CryptoAsset]
    total: int
    matched: int
    limit: int
    offset: int
    summary: dict[str, Any]


#: True only when the asset's last observation belongs to the latest scan that
#: actually ran detection (its summary carries ``findings_total``). A later
#: failed scan before detection therefore does not mark the inventory stale.
_CURRENT_ASSET_EXPR = """
CASE WHEN a.last_seen_scan_id = (
    SELECT s.scan_id FROM scans s
    WHERE s.project_id = a.project_id
      AND s.status IN ('completed', 'partial')
      AND json_extract(s.summary, '$.findings_total') IS NOT NULL
    ORDER BY s.started_at DESC, s.rowid DESC
    LIMIT 1
) THEN 1 ELSE 0 END
"""


class ProjectRepository:
    """Persistence for :class:`~cryptaloom.core.models.Project`."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, project: Project) -> Project:
        payload = (
            project.project_id,
            project.name,
            project.root_path,
            _iso(project.created_at),
            _iso(project.updated_at),
            _json(project.scan_config.model_dump(mode="json")),
            _json(project.platform_info.model_dump(mode="json"))
            if project.platform_info is not None
            else None,
            1 if project.is_fixture else 0,
            project.asset_identity_version,
        )
        try:
            with self._db.transaction() as conn:
                conn.execute(
                    "INSERT INTO projects (project_id, name, root_path, created_at, "
                    "updated_at, scan_config, platform_info, is_fixture, "
                    "asset_identity_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    payload,
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"a project with root path {project.root_path!r} is already registered"
            ) from exc
        return project

    def list_all(self) -> list[Project]:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
        return [self._to_model(row) for row in rows]

    def get(self, project_id: str) -> Project:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"project {project_id!r} not found")
        return self._to_model(row)

    def find_by_root(self, root_path: str) -> Project | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE root_path = ?", (root_path,)
            ).fetchone()
        return None if row is None else self._to_model(row)

    def touch(self, project_id: str, when: datetime) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE projects SET updated_at = ? WHERE project_id = ?",
                (_iso(when), project_id),
            )

    def update_scan_config(self, project_id: str, config: ScanConfig, when: datetime) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE projects SET scan_config = ?, updated_at = ? WHERE project_id = ?",
                (_json(config.model_dump(mode="json")), _iso(when), project_id),
            )

    def update_identity(
        self,
        project_id: str,
        *,
        name: str,
        root_path: str,
        when: datetime,
    ) -> None:
        """Rename a project or move its registered root without touching scans.

        The caller is responsible for refusing a root change once scan data
        exists: old findings and assets were produced against the previous
        directory and cannot be silently re-labelled.
        """
        try:
            with self._db.transaction() as conn:
                conn.execute(
                    "UPDATE projects SET name = ?, root_path = ?, updated_at = ? "
                    "WHERE project_id = ?",
                    (name, root_path, _iso(when), project_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"a project with root path {root_path!r} is already registered"
            ) from exc

    def delete(self, project_id: str) -> bool:
        with self._db.transaction() as conn:
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM scans WHERE project_id = ? "
                "AND status IN ('queued', 'running')",
                (project_id,),
            ).fetchone()
            if active is not None and _row_int(active, "c") > 0:
                raise ConflictError(
                    "project has active scans; cancel them in Scan History before deleting"
                )
            cursor = conn.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
            return cursor.rowcount > 0

    def count(self) -> int:
        with self._db.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM projects").fetchone()
        return _row_int(row, "c") if row is not None else 0

    def scan_count(self, project_id: str) -> int:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM scans WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        return _row_int(row, "c") if row is not None else 0

    @staticmethod
    def _to_model(row: sqlite3.Row) -> Project:
        platform_raw = _row_text_or_none(row, "platform_info")
        return Project(
            project_id=_row_text(row, "project_id"),
            name=_row_text(row, "name"),
            root_path=_row_text(row, "root_path"),
            created_at=_parse_dt(_row_text(row, "created_at")),
            updated_at=_parse_dt(_row_text(row, "updated_at")),
            scan_config=ScanConfig.model_validate(json.loads(_row_text(row, "scan_config"))),
            platform_info=None
            if platform_raw is None
            else PlatformInfo.model_validate(json.loads(platform_raw)),
            is_fixture=bool(_row_int(row, "is_fixture")),
            asset_identity_version=_row_int(row, "asset_identity_version"),
        )

    def set_asset_identity_version(self, project_id: str, version: int) -> None:
        """Record that asset rows were rebuilt with the current identity key."""
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE projects SET asset_identity_version = ? WHERE project_id = ?",
                (version, project_id),
            )


class ScanRepository:
    """Persistence for scan runs and the entries they produced."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, run: ScanRun) -> ScanRun:
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO scans (scan_id, project_id, status, started_at, finished_at, "
                "scanner_version, rule_pack_versions, worker_pid, summary, errors, warnings, "
                "scope) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run.scan_id,
                    run.project_id,
                    run.status.value,
                    _iso(run.started_at),
                    None if run.finished_at is None else _iso(run.finished_at),
                    run.scanner_version,
                    _json(run.rule_pack_versions),
                    run.worker_pid,
                    _json(run.summary),
                    _json(list(run.errors)),
                    _json(list(run.warnings)),
                    _json(run.scope.model_dump(mode="json") if run.scope is not None else {}),
                ),
            )
        return run

    def update(self, run: ScanRun) -> ScanRun:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE scans SET status = ?, finished_at = ?, summary = ?, errors = ?, "
                "warnings = ?, scope = ?, rule_pack_versions = ?, worker_pid = ? "
                "WHERE scan_id = ?",
                (
                    run.status.value,
                    None if run.finished_at is None else _iso(run.finished_at),
                    _json(run.summary),
                    _json(list(run.errors)),
                    _json(list(run.warnings)),
                    _json(run.scope.model_dump(mode="json") if run.scope is not None else {}),
                    _json(run.rule_pack_versions),
                    run.worker_pid,
                    run.scan_id,
                ),
            )
        return run

    def set_worker_pid(self, scan_id: str, pid: int | None) -> None:
        """Record which process owns the run, before the work starts.

        Written separately from :meth:`update` so the pid is durable even if the
        worker crashes before it can persist anything else.
        """
        with self._db.transaction() as conn:
            conn.execute("UPDATE scans SET worker_pid = ? WHERE scan_id = ?", (pid, scan_id))

    def get(self, scan_id: str) -> ScanRun:
        with self._db.connect() as conn:
            row = conn.execute("SELECT * FROM scans WHERE scan_id = ?", (scan_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"scan {scan_id!r} not found")
        return self._to_model(row)

    def recent(
        self,
        project_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ScanRun]:
        query = "SELECT * FROM scans"
        params: list[Any] = []
        if project_id is not None:
            query += " WHERE project_id = ?"
            params.append(project_id)
        query += " ORDER BY started_at DESC, rowid DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._to_model(row) for row in rows]

    def count(self, project_id: str | None = None) -> int:
        query = "SELECT COUNT(*) AS c FROM scans"
        params: list[Any] = []
        if project_id is not None:
            query += " WHERE project_id = ?"
            params.append(project_id)
        with self._db.connect() as conn:
            row = conn.execute(query, params).fetchone()
        return _row_int(row, "c") if row is not None else 0

    def active_count(self) -> int:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM scans WHERE status IN ('queued', 'running')"
            ).fetchone()
        return _row_int(row, "c") if row is not None else 0

    def latest_for_project(self, project_id: str) -> ScanRun | None:
        runs = self.recent(project_id=project_id, limit=1)
        return runs[0] if runs else None

    def latest_completed(self, project_id: str) -> ScanRun | None:
        """Latest scan that produced the project-level asset baseline."""
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM scans WHERE project_id = ? "
                "AND status IN ('completed', 'partial') "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return None if row is None else self._to_model(row)

    def delete(self, scan_id: str) -> bool:
        """Delete one scan and the rows that belong only to it.

        Entries and findings cascade through their foreign keys. Graph builds
        are project-scoped rows keyed by scan and have no cascade, so they are
        removed explicitly. Project-level assets and graph nodes are *not*
        touched: the caller only allows deleting a scan that is not the latest
        completed baseline.
        """
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM graph_builds WHERE scan_id = ?", (scan_id,))
            cursor = conn.execute("DELETE FROM scans WHERE scan_id = ?", (scan_id,))
            return cursor.rowcount > 0

    def save_entries(
        self, scan_id: str, entries: list[tuple[str, str, str | None, int | None, str | None]]
    ) -> int:
        """Insert entries in one transaction; returns the number written."""
        rows = [(scan_id, *entry) for entry in entries]
        with self._db.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO scan_entries "
                "(scan_id, path, entry_type, language, size_bytes, reason) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def entries(
        self,
        scan_id: str,
        *,
        entry_type: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[StoredEntry]:
        query = (
            "SELECT path, entry_type, language, size_bytes, reason FROM scan_entries "
            "WHERE scan_id = ?"
        )
        params: list[Any] = [scan_id]
        if entry_type is not None:
            query += " AND entry_type = ?"
            params.append(entry_type)
        query += " ORDER BY path ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            StoredEntry(
                path=_row_text(row, "path"),
                entry_type=_row_text(row, "entry_type"),
                language=_row_text_or_none(row, "language"),
                size_bytes=_row_int_or_none(row, "size_bytes"),
                reason=_row_text_or_none(row, "reason"),
            )
            for row in rows
        ]

    def entry_counts(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT entry_type, COUNT(*) AS c FROM scan_entries WHERE scan_id = ? "
                "GROUP BY entry_type",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "entry_type"): _row_int(row, "c") for row in rows}

    def analysed_paths(self, scan_id: str) -> tuple[str, ...]:
        """All source/manifest paths the scan actually reached."""
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT path FROM scan_entries "
                "WHERE scan_id = ? AND entry_type IN ('source', 'manifest') "
                "ORDER BY path ASC",
                (scan_id,),
            ).fetchall()
        return tuple(_row_text(row, "path") for row in rows)

    def language_totals(self) -> dict[str, int]:
        """Aggregate scanned files per language across every stored scan."""
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT language, COUNT(*) AS c FROM scan_entries "
                "WHERE entry_type IN ('source', 'manifest') AND language IS NOT NULL "
                "GROUP BY language"
            ).fetchall()
        return {_row_text(row, "language"): _row_int(row, "c") for row in rows}

    def mark_interrupted(
        self,
        when: datetime,
        message: str,
        *,
        is_alive: Callable[[int | None], bool] | None = None,
    ) -> list[str]:
        """Fail scans left non-terminal by a crashed process.

        Without this, a killed process leaves rows stuck in ``running`` forever
        and the UI would show a scan that can never finish.

        ``is_alive`` is what makes the recovery safe once more than one process
        can open the same database: a run whose ``worker_pid`` is still running
        belongs to somebody else and must not be failed. When the predicate is
        omitted every non-terminal run is treated as orphaned, which preserves
        the historical behaviour for callers that know they are the only process.
        """
        interrupted: list[str] = []
        with self._db.transaction() as conn:
            rows = conn.execute(
                "SELECT scan_id, errors, worker_pid FROM scans "
                "WHERE status IN ('queued', 'running')"
            ).fetchall()
            for row in rows:
                pid = _row_int_or_none(row, "worker_pid")
                if is_alive is not None and is_alive(pid):
                    continue
                scan_id = _row_text(row, "scan_id")
                errors = list(_load_json_list(_row_text(row, "errors")))
                errors.append(message)
                conn.execute(
                    "UPDATE scans SET status = ?, finished_at = ?, errors = ? WHERE scan_id = ?",
                    (ScanStatus.FAILED.value, _iso(when), _json(errors), scan_id),
                )
                interrupted.append(scan_id)
        return interrupted

    def counts(self) -> dict[str, int]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(CASE WHEN status IN ('completed', 'partial') THEN 1 ELSE 0 END), 0) "
                "AS ok, "
                "COALESCE(SUM(CASE WHEN status IN ('queued', 'running') THEN 1 ELSE 0 END), 0) "
                "AS active "
                "FROM scans"
            ).fetchone()
        if row is None:
            return {"scans_total": 0, "scans_finished": 0, "scans_active": 0}
        return {
            "scans_total": _row_int(row, "total"),
            "scans_finished": _row_int(row, "ok"),
            "scans_active": _row_int(row, "active"),
        }

    def coverage_totals(self) -> dict[str, int]:
        """Cumulative file/byte counts across every stored scan.

        Cumulative on purpose: the same file scanned twice counts twice, which
        is what "total work performed" means. The UI label says so.
        """
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS files, COALESCE(SUM(size_bytes), 0) AS bytes "
                "FROM scan_entries WHERE entry_type IN ('source', 'manifest')"
            ).fetchone()
        if row is None:
            return {"files": 0, "bytes": 0}
        return {"files": _row_int(row, "files"), "bytes": _row_int(row, "bytes")}

    @staticmethod
    def _to_model(row: sqlite3.Row) -> ScanRun:
        scope_raw = json.loads(_row_text(row, "scope"))
        versions_raw = json.loads(_row_text(row, "rule_pack_versions"))
        return ScanRun(
            scan_id=_row_text(row, "scan_id"),
            project_id=_row_text(row, "project_id"),
            status=ScanStatus(_row_text(row, "status")),
            started_at=_parse_dt(_row_text(row, "started_at")),
            finished_at=_row_dt_or_none(row, "finished_at"),
            scanner_version=_row_text(row, "scanner_version"),
            rule_pack_versions={str(k): str(v) for k, v in versions_raw.items()},
            worker_pid=_row_int_or_none(row, "worker_pid"),
            scope=ScanScope.model_validate(scope_raw) if scope_raw else None,
            summary={str(k): int(v) for k, v in json.loads(_row_text(row, "summary")).items()},
            errors=_load_json_list(_row_text(row, "errors")),
            warnings=_load_json_list(_row_text(row, "warnings")),
        )


class FindingRepository:
    """Persistence for detection findings.

    Findings are written once per scan and never updated: a re-scan produces a
    new ``scan_id`` and therefore a new set. That keeps before/after comparison
    honest - nothing is silently overwritten by a later run.
    """

    def __init__(self, db: Database) -> None:
        self._db = db

    def save_many(self, findings: list[Finding]) -> int:
        if not findings:
            return 0
        rows = [
            (
                finding.finding_id,
                finding.scan_id,
                finding.rule_pack_id,
                finding.rule_id,
                finding.rule_version,
                finding.language.value,
                finding.library,
                finding.symbol,
                finding.scope,
                finding.algorithm,
                finding.usage.value,
                finding.operation.value,
                _json([item.model_dump(mode="json") for item in finding.parameters]),
                _json(list(finding.semantic_basis)),
                _json(list(finding.unknown_fields)),
                finding.location.path,
                finding.location.line_start,
                finding.location.line_end,
                finding.confidence_level.value,
                finding.finding_status.value,
                finding.review_status.value,
                finding.evidence_type.value,
                _json(list(finding.evidence_types or [finding.evidence_type.value])),
                finding.excerpt_digest,
                finding.excerpt_length,
                1 if finding.degraded else 0,
                _json(list(finding.limitations)),
            )
            for finding in findings
        ]
        with self._db.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO findings (finding_id, scan_id, rule_pack_id, rule_id, "
                "rule_version, language, library, symbol, scope, algorithm, usage, operation, "
                "parameters, semantic_basis, unknown_fields, path, line_start, line_end, "
                "confidence_level, finding_status, review_status, evidence_type, evidence_types, "
                "excerpt_digest, excerpt_length, degraded, limitations) VALUES ("
                "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def get(self, finding_id: str) -> Finding:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM findings WHERE finding_id = ?", (finding_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"finding {finding_id!r} not found")
        return self._to_model(row)

    def for_scan(
        self,
        scan_id: str,
        *,
        finding_status: str | None = None,
        language: str | None = None,
        rule_id: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[Finding]:
        where, params = _finding_filters(
            scan_id, finding_status=finding_status, language=language, rule_id=rule_id
        )
        # Only column names come from _finding_filters; every value is bound.
        query = f"SELECT * FROM findings WHERE {where}"  # noqa: S608
        query += " ORDER BY path ASC, line_start ASC, rule_id ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._to_model(row) for row in rows]

    def for_scan_all(self, scan_id: str) -> list[Finding]:
        """All findings from one scan, for complete snapshot reconstruction."""
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM findings WHERE scan_id = ? "
                "ORDER BY path ASC, line_start ASC, rule_id ASC",
                (scan_id,),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def count_for_project(self, project_id: str) -> int:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM findings f JOIN scans s ON s.scan_id = f.scan_id "
                "WHERE s.project_id = ? AND s.status IN ('completed', 'partial')",
                (project_id,),
            ).fetchone()
        return 0 if row is None else _row_int(row, "c")

    def for_project(self, project_id: str, *, include_scan_id: str | None = None) -> list[Finding]:
        """Return every project finding in observation order for aggregation.

        Only completed/partial scans are authoritative. During the current
        scan's own finalisation its row is still ``running``, so the caller may
        pass ``include_scan_id`` to observe the result it is about to publish.
        """
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT f.* FROM findings f JOIN scans s ON s.scan_id = f.scan_id "
                "WHERE s.project_id = ? "
                "AND (s.status IN ('completed', 'partial') OR s.scan_id = ?) "
                "ORDER BY s.started_at ASC, s.rowid ASC, f.path ASC, f.line_start ASC, "
                "f.rule_id ASC",
                (project_id, include_scan_id),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def for_project_through_scan(self, project_id: str, scan_id: str) -> list[Finding]:
        """Findings observable at the end of one scan, in scan order.

        Used by scan reports so exporting an old scan cannot silently include
        assets discovered by a later scan. ``rowid`` orders scans created in the
        same timestamp tick deterministically.
        """
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT f.* FROM findings f JOIN scans s ON s.scan_id = f.scan_id "
                "WHERE s.project_id = ? AND s.status IN ('completed', 'partial') AND s.rowid <= "
                "(SELECT rowid FROM scans WHERE scan_id = ? AND project_id = ?) "
                "ORDER BY s.started_at ASC, s.rowid ASC, f.path ASC, f.line_start ASC, "
                "f.rule_id ASC",
                (project_id, scan_id, project_id),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def for_asset(self, asset_id: str) -> list[Finding]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT f.* FROM findings f "
                "JOIN asset_findings af ON af.finding_id = f.finding_id "
                "WHERE af.asset_id = ? ORDER BY f.scan_id, f.rule_id",
                (asset_id,),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def counts_by_status(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT finding_status, COUNT(*) AS c FROM findings WHERE scan_id = ? "
                "GROUP BY finding_status",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "finding_status"): _row_int(row, "c") for row in rows}

    def counts_by_rule(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT rule_id, COUNT(*) AS c FROM findings WHERE scan_id = ? "
                "GROUP BY rule_id ORDER BY c DESC, rule_id ASC",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "rule_id"): _row_int(row, "c") for row in rows}

    def counts_by_algorithm(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT algorithm, COUNT(*) AS c FROM findings WHERE scan_id = ? "
                "GROUP BY algorithm ORDER BY c DESC, algorithm ASC",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "algorithm"): _row_int(row, "c") for row in rows}

    def counts_by_operation(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT operation, COUNT(*) AS c FROM findings WHERE scan_id = ? "
                "GROUP BY operation ORDER BY c DESC, operation ASC",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "operation"): _row_int(row, "c") for row in rows}

    def counts_by_usage(self, scan_id: str) -> dict[str, int]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT usage, COUNT(*) AS c FROM findings WHERE scan_id = ? "
                "GROUP BY usage ORDER BY c DESC, usage ASC",
                (scan_id,),
            ).fetchall()
        return {_row_text(row, "usage"): _row_int(row, "c") for row in rows}

    def count_for_scan(
        self,
        scan_id: str,
        *,
        finding_status: str | None = None,
        language: str | None = None,
        rule_id: str | None = None,
    ) -> int:
        """Count findings for a scan, honouring the same filters as :meth:`for_scan`.

        Callers that paginate a filtered listing must use the filtered count,
        otherwise ``offset`` runs past a ``total`` that never shrinks.
        """
        where, params = _finding_filters(
            scan_id, finding_status=finding_status, language=language, rule_id=rule_id
        )
        with self._db.connect() as conn:
            # Same fragment as for_scan: column names only, all values bound.
            row = conn.execute(
                f"SELECT COUNT(*) AS c FROM findings WHERE {where}",  # noqa: S608
                params,
            ).fetchone()
        return _row_int(row, "c") if row is not None else 0

    def totals(self) -> dict[str, int]:
        """Cumulative finding counts across every stored scan.

        Deliberately *not* de-duplicated by asset: this counts rule matches,
        and calling the sum "assets" would overstate what the tool
        knows.
        """
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(CASE WHEN finding_status = 'confirmed_static' THEN 1 ELSE 0 END), 0) "
                "AS confirmed, "
                "COALESCE(SUM(CASE WHEN finding_status = 'candidate' THEN 1 ELSE 0 END), 0) "
                "AS candidate, "
                "COALESCE(SUM(CASE WHEN degraded THEN 1 ELSE 0 END), 0) AS degraded "
                "FROM findings"
            ).fetchone()
        if row is None:  # pragma: no cover - aggregate always returns a row
            return {"total": 0, "confirmed": 0, "candidate": 0, "degraded": 0}
        return {
            "total": _row_int(row, "total"),
            "confirmed": _row_int(row, "confirmed"),
            "candidate": _row_int(row, "candidate"),
            "degraded": _row_int(row, "degraded"),
        }

    def delete_for_scan(self, scan_id: str) -> int:
        with self._db.transaction() as conn:
            cursor = conn.execute("DELETE FROM findings WHERE scan_id = ?", (scan_id,))
            return int(cursor.rowcount)

    @staticmethod
    def _to_model(row: sqlite3.Row) -> Finding:
        line_end = _row_int_or_none(row, "line_end")
        evidence_type = EvidenceType(_row_text(row, "evidence_type"))
        stored_types = _load_json_list(_row_text(row, "evidence_types"))
        evidence_types = tuple(EvidenceType(item) for item in stored_types) or (evidence_type,)
        return Finding(
            finding_id=_row_text(row, "finding_id"),
            scan_id=_row_text(row, "scan_id"),
            rule_id=_row_text(row, "rule_id"),
            rule_pack_id=_row_text(row, "rule_pack_id"),
            rule_version=_row_int(row, "rule_version"),
            language=SourceLanguage(_row_text(row, "language")),
            library=_row_text_or_none(row, "library"),
            symbol=_row_text(row, "symbol"),
            scope=_row_text_or_none(row, "scope"),
            algorithm=_row_text(row, "algorithm"),
            usage=UsageType(_row_text(row, "usage")),
            operation=OperationType(_row_text(row, "operation")),
            parameters=_load_parameters(_row_text(row, "parameters")),
            semantic_basis=_load_json_list(_row_text(row, "semantic_basis")),
            unknown_fields=_load_json_list(_row_text(row, "unknown_fields")),
            location={
                "path": _row_text(row, "path"),
                "line_start": _row_int(row, "line_start"),
                "line_end": line_end,
            },
            confidence_level=ConfidenceLevel(_row_text(row, "confidence_level")),
            finding_status=FindingStatus(_row_text(row, "finding_status")),
            review_status=ReviewStatus(_row_text(row, "review_status")),
            evidence_type=evidence_type,
            evidence_types=evidence_types,
            excerpt_digest=_row_text(row, "excerpt_digest"),
            excerpt_length=_row_int(row, "excerpt_length"),
            degraded=bool(_row_int(row, "degraded")),
            limitations=_load_json_list(_row_text(row, "limitations")),
        )


class AssetRepository:
    """Persistence and safe querying for normalized crypto assets."""

    _SORT_COLUMNS: ClassVar[dict[str, str]] = {
        "algorithm": "algorithm",
        "usage": "usage",
        "operation": "operation",
        "library": "library",
        "confidence": "confidence_level",
        "status": "finding_status",
        "review": "review_status",
        "findings": "finding_count",
        "path": "json_extract(source_locations, '$[0].path')",
        "last_seen": "last_seen_scan_id",
    }

    #: Public query parameter -> real column. This stays separate from the
    #: sort map: `confidence` is a valid API name but its column is
    #: `confidence_level`; interpolating the parameter name breaks the SQL.
    _FILTER_COLUMNS: ClassVar[dict[str, str]] = {
        "algorithm": "algorithm",
        "usage": "usage",
        "operation": "operation",
        "library": "library",
        "confidence": "confidence_level",
        "finding_status": "finding_status",
        "review_status": "review_status",
    }

    def __init__(self, db: Database) -> None:
        self._db = db

    def replace_project(self, project_id: str, aggregates: list[AssetAggregate]) -> int:
        """Rebuild one project atomically while preserving human review choices.

        Decisions are matched primarily by the deterministic asset id. When an
        identity-key upgrade changes that id, they are matched again through
        overlapping evidence rows, so a human accepted/rejected call survives
        the rebuild instead of silently reverting to unreviewed.
        """
        with self._db.transaction() as conn:
            previous = {
                _row_text(row, "asset_id"): _row_text(row, "review_status")
                for row in conn.execute(
                    "SELECT asset_id, review_status FROM crypto_assets WHERE project_id = ?",
                    (project_id,),
                ).fetchall()
            }
            previous_findings: dict[str, set[str]] = {}
            for row in conn.execute(
                "SELECT asset_id, finding_id FROM asset_findings WHERE project_id = ?",
                (project_id,),
            ).fetchall():
                previous_findings.setdefault(_row_text(row, "asset_id"), set()).add(
                    _row_text(row, "finding_id")
                )
            conn.execute("DELETE FROM asset_findings WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM crypto_assets WHERE project_id = ?", (project_id,))
            for aggregate in aggregates:
                asset = aggregate.asset
                decisions: set[str] = set()
                direct = previous.get(asset.asset_id)
                if direct in {ReviewStatus.ACCEPTED.value, ReviewStatus.REJECTED.value}:
                    decisions.add(direct)
                for old_asset_id, finding_ids in previous_findings.items():
                    if not finding_ids.intersection(aggregate.finding_ids):
                        continue
                    inherited = previous.get(old_asset_id)
                    if inherited in {ReviewStatus.ACCEPTED.value, ReviewStatus.REJECTED.value}:
                        decisions.add(inherited)
                if not asset.unknown_fields and len(decisions) == 1:
                    asset = asset.model_copy(
                        update={"review_status": ReviewStatus(next(iter(decisions)))}
                    )
                conn.execute(
                    "INSERT INTO crypto_assets (project_id, asset_id, algorithm, usage, operation, "
                    "library, parameters, source_locations, confidence_level, finding_status, "
                    "review_status, first_seen_scan_id, last_seen_scan_id, finding_count, "
                    "unknown_fields, limitations) VALUES ("
                    "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        project_id,
                        asset.asset_id,
                        asset.algorithm_id,
                        asset.usage_type.value,
                        asset.operation.value,
                        asset.library_id,
                        _json(asset.parameters),
                        _json(
                            [
                                location.model_dump(mode="json")
                                for location in asset.source_locations
                            ]
                        ),
                        asset.confidence_level.value,
                        asset.finding_status.value,
                        asset.review_status.value,
                        asset.first_seen_scan_id,
                        asset.last_seen_scan_id,
                        asset.finding_count,
                        _json(list(asset.unknown_fields)),
                        _json(list(asset.limitations)),
                    ),
                )
                conn.executemany(
                    "INSERT INTO asset_findings (project_id, asset_id, finding_id) "
                    "VALUES (?, ?, ?)",
                    [
                        (project_id, asset.asset_id, finding_id)
                        for finding_id in aggregate.finding_ids
                    ],
                )
        return len(aggregates)

    def for_project(self, project_id: str, *, current_only: bool = True) -> list[CryptoAsset]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT a.*, " + _CURRENT_ASSET_EXPR + " AS is_current "
                "FROM crypto_assets a WHERE a.project_id = ? "
                + ("AND " + _CURRENT_ASSET_EXPR + " = 1 " if current_only else "")
                + "ORDER BY a.algorithm, json_extract(a.source_locations, '$[0].path'), a.asset_id",
                (project_id,),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def count_for_project(self, project_id: str) -> int:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM crypto_assets WHERE project_id = ?", (project_id,)
            ).fetchone()
        return 0 if row is None else _row_int(row, "c")

    def get(self, asset_id: str) -> CryptoAsset:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT a.*, " + _CURRENT_ASSET_EXPR + " AS is_current "
                "FROM crypto_assets a WHERE a.asset_id = ?",
                (asset_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"asset {asset_id!r} not found")
        return self._to_model(row)

    def query(
        self,
        *,
        project_id: str | None = None,
        query: str | None = None,
        algorithm: str | None = None,
        usage: str | None = None,
        operation: str | None = None,
        library: str | None = None,
        confidence: str | None = None,
        finding_status: str | None = None,
        review_status: str | None = None,
        sort: str = "algorithm",
        order: str = "asc",
        limit: int = 50,
        offset: int = 0,
        current_only: bool = True,
    ) -> AssetListView:
        if sort not in self._SORT_COLUMNS:
            raise ConfigurationError(f"unsupported asset sort {sort!r}")
        direction = order.lower()
        if direction not in {"asc", "desc"}:
            raise ConfigurationError("asset order must be 'asc' or 'desc'")
        where, params = self._filters(
            project_id=project_id,
            query=query,
            algorithm=algorithm,
            usage=usage,
            operation=operation,
            library=library,
            confidence=confidence,
            finding_status=finding_status,
            review_status=review_status,
            current_only=current_only,
        )
        sort_column = self._SORT_COLUMNS[sort]
        # sort_column and direction are selected from the allowlist above; every
        # user-provided value remains a bound parameter.
        sql = (
            "SELECT a.*, " + _CURRENT_ASSET_EXPR + " AS is_current "
            f"FROM crypto_assets a {where} "
            f"ORDER BY {sort_column} {direction.upper()}, a.asset_id ASC LIMIT ? OFFSET ?"
        )
        page_params = [*params, limit, offset]
        with self._db.connect() as conn:
            rows = conn.execute(sql, page_params).fetchall()
            matched_row = conn.execute(
                "SELECT COUNT(*) AS c FROM crypto_assets a " + where,  # noqa: S608
                params,
            ).fetchone()
        matched = 0 if matched_row is None else _row_int(matched_row, "c")
        summary = self.summary(project_id)
        return AssetListView(
            project_id=project_id,
            items=[self._to_model(row) for row in rows],
            total=int(summary["total"]),
            matched=matched,
            limit=limit,
            offset=offset,
            summary=summary,
        )

    def summary(self, project_id: str | None = None) -> dict[str, Any]:
        project_clause = "a.project_id = ?" if project_id is not None else "1 = 1"
        params = (project_id,) if project_id is not None else ()
        result: dict[str, Any] = {"project_id": project_id}
        current_filter = f"({_CURRENT_ASSET_EXPR}) = 1"
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS historical_total, "  # noqa: S608
                f"COALESCE(SUM(CASE WHEN {current_filter} THEN 1 ELSE 0 END), 0) AS current_total, "
                "COALESCE(SUM(CASE WHEN "
                f"({current_filter}) AND a.review_status = 'needs_review' THEN 1 ELSE 0 END), 0) "
                "AS needs_review, "
                "COALESCE(SUM(CASE WHEN "
                f"({current_filter}) AND a.review_status = 'unreviewed' THEN 1 ELSE 0 END), 0) "
                "AS unreviewed "
                f"FROM crypto_assets a WHERE {project_clause}",
                params,
            ).fetchone()
            historical = 0 if row is None else _row_int(row, "historical_total")
            current = 0 if row is None else _row_int(row, "current_total")
            result["total"] = current
            result["current_total"] = current
            result["historical_total"] = historical
            result["stale_total"] = historical - current
            result["needs_review"] = 0 if row is None else _row_int(row, "needs_review")
            result["unreviewed"] = 0 if row is None else _row_int(row, "unreviewed")
            for key, column in (
                ("by_algorithm", "a.algorithm"),
                ("by_usage", "a.usage"),
                ("by_operation", "a.operation"),
                ("by_confidence", "a.confidence_level"),
                ("by_finding_status", "a.finding_status"),
                ("by_review_status", "a.review_status"),
            ):
                rows = conn.execute(
                    f"SELECT {column} AS name, COUNT(*) AS c FROM crypto_assets a "  # noqa: S608
                    f"WHERE {project_clause} AND {current_filter} "
                    f"GROUP BY {column} ORDER BY c DESC, name ASC",
                    params,
                ).fetchall()
                result[key] = {_row_text(row, "name"): _row_int(row, "c") for row in rows}
            rows = conn.execute(
                "SELECT COALESCE(a.library, '(unresolved)') AS name, COUNT(*) AS c "  # noqa: S608
                f"FROM crypto_assets a WHERE {project_clause} AND {current_filter} "
                "GROUP BY COALESCE(a.library, '(unresolved)') ORDER BY c DESC, name ASC",
                params,
            ).fetchall()
            result["by_library"] = {_row_text(row, "name"): _row_int(row, "c") for row in rows}
        return result

    def update_review(self, asset_ids: list[str], review: ReviewStatus) -> list[CryptoAsset]:
        if not asset_ids:
            raise ConfigurationError("at least one asset_id is required")
        unique_ids = list(dict.fromkeys(asset_ids))
        assets = [self.get(asset_id) for asset_id in unique_ids]
        blocked = [asset.asset_id for asset in assets if asset.unknown_fields]
        if blocked and review in {ReviewStatus.ACCEPTED, ReviewStatus.UNREVIEWED}:
            raise ConflictError(
                "assets with unknown semantic fields must remain needs_review or be rejected: "
                + ", ".join(blocked)
            )
        with self._db.transaction() as conn:
            conn.executemany(
                "UPDATE crypto_assets SET review_status = ? WHERE asset_id = ?",
                [(review.value, asset_id) for asset_id in unique_ids],
            )
        return [self.get(asset_id) for asset_id in unique_ids]

    @classmethod
    def _filters(cls, **filters: str | bool | None) -> tuple[str, list[Any]]:
        where = "WHERE 1 = 1"
        params: list[Any] = []
        query = filters.pop("query", None)
        project_id = filters.pop("project_id", None)
        current_only = bool(filters.pop("current_only", False))
        if project_id is not None:
            where += " AND a.project_id = ?"
            params.append(project_id)
        for key, value in filters.items():
            if value is None:
                continue
            column = cls._FILTER_COLUMNS.get(key)
            if column is None:
                raise ConfigurationError(f"unsupported asset filter {key!r}")
            where += f" AND a.{column} = ?"
            params.append(value)
        if current_only:
            where += f" AND ({_CURRENT_ASSET_EXPR}) = 1"
        if query:
            escaped = str(query).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            where += (
                " AND (a.algorithm LIKE ? ESCAPE '\\' OR a.operation LIKE ? ESCAPE '\\' "
                "OR COALESCE(a.library, '') LIKE ? ESCAPE '\\' "
                "OR a.source_locations LIKE ? ESCAPE '\\' OR a.asset_id LIKE ? ESCAPE '\\')"
            )
            params.extend([pattern] * 5)
        return where, params

    @staticmethod
    def _to_model(row: sqlite3.Row) -> CryptoAsset:
        locations = tuple(
            SourceLocation.model_validate(item)
            for item in json.loads(_row_text(row, "source_locations"))
        )
        has_current = "is_current" in tuple(row.keys())
        is_current = bool(_row_int(row, "is_current")) if has_current else True
        return CryptoAsset(
            project_id=_row_text(row, "project_id"),
            asset_id=_row_text(row, "asset_id"),
            algorithm_id=_row_text(row, "algorithm"),
            usage_type=UsageType(_row_text(row, "usage")),
            operation=OperationType(_row_text(row, "operation")),
            parameters=json.loads(_row_text(row, "parameters")),
            library_id=_row_text_or_none(row, "library"),
            source_locations=locations,
            confidence_level=ConfidenceLevel(_row_text(row, "confidence_level")),
            finding_status=FindingStatus(_row_text(row, "finding_status")),
            review_status=ReviewStatus(_row_text(row, "review_status")),
            first_seen_scan_id=_row_text(row, "first_seen_scan_id"),
            last_seen_scan_id=_row_text(row, "last_seen_scan_id"),
            finding_count=_row_int(row, "finding_count"),
            unknown_fields=_load_json_list(_row_text(row, "unknown_fields")),
            limitations=_load_json_list(_row_text(row, "limitations")),
            is_current=is_current,
        )


class GraphRepository:
    """Project-scoped Crypto Asset Graph storage.

    The graph is rebuilt from a scan, but stored incrementally: stable node and
    edge ids are upserted, rows absent from the newest build are removed, and
    ``first_seen_scan_id`` is preserved. That keeps one project-level graph
    current without pretending every scan has an independent copy.
    """

    def __init__(self, db: Database) -> None:
        self._db = db

    def save(
        self,
        *,
        project_id: str,
        scan_id: str,
        nodes: list[GraphNode],
        edges: list[GraphEdge],
        built_at: datetime,
        warnings: tuple[str, ...] = (),
        errors: tuple[str, ...] = (),
        truncated: bool = False,
        dependency_count: int = 0,
        direct_dependencies: int = 0,
        transitive_dependencies: int = 0,
    ) -> StoredGraphBuild:
        node_ids = {node.node_id for node in nodes}
        if len(node_ids) != len(nodes):
            raise ConflictError("graph build contains duplicate node ids")
        edge_ids = {edge.edge_id for edge in edges}
        if len(edge_ids) != len(edges):
            raise ConflictError("graph build contains duplicate edge ids")
        for edge in edges:
            if edge.source_id not in node_ids or edge.target_id not in node_ids:
                raise ConflictError(
                    f"graph edge {edge.edge_id!r} references a node missing from the build"
                )

        with self._db.transaction() as conn:
            existing_edges = {
                _row_text(row, "edge_id")
                for row in conn.execute(
                    "SELECT edge_id FROM graph_edges WHERE project_id = ?", (project_id,)
                ).fetchall()
            }
            for stale in existing_edges - edge_ids:
                conn.execute(
                    "DELETE FROM graph_edges WHERE project_id = ? AND edge_id = ?",
                    (project_id, stale),
                )

            existing_nodes = {
                _row_text(row, "node_id")
                for row in conn.execute(
                    "SELECT node_id FROM graph_nodes WHERE project_id = ?", (project_id,)
                ).fetchall()
            }
            for stale in existing_nodes - node_ids:
                conn.execute(
                    "DELETE FROM graph_nodes WHERE project_id = ? AND node_id = ?",
                    (project_id, stale),
                )

            conn.executemany(
                "INSERT INTO graph_nodes (project_id, node_id, kind, key, label, properties, "
                "first_seen_scan_id, last_seen_scan_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, node_id) DO UPDATE SET kind = excluded.kind, "
                "key = excluded.key, label = excluded.label, properties = excluded.properties, "
                "last_seen_scan_id = excluded.last_seen_scan_id",
                [
                    (
                        project_id,
                        node.node_id,
                        node.kind.value,
                        node.key,
                        node.label,
                        _json(node.properties),
                        node.first_seen_scan_id,
                        node.last_seen_scan_id,
                    )
                    for node in nodes
                ],
            )
            conn.executemany(
                "INSERT INTO graph_edges (project_id, edge_id, source_id, target_id, relation, "
                "evidence_type, source_uri, path, line_start, line_end, rule_id, limitations, "
                "properties, first_seen_scan_id, last_seen_scan_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, edge_id) DO UPDATE SET relation = excluded.relation, "
                "evidence_type = excluded.evidence_type, source_uri = excluded.source_uri, "
                "path = excluded.path, line_start = excluded.line_start, "
                "line_end = excluded.line_end, rule_id = excluded.rule_id, "
                "limitations = excluded.limitations, properties = excluded.properties, "
                "last_seen_scan_id = excluded.last_seen_scan_id",
                [
                    (
                        project_id,
                        edge.edge_id,
                        edge.source_id,
                        edge.target_id,
                        edge.relation.value,
                        edge.evidence_type.value,
                        edge.source_uri,
                        None if edge.location is None else edge.location.path,
                        None if edge.location is None else edge.location.line_start,
                        None if edge.location is None else edge.location.line_end,
                        edge.rule_id,
                        _json(list(edge.limitations)),
                        _json(edge.properties),
                        edge.first_seen_scan_id,
                        edge.last_seen_scan_id,
                    )
                    for edge in edges
                ],
            )
            conn.execute(
                "INSERT OR REPLACE INTO graph_builds (scan_id, project_id, built_at, node_count, "
                "edge_count, dependency_count, direct_dependencies, transitive_dependencies, "
                "truncated, warnings, errors) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    scan_id,
                    project_id,
                    _iso(built_at),
                    len(nodes),
                    len(edges),
                    dependency_count,
                    direct_dependencies,
                    transitive_dependencies,
                    1 if truncated else 0,
                    _json(list(warnings)),
                    _json(list(errors)),
                ),
            )

        return StoredGraphBuild(
            scan_id=scan_id,
            project_id=project_id,
            built_at=built_at,
            node_count=len(nodes),
            edge_count=len(edges),
            dependency_count=dependency_count,
            direct_dependencies=direct_dependencies,
            transitive_dependencies=transitive_dependencies,
            truncated=truncated,
            warnings=warnings,
            errors=errors,
        )

    def latest_build(self, project_id: str) -> StoredGraphBuild | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM graph_builds WHERE project_id = ? "
                "ORDER BY built_at DESC, rowid DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return None if row is None else self._to_build(row)

    def build_for_scan(self, scan_id: str) -> StoredGraphBuild | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM graph_builds WHERE scan_id = ?", (scan_id,)
            ).fetchone()
        return None if row is None else self._to_build(row)

    def counts(self, project_id: str) -> dict[str, Any]:
        with self._db.connect() as conn:
            node_row = conn.execute(
                "SELECT COUNT(*) AS c FROM graph_nodes WHERE project_id = ?", (project_id,)
            ).fetchone()
            edge_row = conn.execute(
                "SELECT COUNT(*) AS c FROM graph_edges WHERE project_id = ?", (project_id,)
            ).fetchone()
            by_kind = conn.execute(
                "SELECT kind, COUNT(*) AS c FROM graph_nodes WHERE project_id = ? "
                "GROUP BY kind ORDER BY kind",
                (project_id,),
            ).fetchall()
            by_relation = conn.execute(
                "SELECT relation, COUNT(*) AS c FROM graph_edges WHERE project_id = ? "
                "GROUP BY relation ORDER BY relation",
                (project_id,),
            ).fetchall()
        return {
            "nodes": _row_int(node_row, "c") if node_row is not None else 0,
            "edges": _row_int(edge_row, "c") if edge_row is not None else 0,
            "by_kind": {_row_text(row, "kind"): _row_int(row, "c") for row in by_kind},
            "by_relation": {_row_text(row, "relation"): _row_int(row, "c") for row in by_relation},
        }

    def get(
        self,
        project_id: str,
        *,
        node_limit: int = 500,
        edge_limit: int = 1000,
        kind: GraphNodeKind | None = None,
        relation: GraphRelation | None = None,
    ) -> GraphView:
        if node_limit < 1 or edge_limit < 1:
            raise ValueError("graph page limits must be positive")

        node_where = "project_id = ?"
        node_params: list[Any] = [project_id]
        if kind is not None:
            node_where += " AND kind = ?"
            node_params.append(kind.value)
        edge_where = "project_id = ?"
        edge_params: list[Any] = [project_id]
        if relation is not None:
            edge_where += " AND relation = ?"
            edge_params.append(relation.value)

        with self._db.connect() as conn:
            node_rows = conn.execute(
                f"SELECT * FROM graph_nodes WHERE {node_where} "  # noqa: S608
                "ORDER BY kind ASC, label ASC, node_id ASC LIMIT ?",
                [*node_params, node_limit + 1],
            ).fetchall()
            edge_rows = conn.execute(
                f"SELECT * FROM graph_edges WHERE {edge_where} "  # noqa: S608
                "ORDER BY relation ASC, source_uri ASC, line_start ASC, edge_id ASC LIMIT ?",
                [*edge_params, edge_limit + 1],
            ).fetchall()
            matched_nodes = conn.execute(
                f"SELECT COUNT(*) AS c FROM graph_nodes WHERE {node_where}",  # noqa: S608
                node_params,
            ).fetchone()
            matched_edges = conn.execute(
                f"SELECT COUNT(*) AS c FROM graph_edges WHERE {edge_where}",  # noqa: S608
                edge_params,
            ).fetchone()
            matched_by_kind_rows = conn.execute(
                f"SELECT kind, COUNT(*) AS c FROM graph_nodes WHERE {node_where} "  # noqa: S608
                "GROUP BY kind ORDER BY kind",
                node_params,
            ).fetchall()
            matched_by_relation_rows = conn.execute(
                f"SELECT relation, COUNT(*) AS c FROM graph_edges WHERE {edge_where} "  # noqa: S608
                "GROUP BY relation ORDER BY relation",
                edge_params,
            ).fetchall()

        totals = self.counts(project_id)
        build = self.latest_build(project_id)
        truncated = len(node_rows) > node_limit or len(edge_rows) > edge_limit
        return GraphView(
            project_id=project_id,
            build=build,
            nodes=[self._to_node(row) for row in node_rows[:node_limit]],
            edges=[self._to_edge(row) for row in edge_rows[:edge_limit]],
            node_count=totals["nodes"],
            edge_count=totals["edges"],
            matched_nodes=_row_int(matched_nodes, "c") if matched_nodes is not None else 0,
            matched_edges=_row_int(matched_edges, "c") if matched_edges is not None else 0,
            by_kind={_row_text(row, "kind"): _row_int(row, "c") for row in matched_by_kind_rows},
            by_relation={
                _row_text(row, "relation"): _row_int(row, "c") for row in matched_by_relation_rows
            },
            truncated=truncated,
        )

    def trace(
        self,
        project_id: str,
        focus_node_id: str,
        *,
        depth: int = 3,
        node_limit: int = 500,
        edge_limit: int = 1000,
    ) -> GraphView:
        """Return the undirected, depth-bounded neighborhood of one node.

        Evidence edges point from the caller to the called object
        (``api -> algorithm``) and from the contained object to its container
        (``module -> file``), so a *directed* walk would never reach the source
        file from an algorithm. The traversal ignores direction but keeps only
        edges whose two endpoints were reached, which makes the result an
        induced subgraph rather than an unconnected page of rows.
        """
        if depth < 1:
            raise ValueError("graph trace depth must be positive")
        if node_limit < 1 or edge_limit < 1:
            raise ValueError("graph page limits must be positive")

        base = self.get(
            project_id,
            node_limit=_GRAPH_MAX_NODES + 1,
            edge_limit=_GRAPH_MAX_EDGES + 1,
        )
        node_by_id = {node.node_id: node for node in base.nodes}
        if focus_node_id not in node_by_id:
            raise NotFoundError(f"graph node {focus_node_id!r} does not exist in {project_id}")

        adjacency: dict[str, set[str]] = {}
        for edge in base.edges:
            adjacency.setdefault(edge.source_id, set()).add(edge.target_id)
            adjacency.setdefault(edge.target_id, set()).add(edge.source_id)

        selected = {focus_node_id}
        frontier = {focus_node_id}
        for _ in range(depth):
            next_frontier: set[str] = set()
            for node_id in frontier:
                next_frontier.update(adjacency.get(node_id, set()) - selected)
            if not next_frontier:
                break
            selected.update(next_frontier)
            frontier = next_frontier

        selected_nodes = [node for node in base.nodes if node.node_id in selected]
        selected_edges = [
            edge for edge in base.edges if edge.source_id in selected and edge.target_id in selected
        ]
        truncated = (
            base.truncated or len(selected_nodes) > node_limit or len(selected_edges) > edge_limit
        )
        page_nodes = selected_nodes[:node_limit]
        page_edges = selected_edges[:edge_limit]
        return GraphView(
            project_id=project_id,
            build=base.build,
            nodes=page_nodes,
            edges=page_edges,
            node_count=base.node_count,
            edge_count=base.edge_count,
            matched_nodes=len(selected_nodes),
            matched_edges=len(selected_edges),
            by_kind=_count_by_kind(page_nodes),
            by_relation=_count_by_relation(page_edges),
            truncated=truncated,
            focus_node_id=focus_node_id,
            depth=depth,
        )

    def impact(
        self,
        project_id: str,
        focus_node_id: str,
        *,
        direction: str = "both",
        depth: int = 3,
        node_limit: int = 500,
        edge_limit: int = 1000,
    ) -> GraphImpactView:
        """Traverse only proven ``calls_function`` edges, never ambiguities."""
        if direction not in {"callers", "callees", "both"}:
            raise ValueError("impact direction must be callers, callees or both")
        if depth < 1 or depth > 8:
            raise ValueError("impact depth must be between 1 and 8")
        if node_limit < 1 or edge_limit < 1:
            raise ValueError("impact limits must be positive")

        base = self.get(
            project_id,
            node_limit=_GRAPH_MAX_NODES + 1,
            edge_limit=_GRAPH_MAX_EDGES + 1,
        )
        node_by_id = {node.node_id: node for node in base.nodes}
        focus = node_by_id.get(focus_node_id)
        if focus is None:
            raise NotFoundError(f"graph node {focus_node_id!r} does not exist in {project_id}")
        if focus.kind is not GraphNodeKind.FUNCTION:
            raise ValueError("impact analysis requires a function node")

        incoming: dict[str, set[str]] = {}
        outgoing: dict[str, set[str]] = {}
        for edge in base.edges:
            if edge.relation is not GraphRelation.CALLS_FUNCTION:
                continue
            if direction in {"callers", "both"}:
                incoming.setdefault(edge.target_id, set()).add(edge.source_id)
            if direction in {"callees", "both"}:
                outgoing.setdefault(edge.source_id, set()).add(edge.target_id)

        selected = {focus_node_id}
        frontier = {focus_node_id}
        actual_depth = 0
        truncated = False
        for level in range(1, depth + 1):
            next_frontier: set[str] = set()
            for node_id in sorted(frontier):
                if direction in {"callers", "both"}:
                    next_frontier.update(incoming.get(node_id, set()))
                if direction in {"callees", "both"}:
                    next_frontier.update(outgoing.get(node_id, set()))
            next_frontier -= selected
            if not next_frontier:
                break
            remaining = node_limit - len(selected)
            if len(next_frontier) > remaining:
                truncated = True
            selected.update(sorted(next_frontier)[: max(0, remaining)])
            frontier = next_frontier
            actual_depth = level
            if truncated:
                break

        selected_functions = {
            node_id for node_id in selected if node_by_id[node_id].kind is GraphNodeKind.FUNCTION
        }
        asset_edges = [
            edge
            for edge in base.edges
            if edge.relation is GraphRelation.USES_ASSET and edge.source_id in selected_functions
        ]
        for edge in asset_edges:
            if edge.target_id not in selected and len(selected) < node_limit:
                selected.add(edge.target_id)
            elif edge.target_id not in selected:
                truncated = True

        call_edges = [
            edge
            for edge in base.edges
            if edge.relation is GraphRelation.CALLS_FUNCTION
            and edge.source_id in selected
            and edge.target_id in selected
        ]
        kept_edges = [*call_edges, *asset_edges]
        if len(kept_edges) > edge_limit:
            kept_edges = kept_edges[:edge_limit]
            truncated = True
        selected_nodes = [
            node_by_id[node_id] for node_id in sorted(selected) if node_id in node_by_id
        ][:node_limit]
        if len(selected_nodes) < len(selected):
            truncated = True

        project_node = next(
            (node for node in base.nodes if node.kind is GraphNodeKind.PROJECT), None
        )
        properties = {} if project_node is None else project_node.properties
        # Prefer per-function counts so the impact panel reports uncertainty
        # inside the selected neighbourhood, not the whole repository. Older
        # graphs without per-function counters fall back to the project node.
        function_properties = [node_by_id[node_id].properties for node_id in selected_functions]
        if any("call_sites_unresolved" in item for item in function_properties):
            unresolved = sum(
                int(item.get("call_sites_unresolved", 0) or 0) for item in function_properties
            )
            ambiguous = sum(
                int(item.get("call_sites_ambiguous", 0) or 0) for item in function_properties
            )
        else:
            unresolved = int(properties.get("call_sites_unresolved", 0) or 0)
            ambiguous = int(properties.get("call_sites_ambiguous", 0) or 0)
        return GraphImpactView(
            project_id=project_id,
            focus_node_id=focus_node_id,
            direction=direction,
            requested_depth=depth,
            actual_depth=actual_depth,
            nodes=selected_nodes,
            edges=kept_edges,
            node_count=len(selected_nodes),
            edge_count=len(kept_edges),
            truncated=truncated or base.truncated,
            unresolved_call_sites=unresolved,
            ambiguous_call_sites=ambiguous,
        )

    def delete_for_project(self, project_id: str) -> int:
        """Delete every stored graph row that belongs to one project."""
        with self._db.transaction() as conn:
            removed = conn.execute(
                "DELETE FROM graph_edges WHERE project_id = ?", (project_id,)
            ).rowcount
            conn.execute("DELETE FROM graph_nodes WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM graph_builds WHERE project_id = ?", (project_id,))
        return int(removed)

    @staticmethod
    def _to_build(row: sqlite3.Row) -> StoredGraphBuild:
        return StoredGraphBuild(
            scan_id=_row_text(row, "scan_id"),
            project_id=_row_text(row, "project_id"),
            built_at=_parse_dt(_row_text(row, "built_at")),
            node_count=_row_int(row, "node_count"),
            edge_count=_row_int(row, "edge_count"),
            dependency_count=_row_int(row, "dependency_count"),
            direct_dependencies=_row_int(row, "direct_dependencies"),
            transitive_dependencies=_row_int(row, "transitive_dependencies"),
            truncated=bool(_row_int(row, "truncated")),
            warnings=_load_json_list(_row_text(row, "warnings")),
            errors=_load_json_list(_row_text(row, "errors")),
        )

    @staticmethod
    def _to_node(row: sqlite3.Row) -> GraphNode:
        properties = json.loads(_row_text(row, "properties"))
        return GraphNode(
            node_id=_row_text(row, "node_id"),
            project_id=_row_text(row, "project_id"),
            kind=GraphNodeKind(_row_text(row, "kind")),
            key=_row_text(row, "key"),
            label=_row_text(row, "label"),
            properties=properties,
            first_seen_scan_id=_row_text(row, "first_seen_scan_id"),
            last_seen_scan_id=_row_text(row, "last_seen_scan_id"),
        )

    @staticmethod
    def _to_edge(row: sqlite3.Row) -> GraphEdge:
        path = _row_text_or_none(row, "path")
        line_start = _row_int_or_none(row, "line_start")
        location = (
            None
            if path is None or line_start is None
            else SourceLocation(
                path=path,
                line_start=line_start,
                line_end=_row_int_or_none(row, "line_end"),
            )
        )
        return GraphEdge(
            edge_id=_row_text(row, "edge_id"),
            project_id=_row_text(row, "project_id"),
            source_id=_row_text(row, "source_id"),
            target_id=_row_text(row, "target_id"),
            relation=GraphRelation(_row_text(row, "relation")),
            evidence_type=EvidenceType(_row_text(row, "evidence_type")),
            source_uri=_row_text(row, "source_uri"),
            location=location,
            rule_id=_row_text_or_none(row, "rule_id"),
            limitations=_load_json_list(_row_text(row, "limitations")),
            properties=json.loads(_row_text(row, "properties")),
            first_seen_scan_id=_row_text(row, "first_seen_scan_id"),
            last_seen_scan_id=_row_text(row, "last_seen_scan_id"),
        )


class SettingsRepository:
    """Key/value settings with a closed set of accepted keys."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def all(self) -> dict[str, Any]:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        stored = {_row_text(row, "key"): json.loads(_row_text(row, "value")) for row in rows}
        return {**DEFAULT_SETTINGS, **stored}

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULT_SETTINGS:
            raise ConflictError(f"unknown setting {key!r}")
        _validate_setting(key, value)
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (key, _json(value), _iso(datetime.now(UTC))),
            )


@dataclass(frozen=True, slots=True)
class StoredMigrationPlanMetadata:
    """Lightweight plan listing without re-parsing a potentially large DAG."""

    project_id: str
    plan_version: int
    plan_id: str
    profile: str
    input_digest: str
    generated_at: datetime
    summary: dict[str, Any]


class MigrationPlanRepository:
    """Immutable plan snapshots and mutable human decisions."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, plan: MigrationPlan) -> MigrationPlan:
        snapshot = plan.model_copy(update={"decisions": ()})
        try:
            with self._db.transaction() as conn:
                conn.execute(
                    "INSERT INTO migration_plans (project_id, plan_version, plan_id, "
                    "profile, input_digest, generated_at, summary, snapshot) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        plan.project_id,
                        plan.plan_version,
                        plan.plan_id,
                        str(plan.profile),
                        plan.input_digest,
                        _iso(plan.generated_at),
                        _json(plan.summary.model_dump(mode="json")),
                        _json(snapshot.model_dump(mode="json")),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"migration plan {plan.plan_version} already exists for project {plan.project_id!r}"
            ) from exc
        return snapshot

    def get(self, project_id: str, plan_version: int) -> MigrationPlan:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT snapshot FROM migration_plans WHERE project_id = ? AND plan_version = ?",
                (project_id, plan_version),
            ).fetchone()
        if row is None:
            raise NotFoundError(
                f"migration plan {plan_version} not found for project {project_id!r}"
            )
        try:
            return MigrationPlan.model_validate(json.loads(_row_text(row, "snapshot")))
        except ValidationError as exc:
            raise StorageError(
                f"stored migration plan {project_id}/{plan_version} is invalid: {exc}"
            ) from exc

    def find(self, project_id: str, plan_version: int) -> MigrationPlan | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT snapshot FROM migration_plans WHERE project_id = ? AND plan_version = ?",
                (project_id, plan_version),
            ).fetchone()
        if row is None:
            return None
        try:
            return MigrationPlan.model_validate(json.loads(_row_text(row, "snapshot")))
        except ValidationError as exc:
            raise StorageError(
                f"stored migration plan {project_id}/{plan_version} is invalid: {exc}"
            ) from exc

    def list_for_project(self, project_id: str) -> tuple[StoredMigrationPlanMetadata, ...]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM migration_plans WHERE project_id = ? ORDER BY plan_version DESC",
                (project_id,),
            ).fetchall()
        return tuple(
            StoredMigrationPlanMetadata(
                project_id=_row_text(row, "project_id"),
                plan_version=_row_int(row, "plan_version"),
                plan_id=_row_text(row, "plan_id"),
                profile=_row_text(row, "profile"),
                input_digest=_row_text(row, "input_digest"),
                generated_at=_parse_dt(_row_text(row, "generated_at")),
                summary=json.loads(_row_text(row, "summary")),
            )
            for row in rows
        )

    def decisions(self, project_id: str, plan_version: int) -> tuple[PlanDecision, ...]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM migration_plan_decisions "
                "WHERE project_id = ? AND plan_version = ? ORDER BY task_id",
                (project_id, plan_version),
            ).fetchall()
        return tuple(self._to_decision(row) for row in rows)

    def decision(self, project_id: str, plan_version: int, task_id: str) -> PlanDecision | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM migration_plan_decisions "
                "WHERE project_id = ? AND plan_version = ? AND task_id = ?",
                (project_id, plan_version, task_id),
            ).fetchone()
        return None if row is None else self._to_decision(row)

    _DECISION_UPSERT_SQL = (
        "INSERT INTO migration_plan_decisions (project_id, plan_version, plan_id, "
        "task_id, decision_id, decision, reason, owner, status, decided_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(project_id, plan_version, task_id) DO UPDATE SET "
        "plan_id = excluded.plan_id, decision_id = excluded.decision_id, "
        "decision = excluded.decision, reason = excluded.reason, "
        "owner = excluded.owner, status = excluded.status, "
        "decided_at = excluded.decided_at, updated_at = excluded.updated_at"
    )

    @staticmethod
    def _decision_values(decision: PlanDecision) -> tuple[object, ...]:
        return (
            decision.project_id,
            decision.plan_version,
            decision.plan_id,
            decision.task_id,
            decision.decision_id,
            decision.decision.value,
            decision.reason,
            decision.owner,
            decision.status.value,
            _iso(decision.decided_at),
            _iso(decision.updated_at),
        )

    def upsert_decision(self, decision: PlanDecision) -> PlanDecision:
        with self._db.transaction() as conn:
            conn.execute(self._DECISION_UPSERT_SQL, self._decision_values(decision))
        return decision

    def upsert_decisions(self, decisions: tuple[PlanDecision, ...]) -> int:
        """Write several decisions in one transaction; returns the number written."""
        if not decisions:
            return 0
        with self._db.transaction() as conn:
            conn.executemany(
                self._DECISION_UPSERT_SQL,
                [self._decision_values(item) for item in decisions],
            )
        return len(decisions)

    @staticmethod
    def _to_decision(row: sqlite3.Row) -> PlanDecision:
        return PlanDecision(
            decision_id=_row_text(row, "decision_id"),
            project_id=_row_text(row, "project_id"),
            plan_id=_row_text(row, "plan_id"),
            plan_version=_row_int(row, "plan_version"),
            task_id=_row_text(row, "task_id"),
            decision=_row_text(row, "decision"),
            reason=_row_text(row, "reason"),
            owner=_row_text(row, "owner"),
            status=_row_text(row, "status"),
            decided_at=_parse_dt(_row_text(row, "decided_at")),
            updated_at=_parse_dt(_row_text(row, "updated_at")),
        )

    def closures(self, project_id: str, plan_version: int) -> tuple[BlockerClosure, ...]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM migration_blocker_closures "
                "WHERE project_id = ? AND plan_version = ? ORDER BY task_id, blocker_id",
                (project_id, plan_version),
            ).fetchall()
        return tuple(self._to_closure(row) for row in rows)

    def closure(
        self, project_id: str, plan_version: int, task_id: str, blocker_id: str
    ) -> BlockerClosure | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM migration_blocker_closures "
                "WHERE project_id = ? AND plan_version = ? AND task_id = ? AND blocker_id = ?",
                (project_id, plan_version, task_id, blocker_id),
            ).fetchone()
        return None if row is None else self._to_closure(row)

    def upsert_closure(self, closure: BlockerClosure) -> BlockerClosure:
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO migration_blocker_closures (project_id, plan_version, plan_id, "
                "task_id, blocker_id, closure_id, resolved_by, run_id, run_digest, run_status, "
                "note, owner, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, plan_version, task_id, blocker_id) DO UPDATE SET "
                "plan_id = excluded.plan_id, closure_id = excluded.closure_id, "
                "resolved_by = excluded.resolved_by, run_id = excluded.run_id, "
                "run_digest = excluded.run_digest, run_status = excluded.run_status, "
                "note = excluded.note, owner = excluded.owner, "
                "created_at = excluded.created_at, updated_at = excluded.updated_at",
                (
                    closure.project_id,
                    closure.plan_version,
                    closure.plan_id,
                    closure.task_id,
                    closure.blocker_id,
                    closure.closure_id,
                    closure.resolved_by.value,
                    closure.run_id,
                    closure.run_digest,
                    closure.run_status,
                    closure.note,
                    closure.owner,
                    _iso(closure.created_at),
                    _iso(closure.updated_at),
                ),
            )
        return closure

    def delete_closure(
        self, project_id: str, plan_version: int, task_id: str, blocker_id: str
    ) -> bool:
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM migration_blocker_closures "
                "WHERE project_id = ? AND plan_version = ? AND task_id = ? AND blocker_id = ?",
                (project_id, plan_version, task_id, blocker_id),
            )
        return cursor.rowcount > 0

    @staticmethod
    def _to_closure(row: sqlite3.Row) -> BlockerClosure:
        return BlockerClosure(
            closure_id=_row_text(row, "closure_id"),
            project_id=_row_text(row, "project_id"),
            plan_id=_row_text(row, "plan_id"),
            plan_version=_row_int(row, "plan_version"),
            task_id=_row_text(row, "task_id"),
            blocker_id=_row_text(row, "blocker_id"),
            resolved_by=_row_text(row, "resolved_by"),
            run_id=_row_text(row, "run_id") if row["run_id"] is not None else None,
            run_digest=_row_text(row, "run_digest") if row["run_digest"] is not None else None,
            run_status=_row_text(row, "run_status") if row["run_status"] is not None else None,
            note=_row_text(row, "note"),
            owner=_row_text(row, "owner"),
            created_at=_parse_dt(_row_text(row, "created_at")),
            updated_at=_parse_dt(_row_text(row, "updated_at")),
        )


class ValidationRunRepository:
    """Append/update validation evidence scoped to a stored migration plan."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, run: ValidationRunRecord) -> ValidationRunRecord:
        try:
            with self._db.transaction() as conn:
                conn.execute(
                    "INSERT INTO validation_runs (run_id, project_id, plan_id, "
                    "plan_version, task_id, validation_task_id, template_id, test_type, "
                    "adapter_id, status, evidence_status, started_at, finished_at, "
                    "log_digest, snapshot) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        run.run_id,
                        run.project_id,
                        run.plan_id,
                        run.plan_version,
                        run.task_id,
                        run.validation_task_id,
                        run.template_id,
                        str(run.test_type),
                        str(run.adapter_id),
                        str(run.status),
                        str(run.evidence_status),
                        _iso(run.started_at),
                        None if run.finished_at is None else _iso(run.finished_at),
                        run.log_digest,
                        _json(run.model_dump(mode="json")),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"validation run {run.run_id!r} already exists") from exc
        return run

    def update(self, run: ValidationRunRecord) -> ValidationRunRecord:
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE validation_runs SET status = ?, evidence_status = ?, "
                "finished_at = ?, log_digest = ?, snapshot = ? WHERE run_id = ?",
                (
                    str(run.status),
                    str(run.evidence_status),
                    None if run.finished_at is None else _iso(run.finished_at),
                    run.log_digest,
                    _json(run.model_dump(mode="json")),
                    run.run_id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"validation run {run.run_id!r} does not exist")
        return run

    def get(self, run_id: str) -> ValidationRunRecord:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT snapshot FROM validation_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"validation run {run_id!r} not found")
        return self._decode(row)

    def runs_for_plan(self, project_id: str, plan_version: int) -> tuple[ValidationRunRecord, ...]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT snapshot FROM validation_runs "
                "WHERE project_id = ? AND plan_version = ? "
                "ORDER BY started_at ASC, run_id ASC",
                (project_id, plan_version),
            ).fetchall()
        return tuple(self._decode(row) for row in rows)

    def runs_for_task(
        self, project_id: str, plan_version: int, task_id: str
    ) -> tuple[ValidationRunRecord, ...]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT snapshot FROM validation_runs "
                "WHERE project_id = ? AND plan_version = ? AND task_id = ? "
                "ORDER BY started_at ASC, run_id ASC",
                (project_id, plan_version, task_id),
            ).fetchall()
        return tuple(self._decode(row) for row in rows)

    def latest_for_task(
        self, project_id: str, plan_version: int, task_id: str
    ) -> ValidationRunRecord | None:
        runs = self.runs_for_task(project_id, plan_version, task_id)
        return runs[-1] if runs else None

    @staticmethod
    def _decode(row: sqlite3.Row) -> ValidationRunRecord:
        try:
            return ValidationRunRecord.model_validate(json.loads(_row_text(row, "snapshot")))
        except ValidationError as exc:
            raise StorageError(f"stored validation run is invalid: {exc}") from exc
