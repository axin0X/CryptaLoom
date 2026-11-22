"""Packaging configuration guards (v1.1.7 completion audit, P1).

The released sdist once shipped without ``apps/web/dist``: a wheel rebuilt
from it silently degraded to an API-only install. These tests pin the config
that prevents the regression; the CI ``distribution`` job additionally does a
real sdist -> wheel round-trip and asserts the bundled Web UI.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _pyproject() -> dict:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return tomllib.load(stream)


class TestSdistWebAssets:
    def test_sdist_includes_built_web_ui(self) -> None:
        sdist = _pyproject()["tool"]["hatch"]["build"]["targets"]["sdist"]
        assert "/apps/web/dist" in sdist["include"]
        # apps/web/dist is gitignored (global `dist/` pattern); without the
        # artifacts override hatchling would drop it from the sdist anyway.
        assert "apps/web/dist" in sdist["artifacts"]

    def test_sdist_ships_the_build_hook(self) -> None:
        sdist = _pyproject()["tool"]["hatch"]["build"]["targets"]["sdist"]
        assert "/hatch_build.py" in sdist["include"]

    def test_package_script_builds_sdist_with_require_web(self) -> None:
        source = (ROOT / "scripts" / "package.py").read_text(encoding="utf-8")
        assert '"--sdist"' in source
        assert 'environment["CRYPTALOOM_REQUIRE_WEB"] = "1"' in source

    def test_release_workflow_does_not_build_a_second_sdist(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        # package.py is the single release entry point for wheel + sdist; a
        # separate `python -m build --sdist` step would bypass REQUIRE_WEB.
        assert "python -m build --sdist" not in workflow


class TestCbomSchemaPackaging:
    """v1.2: the official CBOM schemas ship inside the package for offline use."""

    def test_vendored_schema_files_exist(self) -> None:
        schema_dir = ROOT / "src" / "cryptaloom" / "cbom" / "schema"
        assert (schema_dir / "bom-1.7.schema.json").is_file()
        assert (schema_dir / "cryptography-defs.schema.json").is_file()

    def test_jsonschema_is_a_runtime_dependency(self) -> None:
        # Local CBOM validation is a product feature; it must not rely on the
        # dev extra being installed (ADR-0018).
        dependencies = _pyproject()["project"]["dependencies"]
        assert any(dep.startswith("jsonschema") for dep in dependencies)

    def test_ci_round_trip_asserts_cbom_schemas(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "cryptaloom/cbom/schema/bom-1.7.schema.json" in workflow
        assert "/cbom/schema/cryptography-defs.schema.json" in workflow
