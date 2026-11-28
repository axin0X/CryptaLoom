"""Graph integrity helpers: dedupe, dangling-endpoint removal, cycle detection."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from cryptaloom.core.enums import GraphNodeKind, GraphRelation
from cryptaloom.core.models import GraphEdge, GraphNode

__all__ = ["GraphValidation", "validate_graph"]

DEFAULT_MAX_NODES = 8000
DEFAULT_MAX_EDGES = 12000

#: When the edge cap has to drop something, bulk call edges go first. A dropped
#: ``calls_function`` edge only narrows one caller list; a dropped
#: ``calls_api``/``uses_asset``/propagation edge erases the graph anchor of a
#: finding or of a crypto-context fact. Real-corpus acceptance (mbedtls 3.6.8,
#: 109 C files) hit the cap once cross-TU edges were added, and the pre-cap
#: append order made every asset/API edge disappear. The priority is applied
#: only when the input exceeds the cap, so graphs that fit keep their order.
_CAP_RELATION_PRIORITY: dict[GraphRelation, int] = {
    GraphRelation.CALLS_API: 0,
    GraphRelation.USES_ASSET: 0,
    GraphRelation.IMPLEMENTS_ALGORITHM: 0,
    GraphRelation.PROPAGATES_CRYPTO_CONTEXT: 0,
    GraphRelation.USES_LIBRARY: 0,
    GraphRelation.LINK_HINT: 0,
    GraphRelation.PROVIDES_LIBRARY: 0,
    GraphRelation.DEPENDS_ON: 0,
    GraphRelation.CONTAINS: 1,
    GraphRelation.DEFINES: 1,
    GraphRelation.CALLS_FUNCTION: 2,
}

#: Each relation has a fixed meaning, so its endpoints must have fixed kinds.
#: A project can contain a module/file, a package provides a library, and only
#: a source file calls an API. Unknown or swapped endpoints are a build bug.
_ENDPOINT_KINDS: dict[GraphRelation, tuple[frozenset[GraphNodeKind], frozenset[GraphNodeKind]]] = {
    GraphRelation.CONTAINS: (
        frozenset({GraphNodeKind.PROJECT, GraphNodeKind.MODULE, GraphNodeKind.SOURCE_FILE}),
        frozenset({GraphNodeKind.MODULE, GraphNodeKind.SOURCE_FILE, GraphNodeKind.ASSET}),
    ),
    GraphRelation.DEPENDS_ON: (
        frozenset({GraphNodeKind.PROJECT}),
        frozenset({GraphNodeKind.PACKAGE}),
    ),
    GraphRelation.LINK_HINT: (
        frozenset({GraphNodeKind.PROJECT}),
        frozenset({GraphNodeKind.LIBRARY}),
    ),
    GraphRelation.PROVIDES_LIBRARY: (
        frozenset({GraphNodeKind.PACKAGE}),
        frozenset({GraphNodeKind.LIBRARY}),
    ),
    GraphRelation.CALLS_API: (
        frozenset({GraphNodeKind.SOURCE_FILE}),
        frozenset({GraphNodeKind.API}),
    ),
    GraphRelation.USES_LIBRARY: (
        frozenset({GraphNodeKind.SOURCE_FILE}),
        frozenset({GraphNodeKind.LIBRARY}),
    ),
    GraphRelation.IMPLEMENTS_ALGORITHM: (
        frozenset({GraphNodeKind.API, GraphNodeKind.ASSET}),
        frozenset({GraphNodeKind.ALGORITHM}),
    ),
    GraphRelation.DEFINES: (
        frozenset({GraphNodeKind.SOURCE_FILE}),
        frozenset({GraphNodeKind.FUNCTION}),
    ),
    GraphRelation.CALLS_FUNCTION: (
        frozenset({GraphNodeKind.FUNCTION}),
        frozenset({GraphNodeKind.FUNCTION}),
    ),
    GraphRelation.PROPAGATES_CRYPTO_CONTEXT: (
        frozenset({GraphNodeKind.FUNCTION}),
        frozenset({GraphNodeKind.FUNCTION}),
    ),
    GraphRelation.USES_ASSET: (
        frozenset({GraphNodeKind.FUNCTION}),
        frozenset({GraphNodeKind.ASSET}),
    ),
}

#: Structural relations are the only ones checked for cycles. A recursive
#: function or a mutual call pair is a real property of the code, not a graph
#: corruption, so call/data-flow edges must survive validation.
_CYCLE_RELATIONS = frozenset(
    {
        GraphRelation.CONTAINS,
        GraphRelation.DEFINES,
        GraphRelation.DEPENDS_ON,
        GraphRelation.LINK_HINT,
        GraphRelation.PROVIDES_LIBRARY,
    }
)


@dataclass(slots=True)
class GraphValidation:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cycles: list[tuple[str, ...]] = field(default_factory=list)
    dropped_duplicate_edges: int = 0
    dropped_cycles: int = 0
    dropped_truncated_edges: int = 0
    truncated: bool = False


def validate_graph(
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    *,
    max_nodes: int = DEFAULT_MAX_NODES,
    max_edges: int = DEFAULT_MAX_EDGES,
) -> GraphValidation:
    """Return a graph that is safe to persist and render.

    The order is deliberate: node cap, edge dedupe, edge cap, endpoint check,
    cycle removal. Only structural relations participate in cycle removal; a
    recursive call is preserved rather than mistaken for a container cycle.
    When the edge cap is exceeded, low-priority bulk call edges are dropped
    before crypto evidence edges (see ``_CAP_RELATION_PRIORITY``).
    """
    result = GraphValidation()
    seen_nodes: set[str] = set()
    for node in nodes:
        if node.node_id in seen_nodes:
            continue
        if len(result.nodes) >= max_nodes:
            result.truncated = True
            result.warnings.append(
                f"graph node limit {max_nodes} reached; remaining nodes were not stored"
            )
            break
        seen_nodes.add(node.node_id)
        result.nodes.append(node)

    known = {node.node_id for node in result.nodes}
    original = {node.node_id for node in nodes}
    node_by_id = {node.node_id: node for node in result.nodes}
    # Deduplicate before applying the size cap: repeated edges (for example a
    # call site emitted twice by different builders) are not new graph size and
    # must not make a graph look truncated when its unique edge set fits.
    unique_edges: list[GraphEdge] = []
    seen_edges: set[str] = set()
    for edge in edges:
        if edge.edge_id in seen_edges:
            result.dropped_duplicate_edges += 1
            continue
        seen_edges.add(edge.edge_id)
        unique_edges.append(edge)
    # Stable sort: within the same priority the builder's order is kept, so the
    # over-cap case only changes which edges survive, not how they read.
    capped = (
        sorted(unique_edges, key=lambda edge: _CAP_RELATION_PRIORITY.get(edge.relation, 1))
        if len(unique_edges) > max_edges
        else unique_edges
    )
    for edge in capped:
        if edge.source_id not in known or edge.target_id not in known:
            # A capped build legitimately drops the far endpoint of an edge.
            # That is truncation, not corrupt data; only a reference absent from
            # the pre-cap node set is a build bug.
            if edge.source_id in original and edge.target_id in original:
                result.dropped_truncated_edges += 1
                result.truncated = True
            else:
                result.errors.append(
                    f"graph edge {edge.edge_id!r} dropped: endpoint node is missing"
                )
            continue
        allowed = _ENDPOINT_KINDS.get(edge.relation)
        if allowed is not None:
            source_kind = node_by_id[edge.source_id].kind
            target_kind = node_by_id[edge.target_id].kind
            if source_kind not in allowed[0] or target_kind not in allowed[1]:
                result.errors.append(
                    f"graph edge {edge.edge_id!r} dropped: {edge.relation.value} cannot connect "
                    f"{source_kind.value} -> {target_kind.value}"
                )
                continue
        if len(result.edges) >= max_edges:
            result.truncated = True
            result.warnings.append(
                f"graph edge limit {max_edges} reached; remaining edges were not stored"
            )
            break
        result.edges.append(edge)

    if result.dropped_truncated_edges:
        result.warnings.append(
            f"{result.dropped_truncated_edges} graph edges were not stored because at least one "
            "endpoint node fell outside the node limit"
        )

    while True:
        cycle = _find_cycle(result.edges)
        if cycle is None:
            break
        cycle_edges = _cycle_edges(result.edges, cycle)
        if not cycle_edges:
            break
        result.cycles.append(cycle)
        dropped = cycle_edges[-1]
        result.edges.remove(dropped)
        result.dropped_cycles += 1
        result.warnings.append(
            "graph cycle detected and one closing edge was dropped: " + " -> ".join(cycle)
        )
    return result


def _find_cycle(edges: list[GraphEdge]) -> tuple[str, ...] | None:
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        if edge.relation not in _CYCLE_RELATIONS:
            continue
        adjacency.setdefault(edge.source_id, []).append(edge.target_id)

    visited: set[str] = set()
    active: set[str] = set()
    path: list[str] = []

    def visit(node: str) -> tuple[str, ...] | None:
        visited.add(node)
        active.add(node)
        path.append(node)
        for target in adjacency.get(node, ()):
            if target in active:
                start = path.index(target)
                return (*path[start:], target)
            if target not in visited:
                found = visit(target)
                if found is not None:
                    return found
        path.pop()
        active.remove(node)
        return None

    for node in adjacency:
        if node in visited:
            continue
        found = visit(node)
        if found is not None:
            return found
    return None


def _cycle_edges(edges: list[GraphEdge], cycle: tuple[str, ...]) -> list[GraphEdge]:
    """Return the edges that form ``cycle`` (last one is the safe removal)."""
    found: list[GraphEdge] = []
    for source, target in itertools.pairwise(cycle):
        for edge in edges:
            if edge.source_id == source and edge.target_id == target:
                found.append(edge)
                break
    return found
