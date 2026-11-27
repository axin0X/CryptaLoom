"""Versioned SQLite migrations.

Migrations are Python data rather than ``.sql`` files on purpose: a wheel must
not depend on package-data inclusion rules to be upgradeable, and keeping the
statements importable lets tests assert on the exact schema without reading
files from a possibly-missing path.

Rules:

* a migration is applied at most once and recorded in ``schema_migrations``;
* versions are strictly increasing and contiguous;
* every migration runs inside one transaction - a failure leaves the database
  at the previous version instead of half-migrated;
* migrations are additive. No migration drops user data implicitly; destructive
  clean-up is an explicit user command.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Migration:
    """One forward-only schema change."""

    version: int
    name: str
    statements: tuple[str, ...]


_INITIAL_SCHEMA = (
    """
    CREATE TABLE projects (
        project_id      TEXT PRIMARY KEY,
        name            TEXT NOT NULL,
        root_path       TEXT NOT NULL,
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL,
        scan_config     TEXT NOT NULL,
        platform_info   TEXT
    )
    """,
    "CREATE UNIQUE INDEX idx_projects_root_path ON projects (root_path)",
    """
    CREATE TABLE scans (
        scan_id          TEXT PRIMARY KEY,
        project_id       TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        status           TEXT NOT NULL,
        started_at       TEXT NOT NULL,
        finished_at      TEXT,
        scanner_version  TEXT NOT NULL,
        summary          TEXT NOT NULL DEFAULT '{}',
        errors           TEXT NOT NULL DEFAULT '[]',
        warnings         TEXT NOT NULL DEFAULT '[]',
        scope            TEXT NOT NULL DEFAULT '{}'
    )
    """,
    "CREATE INDEX idx_scans_project_started ON scans (project_id, started_at DESC)",
    "CREATE INDEX idx_scans_status ON scans (status)",
    """
    CREATE TABLE scan_entries (
        scan_id     TEXT NOT NULL REFERENCES scans (scan_id) ON DELETE CASCADE,
        path        TEXT NOT NULL,
        entry_type  TEXT NOT NULL,
        language    TEXT,
        size_bytes  INTEGER,
        reason      TEXT,
        PRIMARY KEY (scan_id, path, entry_type)
    )
    """,
    "CREATE INDEX idx_scan_entries_type ON scan_entries (scan_id, entry_type)",
    """
    CREATE TABLE settings (
        key         TEXT PRIMARY KEY,
        value       TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    )
    """,
)

#: Detection results, plus the two facts a scan needs to be recoverable.
#:
#: * ``findings`` stores one row per rule match. ``excerpt_digest`` replaces the
#:   source text, so the table never contains proprietary code (§11.1);
#: * ``scans.rule_pack_versions`` records which rule text produced the rows, so
#:   a finding stays explainable after a rule pack update;
#: * ``scans.worker_pid`` lets crash recovery tell "this process died" from
#:   "another process is still working on it".
_FINDINGS_SCHEMA = (
    "ALTER TABLE scans ADD COLUMN rule_pack_versions TEXT NOT NULL DEFAULT '{}'",
    "ALTER TABLE scans ADD COLUMN worker_pid INTEGER",
    """
    CREATE TABLE findings (
        finding_id       TEXT PRIMARY KEY,
        scan_id          TEXT NOT NULL REFERENCES scans (scan_id) ON DELETE CASCADE,
        rule_pack_id     TEXT NOT NULL,
        rule_id          TEXT NOT NULL,
        rule_version     INTEGER NOT NULL,
        language         TEXT NOT NULL,
        library          TEXT,
        symbol           TEXT NOT NULL,
        algorithm        TEXT NOT NULL,
        usage            TEXT NOT NULL,
        path             TEXT NOT NULL,
        line_start       INTEGER NOT NULL,
        line_end         INTEGER,
        confidence_level TEXT NOT NULL,
        finding_status   TEXT NOT NULL,
        review_status    TEXT NOT NULL,
        evidence_type    TEXT NOT NULL,
        excerpt_digest   TEXT NOT NULL,
        excerpt_length   INTEGER NOT NULL DEFAULT 0,
        degraded         INTEGER NOT NULL DEFAULT 0,
        limitations      TEXT NOT NULL DEFAULT '[]'
    )
    """,
    "CREATE INDEX idx_findings_scan ON findings (scan_id, finding_status)",
    "CREATE INDEX idx_findings_rule ON findings (scan_id, rule_id)",
    "CREATE INDEX idx_findings_path ON findings (scan_id, path)",
)

#: Semantics are additive. Existing rows stay readable with ``unknown``
#: operation and empty parameter/basis lists; no user data is rewritten.
_SEMANTIC_SCHEMA = (
    "ALTER TABLE findings ADD COLUMN operation TEXT NOT NULL DEFAULT 'unknown'",
    "ALTER TABLE findings ADD COLUMN parameters TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE findings ADD COLUMN semantic_basis TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE findings ADD COLUMN unknown_fields TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE findings ADD COLUMN evidence_types TEXT NOT NULL DEFAULT '[]'",
    "CREATE INDEX idx_findings_operation ON findings (scan_id, operation)",
    "CREATE INDEX idx_findings_review ON findings (scan_id, review_status)",
)

#: Project-scoped Crypto Asset Graph. Nodes and edges are upserted by
#: stable ids so a re-scan updates the graph instead of duplicating it.
_GRAPH_SCHEMA = (
    """
    CREATE TABLE graph_builds (
        scan_id            TEXT PRIMARY KEY,
        project_id         TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        built_at           TEXT NOT NULL,
        node_count         INTEGER NOT NULL DEFAULT 0,
        edge_count         INTEGER NOT NULL DEFAULT 0,
        dependency_count   INTEGER NOT NULL DEFAULT 0,
        direct_dependencies INTEGER NOT NULL DEFAULT 0,
        transitive_dependencies INTEGER NOT NULL DEFAULT 0,
        truncated          INTEGER NOT NULL DEFAULT 0,
        warnings           TEXT NOT NULL DEFAULT '[]',
        errors             TEXT NOT NULL DEFAULT '[]'
    )
    """,
    "CREATE INDEX idx_graph_builds_project ON graph_builds (project_id, built_at DESC)",
    """
    CREATE TABLE graph_nodes (
        project_id          TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        node_id             TEXT NOT NULL,
        kind                TEXT NOT NULL,
        key                 TEXT NOT NULL,
        label               TEXT NOT NULL,
        properties          TEXT NOT NULL DEFAULT '{}',
        first_seen_scan_id  TEXT NOT NULL,
        last_seen_scan_id   TEXT NOT NULL,
        PRIMARY KEY (project_id, node_id)
    )
    """,
    "CREATE INDEX idx_graph_nodes_kind ON graph_nodes (project_id, kind)",
    "CREATE UNIQUE INDEX idx_graph_nodes_key ON graph_nodes (project_id, kind, key)",
    """
    CREATE TABLE graph_edges (
        project_id          TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        edge_id             TEXT NOT NULL,
        source_id           TEXT NOT NULL,
        target_id           TEXT NOT NULL,
        relation            TEXT NOT NULL,
        evidence_type       TEXT NOT NULL,
        source_uri          TEXT NOT NULL,
        path                TEXT,
        line_start          INTEGER,
        line_end            INTEGER,
        rule_id             TEXT,
        limitations         TEXT NOT NULL DEFAULT '[]',
        properties          TEXT NOT NULL DEFAULT '{}',
        first_seen_scan_id  TEXT NOT NULL,
        last_seen_scan_id   TEXT NOT NULL,
        PRIMARY KEY (project_id, edge_id),
        FOREIGN KEY (project_id, source_id)
            REFERENCES graph_nodes (project_id, node_id) ON DELETE CASCADE,
        FOREIGN KEY (project_id, target_id)
            REFERENCES graph_nodes (project_id, node_id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX idx_graph_edges_source ON graph_edges (project_id, source_id)",
    "CREATE INDEX idx_graph_edges_target ON graph_edges (project_id, target_id)",
    "CREATE INDEX idx_graph_edges_relation ON graph_edges (project_id, relation)",
)

#: Normalized, project-level CryptoAsset records and their evidence links.
#: Asset ids are deterministic, so a rebuild preserves human review decisions.
_ASSET_SCHEMA = (
    """
    CREATE TABLE crypto_assets (
        project_id          TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        asset_id            TEXT NOT NULL,
        algorithm           TEXT NOT NULL,
        usage               TEXT NOT NULL,
        operation           TEXT NOT NULL,
        library             TEXT,
        parameters          TEXT NOT NULL DEFAULT '{}',
        source_locations    TEXT NOT NULL DEFAULT '[]',
        confidence_level    TEXT NOT NULL,
        finding_status      TEXT NOT NULL,
        review_status       TEXT NOT NULL,
        first_seen_scan_id  TEXT NOT NULL,
        last_seen_scan_id   TEXT NOT NULL,
        finding_count       INTEGER NOT NULL DEFAULT 1,
        unknown_fields      TEXT NOT NULL DEFAULT '[]',
        limitations         TEXT NOT NULL DEFAULT '[]',
        PRIMARY KEY (project_id, asset_id)
    )
    """,
    "CREATE UNIQUE INDEX idx_crypto_assets_id ON crypto_assets (asset_id)",
    "CREATE INDEX idx_crypto_assets_algorithm ON crypto_assets (project_id, algorithm)",
    "CREATE INDEX idx_crypto_assets_usage ON crypto_assets (project_id, usage)",
    "CREATE INDEX idx_crypto_assets_review ON crypto_assets (project_id, review_status)",
    """
    CREATE TABLE asset_findings (
        project_id  TEXT NOT NULL,
        asset_id    TEXT NOT NULL,
        finding_id  TEXT NOT NULL REFERENCES findings (finding_id) ON DELETE CASCADE,
        PRIMARY KEY (asset_id, finding_id),
        FOREIGN KEY (project_id, asset_id)
            REFERENCES crypto_assets (project_id, asset_id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX idx_asset_findings_project ON asset_findings (project_id, asset_id)",
    "CREATE INDEX idx_asset_findings_finding ON asset_findings (finding_id)",
)

#: Asset identity becomes line-shift-stable, and demo fixtures are distinguished.
#: ``scope`` records the enclosing function/class for a call; ``is_fixture`` is
#: shown in every UI surface so sample data is never mistaken for user data.
_IDENTITY_METADATA = (
    "ALTER TABLE findings ADD COLUMN scope TEXT",
    "ALTER TABLE projects ADD COLUMN is_fixture INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE projects ADD COLUMN asset_identity_version INTEGER NOT NULL DEFAULT 0",
)

#: Immutable migration-plan snapshots plus human decisions. The snapshot
#: keeps the exact assessment/DAG that was reviewed; decisions are keyed by
#: project, plan version and task so a later re-scan cannot silently rewrite
#: an approved plan.
_MIGRATION_PLAN_SCHEMA = (
    """
    CREATE TABLE migration_plans (
        project_id      TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        plan_version    INTEGER NOT NULL,
        plan_id         TEXT NOT NULL,
        profile         TEXT NOT NULL,
        input_digest    TEXT NOT NULL,
        generated_at    TEXT NOT NULL,
        summary         TEXT NOT NULL DEFAULT '{}',
        snapshot        TEXT NOT NULL,
        PRIMARY KEY (project_id, plan_version)
    )
    """,
    "CREATE UNIQUE INDEX idx_migration_plans_id ON migration_plans (plan_id)",
    "CREATE INDEX idx_migration_plans_project ON migration_plans (project_id, plan_version DESC)",
    """
    CREATE TABLE migration_plan_decisions (
        project_id      TEXT NOT NULL,
        plan_version    INTEGER NOT NULL,
        plan_id         TEXT NOT NULL,
        task_id         TEXT NOT NULL,
        decision_id     TEXT NOT NULL,
        decision        TEXT NOT NULL,
        reason          TEXT NOT NULL,
        owner           TEXT NOT NULL,
        status          TEXT NOT NULL,
        decided_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL,
        PRIMARY KEY (project_id, plan_version, task_id),
        FOREIGN KEY (project_id, plan_version)
            REFERENCES migration_plans (project_id, plan_version) ON DELETE CASCADE
    )
    """,
    "CREATE UNIQUE INDEX idx_migration_decisions_id ON migration_plan_decisions (decision_id)",
)

#: Validation execution evidence. The full domain snapshot preserves the
#: environment, redacted commands, exit codes, checks, scope and optional scan
#: comparison; indexed columns support task/plan history without parsing JSON.
#: A run can only reference an existing migration-plan snapshot, so deleting a
#: plan cascades its evidence instead of leaving orphaned claims.
_VALIDATION_SCHEMA = (
    """
    CREATE TABLE validation_runs (
        run_id          TEXT PRIMARY KEY,
        project_id      TEXT NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
        plan_id         TEXT NOT NULL REFERENCES migration_plans (plan_id) ON DELETE CASCADE,
        plan_version    INTEGER NOT NULL,
        task_id         TEXT NOT NULL,
        validation_task_id TEXT NOT NULL,
        template_id     TEXT NOT NULL,
        test_type       TEXT NOT NULL,
        adapter_id      TEXT NOT NULL,
        status          TEXT NOT NULL,
        evidence_status TEXT NOT NULL,
        started_at      TEXT NOT NULL,
        finished_at     TEXT,
        log_digest      TEXT NOT NULL,
        snapshot        TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_validation_runs_plan ON validation_runs "
    "(project_id, plan_version, started_at DESC)",
    "CREATE INDEX idx_validation_runs_task ON validation_runs "
    "(project_id, plan_version, task_id, started_at DESC)",
)

#: Evidence-blocker closures. One row per (plan version, task, blocker); a
#: closure records who cleared the blocker and on what basis (a passed
#: validation run or an explicit manual statement). Rows are deletable so a
#: closure can be reopened; deleting the plan cascades them.
_BLOCKER_CLOSURE_SCHEMA = (
    """
    CREATE TABLE migration_blocker_closures (
        project_id      TEXT NOT NULL,
        plan_version    INTEGER NOT NULL,
        plan_id         TEXT NOT NULL,
        task_id         TEXT NOT NULL,
        blocker_id      TEXT NOT NULL,
        closure_id      TEXT NOT NULL,
        resolved_by     TEXT NOT NULL,
        run_id          TEXT,
        run_digest      TEXT,
        run_status      TEXT,
        note            TEXT NOT NULL,
        owner           TEXT NOT NULL,
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL,
        PRIMARY KEY (project_id, plan_version, task_id, blocker_id),
        FOREIGN KEY (project_id, plan_version)
            REFERENCES migration_plans (project_id, plan_version) ON DELETE CASCADE
    )
    """,
    "CREATE UNIQUE INDEX idx_blocker_closures_id ON migration_blocker_closures (closure_id)",
)

MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="initial_schema", statements=_INITIAL_SCHEMA),
    Migration(version=2, name="detection_findings", statements=_FINDINGS_SCHEMA),
    Migration(version=3, name="semantic_findings", statements=_SEMANTIC_SCHEMA),
    Migration(version=4, name="crypto_asset_graph", statements=_GRAPH_SCHEMA),
    Migration(version=5, name="crypto_assets", statements=_ASSET_SCHEMA),
    Migration(version=6, name="identity_metadata", statements=_IDENTITY_METADATA),
    Migration(version=7, name="migration_plans", statements=_MIGRATION_PLAN_SCHEMA),
    Migration(version=8, name="validation_runs", statements=_VALIDATION_SCHEMA),
    Migration(version=9, name="blocker_closures", statements=_BLOCKER_CLOSURE_SCHEMA),
)

LATEST_VERSION = MIGRATIONS[-1].version
