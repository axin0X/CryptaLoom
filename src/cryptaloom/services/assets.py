"""Project-level crypto asset inventory and human review workflow."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from cryptaloom.core.enums import ReviewStatus
from cryptaloom.core.models import CryptoAsset, Finding
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.storage.repositories import (
    AssetListView,
    AssetRepository,
    FindingRepository,
    ProjectRepository,
)

#: Bumped whenever the aggregation key changes. Projects migrated from schema
#: v5 carry 0, which forces one rebuild from findings before serving stale ids.
ASSET_IDENTITY_VERSION = 2


def asset_snapshot_digest(assets: Iterable[CryptoAsset]) -> str:
    """Fingerprint the asset snapshot an assessment was computed from.

    Covers identity, freshness and evidence volume: a scan that adds, removes
    or re-sees assets changes the digest, so a paginated client can detect
    that two pages were served from different snapshots. Review decisions are
    deliberately excluded — they do not change assessment inputs.
    """
    rows = sorted(
        f"{asset.asset_id}|{asset.last_seen_scan_id or ''}|{asset.finding_count}"
        for asset in assets
    )
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


class AssetService:
    """Keep asset rows derived from findings and expose consistent list/detail data."""

    def __init__(
        self,
        projects: ProjectRepository,
        findings: FindingRepository,
        assets: AssetRepository,
    ) -> None:
        self._projects = projects
        self._findings = findings
        self._assets = assets

    def rebuild(self, project_id: str) -> int:
        self._projects.get(project_id)
        aggregates = aggregate_assets(project_id, self._findings.for_project(project_id))
        count = self._assets.replace_project(project_id, aggregates)
        self._projects.set_asset_identity_version(project_id, ASSET_IDENTITY_VERSION)
        return count

    def ensure_project(self, project_id: str) -> None:
        """Backfill or re-key assets when findings outlive an older identity.

        Older projects may have no asset rows at all, or rows keyed with a
        line number and all parameters. Both cases are repaired
        here, while accepted/rejected decisions are transferred by evidence
        overlap inside :meth:`AssetRepository.replace_project`.
        """
        project = self._projects.get(project_id)
        if project.asset_identity_version >= ASSET_IDENTITY_VERSION:
            return
        if self._findings.count_for_project(project_id) == 0:
            self._projects.set_asset_identity_version(project_id, ASSET_IDENTITY_VERSION)
            return
        self.rebuild(project_id)

    def ensure_all(self) -> None:
        for project in self._projects.list_all():
            self.ensure_project(project.project_id)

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
        include_stale: bool = False,
    ) -> AssetListView:
        if project_id is not None:
            self.ensure_project(project_id)
        else:
            self.ensure_all()
        return self._assets.query(
            project_id=project_id,
            query=query,
            algorithm=algorithm,
            usage=usage,
            operation=operation,
            library=library,
            confidence=confidence,
            finding_status=finding_status,
            review_status=review_status,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
            current_only=not include_stale,
        )

    def for_project(self, project_id: str, *, include_stale: bool = False) -> list[CryptoAsset]:
        self.ensure_project(project_id)
        return self._assets.for_project(project_id, current_only=not include_stale)

    def review_index(self, project_id: str) -> dict[str, ReviewStatus]:
        """Current review decisions keyed by deterministic asset id.

        A scan-scoped report recomputes the inventory from findings up to that
        scan; human decisions still live on the project-level asset with the
        same id, so they must be overlaid without using the latest asset set.
        """
        self.ensure_project(project_id)
        return {
            asset.asset_id: asset.review_status
            for asset in self._assets.for_project(project_id, current_only=False)
        }

    def summary(self, project_id: str | None = None) -> dict[str, object]:
        if project_id is not None:
            self.ensure_project(project_id)
        else:
            self.ensure_all()
        return self._assets.summary(project_id)

    def get(self, asset_id: str) -> CryptoAsset:
        asset = self._assets.get(asset_id)
        if asset.project_id is not None:
            self.ensure_project(asset.project_id)
            asset = self._assets.get(asset_id)
        return asset

    def detail(self, asset_id: str) -> tuple[CryptoAsset, list[Finding]]:
        asset = self.get(asset_id)
        return asset, self._findings.for_asset(asset_id)

    def review(self, asset_ids: list[str], review: ReviewStatus) -> list[CryptoAsset]:
        return self._assets.update_review(asset_ids, review)
