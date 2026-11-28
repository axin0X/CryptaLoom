"""Serve a real, isolated project for Playwright acceptance tests.

The fixture deliberately contains 25 distinct SHA-256 call sites so pagination is
exercised against SQLite rather than a browser mock. The real PQC
engine against this snapshot. No user data directory is read or modified.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import uvicorn

from cryptaloom.api.app import create_app, default_static_dir
from cryptaloom.core.config import AppPaths


def main() -> None:
    runtime = Path(tempfile.mkdtemp(prefix="cryptaloom-v05-playwright-"))
    project_root = runtime / "project"
    project_root.mkdir()
    functions = "\n\n".join(
        f"""def digest_{index:02d}(data: bytes) -> bytes:
    context = hashes.Hash(hashes.SHA256())
    context.update(data)
    return context.finalize()"""
        for index in range(25)
    )
    chained = (
        "\n\ndef chain_00(data: bytes) -> bytes:\n"
        "    return digest_00(data)\n"
        "\n"
        "def chain_01(data: bytes) -> bytes:\n"
        "    return chain_00(data)\n"
    )
    (project_root / "app.py").write_text(
        "from cryptography.hazmat.primitives import hashes\n\n\n" + functions + chained + "\n",
        encoding="utf-8",
    )
    (project_root / "pyproject.toml").write_text(
        '[project]\nname = "v05-playwright-fixture"\nversion = "1.0.0"\n'
        'dependencies = ["cryptography==44.0.0"]\n',
        encoding="utf-8",
    )

    app = create_app(AppPaths.resolve(runtime / "data"), static_dir=default_static_dir())
    project = app.state.projects.add(project_root, name="[FIXTURE] v05-playwright", is_fixture=True)
    scan = app.state.scans.run_sync(project.project_id)
    assets = app.state.assets.query(project_id=project.project_id, limit=100)
    if scan.status.value != "completed" or assets.matched != 25:
        raise RuntimeError(
            f"fixture did not produce the expected scan/assets: {scan.status}, {assets.matched}"
        )
    port = int(os.environ.get("CRYPTALOOM_E2E_PORT", "8765"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
