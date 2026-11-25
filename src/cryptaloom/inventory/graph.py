"""Build the project-scoped Crypto Asset Graph from real scan artefacts.

The builder's most important rule is negative: a dependency manifest can create
a package node and a ``DEPENDS_ON`` edge, but it cannot create an API call or an
algorithm node. Those require a confirmed parsed call from the detector. This
is what keeps "``cryptography`` is in requirements.txt" from being reported as
"the project signs with RSA".
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from cryptaloom.core.enums import (
    NOT_APPLICABLE,
    DependencyKind,
    EvidenceType,
    GraphNodeKind,
    GraphRelation,
)
from cryptaloom.core.errors import CryptaLoomError
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import Finding, GraphEdge, GraphNode, Project
from cryptaloom.core.paths import ensure_within_root
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.inventory.manifests import (
    DependencyRecord,
    library_id_for_package,
    parse_manifest,
)
from cryptaloom.inventory.validation import DEFAULT_MAX_EDGES, DEFAULT_MAX_NODES, validate_graph
from cryptaloom.rules.registry import RuleRegistry

__all__ = ["GraphBuildResult", "GraphBuilder"]

MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_DEPENDENCIES = 1000

_SAFE_VERSION = re.compile(r"^[A-Za-z0-9.*^~<>=!,| _+\-]+$")


@dataclass(slots=True)
class GraphBuildResult:
    """Everything a scan produced for the graph, before persistence."""

    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    dependencies: list[DependencyRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    truncated: bool = False
    dependency_count: int = 0
    direct_dependencies: int = 0
    transitive_dependencies: int = 0
    link_hints: int = 0

    def counts(self) -> dict[str, int]:
        return {
            "graph_nodes": len(self.nodes),
            "graph_edges": len(self.edges),
            "graph_dependencies": self.dependency_count,
            "graph_direct_dependencies": self.direct_dependencies,
            "graph_transitive_dependencies": self.transitive_dependencies,
            "graph_link_hints": self.link_hints,
            "graph_truncated": 1 if self.truncated else 0,
        }


class GraphBuilder:
    """Construct nodes and evidence edges for one project scan."""

    def __init__(
        self,
        registry: RuleRegistry,
        *,
        max_manifest_bytes: int = MAX_MANIFEST_BYTES,
        max_dependencies: int = MAX_DEPENDENCIES,
        max_nodes: int = DEFAULT_MAX_NODES,
        max_edges: int = DEFAULT_MAX_EDGES,
    ) -> None:
        self._registry = registry
        self._max_manifest_bytes = max_manifest_bytes
        self._max_dependencies = max_dependencies
        self._max_nodes = max_nodes
        self._max_edges = max_edges

    def build(
        self,
        project: Project,
        *,
        scan_id: str,
        source_paths: list[str],
        manifest_paths: list[str],
        findings: list[Finding],
    ) -> GraphBuildResult:
        result = GraphBuildResult()
        root = Path(project.root_path)
        nodes: dict[str, GraphNode] = {}
        edges: list[GraphEdge] = []
        node_asset_refs: dict[str, set[str]] = defaultdict(set)

        def add_node(
            kind: GraphNodeKind,
            key: str,
            label: str,
            properties: dict[str, str | int | float | bool] | None = None,
        ) -> str:
            node_id = stable_id("nod", project.project_id, kind.value, key)
            if node_id not in nodes:
                nodes[node_id] = GraphNode(
                    node_id=node_id,
                    project_id=project.project_id,
                    kind=kind,
                    key=key or kind.value,
                    label=label or key or kind.value,
                    properties=properties or {},
                    first_seen_scan_id=scan_id,
                    last_seen_scan_id=scan_id,
                )
            return node_id

        def add_edge(
            source_id: str,
            target_id: str,
            relation: GraphRelation,
            *,
            evidence_type: EvidenceType,
            source_uri: str,
            location: tuple[str, int] | None = None,
            rule_id: str | None = None,
            limitations: tuple[str, ...] = (),
            properties: dict[str, str | int | float | bool] | None = None,
        ) -> None:
            path, line = (None, None) if location is None else location
            edge_id = stable_id(
                "edg",
                project.project_id,
                relation.value,
                source_id,
                target_id,
                source_uri,
                "" if path is None else path,
                "" if line is None else str(line),
                rule_id or "",
            )
            edges.append(
                GraphEdge(
                    edge_id=edge_id,
                    project_id=project.project_id,
                    source_id=source_id,
                    target_id=target_id,
                    relation=relation,
                    evidence_type=evidence_type,
                    source_uri=source_uri,
                    location=None
                    if path is None or line is None
                    else {"path": path, "line_start": line},
                    rule_id=rule_id,
                    limitations=limitations,
                    properties=properties or {},
                    first_seen_scan_id=scan_id,
                    last_seen_scan_id=scan_id,
                )
            )

        project_node = add_node(GraphNodeKind.PROJECT, project.project_id, project.name)
        source_set = sorted(
            {
                path.replace("\\", "/")
                for path in [*source_paths, *(item.location.path for item in findings)]
                if path
            }
        )
        module_sources: dict[str, list[str]] = defaultdict(list)
        for path in source_set:
            parent = PurePosixPath(path).parent.as_posix()
            module_sources[parent].append(path)

        for parent, paths in sorted(module_sources.items()):
            module_id = add_node(
                GraphNodeKind.MODULE,
                f"module:{parent}",
                parent if parent != "." else "(root)",
                {"path": parent},
            )
            first = paths[0]
            add_edge(
                project_node,
                module_id,
                GraphRelation.CONTAINS,
                evidence_type=EvidenceType.SOURCE_TEXT,
                source_uri=first,
                limitations=("目录归属由扫描路径推导；未解析构建系统的模块边界",),
            )
            for path in paths:
                file_id = add_node(
                    GraphNodeKind.SOURCE_FILE,
                    f"file:{path}",
                    path,
                    {"path": path},
                )
                add_edge(
                    module_id,
                    file_id,
                    GraphRelation.CONTAINS,
                    evidence_type=EvidenceType.SOURCE_TEXT,
                    source_uri=path,
                    limitations=("文件归属按路径前缀推导，不代表构建产物包含该文件",),
                )

        # Ensure a finding's file exists even if the caller supplied a partial
        # source list (for example a direct unit-test invocation).
        package_groups: dict[str, list[DependencyRecord]] = defaultdict(list)
        unsupported: set[str] = set()
        for manifest_path in sorted({path.replace("\\", "/") for path in manifest_paths if path}):
            try:
                text = self._read_manifest(root, manifest_path)
            except (OSError, UnicodeDecodeError, CryptaLoomError) as exc:
                result.errors.append(f"{manifest_path}: cannot read manifest: {exc}")
                continue
            parsed = parse_manifest(manifest_path, text)
            result.errors.extend(parsed.errors)
            for warning in parsed.warnings:
                if warning.startswith(f"{manifest_path}:") and "not parsed" in warning:
                    marker = warning.split(":", 1)[1].strip()
                    if marker not in unsupported:
                        unsupported.add(marker)
                        result.warnings.append(warning)
                else:
                    result.warnings.append(warning)
            for record in parsed.records:
                if record.kind is DependencyKind.STATIC_LINK:
                    library = library_id_for_package(record.name, record.ecosystem)
                    if library is None:
                        continue
                    library_id = add_node(
                        GraphNodeKind.LIBRARY,
                        f"library:{library}",
                        self._library_label(library),
                        {"library_id": library},
                    )
                    result.link_hints += 1
                    add_edge(
                        project_node,
                        library_id,
                        GraphRelation.LINK_HINT,
                        evidence_type=EvidenceType.DEPENDENCY_MANIFEST,
                        source_uri=manifest_path,
                        location=(manifest_path, record.line) if record.line is not None else None,
                        limitations=(
                            "构建文件中的链接目标名只是线索；未证明实际链接、动态加载或调用",
                        ),
                        properties={
                            "ecosystem": record.ecosystem,
                            "link_target": record.name,
                        },
                    )
                    continue
                package_key = self._package_key(record)
                package_groups[package_key].append(record)

        stored_package_keys: set[str] = set()
        for package_key, records in sorted(package_groups.items()):
            if len(stored_package_keys) >= self._max_dependencies:
                result.truncated = True
                result.warnings.append(
                    f"dependency limit {self._max_dependencies} reached; "
                    "remaining packages were not stored"
                )
                break
            stored_package_keys.add(package_key)
            record = next(
                (item for item in records if item.kind is DependencyKind.DIRECT), records[0]
            )
            package_id = add_node(
                GraphNodeKind.PACKAGE,
                package_key,
                record.name,
                {
                    "ecosystem": record.ecosystem,
                    "version": self._safe_version(record.version),
                },
            )
            result.dependencies.extend(records)
            for item in records:
                add_edge(
                    project_node,
                    package_id,
                    GraphRelation.DEPENDS_ON,
                    evidence_type=EvidenceType.DEPENDENCY_MANIFEST,
                    source_uri=item.manifest_path,
                    location=(item.manifest_path, item.line) if item.line is not None else None,
                    limitations=("清单声明或锁文件条目；不证明已安装、已导入或已调用",),
                    properties={
                        "dependency_kind": item.kind.value,
                        "ecosystem": item.ecosystem,
                        **({"dependency_scope": item.scope} if item.scope else {}),
                        **({"condition": item.condition} if item.condition else {}),
                    },
                )
            library = library_id_for_package(record.name, record.ecosystem)
            if library is not None:
                library_id = add_node(
                    GraphNodeKind.LIBRARY,
                    f"library:{library}",
                    self._library_label(library),
                    {"library_id": library},
                )
                add_edge(
                    package_id,
                    library_id,
                    GraphRelation.PROVIDES_LIBRARY,
                    evidence_type=EvidenceType.DEPENDENCY_MANIFEST,
                    source_uri=record.manifest_path,
                    location=(record.manifest_path, record.line)
                    if record.line is not None
                    else None,
                    limitations=("包名与登记库同名只是关联线索；版本、实际加载和符号来源未验证",),
                    properties={"ecosystem": record.ecosystem},
                )

        # API, library, algorithm and exact asset nodes come only from confirmed
        # findings. Asset identity is computed with the same function used by
        # the inventory, so a graph node's asset_id opens the persisted asset.
        asset_by_finding = {
            finding_id: aggregate.asset
            for aggregate in aggregate_assets(project.project_id, list(findings))
            for finding_id in aggregate.finding_ids
        }
        for finding in findings:
            if not finding.is_confirmed:
                continue
            asset = asset_by_finding.get(finding.finding_id)
            asset_id = None if asset is None else asset.asset_id
            source_id = add_node(
                GraphNodeKind.SOURCE_FILE,
                f"file:{finding.location.path}",
                finding.location.path,
                {"path": finding.location.path},
            )
            if asset_id is not None:
                node_asset_refs[source_id].add(asset_id)
            library = finding.library
            api_library_id: str | None = None
            if library:
                api_library_id = add_node(
                    GraphNodeKind.LIBRARY,
                    f"library:{library}",
                    self._library_label(library),
                    {"library_id": library},
                )
            api_key = f"api:{library or 'unknown'}:{finding.symbol}"
            api_id = add_node(
                GraphNodeKind.API,
                api_key,
                finding.symbol,
                {"library_id": library or "unknown", "language": finding.language.value},
            )
            if asset_id is not None:
                node_asset_refs[api_id].add(asset_id)
            add_edge(
                source_id,
                api_id,
                GraphRelation.CALLS_API,
                evidence_type=EvidenceType.AST_CALL,
                source_uri=finding.location.path,
                location=(finding.location.path, finding.location.line_start),
                rule_id=finding.rule_id,
                limitations=("仅证明静态源码存在该调用点；不证明运行时执行或参数安全",),
                properties={"symbol": finding.symbol},
            )
            if api_library_id is not None:
                add_edge(
                    source_id,
                    api_library_id,
                    GraphRelation.USES_LIBRARY,
                    evidence_type=EvidenceType.AST_CALL,
                    source_uri=finding.location.path,
                    location=(finding.location.path, finding.location.line_start),
                    rule_id=finding.rule_id,
                    limitations=("库归属来自规则声明和调用点；未验证实际链接来源或运行时加载",),
                    properties={"library_id": library or "unknown"},
                )
            if finding.algorithm not in {"unknown", NOT_APPLICABLE}:
                algorithm_id = add_node(
                    GraphNodeKind.ALGORITHM,
                    f"algorithm:{finding.algorithm}",
                    self._algorithm_label(finding.algorithm),
                    {"algorithm_id": finding.algorithm},
                )
                if asset_id is not None:
                    node_asset_refs[algorithm_id].add(asset_id)
                add_edge(
                    api_id,
                    algorithm_id,
                    GraphRelation.IMPLEMENTS_ALGORITHM,
                    evidence_type=EvidenceType.AST_CALL,
                    source_uri=finding.location.path,
                    location=(finding.location.path, finding.location.line_start),
                    rule_id=finding.rule_id,
                    limitations=("算法来自该规则命中的语义结论；未证明运行时实际使用或强度",),
                    properties={"algorithm_id": finding.algorithm},
                )
            if asset_id is None or asset is None:
                continue
            asset_node_id = add_node(
                GraphNodeKind.ASSET,
                f"asset:{asset_id}",
                f"{finding.algorithm} · {finding.usage.value} · {finding.operation.value}",
                {
                    "asset_id": asset_id,
                    "algorithm_id": finding.algorithm,
                    "usage_type": finding.usage.value,
                    "operation": finding.operation.value,
                    "library_id": finding.library or "unknown",
                    "finding_status": finding.finding_status.value,
                },
            )
            node_asset_refs[asset_node_id].add(asset_id)
            add_edge(
                source_id,
                asset_node_id,
                GraphRelation.CONTAINS,
                evidence_type=EvidenceType.SOURCE_TEXT,
                source_uri=finding.location.path,
                location=(finding.location.path, finding.location.line_start),
                limitations=("资产节点表示一个静态调用点；不证明运行时执行",),
                properties={"asset_id": asset_id},
            )
            if finding.algorithm not in {"unknown", NOT_APPLICABLE}:
                algorithm_id = stable_id(
                    "nod",
                    project.project_id,
                    GraphNodeKind.ALGORITHM.value,
                    f"algorithm:{finding.algorithm}",
                )
                if algorithm_id in nodes:
                    add_edge(
                        asset_node_id,
                        algorithm_id,
                        GraphRelation.IMPLEMENTS_ALGORITHM,
                        evidence_type=EvidenceType.AST_CALL,
                        source_uri=finding.location.path,
                        location=(finding.location.path, finding.location.line_start),
                        rule_id=finding.rule_id,
                        limitations=("资产到算法的关联来自静态规则结论；未证明运行时使用",),
                        properties={"asset_id": asset_id, "algorithm_id": finding.algorithm},
                    )

        for node_id, asset_ids in node_asset_refs.items():
            node = nodes.get(node_id)
            if node is None:
                continue
            nodes[node_id] = node.model_copy(
                update={
                    "properties": {
                        **node.properties,
                        "asset_ids": ",".join(sorted(asset_ids)),
                    }
                }
            )

        keys = stored_package_keys
        direct_keys = {
            key
            for key in stored_package_keys
            for record in package_groups[key]
            if record.kind is DependencyKind.DIRECT
        }
        transitive_keys = {
            key
            for key in stored_package_keys
            for record in package_groups[key]
            if record.kind is DependencyKind.TRANSITIVE and key not in direct_keys
        }
        result.dependency_count = len(keys)
        result.direct_dependencies = len(direct_keys)
        result.transitive_dependencies = len(transitive_keys)
        validated = validate_graph(
            list(nodes.values()), edges, max_nodes=self._max_nodes, max_edges=self._max_edges
        )
        result.nodes = validated.nodes
        result.edges = validated.edges
        result.link_hints = sum(
            1 for edge in validated.edges if edge.relation is GraphRelation.LINK_HINT
        )
        result.warnings.extend(validated.warnings)
        result.errors.extend(validated.errors)
        result.truncated = result.truncated or validated.truncated
        return result

    def _read_manifest(self, root: Path, manifest_path: str) -> str:
        full = root.joinpath(*PurePosixPath(manifest_path).parts)
        ensure_within_root(full, root)
        if not full.is_file():
            raise FileNotFoundError(f"manifest does not exist: {manifest_path}")
        if full.stat().st_size > self._max_manifest_bytes:
            raise OSError(f"manifest exceeds {self._max_manifest_bytes} bytes and was not parsed")
        return full.read_text(encoding="utf-8")

    @staticmethod
    def _package_key(record: DependencyRecord) -> str:
        name = record.name.strip().lower().replace("_", "-")
        return f"package:{record.ecosystem}:{name}"

    @staticmethod
    def _safe_version(value: str | None) -> str:
        if not value:
            return ""
        return value if _SAFE_VERSION.fullmatch(value) else ""

    def _library_label(self, library_id: str) -> str:
        entry = self._registry.libraries.get(library_id)
        return library_id if entry is None else entry.name

    def _algorithm_label(self, algorithm_id: str) -> str:
        entry = self._registry.algorithms.get(algorithm_id)
        return algorithm_id if entry is None else entry.name
