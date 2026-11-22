"""Boundary tests for manifest parsers: alternate formats and malformed data.

These tests target the parser branches that the happy-path fixtures do not
reach: alternate Python manifests, npm lockfile shapes, pnpm/Yarn descriptors,
unreadable manifests and malformed dependency entries.
"""

from __future__ import annotations

import pytest

from cryptaloom.core.enums import DependencyKind
from cryptaloom.inventory.manifests import (
    ManifestParseResult,
    _parse_yarn_berry,
    _poetry_version,
    _yarn_package_name,
    parse_manifest,
)


def _parse(name: str, text: str) -> ManifestParseResult:
    return parse_manifest(name, text)


def test_alternate_python_manifests_are_parsed() -> None:
    pipfile = _parse(
        "Pipfile",
        """
[packages]
cryptography = {version = "^41", extras = ["ssh"]}
requests = "*"

[dev-packages]
pytest = ">=7"
""",
    )
    assert {record.name for record in pipfile.records} == {
        "cryptography",
        "requests",
        "pytest",
    }
    assert all(record.kind is DependencyKind.DIRECT for record in pipfile.records)
    assert any(record.version == "^41" for record in pipfile.records)

    setup_cfg = _parse(
        "setup.cfg",
        """
[options]
install_requires =
    cryptography>=41
    # comment
    @invalid
""",
    )
    assert [record.name for record in setup_cfg.records] == ["cryptography"]
    assert "not parsed" in setup_cfg.warnings[0]

    setup_cfg_without_options = _parse("setup.cfg", "[metadata]\nname = demo\n")
    assert setup_cfg_without_options.records == []


def test_pyproject_and_poetry_shapes_are_read_without_inventing_records() -> None:
    pyproject = _parse(
        "pyproject.toml",
        """
[project]
dependencies = ["cryptography>=41", "", "@invalid"]
optional-dependencies = {ssh = ["paramiko>=3"]}
""",
    )
    assert {record.name for record in pyproject.records} == {"cryptography", "paramiko"}
    assert "could not parse dependency" in pyproject.warnings[0]

    poetry = _parse(
        "pyproject.toml",
        """
[tool.poetry]
dependencies = {python = "^3.11", requests = {version = "^2.31"}}

[tool.poetry.group]
bad = "not-a-table"

[tool.poetry.group.dev.dependencies]
pytest = {version = "^7.4"}
""",
    )
    assert {record.name for record in poetry.records} == {"requests", "pytest"}
    assert all(record.kind is DependencyKind.DIRECT for record in poetry.records)

    non_mapping = _parse("pyproject.toml", 'project = "not-a-table"\n')
    assert non_mapping.records == []

    bad_poetry = _parse("pyproject.toml", '[tool.poetry]\ndependencies = "not-a-map"\n')
    assert bad_poetry.records == []


def test_pipfile_lock_and_poetry_lock_edge_shapes() -> None:
    lock = _parse(
        "Pipfile.lock",
        """
{"default": {"cryptography": {"version": "==41"}, "requests": "*"},
 "develop": {"pytest": {"version": "==7"}, "bad": []}}
""",
    )
    assert {record.name for record in lock.records} == {
        "cryptography",
        "requests",
        "pytest",
        "bad",
    }
    assert all(record.kind is DependencyKind.TRANSITIVE for record in lock.records)
    assert any(record.version == "41" for record in lock.records)
    assert any(record.version is None for record in lock.records)

    non_mapping_section = _parse("Pipfile.lock", '{"default": []}')
    assert non_mapping_section.records == []

    poetry_lock = _parse(
        "poetry.lock",
        """
[[package]]
name = "cryptography"
version = "41"

[[package]]
name = "noversion"
""",
    )
    assert {record.name for record in poetry_lock.records} == {"cryptography", "noversion"}
    assert any(record.version is None for record in poetry_lock.records)

    non_table = _parse("poetry.lock", 'package = ["not-a-table"]\n')
    assert non_table.records == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("pyproject.toml", "project = [\n"),
        ("poetry.lock", "package = [\n"),
        ("Pipfile", "packages = [\n"),
        ("Pipfile.lock", "{"),
        ("package.json", "{"),
        ("package-lock.json", "{"),
        ("vcpkg.json", "{"),
    ],
)
def test_malformed_python_and_node_manifests_are_explicit_errors(name: str, text: str) -> None:
    result = _parse(name, text)
    assert result.records == []
    assert result.errors


def test_npm_lock_paths_and_v1_children_are_bounded() -> None:
    lock = _parse(
        "package-lock.json",
        """
{"packages": {
  "": {"dependencies": {"crypto-js": "^4.2.0"}},
  "node_modules/@scope/tool": {"version": "1.0.1"},
  "node_modules/foo/node_modules/bar": {"version": "2.0.0"},
  "node_modules/": {"version": "ignored"},
  "weird/path": {"version": "ignored"}
}}
""",
    )
    assert {record.name for record in lock.records} == {"crypto-js", "@scope/tool", "bar"}
    assert any(record.kind is DependencyKind.DIRECT for record in lock.records)
    assert any(record.kind is DependencyKind.TRANSITIVE for record in lock.records)

    non_mapping_root = _parse("package-lock.json", '{"packages": {"": []}}')
    assert non_mapping_root.records == []

    v1 = _parse(
        "package-lock.json",
        """
{"dependencies": {
  "crypto-js": {"version": "4.2.0", "dependencies": {"lodash": "not-a-map"}},
  "not-a-table": "ignored"
}}
""",
    )
    assert {record.name for record in v1.records} == {"crypto-js"}
    assert v1.records[0].kind is DependencyKind.DIRECT

    npm_shrinkwrap = _parse("npm-shrinkwrap.json", '{"packages": {}}')
    assert npm_shrinkwrap.records == []
    assert npm_shrinkwrap.errors == []


def test_pnpm_lock_shapes_and_workspace_links_are_bounded() -> None:
    non_mapping = _parse("pnpm-lock.yaml", "scalar\n")
    assert non_mapping.records == []
    assert non_mapping.errors

    no_tables = _parse("pnpm-lock.yaml", "importers: []\npackages: []\n")
    assert no_tables.records == []

    lock = _parse(
        "pnpm-lock.yaml",
        """
importers:
  .:
    dependencies:
      crypto-js: ^4.2.0
    devDependencies: not-a-map
packages:
  /crypto-js@4.2.0:
    resolution: {integrity: sha512-x}
  /lodash@4.17.21:
    resolution: {integrity: sha512-x}
  /@scope/tool@1.0.1:
    resolution: {integrity: sha512-x}
  /local:
    resolution: {directory: ../local}
""",
    )
    assert {record.name for record in lock.records} == {
        "crypto-js",
        "lodash",
        "@scope/tool",
    }
    assert any(record.kind is DependencyKind.DIRECT for record in lock.records)
    assert all("local" not in record.name for record in lock.records)


def test_yarn_classic_and_berry_descriptors_are_bounded() -> None:
    classic = _parse(
        "yarn.lock",
        """
# yarn lockfile v1
foo@^1, foo@^2:
  version "1.2.3"

@scope/pkg:
  version "2.0.0"

@workspace:foo@*:
  version "0.0.0"

bad entry
:
  version "3.0.0"

noversion@^1:
  resolution: {integrity: sha512-x}
""",
    )
    assert {record.name for record in classic.records} == {"foo", "noversion"}
    assert any(record.version is None for record in classic.records)
    assert "unsupported yarn descriptor" in classic.warnings[0]

    berry = _parse(
        "yarn.lock",
        """
__metadata:
  version: 8
  cacheKey: 10c0

"foo@npm:^1.0.0, foo@^1.0.0":
  version: 1.2.3

"pkg@patch:pkg@npm%3A1.0.0#optional!builtin<compat/pkg>":
  version: 1.0.0

"@scope/pkg":
  version: 2.0.0

"junk":
  not-a-mapping
""",
    )
    assert {record.name for record in berry.records} == {"foo", "pkg"}
    assert "unsupported yarn descriptor" in berry.warnings[0]

    invalid = _parse("yarn.lock", "__metadata:\n  version: [\n")
    assert invalid.records == []
    assert "invalid YAML" in invalid.errors[0]

    non_mapping = _parse_yarn_berry("yarn.lock", "[1]\n")
    assert non_mapping.records == []
    assert "root is not a mapping" in non_mapping.errors[0]


def test_conan_and_vcpkg_edge_entries_are_skipped() -> None:
    conan = _parse(
        "conanfile.txt",
        """
[requires]
# comment
openssl
gmssl/3.0.13
""",
    )
    assert {record.name for record in conan.records} == {"openssl", "gmssl"}
    assert any(record.version is None for record in conan.records)

    vcpkg = _parse(
        "vcpkg.json",
        '{"dependencies": "not-a-list"}',
    )
    assert vcpkg.records == []

    mixed = _parse(
        "vcpkg.json",
        '{"dependencies": ["openssl", {"name": "gmssl"}, {"no-name": true}, 42]}',
    )
    assert {record.name for record in mixed.records} == {"openssl", "gmssl"}


def test_remaining_manifest_branches_are_explicit() -> None:
    requirements = _parse("requirements.txt", "@invalid\n")
    assert requirements.records == []
    assert "could not parse requirement" in requirements.warnings[0]

    optional = _parse(
        "pyproject.toml",
        '[project]\ndependencies = ["cryptography"]\noptional-dependencies = "bad"\n',
    )
    assert {record.name for record in optional.records} == {"cryptography"}

    bad_tool = _parse("pyproject.toml", '[tool]\npoetry = "bad"\n')
    assert bad_tool.records == []

    poetry_lock = _parse(
        "poetry.lock",
        'package = [{version = "1"}, "not-a-table"]\n',
    )
    assert poetry_lock.records == []

    unnamed_package = _parse("poetry.lock", '[[package]]\nversion = "2"\n')
    assert unnamed_package.records == []

    non_mapping_pipfile = _parse("Pipfile", 'packages = "not-a-table"\n')
    assert non_mapping_pipfile.records == []

    pipfile_lock = _parse("Pipfile.lock", '{"default": "not-a-map"}')
    assert pipfile_lock.records == []

    bad_setup_cfg = _parse("setup.cfg", "[options\ninstall_requires = cryptography\n")
    assert bad_setup_cfg.records == []
    assert bad_setup_cfg.errors

    package_json = _parse("package.json", '{"dependencies": "not-a-map"}')
    assert package_json.records == []

    lock_without_packages = _parse("package-lock.json", '{"dependencies": "not-a-map"}')
    assert lock_without_packages.records == []

    pnpm_strings = _parse(
        "pnpm-lock.yaml",
        """
importers: "not-a-map"
packages:
  "":
  "/@scope/pkg":
    resolution: {integrity: sha512-x}
  "/plain":
    resolution: {integrity: sha512-x}
""",
    )
    assert {"@scope/pkg", "plain"} <= {record.name for record in pnpm_strings.records}

    pnpm_importer = _parse("pnpm-lock.yaml", 'importers: {".": "not-a-map"}')
    assert pnpm_importer.records == []

    pnpm_deps = _parse(
        "pnpm-lock.yaml",
        'importers: {".": {dependencies: "not-a-map"}}',
    )
    assert pnpm_deps.records == []

    pnpm_packages = _parse("pnpm-lock.yaml", 'packages: "not-a-map"')
    assert pnpm_packages.records == []

    classic = _parse(
        "yarn.lock",
        """
foo@^1:
  resolution: {integrity: sha512-x}

bar@^2:
  version "2.0.0"
""",
    )
    assert {record.name for record in classic.records} == {"foo", "bar"}
    assert any(record.version is None for record in classic.records)

    invalid_berry = _parse("yarn.lock", "__metadata:\n  version: 8\n  bad: [\n")
    assert invalid_berry.records == []
    assert "invalid YAML" in invalid_berry.errors[0]

    non_mapping_berry = _parse_yarn_berry("yarn.lock", "[1]\n")
    assert non_mapping_berry.records == []
    assert "root is not a mapping" in non_mapping_berry.errors[0]

    assert _yarn_package_name("") is None
    assert _yarn_package_name("foo") == "foo"
    assert _poetry_version({"version": None, "tag": "v1"}) == "v1"
    assert _poetry_version({"unknown": "v1"}) is None
    assert _poetry_version(None) is None


def test_unknown_manifest_and_empty_names_are_reported() -> None:
    unknown = _parse("notes.txt", "cryptography\n")
    assert unknown.records == []
    assert "not parsed by the current manifest parser" in unknown.warnings[0]

    result = ManifestParseResult()
    result.add("  ", None, DependencyKind.DIRECT, path="x", ecosystem="python")
    assert result.records == []
    assert result.warnings == []
