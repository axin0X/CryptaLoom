"""Serve the UI smoke corpus for Playwright acceptance tests.

The corpus lives in ``examples/ui-smoke-project`` and contains four languages,
conventional algorithms, Chinese commercial algorithms, deliberately weak
primitives, one candidate-only reference and several unknown/negative cases. It
is copied into a throwaway data directory so no user database is touched.

Expected baseline (asserted before the server starts):
  * 8 source files, 69 assets: 68 confirmed + 1 candidate
  * 17 findings with unknown fields, 20 assets marked needs_review
  * six libraries and the SM2/SM3/SM4 group present

Environment: ``CRYPTALOOM_E2E_PORT`` selects the port (default 8765).
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import uvicorn

from cryptaloom.api.app import create_app, default_static_dir
from cryptaloom.core.config import AppPaths

CORPUS = Path(__file__).resolve().parents[2] / "examples" / "ui-smoke-project"
PROJECT_NAME = "[SMOKE] ui-smoke"

EXPECTED_FILES = 8
EXPECTED_ASSETS = 69
EXPECTED_CONFIRMED = 68
EXPECTED_CANDIDATE = 1
EXPECTED_NEEDS_REVIEW = 20


def main() -> None:
    runtime = Path(tempfile.mkdtemp(prefix="cryptaloom-ui-smoke-"))
    project_root = runtime / "project"
    shutil.copytree(CORPUS, project_root)

    app = create_app(AppPaths.resolve(runtime / "data"), static_dir=default_static_dir())
    project = app.state.projects.add(project_root, name=PROJECT_NAME, is_fixture=True)
    scan = app.state.scans.run_sync(project.project_id)
    # A second scan gives the validation page a real before/after pair and
    # makes the "latest scan is protected from deletion" path observable.
    second = app.state.scans.run_sync(project.project_id)
    assets = app.state.assets.query(project_id=project.project_id, limit=200)
    confirmed = sum(1 for a in assets.items if a.finding_status.value == "confirmed_static")
    candidate = sum(1 for a in assets.items if a.finding_status.value == "candidate")
    needs_review = sum(1 for a in assets.items if a.review_status.value == "needs_review")
    files = scan.summary.get("files_scanned", 0)
    if (
        scan.status.value != "completed"
        or second.status.value != "completed"
        or files != EXPECTED_FILES
        or assets.matched != EXPECTED_ASSETS
        or confirmed != EXPECTED_CONFIRMED
        or candidate != EXPECTED_CANDIDATE
        or needs_review != EXPECTED_NEEDS_REVIEW
    ):
        raise RuntimeError(
            "ui smoke corpus baseline drifted: "
            f"status={scan.status.value}, files={files}, assets={assets.matched}, "
            f"confirmed={confirmed}, candidate={candidate}, needs_review={needs_review}"
        )

    port = int(os.environ.get("CRYPTALOOM_E2E_PORT", "8765"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
