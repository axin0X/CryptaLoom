"""v0.4 graph integration: real scan -> typed edges, not dependency inference."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from pathlib import Path

import pytest

from cryptaloom.core.enums import EvidenceType, GraphNodeKind, GraphRelation
from cryptaloom.core.errors import ConflictError
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import GraphEdge, GraphNode
from cryptaloom.inventory.graph import GraphBuilder
from cryptaloom.inventory.validation import validate_graph
from cryptaloom.rules.registry import build_builtin_registry

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dependency" / "project"


def _scan(project_service, scan_service, root: Path):
    project = project_service.add(str(root), name="graph-fixture")
    run = scan_service.run_sync(project.project_id)
    return project, run


def test_scan_builds_evidence_backed_graph(project_service, scan_service, repos) -> None:
    project, run = _scan(project_service, scan_service, FIXTURES)
    assert run.status.value in {"completed", "partial"}
    view = repos["graph"].get(project.project_id, node_limit=1000, edge_limit=5000)
    assert view.build is not None
    assert view.node_count > 0
    assert view.edge_count > 0
    assert view.by_kind.get("package", 0) >= 4
    assert view.by_kind.get("library", 0) >= 2
    assert view.build is not None
    assert view.build.direct_dependencies >= 3
    assert view.build.transitive_dependencies >= 1

    for edge in view.edges:
        assert edge.source_uri
        assert edge.source_id != edge.target_id
        assert edge.evidence_type in {
            EvidenceType.SOURCE_TEXT,
            EvidenceType.DEPENDENCY_MANIFEST,
            EvidenceType.AST_CALL,
        }
    edge_by_relation = {edge.relation for edge in view.edges}
    assert GraphRelation.DEPENDS_ON in edge_by_relation
    assert GraphRelation.LINK_HINT in edge_by_relation
    assert GraphRelation.CALLS_API in edge_by_relation
    assert GraphRelation.USES_LIBRARY in edge_by_relation
    assert GraphRelation.IMPLEMENTS_ALGORITHM in edge_by_relation

    # A manifest package such as requests or crypto-js must never conjure an
    # algorithm node. Algorithm nodes are only reachable from API findings.
    algorithm_nodes = {node.node_id for node in view.nodes if node.kind is GraphNodeKind.ALGORITHM}
    api_nodes = {node.node_id for node in view.nodes if node.kind is GraphNodeKind.API}
    asset_nodes = {node.node_id for node in view.nodes if node.kind is GraphNodeKind.ASSET}
    package_nodes = {node.node_id for node in view.nodes if node.kind is GraphNodeKind.PACKAGE}
    algorithm_sources = {
        edge.source_id for edge in view.edges if edge.relation is GraphRelation.IMPLEMENTS_ALGORITHM
    }
    assert algorithm_nodes
    assert algorithm_sources
    assert algorithm_sources <= api_nodes | asset_nodes
    assert algorithm_nodes.isdisjoint(package_nodes)
    assert asset_nodes

    dependency_only = {
        "requests",
        "crypto-js",
        "lodash",
    }
    package_labels = {node.label for node in view.nodes if node.kind is GraphNodeKind.PACKAGE}
    assert dependency_only <= package_labels

    module_labels = {node.label for node in view.nodes if node.kind is GraphNodeKind.MODULE}
    assert "src/app" in module_labels
    source_nodes = {
        node.node_id
        for node in view.nodes
        if node.kind is GraphNodeKind.SOURCE_FILE and node.key == "file:src/app/sign.py"
    }
    assert source_nodes
    assert any(
        edge.source_id in source_nodes and edge.relation is GraphRelation.CALLS_API
        for edge in view.edges
    )
    call_edges = [edge for edge in view.edges if edge.relation is GraphRelation.CALLS_API]
    api_ids = {node.node_id for node in view.nodes if node.kind is GraphNodeKind.API}
    assert call_edges
    assert {edge.target_id for edge in call_edges} <= api_ids
    assert any(
        edge.source_id in {edge.target_id for edge in call_edges}
        and edge.relation is GraphRelation.IMPLEMENTS_ALGORITHM
        for edge in view.edges
    )

    # Dependency provenance is not promoted to a call edge.
    assert all(
        edge.rule_id is None for edge in view.edges if edge.relation is GraphRelation.DEPENDS_ON
    )
    assert all(edge.rule_id for edge in view.edges if edge.relation is GraphRelation.CALLS_API)


def _node(project_id: str, scan_id: str, kind: GraphNodeKind, key: str) -> GraphNode:
    node_id = stable_id("nod", project_id, kind.value, key)
    return GraphNode(
        node_id=node_id,
        project_id=project_id,
        kind=kind,
        key=key,
        label=key,
        first_seen_scan_id=scan_id,
        last_seen_scan_id=scan_id,
    )


def _edge(
    project_id: str,
    scan_id: str,
    source: GraphNode,
    target: GraphNode,
    *,
    source_uri: str = "requirements.txt",
    relation: GraphRelation = GraphRelation.DEPENDS_ON,
    evidence_type: EvidenceType = EvidenceType.DEPENDENCY_MANIFEST,
    rule_id: str | None = None,
) -> GraphEdge:
    edge_id = stable_id(
        "edg",
        project_id,
        relation.value,
        source.node_id,
        target.node_id,
        source_uri,
        "",
        "",
        rule_id or "",
    )
    properties = {"dependency_kind": "direct"} if relation is GraphRelation.DEPENDS_ON else {}
    return GraphEdge(
        edge_id=edge_id,
        project_id=project_id,
        source_id=source.node_id,
        target_id=target.node_id,
        relation=relation,
        evidence_type=evidence_type,
        source_uri=source_uri,
        rule_id=rule_id,
        properties=properties,
        first_seen_scan_id=scan_id,
        last_seen_scan_id=scan_id,
    )


def test_graph_keys_use_posix_on_every_platform(project_service, tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("cryptography\n", encoding="utf-8")
    project = project_service.add(str(tmp_path), name="cross-platform")
    result = GraphBuilder(build_builtin_registry()).build(
        project,
        scan_id="scan-cross-platform",
        source_paths=[str(Path("src") / "app" / "sign.py")],
        manifest_paths=["requirements.txt"],
        findings=[],
    )

    keys = {node.key for node in result.nodes}
    assert "module:src/app" in keys
    assert "file:src/app/sign.py" in keys
    assert all("\\" not in node.key for node in result.nodes)
    assert all("\\" not in edge.source_uri for edge in result.edges)


def test_graph_repository_updates_incrementally(repos, project_service, tmp_path: Path) -> None:
    project = project_service.add(str(FIXTURES), name="incremental")
    graph = repos["graph"]
    project_node = _node(project.project_id, "scan-one", GraphNodeKind.PROJECT, project.project_id)
    old_pkg = _node(project.project_id, "scan-one", GraphNodeKind.PACKAGE, "package:python:old")
    old_edge = _edge(project.project_id, "scan-one", project_node, old_pkg)
    first = graph.save(
        project_id=project.project_id,
        scan_id="scan-one",
        nodes=[project_node, old_pkg],
        edges=[old_edge],
        built_at=datetime(2026, 1, 1, tzinfo=UTC),
        dependency_count=1,
        direct_dependencies=1,
    )
    assert first.node_count == 2

    new_pkg = _node(project.project_id, "scan-two", GraphNodeKind.PACKAGE, "package:python:new")
    new_edge = _edge(
        project.project_id,
        "scan-two",
        project_node.model_copy(update={"last_seen_scan_id": "scan-two"}),
        new_pkg,
        source_uri="requirements-dev.txt",
    )
    graph.save(
        project_id=project.project_id,
        scan_id="scan-two",
        nodes=[
            project_node.model_copy(update={"last_seen_scan_id": "scan-two"}),
            new_pkg,
        ],
        edges=[new_edge],
        built_at=datetime(2026, 1, 2, tzinfo=UTC),
        dependency_count=1,
    )
    view = graph.get(project.project_id, node_limit=10, edge_limit=10)
    assert view.node_count == 2
    assert {node.label for node in view.nodes} == {project.project_id, "package:python:new"}
    project_node_out = next(node for node in view.nodes if node.kind is GraphNodeKind.PROJECT)
    assert project_node_out.first_seen_scan_id == "scan-one"  # stable node, new scan
    assert view.build is not None
    assert view.build.scan_id == "scan-two"
    assert graph.counts(project.project_id)["edges"] == 1


def test_graph_repository_rejects_dangling_edges(repos, project_service) -> None:
    project = project_service.add(str(FIXTURES), name="dangling")
    project_node = _node(project.project_id, "s1", GraphNodeKind.PROJECT, project.project_id)
    missing = _node(project.project_id, "s1", GraphNodeKind.PACKAGE, "package:python:missing")
    edge = _edge(project.project_id, "s1", project_node, missing)
    with pytest.raises(ConflictError, match="references a node"):
        repos["graph"].save(
            project_id=project.project_id,
            scan_id="s1",
            nodes=[project_node],
            edges=[edge],
            built_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_validation_dedupes_and_breaks_cycles() -> None:
    project_id = stable_id("prj", "cycle")
    a = _node(project_id, "s", GraphNodeKind.MODULE, "module:a")
    b = _node(project_id, "s", GraphNodeKind.MODULE, "module:b")
    c = _node(project_id, "s", GraphNodeKind.MODULE, "module:c")
    ab = _edge(
        project_id,
        "s",
        a,
        b,
        source_uri="a.py",
        relation=GraphRelation.CONTAINS,
        evidence_type=EvidenceType.SOURCE_TEXT,
    )
    bc = _edge(
        project_id,
        "s",
        b,
        c,
        source_uri="b.py",
        relation=GraphRelation.CONTAINS,
        evidence_type=EvidenceType.SOURCE_TEXT,
    )
    ca = _edge(
        project_id,
        "s",
        c,
        a,
        source_uri="c.py",
        relation=GraphRelation.CONTAINS,
        evidence_type=EvidenceType.SOURCE_TEXT,
    )
    result = validate_graph([a, b, c], [ab, bc, ca, ab])
    assert result.dropped_duplicate_edges == 1
    assert result.dropped_cycles == 1
    assert result.cycles
    assert len(result.edges) == 2
    assert any("cycle" in warning for warning in result.warnings)


def test_validation_enforces_limits() -> None:
    project_id = stable_id("prj", "limit")
    nodes = [_node(project_id, "s", GraphNodeKind.MODULE, f"module:m{i}") for i in range(5)]
    edges = [
        _edge(
            project_id,
            "s",
            a,
            b,
            source_uri=f"{a.key}.py",
            relation=GraphRelation.CONTAINS,
            evidence_type=EvidenceType.SOURCE_TEXT,
        )
        for a, b in itertools.pairwise(nodes)
    ]
    result = validate_graph(nodes, edges, max_nodes=2, max_edges=1)
    assert result.truncated
    assert len(result.nodes) == 2
    assert len(result.edges) == 1
    assert any("limit" in warning for warning in result.warnings)


def test_validation_rejects_wrong_relation_endpoints() -> None:
    project_id = stable_id("prj", "endpoints")
    project_node = _node(project_id, "s", GraphNodeKind.PROJECT, project_id)
    api_node = _node(project_id, "s", GraphNodeKind.API, "api:sha256")
    edge = _edge(project_id, "s", project_node, api_node)
    result = validate_graph([project_node, api_node], [edge])
    assert result.edges == []
    assert any("cannot connect project -> api" in error for error in result.errors)


def test_graph_repository_cascade_on_project_delete(repos, project_service, database) -> None:
    project = project_service.add(str(FIXTURES), name="cascade")
    node = _node(project.project_id, "s", GraphNodeKind.PROJECT, project.project_id)
    repos["graph"].save(
        project_id=project.project_id,
        scan_id="s",
        nodes=[node],
        edges=[],
        built_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    repos["projects"].delete(project.project_id)
    assert repos["graph"].counts(project.project_id)["nodes"] == 0
    with database.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM graph_builds").fetchone()[0] == 0
