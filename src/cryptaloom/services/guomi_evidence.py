"""Orchestration for the read-only Guomi evidence report."""

from __future__ import annotations

from cryptaloom.certificates import CertificateSummary
from cryptaloom.guomi_evidence.engine import GuomiEvidenceEngine
from cryptaloom.guomi_evidence.models import (
    GuomiEvidenceContext,
    GuomiEvidenceMapping,
    GuomiEvidenceReport,
    GuomiStandardCatalog,
)
from cryptaloom.policies.guomi import GuomiAssessmentContext
from cryptaloom.services.assets import AssetService
from cryptaloom.services.guomi import GuomiService
from cryptaloom.storage.repositories import ProjectRepository


class GuomiEvidenceService:
    """Compose project assets with explicitly supplied certificate/TLCP evidence."""

    def __init__(
        self,
        projects: ProjectRepository,
        assets: AssetService,
        guomi: GuomiService,
        engine: GuomiEvidenceEngine | None = None,
    ) -> None:
        self._projects = projects
        self._assets = assets
        self._guomi = guomi
        self._engine = engine if engine is not None else GuomiEvidenceEngine()

    @property
    def catalog(self) -> GuomiStandardCatalog:
        return self._engine.catalog

    @property
    def mapping(self) -> GuomiEvidenceMapping:
        return self._engine.mapping

    def evaluate_project(
        self,
        project_id: str,
        *,
        system_level: int = 3,
        certificate_paths: tuple[str, ...] = (),
        tlcp_paths: tuple[str, ...] = (),
        probe_tools: bool = False,
        context: GuomiAssessmentContext | None = None,
    ) -> GuomiEvidenceReport:
        self._projects.get(project_id)
        assets = tuple(self._assets.for_project(project_id))
        assessment = self._guomi.assess_snapshot(project_id, assets, context)
        evidence = self._guomi.inspect_evidence(
            certificate_paths=certificate_paths,
            tlcp_paths=tlcp_paths,
            probe_tools=probe_tools,
        )
        certificate_summary = CertificateSummary.model_validate(evidence["certificates"])
        evidence_context = GuomiEvidenceContext(
            system_level=system_level,
            certificate_input=bool(certificate_paths),
            tlcp_input=bool(tlcp_paths),
            tools_probed=probe_tools,
        )
        return self._engine.evaluate(
            project_id=project_id,
            context=evidence_context,
            assets=assets,
            assessment=assessment,
            certificate_summary=certificate_summary,
            tlcp_configs=tuple(evidence["tlcp_configs"]),
            tlcp_errors=tuple(evidence["tlcp_errors"]),
            tools=evidence["tools"],
        )
