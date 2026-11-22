"""Before/after scan comparison for migration evidence.

The engine is intentionally conservative. A source asset that disappears is
never called migrated unless the after scan completed over the same path and a
planned target algorithm is observed there. Anything else is ``uncovered`` or
``removed``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime

from cryptaloom.core.enums import ScanStatus, UsageType
from cryptaloom.core.models import CryptoAsset, ScanRun
from cryptaloom.validation.models import (
    ScanAssetRef,
    ScanComparison,
    ScanMigrationPair,
)

_COMPLETE = ScanStatus.COMPLETED


class ScanComparisonEngine:
    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))

    def compare(
        self,
        *,
        before_scan: ScanRun,
        after_scan: ScanRun,
        before_assets: Iterable[CryptoAsset],
        after_assets: Iterable[CryptoAsset],
        before_paths: Mapping[str, Iterable[str]],
        after_paths: Iterable[str],
        target_families: tuple[str, ...],
    ) -> ScanComparison:
        after_set = {item.asset_id: item for item in after_assets}
        before_set = {item.asset_id: item for item in before_assets}
        scanned_paths = {self._normalise_path(item) for item in after_paths}
        coverage_complete = after_scan.status is _COMPLETE and (
            after_scan.scope is None or not after_scan.scope.truncated
        )

        migrated: list[ScanMigrationPair] = []
        remaining: list[ScanAssetRef] = []
        uncovered: list[ScanAssetRef] = []
        removed: list[ScanAssetRef] = []
        used_after: set[str] = set()

        for asset_id, asset in before_set.items():
            if asset_id in after_set:
                remaining.append(self._ref(after_set[asset_id]))
                used_after.add(asset_id)
                continue
            paths = self._asset_paths(asset, before_paths)
            if not coverage_complete or not paths or not paths.issubset(scanned_paths):
                uncovered.append(self._ref(asset, paths))
                continue
            target = self._find_target(
                paths=paths,
                after_assets=after_set,
                target_families=target_families,
                used_after=used_after,
            )
            if target is None:
                removed.append(self._ref(asset, paths))
                continue
            shared = tuple(sorted(paths.intersection(self._asset_paths(target, {}))))
            if not shared:
                removed.append(self._ref(asset, paths))
                continue
            migrated.append(
                ScanMigrationPair(
                    source=self._ref(asset, paths),
                    target=self._ref(target),
                    shared_paths=shared,
                )
            )
            used_after.add(target.asset_id)

        new = [
            self._ref(asset)
            for asset_id, asset in after_set.items()
            if asset_id not in before_set and asset_id not in used_after
        ]

        limitations: list[str] = []
        if not coverage_complete:
            limitations.append(
                "迁移后扫描未 completed 或其范围被截断：消失资产只列为 uncovered，不判为 migrated。"
            )
        limitations.append(
            "migrated 表示同一路径观察到计划目标算法，不等于密码学等价、协议兼容或人工变更已审计。"
        )
        limitations.append(
            "removed 表示该资产未在迁移后范围内观察到，不等于已迁移，也不证明文件被删除。"
        )
        if before_set and not scanned_paths:
            limitations.append(
                "迁移后扫描未记录任何 source/manifest 路径，所有源资产只能列为 uncovered。"
            )
        return ScanComparison(
            before_scan_id=before_scan.scan_id,
            after_scan_id=after_scan.scan_id,
            before_status=before_scan.status.value,
            after_status=after_scan.status.value,
            migrated=tuple(migrated),
            remaining=tuple(remaining),
            uncovered=tuple(uncovered),
            new=tuple(new),
            removed=tuple(removed),
            coverage_complete=coverage_complete,
            limitations=tuple(limitations),
            computed_at=self._clock(),
        )

    @staticmethod
    def _normalise_path(path: str) -> str:
        return path.replace("\\", "/").strip("/")

    def _asset_paths(self, asset: CryptoAsset, paths: Mapping[str, Iterable[str]]) -> set[str]:
        fallback = paths.get(asset.asset_id, ())
        locations = {self._normalise_path(item.path) for item in asset.source_locations}
        if locations:
            return locations
        return {self._normalise_path(item) for item in fallback}

    def _ref(self, asset: CryptoAsset, paths: Iterable[str] | None = None) -> ScanAssetRef:
        if paths is None:
            paths = {item.path for item in asset.source_locations}
        return ScanAssetRef(
            asset_id=asset.asset_id,
            algorithm_id=asset.algorithm_id,
            usage_type=asset.usage_type,
            paths=tuple(sorted({self._normalise_path(item) for item in paths})),
        )

    def _find_target(
        self,
        *,
        paths: set[str],
        after_assets: Mapping[str, CryptoAsset],
        target_families: tuple[str, ...],
        used_after: set[str],
    ) -> CryptoAsset | None:
        for asset_id, asset in after_assets.items():
            if asset_id in used_after:
                continue
            if not self._matches_family(asset, target_families):
                continue
            if paths.intersection(self._asset_paths(asset, {})):
                return asset
        return None

    @staticmethod
    def _matches_family(asset: CryptoAsset, families: tuple[str, ...]) -> bool:
        algorithm = asset.algorithm_id.casefold().replace("_", "-")
        for family in families:
            folded = family.casefold().replace("_", "-")
            if not folded:
                continue
            if algorithm == folded or algorithm.startswith(f"{folded}-"):
                return True
        return False


def default_target_families(usages: Iterable[UsageType]) -> tuple[str, ...]:
    """Conservative family set when no plan tasks are available.

    A caller with a plan should pass the plan's candidate families instead;
    this helper exists only for ad-hoc comparisons.
    """

    found = set(usages)
    if found & {
        UsageType.DIGITAL_SIGNATURE,
        UsageType.SIGNATURE_VERIFICATION,
        UsageType.CERTIFICATE,
    }:
        return ("ml-dsa", "sm2")
    if found & {
        UsageType.KEY_EXCHANGE,
        UsageType.KEY_ENCAPSULATION,
        UsageType.PUBLIC_KEY_ENCRYPTION,
    }:
        return ("ml-kem", "sm2")
    return ()
