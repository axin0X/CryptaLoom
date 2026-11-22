"""First-batch manifest parser tests: evidence, kinds and explicit gaps."""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.core.enums import DependencyKind
from cryptaloom.inventory.manifests import (
    ManifestParseResult,
    library_id_for_package,
    parse_manifest,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dependency"


def _parse(path: str) -> ManifestParseResult:
    return parse_manifest(path, (FIXTURES / path).read_text(encoding="utf-8"))


def test_python_pyproject_and_requirements_are_direct() -> None:
    result = _parse("python/pyproject.toml")
    names = {record.name for record in result.records}
    assert names == {"cryptography", "requests", "pytest", "pycryptodome"}
    assert all(record.kind is DependencyKind.DIRECT for record in result.records)

    req = _parse("python/requirements.txt")
    assert [record.name for record in req.records] == ["cryptography", "pycryptodome"]
    assert any("unsupported requirements directive" in warning for warning in req.warnings)


def test_python_lock_files_are_transitive() -> None:
    lock = _parse("python/poetry.lock")
    assert {record.name for record in lock.records} == {
        "cryptography",
        "cffi",
        "pycryptodome",
    }
    assert all(record.kind is DependencyKind.TRANSITIVE for record in lock.records)
    pipfile = _parse("python/Pipfile.lock")
    assert {record.name for record in pipfile.records} == {"cryptography", "cffi"}


def test_node_manifest_and_lock_keep_direct_and_transitive_apart() -> None:
    manifest = _parse("node/package.json")
    assert {record.name for record in manifest.records} == {"crypto-js", "typescript"}
    assert all(record.kind is DependencyKind.DIRECT for record in manifest.records)

    lock = _parse("node/package-lock.json")
    names = {record.name for record in lock.records}
    assert {"crypto-js", "lodash", "typescript"} <= names
    assert any(
        record.name == "lodash" and record.kind is DependencyKind.TRANSITIVE
        for record in lock.records
    )


def test_node_lock_variants_are_read_without_inventing_parents() -> None:
    pnpm = _parse("node/pnpm-lock.yaml")
    assert {record.name for record in pnpm.records} == {
        "crypto-js",
        "typescript",
        "lodash",
        "@scope/tool",
    }
    assert any(
        record.name == "crypto-js" and record.kind is DependencyKind.DIRECT
        for record in pnpm.records
    )
    assert any(
        record.name == "lodash" and record.kind is DependencyKind.TRANSITIVE
        for record in pnpm.records
    )
    assert any(record.name == "crypto-js" and record.version == "4.2.0" for record in pnpm.records)

    yarn = _parse("node/yarn.lock")
    assert {record.name for record in yarn.records} == {"crypto-js", "lodash", "@scope/tool"}
    assert all(record.kind is DependencyKind.TRANSITIVE for record in yarn.records)
    assert any(
        record.name == "@scope/tool" and record.version == "1.0.1" for record in yarn.records
    )

    berry = _parse("node/berry/yarn.lock")
    assert {record.name for record in berry.records} == {"crypto-js", "lodash", "@scope/tool"}
    assert all(record.kind is DependencyKind.TRANSITIVE for record in berry.records)
    assert any(
        record.name == "@scope/tool" and record.version == "1.0.1" for record in berry.records
    )

    npm_v1 = _parse("node/v1/package-lock.json")
    assert any(
        record.name == "crypto-js" and record.kind is DependencyKind.DIRECT
        for record in npm_v1.records
    )
    assert any(
        record.name == "lodash" and record.kind is DependencyKind.TRANSITIVE
        for record in npm_v1.records
    )


def test_invalid_node_yaml_is_an_explicit_error() -> None:
    invalid = parse_manifest("node/pnpm-lock.yaml", "packages: [\n")
    assert invalid.records == []
    assert "invalid YAML" in invalid.errors[0]


def test_c_build_files_record_declarations_and_link_hints() -> None:
    cmake = _parse("c/CMakeLists.txt")
    assert {record.name for record in cmake.records} >= {"OpenSSL", "Tongsuo"}
    assert any(record.kind is DependencyKind.STATIC_LINK for record in cmake.records)

    conan = _parse("c/conanfile.txt")
    assert {record.name for record in conan.records} == {"openssl", "gmssl"}
    vcpkg = _parse("c/vcpkg.json")
    assert {record.name for record in vcpkg.records} == {"openssl", "gmssl"}
    meson = _parse("c/meson.build")
    assert {record.name for record in meson.records} == {"openssl", "gmssl"}
    make = _parse("c/Makefile")
    assert {record.name for record in make.records} == {"openssl", "gmssl"}


def test_unsupported_script_manifests_are_named() -> None:
    result = _parse("unsupported/setup.py")
    assert result.records == []
    assert "would run project code" in result.warnings[0]


def test_library_mapping_is_ecosystem_specific() -> None:
    assert library_id_for_package("cryptography", "python") == "cryptography"
    assert library_id_for_package("pycryptodomex", "python") == "pycryptodome"
    assert library_id_for_package("openssl", "c") == "openssl"
    assert library_id_for_package("gmssl", "python") is None
    assert library_id_for_package("gmssl", "c") == "gmssl"
    assert library_id_for_package("crypto-js", "node") is None


@pytest.mark.parametrize(
    "path",
    ["python/pyproject.toml", "node/package.json", "c/CMakeLists.txt"],
)
def test_parse_is_read_only_and_repeatable(path: str) -> None:
    first = _parse(path)
    second = _parse(path)
    assert [record.name for record in first.records] == [record.name for record in second.records]
