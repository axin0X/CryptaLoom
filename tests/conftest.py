"""Shared pytest fixtures and factory helpers.

Factories keep the test suite readable and make the four axes of a finding
(confidence, finding status, review status, evidence type) explicit at every
call site instead of being hidden in positional arguments.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    ReviewStatus,
    ScanStatus,
    UsageType,
)
from cryptaloom.core.hashing import excerpt_digest
from cryptaloom.core.models import (
    CryptoAsset,
    Evidence,
    Project,
    ScanConfig,
    ScanRun,
    ScanScope,
    SourceLocation,
)

BASE_TIME = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)


@pytest.fixture
def base_time() -> datetime:
    return BASE_TIME


@pytest.fixture
def make_project() -> Callable[..., Project]:
    def factory(**overrides: object) -> Project:
        payload: dict[str, object] = {
            "project_id": "prj_0123456789abcdef01234567",
            "name": "example",
            "root_path": str(_fake_root()),
            "created_at": BASE_TIME,
            "updated_at": BASE_TIME + timedelta(minutes=1),
            "scan_config": ScanConfig(),
        }
        payload.update(overrides)
        return Project.model_validate(payload)

    return factory


@pytest.fixture
def make_scan_run() -> Callable[..., ScanRun]:
    def factory(**overrides: object) -> ScanRun:
        payload: dict[str, object] = {
            "scan_id": "scn_0123456789abcdef01234567",
            "project_id": "prj_0123456789abcdef01234567",
            "status": ScanStatus.COMPLETED,
            "started_at": BASE_TIME,
            "finished_at": BASE_TIME + timedelta(seconds=30),
            "scanner_version": "0.0.1",
            "scope": ScanScope(file_count=0),
        }
        payload.update(overrides)
        return ScanRun.model_validate(payload)

    return factory


@pytest.fixture
def make_asset() -> Callable[..., CryptoAsset]:
    def factory(**overrides: object) -> CryptoAsset:
        payload: dict[str, object] = {
            "asset_id": "ast_0123456789abcdef01234567",
            "algorithm_id": "alg.rsa",
            "usage_type": UsageType.DIGITAL_SIGNATURE,
            "confidence_level": ConfidenceLevel.C2,
            "finding_status": FindingStatus.CONFIRMED_STATIC,
        }
        payload.update(overrides)
        return CryptoAsset.model_validate(payload)

    return factory


@pytest.fixture
def make_evidence() -> Callable[..., Evidence]:
    def factory(**overrides: object) -> Evidence:
        payload: dict[str, object] = {
            "evidence_id": "evd_0123456789abcdef01234567",
            "evidence_type": EvidenceType.AST_CALL,
            "source_uri": "src/app/sign.py",
            "scope": "scan scope: src/",
            "collected_at": BASE_TIME,
            "scanner_version": "0.0.1",
            "excerpt_digest": excerpt_digest("sign(private_key)"),
            "excerpt_length": 19,
            "location": SourceLocation(path="src/app/sign.py", line_start=42),
        }
        payload.update(overrides)
        return Evidence.model_validate(payload)

    return factory


@pytest.fixture
def unreviewed() -> ReviewStatus:
    return ReviewStatus.UNREVIEWED


def _fake_root() -> str:
    """Return a plausible absolute root path for the host platform."""
    return "C:/work/example" if sys.platform == "win32" else "/work/example"


# ---------------------------------------------------------------------------
# Shared fixtures: storage, services and a small real project tree
# ---------------------------------------------------------------------------
@pytest.fixture
def data_dir(tmp_path):
    """An application data directory that does not exist yet.

    Left uncreated on purpose: code under test is responsible for creating it,
    which is what makes the "unwritable data directory" paths reachable.
    """
    return tmp_path / "data"


@pytest.fixture
def database(tmp_path):
    """A migrated SQLite database in a temporary directory."""
    from cryptaloom.storage.db import Database

    db = Database(tmp_path / "db" / "cryptaloom.sqlite3")
    (tmp_path / "db").mkdir(parents=True, exist_ok=True)
    db.migrate()
    return db


@pytest.fixture
def repos(database):
    """Repositories bound to the temporary database."""
    from cryptaloom.storage.repositories import (
        AssetRepository,
        FindingRepository,
        GraphRepository,
        ProjectRepository,
        ScanRepository,
        SettingsRepository,
    )

    return {
        "projects": ProjectRepository(database),
        "scans": ScanRepository(database),
        "settings": SettingsRepository(database),
        "findings": FindingRepository(database),
        "graph": GraphRepository(database),
        "assets": AssetRepository(database),
    }


@pytest.fixture(scope="session")
def rule_registry():
    """The shipped rule packs, loaded once for the whole session."""
    from cryptaloom.rules import build_builtin_registry

    return build_builtin_registry()


@pytest.fixture
def project_service(tmp_path, repos):
    from cryptaloom.core.config import AppPaths
    from cryptaloom.services.projects import ProjectService

    return ProjectService(repos["projects"], repos["settings"], AppPaths.resolve(tmp_path / "data"))


@pytest.fixture
def scan_service(repos, rule_registry):
    """A scan service with detection wired, matching what the CLI and API build."""
    from cryptaloom.services.scans import ScanService

    return ScanService(
        repos["projects"],
        repos["scans"],
        version="0.1.0-test",
        findings=repos["findings"],
        graph=repos["graph"],
        assets=repos["assets"],
        registry=rule_registry,
    )


@pytest.fixture
def asset_service(repos):
    from cryptaloom.services.assets import AssetService

    return AssetService(repos["projects"], repos["findings"], repos["assets"])


@pytest.fixture
def sample_tree(tmp_path):
    """A small but realistic project tree with real, excludable content.

    Layout::

        root/
          src/app/main.py        (source, python)
          src/app/sign.c         (source, c)
          src/app/notes.txt      (ignored)
          requirements.txt       (manifest)
          .git/config            (excluded directory)
          node_modules/pkg/x.js  (excluded directory)
    """
    root = tmp_path / "sample"
    (root / "src" / "app").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "node_modules" / "pkg").mkdir(parents=True)

    (root / "src" / "app" / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "src" / "app" / "sign.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    (root / "src" / "app" / "notes.txt").write_text("scratch\n", encoding="utf-8")
    (root / "requirements.txt").write_text("pydantic==2.14.4\n", encoding="utf-8")
    (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (root / "node_modules" / "pkg" / "x.js").write_text("module.exports = 1;\n", encoding="utf-8")
    return root
