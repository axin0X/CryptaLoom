"""Controlled, non-executing JAR metadata and bytecode inspection (v1.4.5).

The archive is treated as untrusted input.  This module never extracts entries
to disk, never loads a class into a JVM, and never reads key stores.  It reads
only ``META-INF/MANIFEST.MF``, Maven ``pom.properties`` files and ``.class``
entries, each under an explicit size cap.  JVM bytecode is decoded with
``javainspect`` (pure Python, wheel-installable on Windows/Linux); the archive
itself is opened with the standard library :mod:`zipfile` after a preflight that
rejects duplicate names, unsafe paths, symlinks, encryption and suspicious
compression ratios.

Bytecode calls are reported as ``BYTECODE_CALL`` evidence, never ``AST_CALL``.
They are candidates (C1): bytecode proves that an invoke instruction exists, but
this milestone does not perform general receiver/data-flow analysis, so it
cannot prove that a particular runtime object executed the operation.
"""

from __future__ import annotations

import hashlib
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from javainspect import ClassFormatError, parse_class_bytes  # type: ignore[import-untyped]

from cryptaloom.core.enums import (
    ArgumentKind,
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    SourceLanguage,
)
from cryptaloom.core.hashing import excerpt_digest
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import (
    Finding,
    RuleDefinition,
    SemanticEvidence,
    SourceLocation,
)
from cryptaloom.detection.models import CallArgument, Hit
from cryptaloom.rules.registry import RuleRegistry, build_builtin_registry
from cryptaloom.semantic import evaluate_semantics


@dataclass(frozen=True, slots=True)
class JarScanLimits:
    """Hard caps applied before and during archive inspection."""

    max_archive_bytes: int = 64 * 1024 * 1024
    max_entries: int = 20_000
    max_total_uncompressed: int = 256 * 1024 * 1024
    max_entry_bytes: int = 32 * 1024 * 1024
    max_class_bytes: int = 16 * 1024 * 1024
    max_classes: int = 5_000
    max_compression_ratio: int = 100
    max_manifest_bytes: int = 1024 * 1024


@dataclass(frozen=True, slots=True)
class JarMetadata:
    archive_path: str
    archive_sha256: str
    archive_bytes: int
    manifest: dict[str, str]
    maven_coordinates: tuple[dict[str, str], ...] = ()
    module_name: str | None = None
    packages: tuple[str, ...] = ()
    class_count: int = 0
    resource_count: int = 0
    total_uncompressed: int = 0


@dataclass(slots=True)
class JarAnalysis:
    metadata: JarMetadata
    findings: list[Finding] = field(default_factory=list)
    classes_parsed: int = 0
    class_parse_failures: int = 0
    bytecode_calls: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped_entries: int = 0

    @property
    def parse_coverage(self) -> float:
        if self.metadata.class_count == 0:
            return 0.0
        return self.classes_parsed / self.metadata.class_count


_JCA_OWNER_PREFIXES = (
    "java/security/",
    "javax/crypto/",
    "java/security/spec/",
    "javax/crypto/spec/",
)
_BC_OWNER_PREFIX = "org/bouncycastle/"
_LIBRARY_OWNER_PREFIXES = {
    "java.jca": _JCA_OWNER_PREFIXES,
    "java.bouncycastle": (_BC_OWNER_PREFIX,),
}


def _safe_member_name(name: str) -> str | None:
    """Return a normalised ZIP member name, or ``None`` when unsafe."""
    if not name or "\x00" in name:
        return None
    normalised = name.replace("\\", "/")
    if normalised.startswith("/") or re.match(r"^[A-Za-z]:", normalised):
        return None
    parts = normalised.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return normalised


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0xFFFF
    return stat.S_ISLNK(mode)


def _read_capped(archive: zipfile.ZipFile, info: zipfile.ZipInfo, cap: int) -> bytes:
    with archive.open(info) as stream:
        data = stream.read(cap + 1)
    if len(data) > cap:
        raise OverflowError(f"{info.filename}: exceeds {cap} bytes")
    return data


def _parse_manifest(text: str) -> dict[str, str]:
    """Read only the main manifest section, never a per-entry section."""
    values: dict[str, str] = {}
    current: str | None = None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line:
            break
        if line.startswith(" ") and current is not None:
            values[current] += line[1:]
            continue
        if ":" not in line:
            current = None
            continue
        key, value = line.split(":", 1)
        current = key.strip()
        values[current] = value.lstrip(" ")
    return values


def _parse_properties(text: str) -> dict[str, str]:
    properties: dict[str, str] = {}
    pending = ""
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if pending:
            line = pending + line
            pending = ""
        if line.endswith("\\") and not line.endswith("\\\\"):
            pending = line[:-1]
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        properties[key.strip()] = value.strip()
    return properties


def _package_name(class_name: str) -> str | None:
    parts = class_name.split(".")
    if len(parts) <= 1:
        return None
    package = ".".join(parts[:-1])
    if package in {"META-INF.versions"} or package.startswith("META-INF.versions."):
        return None
    return package


def _simple_owner(owner: str) -> str:
    return owner.rsplit("/", 1)[-1].split("$")[-1]


def _allowed_owner(rule: RuleDefinition, owner: str) -> bool:
    prefixes = _LIBRARY_OWNER_PREFIXES.get(rule.library or "")
    return bool(prefixes and owner.startswith(prefixes))


def _preceding_strings(instructions: list[object], index: int) -> tuple[str, ...]:
    """Return contiguous literal strings pushed immediately before an invoke."""
    values: list[str] = []
    for cursor in range(index - 1, max(index - 6, -1), -1):
        instruction = instructions[cursor]
        value = instruction.get_string_constant()  # type: ignore[attr-defined]
        if value is None:
            break
        values.append(value)
    values.reverse()
    return tuple(values)


def _preceding_int(instructions: list[object], index: int) -> int | None:
    """Read a small int constant immediately before an invoke.

    ``javac`` emits ``iconst_1``/``iconst_2`` with no operands; the opcode name
    is the only stable source.  This is deliberately narrow: only the five
    instructions directly before the call are considered.
    """
    for cursor in range(index - 1, max(index - 6, -1), -1):
        name = getattr(instructions[cursor], "opcode_name", "")
        match = re.fullmatch(r"iconst_([0-5])", str(name))
        if match:
            return int(match.group(1))
        if name not in {"aload", "aload_0", "aload_1", "aload_2", "aload_3"}:
            return None
    return None


def _call_arguments(
    method: str,
    strings: tuple[str, ...],
    mode: int | None,
) -> tuple[CallArgument, ...]:
    arguments: list[CallArgument] = []
    if method == "init" and mode is not None:
        arguments.append(
            CallArgument(
                position=0,
                kind=ArgumentKind.CONSTANT,
                text=str(mode),
                value=str(mode),
            )
        )
    if strings:
        values = list(strings)
        if method == "getInstance" and len(values) >= 2:
            # JCA getInstance overloads take (algorithm) or (algorithm, provider).
            # The descriptor is not needed here; if three literals were pushed,
            # the last two are the likely pair and the first is not attributable.
            arguments.append(
                CallArgument(
                    position=0,
                    kind=ArgumentKind.CONSTANT,
                    text=values[0],
                    value=values[0],
                )
            )
            arguments.append(
                CallArgument(
                    position=1,
                    kind=ArgumentKind.CONSTANT,
                    text=values[1],
                    value=values[1],
                )
            )
        elif method == "getInstance":
            arguments.append(
                CallArgument(
                    position=0,
                    kind=ArgumentKind.CONSTANT,
                    text=values[-1],
                    value=values[-1],
                )
            )
    return tuple(arguments)


def _algorithm_context(algorithm: str) -> tuple[CallArgument, ...]:
    return (
        CallArgument(
            position=10,
            kind=ArgumentKind.CONSTANT,
            text=algorithm,
            value=algorithm,
        ),
    )


def _mode_context(mode: str | None, algorithm: str) -> tuple[CallArgument, ...]:
    arguments = list(_algorithm_context(algorithm))
    if mode in {"1", "2"}:
        arguments.insert(
            0,
            CallArgument(
                position=0,
                kind=ArgumentKind.CONSTANT,
                text=mode,
                value=mode,
            ),
        )
    return tuple(arguments)


def _finding(
    *,
    scan_id: str,
    entry_name: str,
    class_name: str,
    method_name: str,
    offset: int,
    rule: RuleDefinition,
    registry: RuleRegistry,
    semantic: SemanticEvidence,
) -> Finding:
    source_uri = entry_name
    excerpt = f"{class_name}.{method_name}@{offset}:{rule.symbols[0]}"
    limitations = list(semantic.limitations)
    limitations.append(
        f"字节码偏移 {offset} 无源码行号；该调用只能证明 class 文件中有 invoke 指令，"
        "不能证明运行时接收者、动态分派目标或实际执行路径"
    )
    limitations.append("JAR 仅做静态读取，未加载、未执行、未解压到磁盘")
    return Finding(
        finding_id=stable_id("finding", scan_id, source_uri, rule.rule_id, str(offset)),
        scan_id=scan_id,
        rule_id=rule.rule_id,
        rule_pack_id=registry.pack_id_for(rule.rule_id),
        rule_version=rule.rule_version,
        language=SourceLanguage.JAVA,
        library=rule.library,
        symbol=rule.symbols[0] if rule.symbols else method_name,
        scope=f"{class_name}.{method_name}",
        algorithm=semantic.algorithm,
        usage=semantic.usage,
        operation=semantic.operation,
        parameters=semantic.parameters,
        semantic_basis=semantic.basis,
        unknown_fields=semantic.unknown_fields,
        location=SourceLocation(
            path=source_uri,
            line_start=1,
            symbol=f"{class_name}.{method_name}",
        ),
        confidence_level=ConfidenceLevel.C1,
        finding_status=FindingStatus.CANDIDATE,
        review_status=semantic.review_status,
        evidence_type=EvidenceType.BYTECODE_CALL,
        evidence_types=(EvidenceType.BYTECODE_CALL,),
        excerpt_digest=excerpt_digest(excerpt),
        excerpt_length=len(excerpt),
        limitations=tuple(dict.fromkeys(limitations)),
    )


def _candidate_entries(
    archive: zipfile.ZipFile,
    limits: JarScanLimits,
    analysis: JarAnalysis,
) -> list[zipfile.ZipInfo]:
    entries = archive.infolist()
    if len(entries) > limits.max_entries:
        analysis.errors.append(
            f"archive has {len(entries)} entries, exceeding limit {limits.max_entries}"
        )
        return []
    total = 0
    selected: list[zipfile.ZipInfo] = []
    seen: set[str] = set()
    for entry in entries:
        if entry.is_dir():
            continue
        if entry.flag_bits & 0x1:
            analysis.warnings.append(f"encrypted entry skipped: {entry.filename}")
            analysis.skipped_entries += 1
            continue
        normalised = _safe_member_name(entry.filename)
        if normalised is None:
            analysis.warnings.append(f"unsafe archive path skipped: {entry.filename!r}")
            analysis.skipped_entries += 1
            continue
        if normalised in seen:
            analysis.warnings.append(f"duplicate archive entry skipped: {normalised!r}")
            analysis.skipped_entries += 1
            continue
        seen.add(normalised)
        if _is_symlink(entry):
            analysis.warnings.append(f"symlink archive entry skipped: {normalised!r}")
            analysis.skipped_entries += 1
            continue
        if entry.file_size > limits.max_entry_bytes:
            analysis.warnings.append(f"oversized archive entry skipped: {normalised!r}")
            analysis.skipped_entries += 1
            continue
        if entry.compress_size and entry.file_size / entry.compress_size > (
            limits.max_compression_ratio
        ):
            analysis.errors.append(
                f"compression ratio too high at {normalised!r}; archive rejected"
            )
            return []
        total += entry.file_size
        if total > limits.max_total_uncompressed:
            analysis.errors.append(
                f"declared uncompressed size exceeds limit {limits.max_total_uncompressed}"
            )
            return []
        selected.append(entry)
    return selected


def analyze_jar(
    path: str | Path,
    registry: RuleRegistry | None = None,
    *,
    scan_id: str | None = None,
    limits: JarScanLimits | None = None,
) -> JarAnalysis:
    """Inspect one JAR without executing or extracting it.

    The returned findings use ``BYTECODE_CALL`` evidence and stay at C1
    candidate level.  A malformed class is recorded and skipped; it never aborts
    the whole archive unless resource limits are exceeded.
    """
    archive_path = Path(path)
    limits = limits or JarScanLimits()
    registry = registry or build_builtin_registry()
    scan_id = scan_id or stable_id("jarscan", str(archive_path.resolve()))
    empty = JarMetadata(str(archive_path), "", 0, {})
    analysis = JarAnalysis(empty)

    try:
        archive_bytes = archive_path.stat().st_size
    except OSError as exc:
        analysis.errors.append(f"cannot stat archive: {exc}")
        return analysis
    if archive_bytes > limits.max_archive_bytes:
        analysis.errors.append(
            f"archive size {archive_bytes} exceeds limit {limits.max_archive_bytes}"
        )
        return analysis

    try:
        digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    except OSError as exc:
        analysis.errors.append(f"cannot read archive: {exc}")
        return analysis

    try:
        archive = zipfile.ZipFile(archive_path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        analysis.errors.append(f"not a readable ZIP/JAR archive: {exc}")
        return analysis

    with archive:
        entries = _candidate_entries(archive, limits, analysis)
        if not entries and analysis.errors:
            return analysis

        metadata = _read_metadata(archive, entries, limits, analysis, archive_path, digest)
        analysis.metadata = metadata
        class_entries = [
            entry
            for entry in entries
            if entry.filename.endswith(".class")
            and not entry.filename.startswith("META-INF/versions/")
            and not entry.filename.endswith(("module-info.class", "package-info.class"))
        ]
        analysis.metadata = JarMetadata(
            archive_path=str(archive_path),
            archive_sha256=digest,
            archive_bytes=archive_bytes,
            manifest=metadata.manifest,
            maven_coordinates=metadata.maven_coordinates,
            module_name=metadata.module_name,
            packages=metadata.packages,
            class_count=len(class_entries),
            resource_count=len(entries) - len(class_entries),
            total_uncompressed=metadata.total_uncompressed,
        )

        if len(class_entries) > limits.max_classes:
            analysis.warnings.append(
                f"class count {len(class_entries)} exceeds limit {limits.max_classes}; "
                "remaining classes were not parsed"
            )
            class_entries = class_entries[: limits.max_classes]

        rules_by_symbol = {
            rule.symbols[0]: rule
            for rule in registry.for_language(SourceLanguage.JAVA)
            if rule.enabled and len(rule.symbols) == 1
        }
        raw_classes: list[tuple[str, object]] = []
        actual_class_bytes = 0
        for entry in class_entries:
            try:
                data = _read_capped(archive, entry, limits.max_class_bytes)
                actual_class_bytes += len(data)
                if actual_class_bytes > limits.max_total_uncompressed:
                    analysis.errors.append(
                        "actual class bytes exceed total limit "
                        f"{limits.max_total_uncompressed}; remaining classes were not parsed"
                    )
                    break
                class_file = parse_class_bytes(data)
            except (
                OverflowError,
                ClassFormatError,
                ValueError,
                IndexError,
                OSError,
                RuntimeError,
                zipfile.BadZipFile,
            ) as exc:
                analysis.class_parse_failures += 1
                analysis.errors.append(f"{entry.filename}: class parse failed: {exc}")
                continue
            except Exception as exc:
                analysis.class_parse_failures += 1
                analysis.errors.append(f"{entry.filename}: class parser error: {exc}")
                continue
            analysis.classes_parsed += 1
            raw_classes.append((entry.filename, class_file))

        algorithm_map: dict[tuple[str, str], set[str]] = {}
        mode_map: dict[tuple[str, str], set[str]] = {}
        for entry_name, class_file in raw_classes:
            for method in getattr(class_file, "methods", ()):
                instructions = list(getattr(method, "instructions", ()))
                for index, instruction in enumerate(instructions):
                    if not instruction.is_method_call():
                        continue
                    info = instruction.get_method_info()
                    if info is None:
                        continue
                    owner, method_name, _descriptor = info
                    if not isinstance(owner, str) or not isinstance(method_name, str):
                        continue
                    simple = _simple_owner(owner)
                    symbol = f"{simple}.{method_name}"
                    rule = rules_by_symbol.get(symbol)
                    if rule is None or not _allowed_owner(rule, owner):
                        continue
                    analysis.bytecode_calls += 1
                    strings = _preceding_strings(instructions, index)
                    mode = _preceding_int(instructions, index) if method_name == "init" else None
                    args = _call_arguments(method_name, strings, mode)
                    if method_name == "getInstance" and args:
                        # Evaluate only the factory call first; its semantic
                        # algorithm is reused for operations in the same class.
                        hit = _make_hit(rule, class_file, method_name, instruction, args, ())
                        semantic = _evaluate(rule, hit)
                        if semantic.algorithm not in {"unknown", "not_applicable"}:
                            algorithm_map.setdefault((entry_name, simple), set()).add(
                                semantic.algorithm
                            )
                    if method_name == "init" and mode in {1, 2}:
                        mode_map.setdefault((entry_name, simple), set()).add(str(mode))

        findings: list[Finding] = []
        seen_findings: set[str] = set()
        for entry_name, class_file in raw_classes:
            class_name = str(getattr(class_file, "name", entry_name.removesuffix(".class")))
            for method in getattr(class_file, "methods", ()):
                method_name = str(getattr(method, "name", "<unknown>"))
                instructions = list(getattr(method, "instructions", ()))
                for index, instruction in enumerate(instructions):
                    if not instruction.is_method_call():
                        continue
                    info = instruction.get_method_info()
                    if info is None:
                        continue
                    owner, called_name, _descriptor = info
                    if not isinstance(owner, str) or not isinstance(called_name, str):
                        continue
                    simple = _simple_owner(owner)
                    symbol = f"{simple}.{called_name}"
                    rule = rules_by_symbol.get(symbol)
                    if rule is None or not _allowed_owner(rule, owner):
                        continue
                    strings = _preceding_strings(instructions, index)
                    mode = _preceding_int(instructions, index) if called_name == "init" else None
                    args = _call_arguments(called_name, strings, mode)
                    algorithms = algorithm_map.get((entry_name, simple), set())
                    algorithm = next(iter(algorithms)) if len(algorithms) == 1 else "unknown"
                    modes = mode_map.get((entry_name, simple), set())
                    context_mode = next(iter(modes)) if len(modes) == 1 else None
                    context: tuple[CallArgument, ...] = ()
                    if algorithm != "unknown":
                        if called_name in {"doFinal", "update"} and simple == "Cipher":
                            context = _mode_context(context_mode, algorithm)
                        elif called_name != "getInstance":
                            context = _algorithm_context(algorithm)
                    hit = _make_hit(
                        rule,
                        class_file,
                        called_name,
                        instruction,
                        args,
                        context,
                        method_name,
                    )
                    semantic = _evaluate(rule, hit)
                    finding = _finding(
                        scan_id=scan_id,
                        entry_name=entry_name,
                        class_name=class_name,
                        method_name=method_name,
                        offset=int(getattr(instruction, "offset", 0)),
                        rule=rule,
                        registry=registry,
                        semantic=semantic,
                    )
                    if finding.finding_id in seen_findings:
                        continue
                    seen_findings.add(finding.finding_id)
                    findings.append(finding)

        analysis.findings = findings
        return analysis


def _make_hit(
    rule: RuleDefinition,
    class_file: object,
    method_name: str,
    instruction: object,
    arguments: tuple[CallArgument, ...],
    context: tuple[CallArgument, ...] = (),
    containing_method: str | None = None,
) -> Hit:
    class_name = str(getattr(class_file, "name", "Unknown"))
    scope = f"{class_name}.{containing_method or method_name}"
    return Hit(
        rule_id=rule.rule_id,
        symbol=rule.symbols[0] if rule.symbols else method_name,
        line_start=1,
        line_end=1,
        excerpt=f"{scope}@{getattr(instruction, 'offset', 0)}",
        arguments=arguments,
        context=context,
        receiver=_simple_owner(str(getattr(class_file, "name", ""))),
        scope=scope,
    )


def _evaluate(rule: RuleDefinition, hit: Hit) -> SemanticEvidence:
    return evaluate_semantics(
        rule,
        hit,
        confidence=ConfidenceLevel.C1,
        status=FindingStatus.CANDIDATE,
        evidence_types=(EvidenceType.BYTECODE_CALL,),
        parse_ok=True,
    )


def _read_metadata(
    archive: zipfile.ZipFile,
    entries: list[zipfile.ZipInfo],
    limits: JarScanLimits,
    analysis: JarAnalysis,
    archive_path: Path,
    digest: str,
) -> JarMetadata:
    manifest: dict[str, str] = {}
    maven: list[dict[str, str]] = []
    total_uncompressed = sum(entry.file_size for entry in entries)
    for entry in entries:
        if entry.filename == "META-INF/MANIFEST.MF":
            try:
                text = _read_capped(archive, entry, limits.max_manifest_bytes).decode(
                    "utf-8", errors="replace"
                )
            except (OSError, OverflowError, RuntimeError, zipfile.BadZipFile) as exc:
                analysis.warnings.append(f"manifest unreadable: {exc}")
                continue
            try:
                manifest = _parse_manifest(text)
            except (UnicodeError, ValueError) as exc:
                analysis.warnings.append(f"manifest malformed: {exc}")
            continue
        if (
            entry.filename.startswith("META-INF/maven/")
            and entry.filename.endswith("/pom.properties")
            and len(maven) < 20
        ):
            try:
                text = _read_capped(archive, entry, 256 * 1024).decode("utf-8", errors="replace")
                values = _parse_properties(text)
            except (OSError, OverflowError, RuntimeError, zipfile.BadZipFile) as exc:
                analysis.warnings.append(f"pom.properties unreadable: {exc}")
                continue
            if values:
                maven.append(values)
    module_name = manifest.get("Automatic-Module-Name") or None
    packages = sorted(
        {
            package
            for entry in entries
            if entry.filename.endswith(".class")
            and not entry.filename.startswith("META-INF/versions/")
            if (package := _package_name(entry.filename.removesuffix(".class").replace("/", ".")))
        }
    )
    return JarMetadata(
        archive_path=str(archive_path),
        archive_sha256=digest,
        archive_bytes=archive_path.stat().st_size,
        manifest=manifest,
        maven_coordinates=tuple(maven),
        module_name=module_name,
        packages=tuple(packages),
        resource_count=sum(1 for entry in entries if not entry.filename.endswith(".class")),
        total_uncompressed=total_uncompressed,
    )
