"""Read-only PQC assessment orchestration shared by CLI, API and reports."""

from __future__ import annotations

from collections.abc import Iterable

from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.pqc import (
    PQCAssessment,
    PQCAssessmentContext,
    PQCEngine,
    PQCProjectAssessment,
)
from cryptaloom.services.assets import AssetService, asset_snapshot_digest
from cryptaloom.storage.repositories import ProjectRepository

PROJECT_LIMITATION = (
    "PQC 评估基于已发现资产、规则包和可选上下文，不是迁移完成证明、"
    "参数集选定、协议安全认证或合规结论；Guomi 是独立 profile，不沿用本结论。"
)


class PQCService:
    def __init__(
        self,
        projects: ProjectRepository,
        assets: AssetService,
        engine: PQCEngine | None = None,
    ) -> None:
        self._projects = projects
        self._assets = assets
        self._engine = engine if engine is not None else PQCEngine()

    @property
    def engine(self) -> PQCEngine:
        return self._engine

    def evaluate(
        self, asset: CryptoAsset, context: PQCAssessmentContext | None = None
    ) -> PQCAssessment:
        return self._engine.evaluate(asset, context)

    def evaluate_asset(
        self, asset_id: str, context: PQCAssessmentContext | None = None
    ) -> PQCAssessment:
        return self._engine.evaluate(self._assets.get(asset_id), context)

    def assess_project(
        self, project_id: str, context: PQCAssessmentContext | None = None
    ) -> PQCProjectAssessment:
        self._projects.get(project_id)
        return self.assess_snapshot(project_id, self._assets.for_project(project_id), context)

    def assess_snapshot(
        self,
        project_id: str,
        assets: Iterable[CryptoAsset],
        context: PQCAssessmentContext | None = None,
    ) -> PQCProjectAssessment:
        """Assess an explicit asset snapshot without reading the live inventory."""
        effective = context if context is not None else PQCAssessmentContext()
        snapshot = tuple(assets)
        items = self._engine.evaluate_many(snapshot, effective)
        return PQCProjectAssessment(
            project_id=project_id,
            rule_pack_id=self._engine.pack.rule_pack_id,
            rule_pack_version=self._engine.pack.rule_pack_version,
            context=effective,
            context_digest=effective.digest,
            snapshot_digest=asset_snapshot_digest(snapshot),
            total=len(items),
            items=items,
            limitation=PROJECT_LIMITATION,
        )
