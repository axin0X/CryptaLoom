"""Aggregated numbers for the Dashboard.

Every number here is a ``COUNT`` over rows written by a real traversal or a real
rule match. Two honesty rules apply:

* the "detection unavailable" placeholder exists only for a service that was
  built without a rule registry. When detection is wired, the dashboard reports
  the counts it actually has;
* ``assets.measured`` counts **rule hits**, not de-duplicated assets. The same
  call seen in three scans is three hits and one asset. The API adds
  ``asset_inventory`` separately (v0.5) so the two numbers cannot be conflated
  (PROJECT_PLAN §9.1).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from cryptaloom.core.config import AppPaths
from cryptaloom.core.enums import RuleType
from cryptaloom.rules.registry import RuleRegistry
from cryptaloom.storage.repositories import (
    FindingRepository,
    ProjectRepository,
    ScanRepository,
)

ASSET_UNAVAILABLE_REASON = "本次运行的扫描服务没有装配规则注册表，因此没有密码资产识别结果可展示"

FINDINGS_NOT_ASSETS_NOTE = (
    "统计对象是规则命中条目，不等于去重后的密码资产；"
    "同一调用点在多次扫描中会被重复计数，去重资产从 v0.5 起单独见 asset_inventory"
)

STATIC_ONLY_NOTE = "命中仅表示静态分析发现了该调用点，不表示运行时确实执行到该路径"


def build_summary(
    projects: ProjectRepository,
    scans: ScanRepository,
    paths: AppPaths,
    *,
    findings: FindingRepository | None = None,
    registry: RuleRegistry | None = None,
) -> dict[str, Any]:
    """Return dashboard counters plus the scope they were computed over."""
    scan_counts: dict[str, Any] = dict(scans.counts())
    # The Dashboard needs the actual latest run, not a front-end guess or an
    # optional field that silently disappears from the response model.
    scan_counts["recent"] = [run.model_dump(mode="json") for run in scans.recent(limit=1)]
    coverage = scans.coverage_totals()
    return {
        "projects": {"total": projects.count()},
        "scans": scan_counts,
        "coverage": {
            "files_scanned": coverage["files"],
            "bytes_scanned": coverage["bytes"],
            "languages": scans.language_totals(),
            "note": "跨全部已保存扫描累计；同一文件被扫两次会计两次",
        },
        "assets": _assets_block(findings),
        "detection": _detection_block(registry),
        "data_dir": str(paths.data_dir),
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _assets_block(findings: FindingRepository | None) -> dict[str, Any]:
    if findings is None:
        return {"available": False, "reason": ASSET_UNAVAILABLE_REASON}
    return {
        "available": True,
        "measured": findings.totals(),
        "note": FINDINGS_NOT_ASSETS_NOTE,
        "limitation": STATIC_ONLY_NOTE,
    }


def _detection_block(registry: RuleRegistry | None) -> dict[str, Any]:
    if registry is None:
        return {"enabled": False, "rules": 0, "rule_packs": {}}
    stats = registry.stats()
    return {
        "enabled": True,
        "rules": stats["rules"],
        "api_detection_rules": stats["api_detection_rules"],
        "algorithm_registry_rules": stats["algorithm_registry_rules"],
        "library_rules": stats["library_rules"],
        "symbols": stats["symbols"],
        "rule_packs": registry.version_map(),
        "languages": sorted(
            {
                rule.language.value
                for rule in registry.rules
                if rule.rule_type is RuleType.API_DETECTION
            }
        ),
        "note": (
            "C++ 继承 C 规则集；Java 源码按 JCA/Provider 规则分析，JAR 字节码只通过 "
            "jar inspect；其他语言不分析，未分析的文件不计入命中"
        ),
    }
