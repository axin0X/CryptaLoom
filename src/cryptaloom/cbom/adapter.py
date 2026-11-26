"""Read-only CBOM adapter: internal report payload -> CycloneDX 1.7 BOM.

The adapter consumes the exact payload produced by
:meth:`cryptaloom.services.reports.ReportService.build` (the single source of
truth shared by JSON/HTML/SARIF/Web) and returns a derived BOM plus explicit
warnings. It never writes to the database, never mutates the payload, and never
invents standard fields: anything the standard cannot express is kept under the
``cryptaloom:`` property namespace or reported as a warning (ADR-0018,
``docs/architecture/cbom-mapping.md``).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from cryptaloom.cbom import mapping

#: Property namespace for all CryptaLoom extensions.
NS = "cryptaloom:"

_SERIAL_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/axin0X/CryptaLoom")


@dataclass(frozen=True)
class CbomWarning:
    """One export warning; ``count`` aggregates repeated occurrences."""

    code: str
    message: str
    count: int = 1


@dataclass
class _Warnings:
    items: dict[str, CbomWarning] = field(default_factory=dict)

    def add(self, code: str, message: str, count: int = 1) -> None:
        existing = self.items.get(code)
        if existing is None:
            self.items[code] = CbomWarning(code=code, message=message, count=count)
        else:
            self.items[code] = CbomWarning(
                code=code, message=existing.message, count=existing.count + count
            )

    def ordered(self) -> tuple[CbomWarning, ...]:
        return tuple(self.items[code] for code in sorted(self.items))


@dataclass(frozen=True)
class CbomExport:
    """Derived BOM document, warnings and a human-readable export summary."""

    bom: dict[str, Any]
    warnings: tuple[CbomWarning, ...]
    summary: dict[str, Any]


def _prop(name: str, value: object) -> dict[str, str]:
    if isinstance(value, str):
        text = value
    elif isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = str(value)
    else:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return {"name": NS + name, "value": text}


def _sorted_props(props: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(props, key=lambda item: item["name"])


def _json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def build_cbom(payload: dict[str, Any]) -> CbomExport:
    """Derive a CycloneDX 1.7 CBOM from an internal report payload.

    The payload is treated as strictly read-only. Empty projects, incomplete
    scans and partially unmappable assets all produce a valid BOM; the gaps are
    surfaced through ``compositions``, properties and warnings instead of being
    hidden or fabricated.
    """
    warnings = _Warnings()
    project = payload["project"]
    root_ref = project["project_id"]
    generator = payload.get("generator", {})
    coverage = payload.get("coverage", {})
    inventory = payload.get("asset_inventory", {})
    graph = payload.get("graph", {})

    components: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    # -- project root component (metadata.component) -------------------------
    root_props = [
        _prop("scope", coverage.get("scope")),
        _prop("coverage_statistics", coverage.get("statistics", {})),
        _prop("findings_breakdown", coverage.get("findings_breakdown", {})),
        _prop("truncation", coverage.get("truncation", {})),
    ]
    root_component: dict[str, Any] = {
        "type": "application",
        "bom-ref": root_ref,
        "name": project["name"],
        "properties": _sorted_props(root_props),
    }

    # -- library / package components from graph nodes -----------------------
    node_ref_by_id: dict[str, str] = {}
    for node in graph.get("nodes", []):
        kind = node.get("kind")
        if kind == "project":
            node_ref_by_id[node["node_id"]] = root_ref
            continue
        if kind not in {"package", "library"}:
            continue
        ref = node["node_id"]
        node_ref_by_id[ref] = ref
        if ref in seen_refs:
            continue
        seen_refs.add(ref)
        key = node.get("key", "")
        props = node.get("properties", {})
        if kind == "package":
            # key = "package:<ecosystem>:<name>" (name may contain ':')
            parts = key.split(":", 2)
            ecosystem = parts[1] if len(parts) >= 3 else None
            name = parts[2] if len(parts) >= 3 else node.get("label", key)
        else:
            ecosystem = None
            name = key.split(":", 1)[1] if ":" in key else node.get("label", key)
        version = props.get("version")
        version_text = str(version) if version not in {None, "", "unknown"} else None
        component: dict[str, Any] = {
            "type": "library",
            "bom-ref": ref,
            "name": name,
            "properties": _sorted_props(
                [
                    _prop("node_kind", kind),
                    *([_prop("ecosystem", ecosystem)] if ecosystem else []),
                ]
            ),
        }
        if version_text:
            component["version"] = version_text
        purl = mapping.purl(ecosystem, name, version_text)
        if purl:
            component["purl"] = purl
        components.append(component)

    # -- cryptographic asset components --------------------------------------
    asset_count = 0
    unmapped_families = 0
    ambiguous_families = 0
    for item in inventory.get("items", []):
        ref = item["asset_id"]
        if ref in seen_refs:
            # Stable ids already deduplicate; defensive only.
            continue
        seen_refs.add(ref)
        asset_count += 1
        components.append(_asset_component(item, warnings))
        family_status = mapping.algorithm_family_status(
            item.get("algorithm_id", "unknown"),
            item.get("usage_type", "unknown"),
            item.get("parameters", {}),
        )
        if family_status == "unmapped":
            unmapped_families += 1
        elif family_status == "ambiguous":
            ambiguous_families += 1

    if unmapped_families:
        warnings.add(
            "unmapped_algorithm_family",
            f"{unmapped_families} 个资产的内部算法 ID 未命中官方 algorithmFamily 枚举，"
            "已省略该标准字段并保留 cryptaloom:algorithm_id。",
            count=unmapped_families,
        )

    components.sort(key=lambda component: component["bom-ref"])

    # -- dependencies (supply-chain edges only) ------------------------------
    exported_relations = {"depends_on", "provides_library"}
    skipped_edges = 0
    depends: dict[str, set[str]] = {}
    for edge in graph.get("edges", []):
        relation = edge.get("relation")
        if relation not in exported_relations:
            skipped_edges += 1
            continue
        source = node_ref_by_id.get(edge["source_id"])
        target = node_ref_by_id.get(edge["target_id"])
        if source is None or target is None or source == target:
            skipped_edges += 1
            continue
        depends.setdefault(source, set()).add(target)
    if skipped_edges:
        warnings.add(
            "evidence_edges_not_exported",
            f"{skipped_edges} 条证据边（link_hint/calls_api/uses_library/implements_algorithm/"
            "contains 或端点未导出）未进入 dependencies；CBOM dependencies 只表达供应链声明。",
            count=skipped_edges,
        )
    dependencies = [
        {"ref": ref, "dependsOn": sorted(targets)} for ref, targets in sorted(depends.items())
    ]

    # -- compositions (scan completeness) ------------------------------------
    aggregate = _aggregate(payload, coverage)
    compositions = [{"aggregate": aggregate, "assemblies": [root_ref]}]

    # -- BOM-level warnings --------------------------------------------------
    warnings.add(
        "security_level_not_derived",
        "classicalSecurityLevel / nistQuantumSecurityLevel 已省略：注册表只回答“是什么”，"
        "不回答“够不够安全”，无数据来源，不猜测。",
    )
    warnings.add(
        "execution_context_not_derived",
        "executionEnvironment / implementationPlatform / certificationLevel 已省略："
        "静态分析无法证明运行环境、平台与认证级别。",
    )
    warnings.add(
        "reserved_asset_types_not_emitted",
        "certificate / protocol / related-crypto-material 三类 assetType 的映射规则已定义"
        "（cbom-mapping.md §6），但 v1.2 不产出：扫描报告不含证书实体、协议端点与密钥材料。",
    )
    truncation = coverage.get("truncation", {})
    if truncation.get("findings_truncated"):
        warnings.add(
            "findings_truncated",
            f"报告导出上限之外还有 {truncation.get('findings_dropped', 0)} 条命中未导出。",
        )
    if any(value is None for value in truncation.values() if not isinstance(value, (bool, str))):
        warnings.add(
            "legacy_scan_missing_counters",
            "旧扫描缺少部分截断计数键，properties 中以 null 表示“未记录”，不是 0。",
        )

    ordered_warnings = warnings.ordered()

    # -- envelope ------------------------------------------------------------
    serial = uuid.uuid5(_SERIAL_NAMESPACE, f"{root_ref}:{payload.get('scan_id', '')}")
    metadata: dict[str, Any] = {
        "timestamp": payload.get("generated_at"),
        "tools": {
            "components": [
                {
                    "type": "application",
                    "name": generator.get("name", "CryptaLoom"),
                    "version": generator.get("version", "unknown"),
                }
            ]
        },
        "component": root_component,
        "properties": _sorted_props(
            [
                _prop("scan_id", payload.get("scan_id")),
                _prop("report_schema", payload.get("report_schema")),
                _prop("scanner_version", payload.get("scanner_version")),
                _prop("rule_pack_versions", payload.get("rule_pack_versions", {})),
                _prop("asset_scope", inventory.get("asset_scope")),
                _prop("asset_snapshot", inventory.get("snapshot")),
                _prop(
                    "export_warnings",
                    [
                        {"code": w.code, "message": w.message, "count": w.count}
                        for w in ordered_warnings
                    ],
                ),
            ]
        ),
    }
    bom: dict[str, Any] = {
        "bomFormat": "CycloneDX",
        "specVersion": mapping.SPEC_VERSION,
        "serialNumber": f"urn:uuid:{serial}",
        "version": 1,
        "metadata": metadata,
        "components": components,
        "dependencies": dependencies,
        "compositions": compositions,
    }

    summary = {
        "spec_version": mapping.SPEC_VERSION,
        "exporter_version": generator.get("version", "unknown"),
        "components_total": len(components) + 1,
        "cryptographic_assets": asset_count,
        "library_components": len(components) - asset_count,
        "dependencies": len(dependencies),
        "completeness": aggregate,
        "warnings_total": sum(w.count for w in ordered_warnings),
        "warning_codes": [w.code for w in ordered_warnings],
        "ambiguous_algorithm_families": ambiguous_families,
        "reserved_asset_types_not_emitted": [
            "certificate",
            "protocol",
            "related-crypto-material",
        ],
    }
    return CbomExport(bom=bom, warnings=ordered_warnings, summary=summary)


def _aggregate(payload: dict[str, Any], coverage: dict[str, Any]) -> str:
    status = payload.get("status")
    if status not in {"completed", "partial"}:
        return "unknown"
    statistics = coverage.get("statistics", {})
    truncation = coverage.get("truncation", {})
    truncated = bool(statistics.get("truncated")) or bool(truncation.get("scope_truncated"))
    if status == "partial" or truncated:
        return "incomplete"
    return "complete"


def _asset_component(item: dict[str, Any], warnings: _Warnings) -> dict[str, Any]:
    algorithm_id = item.get("algorithm_id", "unknown")
    usage = item.get("usage_type", "unknown")
    operation = item.get("operation", "unknown")
    parameters = item.get("parameters", {}) or {}
    direction = parameters.get("direction")
    block_mode = parameters.get("mode")
    # Java ``Cipher.init`` historically stored ENCRYPT_MODE/DECRYPT_MODE under
    # ``mode``, which is the key direction, not the block-cipher mode. Accept
    # both the corrected ``direction`` field and legacy rows without emitting
    # a bogus standard ``mode: other``.
    if (
        direction is None
        and isinstance(block_mode, str)
        and block_mode.lower()
        in {
            "encrypt",
            "decrypt",
        }
    ):
        direction = block_mode
        block_mode = None

    algo_props: dict[str, Any] = {
        "primitive": mapping.primitive(usage, mapping.internal_family(algorithm_id)),
        "cryptoFunctions": mapping.crypto_functions(operation),
    }
    family_status = mapping.algorithm_family_status(algorithm_id, usage, parameters)
    family = mapping.algorithm_family(algorithm_id, usage, parameters)
    if family is not None:
        algo_props["algorithmFamily"] = family
    parameter_set = mapping.parameter_set_identifier(algorithm_id, parameters)
    if parameter_set is not None:
        algo_props["parameterSetIdentifier"] = parameter_set
    mode, mode_raw = mapping.normalise_mode(block_mode)
    if mode is not None:
        algo_props["mode"] = mode
    if mode_raw is not None:
        warnings.add(
            "unknown_mode",
            f"资产 {item['asset_id']} 的模式 {mode_raw!r} 无法归一化到标准枚举，mode=other，"
            "原值保留在 cryptaloom:parameters。",
        )
    padding = mapping.normalise_padding(parameters.get("padding"))
    if padding is not None:
        algo_props["padding"] = padding
    curve_raw = parameters.get("curve")
    official_curve, unmapped_curve = mapping.elliptic_curve(curve_raw)
    if official_curve is not None:
        algo_props["ellipticCurve"] = official_curve
    if curve_raw not in {None, ""}:
        algo_props["curve"] = str(curve_raw)
    if unmapped_curve is not None:
        warnings.add(
            "unmapped_curve",
            f"资产 {item['asset_id']} 的曲线 {unmapped_curve!r} 未命中官方 ellipticCurve 枚举，"
            "已省略该标准字段，原值保留在 curve 与 cryptaloom:parameters。",
        )

    evidence = item.get("evidence") or []
    representative = evidence[0] if evidence else {}
    props = [
        _prop("asset_id", item["asset_id"]),
        _prop("algorithm_id", algorithm_id),
        _prop("usage_type", usage),
        _prop("operation", operation),
        _prop("confidence_level", item.get("confidence_level")),
        _prop("finding_status", item.get("finding_status")),
        _prop("review_status", item.get("review_status")),
        _prop("evidence_types", representative.get("evidence_types", [])),
        _prop("finding_count", item.get("finding_count", len(evidence))),
        _prop("unknown_fields", item.get("unknown_fields", [])),
        _prop("limitations", item.get("limitations", [])),
        _prop("is_current", item.get("is_current", True)),
        _prop("parameters", parameters),
    ]
    if item.get("first_seen_scan_id"):
        props.append(_prop("first_seen_scan_id", item["first_seen_scan_id"]))
    if item.get("last_seen_scan_id"):
        props.append(_prop("last_seen_scan_id", item["last_seen_scan_id"]))
    if family_status == "ambiguous":
        props.append(_prop("algorithm_family_status", "ambiguous"))
    if direction not in {None, ""}:
        props.append(_prop("direction", str(direction).lower()))
    if representative.get("excerpt_digest"):
        props.append(_prop("excerpt_digest", representative["excerpt_digest"]))
    for index, location in enumerate(item.get("source_locations", []) or []):
        line_end = location.get("line_end")
        suffix = f"-{line_end}" if line_end else ""
        props.append(
            _prop(
                f"source_location:{index}",
                f"{location['path']}:{location['line_start']}{suffix}",
            )
        )

    return {
        "type": "cryptographic-asset",
        "bom-ref": item["asset_id"],
        "name": f"{algorithm_id} ({usage})",
        "cryptoProperties": {
            "assetType": "algorithm",
            "algorithmProperties": algo_props,
        },
        "properties": _sorted_props(props),
    }
