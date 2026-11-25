"""First-batch dependency manifest parsers for v0.4.

The parsers deliberately read *data* only. ``setup.py`` and ``conanfile.py`` are
reported as unsupported: executing them would violate the project rule that
scanned code is never run (PROJECT_PLAN §11.2). Every record keeps its manifest
path, line (when cheaply available), ecosystem and dependency kind so the graph
can distinguish a direct declaration, a lock-file transitive entry and a static
link clue.
"""

from __future__ import annotations

import configparser
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import PurePosixPath

import yaml
from defusedxml import ElementTree as DefusedET  # type: ignore[import-untyped]
from defusedxml.common import DefusedXmlException  # type: ignore[import-untyped]

from cryptaloom.core.enums import DependencyKind

__all__ = [
    "DependencyRecord",
    "ManifestParseResult",
    "library_id_for_package",
    "parse_manifest",
]

_REQUIREMENT = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\s*\[[^\]]+\])?\s*(?P<spec>.*)$"
)
_CMAKE_FIND = re.compile(r"find_package\s*\(\s*([A-Za-z0-9_]+)", re.IGNORECASE)
_CMAKE_LINK = re.compile(r"target_link_libraries\s*\(([^)]*)\)", re.IGNORECASE | re.DOTALL)
_MESON_DEP = re.compile(r"dependency\s*\(\s*['\"]([^'\"]+)")
_MAKE_LINK = re.compile(r"-l(ssl|crypto|openssl|gmssl)", re.IGNORECASE)
_YARN_VERSION = re.compile(r"^\s+version\s+\"?([^\"\s]+)\"?\s*$")
_GRADLE_BLOCK = re.compile(r"dependencies\s*\{(?P<body>.*?)\}", re.DOTALL)
_GRADLE_DEPENDENCY = re.compile(
    r"(?P<configuration>[A-Za-z][A-Za-z0-9_]*)\s*\(?\s*"
    r"(?P<call>platform|enforcedPlatform)?\s*\(?\s*['\"](?P<coordinate>[^'\"]+)['\"]"
)
_GRADLE_LOCK_LINE = re.compile(
    r"^\s*(?P<group>[^:#\s]+):(?P<name>[^:#\s]+):(?P<version>[^=\s]+)\s*="
)

_CMAKE_LIBRARIES = {
    "openssl": "openssl",
    "openssl::ssl": "openssl",
    "openssl::crypto": "openssl",
    "ssl": "openssl",
    "crypto": "openssl",
    "libssl": "openssl",
    "libcrypto": "openssl",
    "gmssl": "gmssl",
    "tongsuo": "openssl",
}

#: Only packages whose ecosystem and identity are unambiguous are promoted to a
#: registered library. A PyPI package named ``gmssl`` is not the GmSSL C
#: library, so it is deliberately absent from this Python map.
_LIBRARY_BY_PACKAGE: dict[str, dict[str, str]] = {
    "python": {
        "cryptography": "cryptography",
        "pycryptodome": "pycryptodome",
        "pycryptodomex": "pycryptodome",
    },
    "node": {},
    "c": {
        "openssl": "openssl",
        "libssl": "openssl",
        "libcrypto": "openssl",
        "gmssl": "gmssl",
        "tongsuo": "openssl",
    },
    "java": {
        "bcprov": "java.bouncycastle",
        "bcprov-jdk15on": "java.bouncycastle",
        "bcprov-jdk18on": "java.bouncycastle",
        "bcpkix": "java.bouncycastle",
        "bcpkix-jdk15on": "java.bouncycastle",
        "bcpkix-jdk18on": "java.bouncycastle",
        "bcutil-jdk18on": "java.bouncycastle",
    },
}


@dataclass(frozen=True, slots=True)
class DependencyRecord:
    """One dependency fact with its manifest provenance."""

    name: str
    version: str | None
    kind: DependencyKind
    manifest_path: str
    ecosystem: str
    line: int | None = None
    declared_value: str | None = None
    scope: str | None = None
    condition: str | None = None


@dataclass(slots=True)
class ManifestParseResult:
    """Records plus non-fatal reasons a manifest could not be fully read."""

    records: list[DependencyRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)

    def add(
        self,
        name: str,
        version: str | None,
        kind: DependencyKind,
        *,
        path: str,
        ecosystem: str,
        line: int | None = None,
        declared: str | None = None,
        scope: str | None = None,
        condition: str | None = None,
    ) -> None:
        cleaned = name.strip().strip("\"'")
        if not cleaned:
            return
        self.records.append(
            DependencyRecord(
                name=cleaned,
                version=None if version is None else version.strip() or None,
                kind=kind,
                manifest_path=path,
                ecosystem=ecosystem,
                line=line,
                declared_value=declared,
                scope=scope,
                condition=condition,
            )
        )


def library_id_for_package(name: str, ecosystem: str) -> str | None:
    """Return the registered library a package name unambiguously denotes.

    ``None`` means "not a known crypto provider" or "ambiguous"; it is never a
    licence to invent a library node from a package name.
    """
    normalised = name.strip().lower()
    return _LIBRARY_BY_PACKAGE.get(ecosystem, {}).get(normalised)


def parse_manifest(manifest_path: str, text: str) -> ManifestParseResult:
    """Parse one manifest by basename.

    Unknown formats produce an explicit warning rather than an empty success.
    """
    name = PurePosixPath(manifest_path).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        return _parse_requirements(manifest_path, text)
    if name == "pyproject.toml":
        return _parse_pyproject(manifest_path, text)
    if name == "pom.xml":
        return _parse_maven_pom(manifest_path, text)
    if name in {"build.gradle", "build.gradle.kts"}:
        return _parse_gradle(manifest_path, text)
    if name == "gradle.lockfile" or name.endswith(".lockfile"):
        return _parse_gradle_lock(manifest_path, text)
    if name == "poetry.lock":
        return _parse_poetry_lock(manifest_path, text)
    if name == "pipfile":
        return _parse_pipfile(manifest_path, text)
    if name == "pipfile.lock":
        return _parse_pipfile_lock(manifest_path, text)
    if name == "setup.cfg":
        return _parse_setup_cfg(manifest_path, text)
    if name == "package.json":
        return _parse_package_json(manifest_path, text)
    if name == "package-lock.json":
        return _parse_package_lock(manifest_path, text)
    if name in {"npm-shrinkwrap.json"}:
        return _parse_package_lock(manifest_path, text)
    if name == "pnpm-lock.yaml":
        return _parse_pnpm_lock(manifest_path, text)
    if name == "yarn.lock":
        return _parse_yarn_lock(manifest_path, text)
    if name in {"cmakelists.txt"}:
        return _parse_cmake(manifest_path, text)
    if name == "conanfile.txt":
        return _parse_conan(manifest_path, text)
    if name == "vcpkg.json":
        return _parse_vcpkg(manifest_path, text)
    if name == "meson.build":
        return _parse_meson(manifest_path, text)
    if name in {"makefile", "gnumakefile"}:
        return _parse_makefile(manifest_path, text)
    if name in {"setup.py", "conanfile.py"}:
        result = ManifestParseResult()
        result.warnings.append(
            f"{manifest_path}: {name} is not parsed because evaluating it would run "
            "project code; declare the dependency in a data-only manifest"
        )
        return result
    result = ManifestParseResult()
    result.warnings.append(
        f"{manifest_path}: manifest format not parsed by the current manifest parser"
    )
    return result


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
def _parse_requirements(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith(("-", "git+", "http://", "https://", "file:")):
            result.warnings.append(f"{path}:{number}: unsupported requirements directive skipped")
            continue
        match = _REQUIREMENT.match(line)
        if match is None:
            result.warnings.append(f"{path}:{number}: could not parse requirement")
            continue
        spec = match.group("spec").strip()
        result.add(
            match.group("name"),
            spec or None,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="python",
            line=number,
            declared=line,
        )
    return result


def _parse_pyproject(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result.errors.append(f"{path}: invalid TOML: {exc}")
        return result

    project = data.get("project", {})
    if isinstance(project, dict):
        for dep in project.get("dependencies", []) or []:
            _add_pep508(result, str(dep), path, DependencyKind.DIRECT)
        optional = project.get("optional-dependencies", {}) or {}
        if isinstance(optional, dict):
            for deps in optional.values():
                for dep in deps or []:
                    _add_pep508(result, str(dep), path, DependencyKind.DIRECT)

    poetry = data.get("tool", {}).get("poetry", {}) if isinstance(data.get("tool"), dict) else {}
    if isinstance(poetry, dict):
        dependencies = poetry.get("dependencies", {}) or {}
        if isinstance(dependencies, dict):
            for name, value in dependencies.items():
                if name.lower() == "python":
                    continue
                result.add(
                    str(name),
                    _poetry_version(value),
                    DependencyKind.DIRECT,
                    path=path,
                    ecosystem="python",
                    declared=str(value),
                )
        for group in (poetry.get("group", {}) or {}).values():
            if not isinstance(group, dict):
                continue
            for name, value in (group.get("dependencies", {}) or {}).items():
                result.add(
                    str(name),
                    _poetry_version(value),
                    DependencyKind.DIRECT,
                    path=path,
                    ecosystem="python",
                    declared=str(value),
                )
    return result


def _parse_poetry_lock(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result.errors.append(f"{path}: invalid TOML lock file: {exc}")
        return result
    for package in data.get("package", []) or []:
        if not isinstance(package, dict):
            continue
        name = package.get("name")
        if isinstance(name, str):
            result.add(
                name,
                str(package.get("version")) if package.get("version") is not None else None,
                DependencyKind.TRANSITIVE,
                path=path,
                ecosystem="python",
            )
    return result


def _parse_pipfile(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result.errors.append(f"{path}: invalid TOML Pipfile: {exc}")
        return result
    for section in ("packages", "dev-packages"):
        deps = data.get(section, {}) or {}
        if not isinstance(deps, dict):
            continue
        for name, value in deps.items():
            result.add(
                str(name),
                _poetry_version(value),
                DependencyKind.DIRECT,
                path=path,
                ecosystem="python",
                declared=str(value),
            )
    return result


def _parse_pipfile_lock(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(f"{path}: invalid JSON lock file: {exc}")
        return result
    for section in ("default", "develop"):
        deps = data.get(section, {}) or {}
        if not isinstance(deps, dict):
            continue
        for name, payload in deps.items():
            version = None
            if isinstance(payload, dict) and payload.get("version"):
                version = str(payload["version"]).lstrip("=")
            result.add(
                str(name),
                version,
                DependencyKind.TRANSITIVE,
                path=path,
                ecosystem="python",
            )
    return result


def _parse_setup_cfg(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error as exc:
        result.errors.append(f"{path}: invalid setup.cfg: {exc}")
        return result
    if not parser.has_section("options"):
        return result
    raw = parser.get("options", "install_requires", fallback="")
    for number, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _REQUIREMENT.match(stripped)
        if match is None:
            result.warnings.append(f"{path}: install_requires line {number} not parsed")
            continue
        result.add(
            match.group("name"),
            match.group("spec").strip() or None,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="python",
            line=number,
        )
    return result


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------
def _parse_package_json(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(f"{path}: invalid JSON: {exc}")
        return result
    for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        deps = data.get(section, {}) or {}
        if not isinstance(deps, dict):
            continue
        for name, spec in deps.items():
            result.add(
                str(name),
                str(spec),
                DependencyKind.DIRECT,
                path=path,
                ecosystem="node",
                declared=f"{name}@{spec}",
            )
    return result


def _parse_package_lock(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(f"{path}: invalid JSON lock file: {exc}")
        return result

    packages = data.get("packages")
    if isinstance(packages, dict):
        root = packages.get("", {})
        if isinstance(root, dict):
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                for name, spec in (root.get(section, {}) or {}).items():
                    result.add(
                        str(name),
                        str(spec),
                        DependencyKind.DIRECT,
                        path=path,
                        ecosystem="node",
                    )
        for package_path, payload in packages.items():
            if not package_path or not isinstance(payload, dict):
                continue
            name = _npm_name_from_path(str(package_path))
            if not name:
                continue
            version = payload.get("version")
            result.add(
                name,
                None if version is None else str(version),
                DependencyKind.TRANSITIVE,
                path=path,
                ecosystem="node",
            )
        return result

    # npm lockfile v1: a nested ``dependencies`` object. Top-level entries are
    # direct, their children are transitive.
    dependencies = data.get("dependencies")
    if isinstance(dependencies, dict):
        _walk_npm_v1(dependencies, path, result, direct=True)
    return result


def _walk_npm_v1(
    dependencies: dict[str, object], path: str, result: ManifestParseResult, *, direct: bool
) -> None:
    for name, payload in dependencies.items():
        if not isinstance(payload, dict):
            continue
        result.add(
            str(name),
            None if payload.get("version") is None else str(payload["version"]),
            DependencyKind.DIRECT if direct else DependencyKind.TRANSITIVE,
            path=path,
            ecosystem="node",
        )
        children = payload.get("dependencies")
        if isinstance(children, dict):
            _walk_npm_v1(children, path, result, direct=False)


def _npm_name_from_path(path: str) -> str | None:
    marker = "node_modules/"
    if marker not in path:
        return None
    tail = path.rsplit(marker, 1)[-1].strip("/")
    if not tail:
        return None
    parts = tail.split("/")
    if tail.startswith("@") and len(parts) >= 2:
        return "/".join(parts[:2])
    return parts[0]


def _parse_pnpm_lock(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        result.errors.append(f"{path}: invalid YAML lock file: {exc}")
        return result
    if not isinstance(data, dict):
        result.errors.append(f"{path}: pnpm lock root is not a mapping")
        return result

    importers = data.get("importers", {}) or {}
    if isinstance(importers, dict):
        root_importer = importers.get(".", {})
        if isinstance(root_importer, dict):
            for deps_section in ("dependencies", "devDependencies", "optionalDependencies"):
                deps = root_importer.get(deps_section, {}) or {}
                if not isinstance(deps, dict):
                    continue
                for name, payload in deps.items():
                    version = payload.get("version") if isinstance(payload, dict) else payload
                    result.add(
                        str(name),
                        None if version is None else str(version),
                        DependencyKind.DIRECT,
                        path=path,
                        ecosystem="node",
                    )

    packages = data.get("packages", {}) or {}
    if isinstance(packages, dict):
        for key, payload in packages.items():
            name, version = _pnpm_key(str(key))
            if not name:
                continue
            resolution = payload.get("resolution") if isinstance(payload, dict) else None
            if isinstance(resolution, dict) and resolution.get("directory"):
                # A workspace link is not a registry package; keeping it would
                # duplicate the project itself in the dependency graph.
                continue
            result.add(
                name,
                version,
                DependencyKind.TRANSITIVE,
                path=path,
                ecosystem="node",
            )
    return result


def _pnpm_key(value: str) -> tuple[str, str | None]:
    cleaned = value.strip().lstrip("/")
    if cleaned.startswith("@"):
        slash = cleaned.find("/")
        at = cleaned.rfind("@")
        if slash != -1 and at > slash:
            return cleaned[:at], cleaned[at + 1 :]
        return cleaned, None
    at = cleaned.rfind("@")
    if at > 0:
        return cleaned[:at], cleaned[at + 1 :]
    return cleaned, None


def _parse_yarn_lock(path: str, text: str) -> ManifestParseResult:
    """Parse ``yarn.lock`` in both classic and Berry formats.

    The lockfile lists resolved descriptors, not parent/child relationships, so
    every entry is a transitive record. Workspace links are skipped: they are
    not registry packages and would duplicate the project itself.
    """
    result = ManifestParseResult()
    lines = text.splitlines()
    first_content = next(
        (line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")),
        "",
    )
    if first_content.startswith("__metadata:"):
        return _parse_yarn_berry(path, text)

    for index, raw in enumerate(lines):
        if not raw or raw[0].isspace() or raw.startswith("#"):
            continue
        header = raw.rstrip()
        if not header.endswith(":"):
            continue
        descriptors = [part.strip().strip("\"'") for part in header[:-1].split(",")]
        descriptor = descriptors[0] if descriptors else ""
        if not descriptor or "@workspace:" in descriptor:
            continue
        name = _yarn_package_name(descriptor)
        if name is None:
            result.warnings.append(f"{path}:{index + 1}: unsupported yarn descriptor {descriptor}")
            continue
        version: str | None = None
        for candidate in lines[index + 1 :]:
            if candidate and not candidate[0].isspace():
                break
            match = _YARN_VERSION.match(candidate)
            if match is not None:
                version = match.group(1)
                break
        result.add(
            name,
            version,
            DependencyKind.TRANSITIVE,
            path=path,
            ecosystem="node",
            line=index + 1,
            declared=descriptor,
        )
    return result


def _parse_yarn_berry(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        result.errors.append(f"{path}: invalid YAML yarn.lock: {exc}")
        return result
    if not isinstance(data, dict):
        result.errors.append(f"{path}: yarn.lock root is not a mapping")
        return result
    for key, payload in data.items():
        if str(key) == "__metadata" or not isinstance(payload, dict):
            continue
        version = payload.get("version")
        descriptors = [part.strip().strip("\"'") for part in str(key).split(",")]
        descriptor = descriptors[0] if descriptors else ""
        if not descriptor or "@workspace:" in descriptor:
            continue
        name = _yarn_berry_name(descriptor)
        if name is None:
            result.warnings.append(f"{path}: unsupported yarn descriptor {descriptor}")
            continue
        result.add(
            name,
            None if version is None else str(version),
            DependencyKind.TRANSITIVE,
            path=path,
            ecosystem="node",
            declared=descriptor,
        )
    return result


def _yarn_berry_name(descriptor: str) -> str | None:
    cleaned = descriptor.strip().strip("\"'")
    for protocol in ("@npm:", "@patch:", "@workspace:"):
        if protocol in cleaned:
            return cleaned.split(protocol, 1)[0]
    return _yarn_package_name(cleaned)


def _yarn_package_name(descriptor: str) -> str | None:
    cleaned = descriptor.strip().strip("\"'")
    if not cleaned:
        return None
    if cleaned.startswith("@"):
        slash = cleaned.find("/")
        at = cleaned.rfind("@")
        if slash == -1 or at <= slash:
            return None
        return cleaned[:at]
    at = cleaned.rfind("@")
    if at <= 0:
        return cleaned
    return cleaned[:at]


# ---------------------------------------------------------------------------
# C / C++
# ---------------------------------------------------------------------------
def _parse_cmake(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for match in _CMAKE_FIND.finditer(text):
        name = match.group(1)
        result.add(
            name,
            None,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="c",
            line=text[: match.start()].count("\n") + 1,
            declared=match.group(0),
        )
    for match in _CMAKE_LINK.finditer(text):
        line = text[: match.start()].count("\n") + 1
        for token in re.split(r"\s+", match.group(1).strip()):
            cleaned = token.strip("\"'()").lower()
            library = _CMAKE_LIBRARIES.get(cleaned)
            if library is None:
                continue
            result.add(
                library,
                None,
                DependencyKind.STATIC_LINK,
                path=path,
                ecosystem="c",
                line=line,
                declared=token,
            )
    return result


def _parse_conan(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    section = _ini_section(text, "requires")
    for number, value in enumerate(section, start=1):
        if not value or value.startswith("#"):
            continue
        if "/" in value:
            name, version = value.split("/", 1)
        else:
            name, version = value, None
        result.add(
            name,
            version,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="c",
            line=number,
        )
    return result


def _ini_section(text: str, section: str) -> list[str]:
    """Read a value-less INI section such as conan's ``[requires]``.

    ``configparser`` treats ``openssl/3.0.13`` as an option without a value and
    collapses it; reading the section literally preserves the conan syntax.
    """
    lines = text.splitlines()
    collecting = False
    values: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            collecting = stripped[1:-1].strip().lower() == section.lower()
            continue
        if collecting and stripped:
            values.append(stripped)
    return values


def _parse_vcpkg(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(f"{path}: invalid vcpkg.json: {exc}")
        return result
    dependencies = data.get("dependencies", []) if isinstance(data, dict) else []
    if isinstance(dependencies, list):
        for entry in dependencies:
            if isinstance(entry, str):
                name = entry
            elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
                name = str(entry["name"])
            else:
                continue
            result.add(
                name,
                None,
                DependencyKind.DIRECT,
                path=path,
                ecosystem="c",
            )
    return result


def _parse_meson(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for match in _MESON_DEP.finditer(text):
        result.add(
            match.group(1),
            None,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="c",
            line=text[: match.start()].count("\n") + 1,
        )
    return result


def _parse_makefile(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for match in _MAKE_LINK.finditer(text):
        target = match.group(1).lower()
        name = "gmssl" if target == "gmssl" else "openssl"
        result.add(
            name,
            None,
            DependencyKind.STATIC_LINK,
            path=path,
            ecosystem="c",
            line=text[: match.start()].count("\n") + 1,
            declared=match.group(0),
        )
    return result


# ---------------------------------------------------------------------------
# Java: Maven and Gradle
# ---------------------------------------------------------------------------
def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(node: ET.Element, name: str) -> ET.Element | None:
    for item in node:
        if _local_name(item.tag) == name:
            return item
    return None


def _child_text(node: ET.Element | None, name: str) -> str | None:
    if node is None:
        return None
    child = _child(node, name)
    if child is None or child.text is None:
        return None
    return child.text.strip() or None


def _resolve_maven(value: str | None, properties: dict[str, str]) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    result = value
    for _ in range(6):
        match = re.search(r"\$\{([^}]+)\}", result)
        if match is None:
            return result, None
        key = match.group(1).strip()
        replacement = properties.get(key)
        if replacement is None:
            return result, key
        result = result.replace(match.group(0), replacement)
    return result, "expression_too_deep"


def _parse_maven_pom(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        result.errors.append(
            f"{path}: XML DTD/ENTITY declarations are rejected; Maven POMs are parsed as data only"
        )
        return result
    try:
        root = DefusedET.fromstring(text)
    except (ET.ParseError, DefusedXmlException) as exc:
        result.errors.append(f"{path}: invalid Maven POM XML: {exc}")
        return result
    if _local_name(root.tag) != "project":
        result.errors.append(f"{path}: Maven POM root is not <project>")
        return result

    parent = _child(root, "parent")
    parent_group = _child_text(parent, "groupId")
    parent_version = _child_text(parent, "version")
    properties: dict[str, str] = {}
    properties_node = _child(root, "properties")
    if properties_node is not None:
        for item in properties_node:
            if item.text is not None:
                properties[_local_name(item.tag)] = item.text.strip()
    group_id = _child_text(root, "groupId") or parent_group
    artifact_id = _child_text(root, "artifactId")
    version = _child_text(root, "version") or parent_version
    if group_id:
        properties.setdefault("project.groupId", group_id)
        properties.setdefault("pom.groupId", group_id)
    if artifact_id:
        properties.setdefault("project.artifactId", artifact_id)
        properties.setdefault("pom.artifactId", artifact_id)
    if version:
        properties.setdefault("project.version", version)
        properties.setdefault("pom.version", version)
    if parent_version:
        properties.setdefault("parent.version", parent_version)

    modules_node = _child(root, "modules")
    if modules_node is not None:
        for module in modules_node:
            if _local_name(module.tag) == "module" and module.text:
                result.modules.append(module.text.strip())

    managed: dict[str, str | None] = {}
    management = _child(root, "dependencyManagement")
    if management is not None:
        dependencies_node = _child(management, "dependencies")
        for dependency in _children(dependencies_node, "dependency"):
            group = _child_text(dependency, "groupId")
            artifact = _child_text(dependency, "artifactId")
            if not group or not artifact:
                continue
            managed_version, unresolved = _resolve_maven(
                _child_text(dependency, "version"), properties
            )
            if unresolved:
                result.warnings.append(
                    f"{path}: dependencyManagement {group}:{artifact} version "
                    f"uses unresolved property ${{{unresolved}}}"
                )
            managed[f"{group}:{artifact}"] = managed_version

    dependencies_node = _child(root, "dependencies")
    for dependency in _children(dependencies_node, "dependency"):
        group = _child_text(dependency, "groupId")
        artifact = _child_text(dependency, "artifactId")
        if not group or not artifact:
            result.warnings.append(f"{path}: dependency without groupId/artifactId skipped")
            continue
        raw_version = _child_text(dependency, "version")
        resolved_version, unresolved = _resolve_maven(raw_version, properties)
        if resolved_version is None:
            resolved_version = managed.get(f"{group}:{artifact}")
        if unresolved:
            result.warnings.append(
                f"{path}: {group}:{artifact} version uses unresolved property ${{{unresolved}}}"
            )
        scope = _child_text(dependency, "scope") or "compile"
        optional = (_child_text(dependency, "optional") or "").lower() == "true"
        result.add(
            artifact,
            resolved_version,
            DependencyKind.DIRECT,
            path=path,
            ecosystem="java",
            declared=f"{group}:{artifact}:{resolved_version or ''}",
            scope=scope,
            condition="optional=true" if optional else None,
        )

    profiles = _child(root, "profiles")
    if profiles is not None:
        for profile in _children(profiles, "profile"):
            profile_id = _child_text(profile, "id") or "unnamed"
            dependencies_node = _child(profile, "dependencies")
            for dependency in _children(dependencies_node, "dependency"):
                group = _child_text(dependency, "groupId")
                artifact = _child_text(dependency, "artifactId")
                if not group or not artifact:
                    continue
                resolved, unresolved = _resolve_maven(
                    _child_text(dependency, "version"), properties
                )
                if unresolved:
                    result.warnings.append(
                        f"{path}: profile {profile_id} dependency {group}:{artifact} "
                        f"uses unresolved property ${{{unresolved}}}"
                    )
                result.add(
                    artifact,
                    resolved,
                    DependencyKind.UNKNOWN,
                    path=path,
                    ecosystem="java",
                    declared=f"{group}:{artifact}:{resolved or ''}",
                    scope="profile",
                    condition=f"profile:{profile_id}",
                )
    return result


def _children(node: ET.Element | None, name: str) -> list[ET.Element]:
    if node is None:
        return []
    return [item for item in node if _local_name(item.tag) == name]


_GRADLE_SCOPES = {
    "implementation": "compile",
    "api": "compile",
    "compile": "compile",
    "compileOnly": "provided",
    "compileOnlyApi": "provided",
    "runtimeOnly": "runtime",
    "runtime": "runtime",
    "testImplementation": "test",
    "testCompileOnly": "test",
    "testRuntimeOnly": "test",
    "annotationProcessor": "provided",
    "kapt": "provided",
    "ksp": "provided",
}


def _parse_gradle(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for block in _GRADLE_BLOCK.finditer(text):
        body = block.group("body")
        for match in _GRADLE_DEPENDENCY.finditer(body):
            configuration = match.group("configuration")
            coordinate = match.group("coordinate").strip()
            if coordinate.startswith(("project(", "files(", "fileTree(")):
                result.warnings.append(
                    f"{path}: {configuration} uses a project/file dependency "
                    f"{coordinate!r}; not a registry package"
                )
                continue
            parts = coordinate.split(":")
            if len(parts) < 2:
                result.warnings.append(
                    f"{path}: unsupported Gradle dependency coordinate {coordinate!r}"
                )
                continue
            group, artifact = parts[0], parts[1]
            dependency_version = parts[2] if len(parts) > 2 and parts[2] else None
            call = match.group("call")
            scope = "platform" if call else _GRADLE_SCOPES.get(configuration, "unknown")
            if dependency_version and (
                "$" in dependency_version
                or "+" in dependency_version
                or "[" in dependency_version
                or "(" in dependency_version
            ):
                result.warnings.append(
                    f"{path}: {group}:{artifact} version {dependency_version!r} is "
                    "dynamic or a range; the declaration is kept without resolution"
                )
            line = text[: block.start("body") + match.start()].count("\n") + 1
            result.add(
                artifact,
                dependency_version,
                DependencyKind.DIRECT,
                path=path,
                ecosystem="java",
                line=line,
                declared=coordinate,
                scope=scope,
            )
    if "dependencies" not in text:
        result.warnings.append(f"{path}: no Gradle dependencies block found")
    return result


def _parse_gradle_lock(path: str, text: str) -> ManifestParseResult:
    result = ManifestParseResult()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("empty="):
            continue
        match = _GRADLE_LOCK_LINE.match(line)
        if match is None:
            result.warnings.append(f"{path}:{number}: could not parse Gradle lock line")
            continue
        result.add(
            match.group("name"),
            match.group("version"),
            DependencyKind.TRANSITIVE,
            path=path,
            ecosystem="java",
            line=number,
            declared=line,
            scope="lockfile",
        )
    return result


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _add_pep508(result: ManifestParseResult, value: str, path: str, kind: DependencyKind) -> None:
    line = value.strip()
    if not line or line.startswith("#"):
        return
    match = _REQUIREMENT.match(line)
    if match is None:
        result.warnings.append(f"{path}: could not parse dependency {line!r}")
        return
    result.add(
        match.group("name"),
        match.group("spec").strip() or None,
        kind,
        path=path,
        ecosystem="python",
        declared=line,
    )


def _poetry_version(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("version", "tag", "rev", "path", "git"):
            if value.get(key) is not None:
                return str(value[key])
    return None
