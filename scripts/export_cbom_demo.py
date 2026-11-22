#!/usr/bin/env python3
"""Regenerate the public CBOM demo from a real scan of ``examples/cbom-demo``.

The committed ``examples/cbom-demo/demo.cbom.json`` is produced by this script
from an actual scan — never hand-written or hardcoded. Run it after changing
the demo sources or the adapter:

    python scripts/export_cbom_demo.py

The scan uses a throw-away data directory; the user's real data is untouched.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from cryptaloom import __version__
from cryptaloom.cbom import validate_cbom
from cryptaloom.core.config import AppPaths
from cryptaloom.rules import build_builtin_registry
from cryptaloom.services.assets import AssetService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.projects import ProjectService
from cryptaloom.services.reports import ReportService
from cryptaloom.services.scans import ScanService
from cryptaloom.storage.db import Database
from cryptaloom.storage.repositories import (
    AssetRepository,
    FindingRepository,
    GraphRepository,
    ProjectRepository,
    ScanRepository,
    SettingsRepository,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "cbom-demo"
OUTPUT = DEMO / "demo.cbom.json"


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="cryptaloom-cbom-demo-") as tmp:
        data_dir = Path(tmp) / "data"
        paths = AppPaths.resolve(data_dir).ensure()
        db = Database(paths.db_path)
        db.migrate()
        projects = ProjectRepository(db)
        scans = ScanRepository(db)
        findings = FindingRepository(db)
        graph = GraphRepository(db)
        assets = AssetRepository(db)
        settings = SettingsRepository(db)

        project_service = ProjectService(projects, settings, paths)
        project = project_service.add(DEMO / "src", name="cbom-demo")
        scan_service = ScanService(
            projects,
            scans,
            version=__version__,
            findings=findings,
            graph=graph,
            assets=assets,
            registry=build_builtin_registry(),
        )
        run = scan_service.run_sync(project.project_id)
        reports = ReportService(
            projects,
            scans,
            findings,
            AssetService(projects, findings, assets),
            GraphService(projects, graph),
            version=__version__,
        )
        export = reports.cbom_export(run.scan_id)
        validate_cbom(export.bom)
        OUTPUT.write_text(
            json.dumps(export.bom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"wrote {OUTPUT.relative_to(ROOT)}: "
            f"{export.summary['cryptographic_assets']} cryptographic assets, "
            f"completeness={export.summary['completeness']}, "
            f"schema tag 1.7.2 validated"
        )


if __name__ == "__main__":
    main()
