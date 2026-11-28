"""Read-side service for the Crypto Asset Graph.

CLI and HTTP handlers must not reach into :class:`GraphRepository` directly:
the project-existence check and the stable response shape belong to the service
layer, just like every other capability (ADR-0005).
"""

from __future__ import annotations

from cryptaloom.core.enums import GraphNodeKind, GraphRelation
from cryptaloom.storage.repositories import (
    GraphImpactView,
    GraphRepository,
    GraphView,
    ProjectRepository,
)

__all__ = ["GraphService"]


class GraphService:
    def __init__(self, projects: ProjectRepository, graph: GraphRepository) -> None:
        self._projects = projects
        self._graph = graph

    def view(
        self,
        project_id: str,
        *,
        node_limit: int = 500,
        edge_limit: int = 1000,
        kind: GraphNodeKind | None = None,
        relation: GraphRelation | None = None,
    ) -> GraphView:
        self._projects.get(project_id)  # raises NotFoundError before any graph query
        return self._graph.get(
            project_id,
            node_limit=node_limit,
            edge_limit=edge_limit,
            kind=kind,
            relation=relation,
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
        self._projects.get(project_id)  # raises NotFoundError before any graph query
        return self._graph.trace(
            project_id,
            focus_node_id,
            depth=depth,
            node_limit=node_limit,
            edge_limit=edge_limit,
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
        self._projects.get(project_id)
        return self._graph.impact(
            project_id,
            focus_node_id,
            direction=direction,
            depth=depth,
            node_limit=node_limit,
            edge_limit=edge_limit,
        )
