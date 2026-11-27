"""Project management.

A project is the authorisation boundary: the user names one directory and every
later scan is confined to it. This service therefore
validates the root *before* storing it - registering a path that does not exist
or is a file would produce scans that can only fail.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from cryptaloom.core.config import AppPaths
from cryptaloom.core.errors import ConfigurationError, ConflictError, NotFoundError
from cryptaloom.core.ids import new_id
from cryptaloom.core.models import PlatformInfo, Project, ScanConfig
from cryptaloom.core.paths import normalize_path, resolve_real_path
from cryptaloom.storage.repositories import ProjectRepository, SettingsRepository


class ProjectService:
    """Create, list and remove projects."""

    def __init__(
        self,
        projects: ProjectRepository,
        settings: SettingsRepository,
        paths: AppPaths,
    ) -> None:
        self._projects = projects
        self._settings = settings
        self._paths = paths

    def add(
        self,
        root_path: str | Path,
        *,
        name: str | None = None,
        scan_config: ScanConfig | None = None,
        is_fixture: bool = False,
    ) -> Project:
        """Register ``root_path`` as a project.

        Raises:
            ConfigurationError: if the path does not exist or is not a directory.
            ConflictError: if the same directory is already registered.
        """
        candidate = normalize_path(root_path)
        if not candidate.exists():
            raise ConfigurationError(f"path does not exist: {candidate}")
        if not candidate.is_dir():
            raise ConfigurationError(f"path is not a directory: {candidate}")
        resolved = resolve_real_path(candidate)

        config = scan_config if scan_config is not None else self.default_scan_config()
        now = datetime.now(UTC)
        project = Project(
            project_id=new_id("prj"),
            name=name or resolved.name or str(resolved),
            root_path=str(resolved),
            created_at=now,
            updated_at=now,
            scan_config=config,
            platform_info=PlatformInfo.current(),
            is_fixture=is_fixture,
        )
        return self._projects.add(project)

    def list(self) -> list[Project]:
        return self._projects.list_all()

    def get(self, project_id: str) -> Project:
        return self._projects.get(project_id)

    def delete(self, project_id: str) -> None:
        if not self._projects.delete(project_id):
            raise NotFoundError(f"project {project_id!r} not found")

    def update_scan_config(self, project_id: str, config: ScanConfig) -> Project:
        self._projects.update_scan_config(project_id, config, datetime.now(UTC))
        return self._projects.get(project_id)

    def update(
        self,
        project_id: str,
        *,
        name: str | None = None,
        root_path: str | Path | None = None,
    ) -> Project:
        """Rename a project and/or move its registered root.

        A root change is accepted only before the project has any scan rows.
        Findings, assets and graph edges are tied to observations under the old
        directory; relabelling them onto a new directory would fabricate
        provenance. Users who need to scan a different tree can add a new
        project (or delete the old one explicitly).
        """
        current = self._projects.get(project_id)
        new_name = current.name
        if name is not None:
            new_name = name.strip()
            if not new_name:
                raise ConfigurationError("project name must not be empty")
        new_root = current.root_path
        if root_path is not None:
            candidate = normalize_path(root_path)
            if not candidate.exists():
                raise ConfigurationError(f"path does not exist: {candidate}")
            if not candidate.is_dir():
                raise ConfigurationError(f"path is not a directory: {candidate}")
            resolved = str(resolve_real_path(candidate))
            if resolved != current.root_path:
                if self._projects.scan_count(project_id) > 0:
                    raise ConflictError(
                        "project already has scan records; changing the root would "
                        "relabel observations from the old directory. Add a new "
                        "project instead."
                    )
                new_root = resolved
        if new_name == current.name and new_root == current.root_path:
            return current
        self._projects.update_identity(
            project_id,
            name=new_name,
            root_path=new_root,
            when=datetime.now(UTC),
        )
        return self._projects.get(project_id)

    def default_scan_config(self) -> ScanConfig:
        raw = self._settings.all().get("default_scan_config", {})
        return ScanConfig.model_validate(raw)

    @property
    def data_dir(self) -> Path:
        return self._paths.data_dir
