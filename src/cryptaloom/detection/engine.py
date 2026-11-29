"""Detection engine: file selection, decoding, confidence policy, persistence shape.

Confidence policy:

===========================  =========================  ======================
situation                     finding_status              confidence / evidence
===========================  =========================  ======================
parsed call, rule allows C2   ``confirmed_static``        C2 / ``AST_CALL``
local data flow supports call ``confirmed_static``        C3 / ``AST_CALL`` + ``DATA_FLOW``
parsed call, rule caps at C1  ``candidate``               C1 / ``AST_CALL``
C/C++ library rule, missing  ``candidate``               C1 / ``AST_CALL``
or foreign provenance
call site inside a relaxed   ``candidate``               C1 / ``AST_CALL``
conditional parse
call site inside a file with  ``candidate``               C1 / ``AST_CALL``
syntax errors
file did not parse at all     ``candidate``               C0 / ``SOURCE_TEXT``
===========================  =========================  ======================

The second row exists so a rule author can say "this symbol is only a hint".
The third row prevents a bare symbol name from proving a library origin when
the file includes another crypto library or has no positive header/path
evidence. The next row keeps a conditional-branch recovery from being read as
proof. The last row is the only path that produces ``SOURCE_TEXT`` evidence, and
:class:`~cryptaloom.core.models.Finding` refuses to let such a record claim
anything stronger than ``candidate``/``C0``.
"""

from __future__ import annotations

import multiprocessing
import os
import threading
from collections.abc import Iterable
from concurrent.futures import Future, ProcessPoolExecutor
from pathlib import Path

from cryptaloom.core.enums import (
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    SourceLanguage,
)
from cryptaloom.core.errors import ScanCancelledError
from cryptaloom.core.hashing import excerpt_digest
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import Finding, RuleDefinition, ScanConfig
from cryptaloom.detection.c_detector import detect_c
from cryptaloom.detection.call_resolver import resolve_calls
from cryptaloom.detection.clang_index import (
    ClangCrossTUIndex,
    build_clang_index,
    clang_available,
    load_compile_commands,
)
from cryptaloom.detection.java_detector import detect_java
from cryptaloom.detection.models import DetectionReport, FileAnalysis, Hit
from cryptaloom.detection.project_index import build_symbol_index
from cryptaloom.detection.propagation import propagate_crypto_context
from cryptaloom.detection.python_detector import detect_python
from cryptaloom.detection.symbol_extractors import extract_c, extract_java, extract_python
from cryptaloom.detection.symbols import ResolutionStatus
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry
from cryptaloom.rules.registry import RuleRegistry
from cryptaloom.semantic import evaluate_semantics

#: Languages this milestone can analyse. Anything else is discovered but not
#: parsed, and the report says so instead of implying full coverage.
ANALYZED_LANGUAGES: tuple[SourceLanguage, ...] = (
    SourceLanguage.PYTHON,
    SourceLanguage.C,
    SourceLanguage.CPP,
    SourceLanguage.JAVA,
)

#: A ceiling so a pathological tree cannot turn one scan into a huge table.
#: Libraries with OpenSSL compatibility layers (wolfSSL) legitimately reach
#: several thousand call sites once macro expansion resolves, so the earlier
#: 5,000 cap was truncating real projects and the limit moved to 20,000.
#: Findings stream to SQLite per file and the report layer has its own larger
#: cap (MAX_REPORT_FINDINGS), so the number stays bounded.
MAX_FINDINGS_PER_SCAN = 20_000
MAX_RECORDED_PROBLEMS = 200

#: Below this many analysable files, spawning workers costs more than it saves.
#: An explicit ``workers >= 2`` overrides the threshold; auto mode does not.
PARALLEL_MIN_FILES = 32
MAX_AUTO_WORKERS = 8
#: Each spawn worker re-imports the package and unpickles the registry
#: (~tens of MB and a fraction of a second) before doing any work. Auto mode
#: therefore grants one worker per this many source bytes, so a project of many
#: tiny files stays serial instead of paying process startup for trivial compute.
#: Measured on the 600-file synthetic baseline (370 KB): auto=8 was 1.8x slower
#: and 4x heavier than serial; sizing workers by bytes removes that regression.
AUTO_BYTES_PER_WORKER = 2_000_000

#: Highest confidence a static call can earn. C3 requires proven local data
#: flow; C4 requires runtime or test evidence and is never produced here.
_MAX_STATIC_CONFIDENCE_RANK = 3

#: Header prefixes that positively identify a C/C++ library. A rule may stay
#: confirmed only when at least one of its own prefixes is present; any other
#: known prefix is a conflicting declaration source.
_LIBRARY_HEADER_PREFIXES: dict[str, tuple[str, ...]] = {
    "openssl": ("openssl/",),
    "gmssl": ("gmssl/",),
    "mbedtls": ("mbedtls/",),
    "libsodium": ("sodium",),
    "wolfssl": ("wolfssl/", "wolfcrypt/"),
}
_OTHER_HEADER_OWNERS: dict[str, str] = {
    "botan/": "botan",
    "cryptopp/": "cryptopp",
    "nettle/": "nettle",
    "libressl/": "libressl",
    "boring": "boring",
    "gnutls": "gnutls",
}
_AMBIGUOUS_OPENSSL_SYMBOLS = frozenset({"HMAC", "HMAC_Init_ex", "HMAC_Update", "HMAC_Final"})
_OPENSSL_LOCAL_EVIDENCE = frozenset({"ssl_local.h", "apps.h", "progs.h"})
_OPENSSL_PROJECT_HEADER_PREFIXES = ("crypto/", "internal/", "providers/", "ssl/")
#: Source subtrees that only exist inside the library's own repository. These
#: are a fallback when the implementation file includes local headers instead of
#: its installed public prefix. They are deliberately narrow: no generic
#: ``src/`` or ``tests/`` prefix, which would confirm any consumer project.
_LIBRARY_PROJECT_PATHS: dict[str, tuple[str, ...]] = {
    "openssl": ("crypto/", "ssl/", "providers/", "apps/", "test/", "fuzz/"),
    "libsodium": ("src/libsodium/",),
    "mbedtls": ("library/", "tf-psa-crypto/"),
    "wolfssl": ("wolfcrypt/src/", "wolfssl/src/"),
}


def _project_internal(library: str, path: str) -> bool:
    normalised = path.replace("\\", "/")
    return any(normalised.startswith(prefix) for prefix in _LIBRARY_PROJECT_PATHS.get(library, ()))


def _hint_library(hint: str) -> str | None:
    """Return the library a header target positively belongs to."""
    for library, prefixes in _LIBRARY_HEADER_PREFIXES.items():
        if hint.startswith(prefixes):
            return library
    for prefix, owner in _OTHER_HEADER_OWNERS.items():
        if hint.startswith(prefix):
            return owner
    return None


def _library_conflict(rule: RuleDefinition, hit: Hit, path: str = "") -> str | None:
    """Return why a symbol-only C/C++ match lacks declaring-library provenance.

    A rule match proves the spelling, not the declaring library. For the known
    C libraries, a finding stays confirmed only when the file carries positive
    evidence for the same library: its public header prefix, or (for OpenSSL)
    a project-internal header. A header from another crypto library, or no
    library header at all, downgrades the match to a candidate.
    """
    if rule.library not in _LIBRARY_HEADER_PREFIXES:
        return None
    if rule.language not in {SourceLanguage.C, SourceLanguage.CPP}:
        return None
    hints = tuple(hint.lower() for hint in hit.include_hints)
    foreign = next(
        (
            hint
            for hint in hints
            if (owner := _hint_library(hint)) is not None and owner != rule.library
        ),
        None,
    )
    if foreign is not None:
        owner = _hint_library(foreign)
        return f"头文件 {foreign} 指向 {owner}；该同名符号不能归因为 {rule.library}，仅作为候选线索"
    own = _LIBRARY_HEADER_PREFIXES[rule.library]
    if _project_internal(rule.library, path):
        return None
    if any(hint.startswith(own) for hint in hints):
        return None
    if rule.library == "openssl" and any(
        hint in _OPENSSL_LOCAL_EVIDENCE or hint.startswith(_OPENSSL_PROJECT_HEADER_PREFIXES)
        for hint in hints
    ):
        return None
    if rule.library == "openssl" and hit.symbol in _AMBIGUOUS_OPENSSL_SYMBOLS:
        return (
            f"符号 {hit.symbol} 与独立密码库的类/方法同名，且文件没有 openssl/ 或 "
            "OpenSSL 项目内部头文件；不能确认库归属，仅作为候选线索"
        )
    return (
        f"符号 {hit.symbol} 在文件中没有 {rule.library} 的头文件证据；"
        "裸符号不能证明库归属，仅作为候选线索"
    )


def _attribution_basis(rule: RuleDefinition, hit: Hit, path: str = "") -> str | None:
    """Name the provenance level behind a C/C++ library attribution."""
    if rule.library not in _LIBRARY_HEADER_PREFIXES:
        return None
    if rule.language not in {SourceLanguage.C, SourceLanguage.CPP}:
        return None
    hints = tuple(hint.lower() for hint in hit.include_hints)
    own = _LIBRARY_HEADER_PREFIXES[rule.library]
    if any(hint.startswith(own) for hint in hints):
        return f"attribution:{rule.library}:public_header"
    if _project_internal(rule.library, path) or (
        rule.library == "openssl"
        and any(
            hint in _OPENSSL_LOCAL_EVIDENCE or hint.startswith(_OPENSSL_PROJECT_HEADER_PREFIXES)
            for hint in hints
        )
    ):
        return f"attribution:{rule.library}:project_internal_header"
    return f"attribution:{rule.library}:symbol_only"


class DetectionEngine:
    """Runs the registry's rules over the files a scan discovered."""

    def __init__(
        self,
        registry: RuleRegistry,
        *,
        version: str,
        max_findings: int = MAX_FINDINGS_PER_SCAN,
    ) -> None:
        self._registry = registry
        self._version = version
        self._max_findings = max_findings
        self._rules: dict[SourceLanguage, tuple[RuleDefinition, ...]] = {
            language: registry.detection_rules(language) for language in ANALYZED_LANGUAGES
        }

    @property
    def rules_loaded(self) -> int:
        """Distinct rules available to the engine, across every analysable language.

        C++ inherits the C packs, so summing per-language lists would count the
        same OpenSSL rule twice.
        """
        return len({rule.rule_id for rules in self._rules.values() for rule in rules})

    @property
    def rules_evaluated(self) -> int:
        """Rules that actually ran; equal to :attr:`rules_loaded` before any file."""
        return self.rules_loaded

    def run(
        self,
        root: Path,
        entries: Iterable[ScanEntry],
        *,
        scan_id: str,
        cancel_event: threading.Event | None = None,
        config: ScanConfig | None = None,
        workers: int | None = None,
    ) -> DetectionReport:
        """Analyse every eligible source entry and return the findings.

        ``workers`` overrides :attr:`ScanConfig.workers` (the CLI uses it).
        ``0`` means auto: up to eight processes, but only for a project large
        enough to amortise spawn start-up. ``1`` forces the serial path.
        """
        enabled = set(config.enabled_languages) if config and config.enabled_languages else None
        active: list[ScanEntry] = []
        for entry in entries:
            if entry.entry_type != ENTRY_SOURCE or entry.language is None:
                continue
            try:
                language = SourceLanguage(entry.language)
            except ValueError:  # pragma: no cover - walker only emits known values
                continue
            if language not in ANALYZED_LANGUAGES:
                continue
            if enabled is not None and language not in enabled:
                continue
            if not self._rules[language] and language is not SourceLanguage.JAVA:
                continue
            active.append(entry)

        report = DetectionReport(rules_loaded=self.rules_loaded)
        if cancel_event is not None and cancel_event.is_set():
            raise ScanCancelledError("scan cancelled by user")
        if not active:
            return report

        requested = workers if workers is not None else (config.workers if config else 0)
        requested = max(0, requested)
        workers_setting = requested
        automatic = requested == 0
        if automatic:
            requested = min(MAX_AUTO_WORKERS, os.cpu_count() or 1)
            total_bytes = sum(entry.size_bytes or 0 for entry in active)
            if total_bytes > 0:
                # Size the pool by the amount of source to parse so many tiny
                # files do not pay for more workers than the work can amortise.
                requested = min(requested, max(1, total_bytes // AUTO_BYTES_PER_WORKER))
        count = min(requested, len(active), 64)
        parallel = (
            count > 1 and len(active) >= 2 and (not automatic or len(active) >= PARALLEL_MIN_FILES)
        )
        if parallel:
            report = self._run_parallel(
                root,
                active,
                scan_id=scan_id,
                cancel_event=cancel_event,
                report=report,
                workers=count,
            )
        else:
            report = self._run_serial(
                root,
                active,
                scan_id=scan_id,
                cancel_event=cancel_event,
                report=report,
            )
        self._link_symbols(report, root, workers=workers_setting)
        return report

    def _link_symbols(
        self,
        report: DetectionReport,
        root: Path,
        *,
        workers: int | None = None,
    ) -> None:
        """Resolve project-internal calls after every file has been analysed."""
        if not report.symbol_files:
            return
        index = build_symbol_index(report.symbol_files)
        clang_index = self._build_clang_index(report, root, workers=workers)
        if clang_index is not None:
            report.compile_commands_used = True
        resolution = resolve_calls(index, clang_index)
        report.clang_cross_tu_resolved = sum(
            1
            for call in resolution.callsites
            if call.resolution_reason == "clang_cross_translation_unit"
        )
        report.callsites = list(resolution.callsites)
        report.call_sites_total = len(resolution.callsites)
        report.call_sites_resolved = resolution.resolved
        report.call_sites_ambiguous = resolution.ambiguous
        report.call_sites_unresolved = resolution.unresolved
        report.call_sites_external = resolution.external
        report.call_graph_edges = len(resolution.edges)
        propagation = propagate_crypto_context(index, resolution.callsites, report.findings)
        report.findings = propagation.findings
        report.flow_facts = propagation.facts
        report.propagation_edges = propagation.edges
        report.flow_facts_unique = propagation.unique
        report.flow_facts_conflict = propagation.conflict
        report.truncated = report.truncated or propagation.truncated
        file_languages = {file.path: file.language for file in report.symbol_files}
        for file in report.symbol_files:
            if file.language is SourceLanguage.PYTHON:
                report.symbols_python += len(file.symbols)
            elif file.language is SourceLanguage.C:
                report.symbols_c += len(file.symbols)
            elif file.language is SourceLanguage.CPP:
                report.symbols_cpp += len(file.symbols)
            elif file.language is SourceLanguage.JAVA:
                report.symbols_java += len(file.symbols)
        for call in resolution.callsites:
            if call.resolution_status is not ResolutionStatus.RESOLVED:
                continue
            language = file_languages.get(call.path)
            if language is SourceLanguage.PYTHON:
                report.calls_python_resolved += 1
            elif language is SourceLanguage.C:
                report.calls_c_resolved += 1
            elif language is SourceLanguage.CPP:
                report.calls_cpp_resolved += 1
            elif language is SourceLanguage.JAVA:
                report.calls_java_resolved += 1

    def _build_clang_index(
        self,
        report: DetectionReport,
        root: Path,
        *,
        workers: int | None = None,
    ) -> ClangCrossTUIndex | None:
        """Build the optional cross-TU clang index from a compilation database.

        Returns ``None`` when libclang is unavailable or the project ships no
        ``compile_commands.json``; the scanner then keeps its conservative
        tree-sitter behaviour. The database is read as data — no build tool is
        executed to produce it.
        """
        if not clang_available():
            return None
        database: Path | None = None
        for candidate in (root / "compile_commands.json", root / "build" / "compile_commands.json"):
            if candidate.is_file():
                database = candidate
                break
        if database is None:
            return None
        source_paths = {
            file.path
            for file in report.symbol_files
            if file.language in {SourceLanguage.C, SourceLanguage.CPP}
        }
        if not source_paths:
            return None
        commands = load_compile_commands(database, root)
        if not commands:
            return None
        return build_clang_index(commands, source_paths, workers=workers)

    def analyze_entry(self, root: Path, entry: ScanEntry, *, scan_id: str) -> FileAnalysis:
        """Analyse one already-filtered source entry.

        This is the public unit of work shared by the serial loop and the
        process-pool worker. It never writes to the database and never raises
        for an unreadable file: errors ride back in the result.
        """
        try:
            language = SourceLanguage(entry.language) if entry.language is not None else None
        except ValueError:
            language = None
        if language is None or language not in ANALYZED_LANGUAGES:
            return FileAnalysis(path=entry.path, read_ok=False)
        rules = self._rules[language]
        analysis = FileAnalysis(
            path=entry.path,
            applied_rules=tuple(rule.rule_id for rule in rules),
        )
        if not rules and language is not SourceLanguage.JAVA:
            return analysis

        text = self._read(root / entry.path, entry.path, analysis.errors, analysis.warnings)
        if text is None:
            analysis.read_ok = False
            return analysis

        try:
            analysis.symbols = (
                extract_python(text, entry.path)
                if language is SourceLanguage.PYTHON
                else extract_java(text, entry.path)
                if language is SourceLanguage.JAVA
                else extract_c(text, entry.path, language)
            )
        except Exception as exc:  # pragma: no cover - defensive worker boundary
            _record(
                analysis.errors,
                f"{entry.path}: symbol extraction failed: {type(exc).__name__}: {exc}",
            )

        result = (
            detect_python(text, rules)
            if language is SourceLanguage.PYTHON
            else detect_java(text, rules)
            if language is SourceLanguage.JAVA
            else detect_c(
                text,
                rules,
                language,
                header=entry.path.lower().endswith(".h"),
                source_path=entry.path,
                root=root,
            )
        )
        analysis.parse_ok = result.parse_ok
        analysis.parse_error = result.parse_error
        if not result.parse_ok:
            _record(
                analysis.errors,
                f"{entry.path}: parse error: {result.parse_error}",
            )
        for note in result.notes:
            _record(analysis.warnings, f"{entry.path}: {note}")

        used_ids: set[str] = set()
        for hit in result.hits:
            finding = self._to_finding(
                hit,
                scan_id=scan_id,
                language=language,
                path=entry.path,
                parse_ok=result.parse_ok,
                used_ids=used_ids,
            )
            analysis.findings.append(finding)
            if finding.degraded:
                analysis.degraded_findings += 1
        return analysis

    def _run_serial(
        self,
        root: Path,
        active: list[ScanEntry],
        *,
        scan_id: str,
        cancel_event: threading.Event | None,
        report: DetectionReport,
    ) -> DetectionReport:
        applied: set[str] = set()
        for entry in active:
            if cancel_event is not None and cancel_event.is_set():
                raise ScanCancelledError("scan cancelled by user")
            analysis = self.analyze_entry(root, entry, scan_id=scan_id)
            if self._absorb(report, analysis, applied):
                report.warnings.append(
                    f"finding limit reached ({self._max_findings}); "
                    "remaining matches were not recorded"
                )
                break
        report.rules_evaluated = len(applied)
        return report

    def _run_parallel(
        self,
        root: Path,
        active: list[ScanEntry],
        *,
        scan_id: str,
        cancel_event: threading.Event | None,
        report: DetectionReport,
        workers: int,
    ) -> DetectionReport:
        from cryptaloom.detection.pool import analyze_files, initialize_worker

        payloads = [(str(root), entry, scan_id) for entry in active]
        # Batch files per task so the spawn pool amortises IPC/pickle
        # overhead instead of paying a round-trip per tiny file. ~4 chunks per
        # worker keeps load balanced without flooding the queue.
        chunk_size = max(1, (len(payloads) + workers * 4 - 1) // (workers * 4))
        chunks = [payloads[i : i + chunk_size] for i in range(0, len(payloads), chunk_size)]
        context = multiprocessing.get_context("spawn")
        executor = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=context,
            initializer=initialize_worker,
            initargs=(self._registry, self._version, self._max_findings),
        )
        aborted = False
        applied: set[str] = set()
        try:
            futures: list[Future[list[FileAnalysis]] | Exception] = []
            for chunk in chunks:
                try:
                    futures.append(executor.submit(analyze_files, chunk))
                except Exception as exc:
                    futures.append(exc)
            for chunk_index, future in enumerate(futures):
                if cancel_event is not None and cancel_event.is_set():
                    aborted = True
                    raise ScanCancelledError("scan cancelled by user")
                chunk = chunks[chunk_index]
                try:
                    if isinstance(future, Exception):
                        raise future
                    analyses = future.result()
                except Exception as exc:
                    # A worker that dies (OOM, native crash) makes the pool
                    # raise here. Record every file in the chunk instead of
                    # losing the other results that are still waiting.
                    analyses = [
                        FileAnalysis(
                            path=entry.path,
                            read_ok=False,
                            errors=[f"{entry.path}: worker failed: {type(exc).__name__}: {exc}"],
                        )
                        for _root, entry, _scan_id in chunk
                    ]
                for analysis in analyses:
                    if cancel_event is not None and cancel_event.is_set():
                        aborted = True
                        raise ScanCancelledError("scan cancelled by user")
                    if self._absorb(report, analysis, applied):
                        report.warnings.append(
                            f"finding limit reached ({self._max_findings}); "
                            "remaining matches were not recorded"
                        )
                        aborted = True
                        break
                if aborted:
                    break
        except ScanCancelledError:
            aborted = True
            raise
        finally:
            executor.shutdown(wait=not aborted, cancel_futures=True)
        report.rules_evaluated = len(applied)
        return report

    def _absorb(
        self,
        report: DetectionReport,
        analysis: FileAnalysis,
        applied: set[str],
    ) -> bool:
        """Merge one file result into the aggregate; return True if capped."""
        report.files_analyzed += 1
        if analysis.read_ok:
            if analysis.parse_ok:
                report.files_parsed += 1
            else:
                report.files_parse_failed += 1
        report.degraded_findings += analysis.degraded_findings
        applied.update(analysis.applied_rules)
        for message in analysis.errors:
            _record(report.errors, message)
        for message in analysis.warnings:
            _record(report.warnings, message)
        if analysis.symbols is not None:
            report.symbol_files.append(analysis.symbols)
            report.symbols_total += len(analysis.symbols.symbols)
            report.call_sites_total += len(analysis.symbols.calls)
            report.callsites.extend(analysis.symbols.calls)

        remaining = self._max_findings - len(report.findings)
        if remaining <= 0:
            return bool(analysis.findings)
        if len(analysis.findings) > remaining:
            report.findings.extend(analysis.findings[:remaining])
            return True
        report.findings.extend(analysis.findings)
        return False

    # -- internals -------------------------------------------------------
    def _read(
        self,
        path: Path,
        display: str,
        errors: list[str],
        warnings: list[str],
    ) -> str | None:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            _record(errors, f"{display}: cannot read file: {exc.strerror or exc}")
            return None
        try:
            # ``utf-8-sig`` drops a BOM, which otherwise breaks the first token.
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            _record(warnings, f"{display}: not valid UTF-8; undecodable bytes replaced")
            return raw.decode("utf-8", errors="replace")

    def _to_finding(
        self,
        hit: Hit,
        *,
        scan_id: str,
        language: SourceLanguage,
        path: str,
        parse_ok: bool,
        used_ids: set[str],
    ) -> Finding:
        rule = self._registry.get(hit.rule_id)
        limitations: list[str] = []
        if hit.provenance_note:
            limitations.append(hit.provenance_note)
        if hit.include_hints:
            limitations.append(
                "头文件线索: 文件包含 "
                + "、".join(hit.include_hints)
                + "；这只能说明符号可能来自该库，未验证声明或链接来源"
            )
        if hit.import_hints:
            limitations.append(
                "Java 导入线索: "
                + "、".join(hit.import_hints)
                + "；导入声明只证明编译单元引用了该类型，不证明运行时实现或 Provider 被使用"
            )
        evidence_types: tuple[EvidenceType, ...]
        conflict = _library_conflict(rule, hit, path)
        if hit.degraded:
            status = FindingStatus.CANDIDATE
            confidence = ConfidenceLevel.C0
            evidence_types = (EvidenceType.SOURCE_TEXT,)
        else:
            evidence_types = (EvidenceType.AST_CALL,)
            rank = min(rule.max_confidence.rank, _MAX_STATIC_CONFIDENCE_RANK)
            if hit.type_reference:
                # A declared type is a configuration clue: the type is used,
                # but no call, construction or execution is proven. It never
                # becomes a confirmed call.
                evidence_types = (EvidenceType.TYPE_REFERENCE,)
                rank = min(rank, 1)
            if hit.reference:
                evidence_types = (EvidenceType.AST_CALL, EvidenceType.IMPORT_REFERENCE)
            data_flow = rank >= 3 and EvidenceType.DATA_FLOW in rule.evidence_requirements
            if data_flow and hit.context:
                evidence_types = (EvidenceType.AST_CALL, EvidenceType.DATA_FLOW)
            else:
                rank = min(rank, 2)
            if conflict is not None:
                status = FindingStatus.CANDIDATE
                confidence = ConfidenceLevel.C1
            elif hit.preprocessor_relaxed:
                status = FindingStatus.CANDIDATE
                confidence = ConfidenceLevel.C1
                limitations.append(
                    "该文件常规解析失败，命中来自屏蔽条件编译指令后的恢复解析；"
                    "无法确认该调用所在分支会被编译，仅作为候选线索"
                )
            elif parse_ok and rank >= 2:
                status = FindingStatus.CONFIRMED_STATIC
                confidence = ConfidenceLevel.C3 if rank >= 3 else ConfidenceLevel.C2
            else:
                status = FindingStatus.CANDIDATE
                confidence = ConfidenceLevel.C1
                if not parse_ok:
                    limitations.append("该文件存在语法错误，命中未经完整解析，仅作为候选线索")
        if conflict is not None:
            limitations.append(conflict)

        semantic = evaluate_semantics(
            rule,
            hit,
            confidence=confidence,
            status=status,
            evidence_types=evidence_types,
            parse_ok=parse_ok,
        )
        limitations.extend(semantic.limitations)
        attribution = _attribution_basis(rule, hit, path)
        semantic_basis = semantic.basis
        if attribution is not None:
            semantic_basis = (*semantic_basis, attribution)

        finding_id = _unique_id(
            stable_id("fnd", scan_id, hit.rule_id, path, str(hit.line_start), hit.symbol),
            used_ids,
        )
        return Finding(
            finding_id=finding_id,
            scan_id=scan_id,
            rule_id=hit.rule_id,
            rule_pack_id=self._registry.pack_id_for(hit.rule_id),
            rule_version=rule.rule_version,
            language=language,
            library=rule.library,
            symbol=hit.symbol,
            scope=hit.scope,
            algorithm=semantic.algorithm,
            usage=semantic.usage,
            operation=semantic.operation,
            parameters=semantic.parameters,
            semantic_basis=semantic_basis,
            unknown_fields=semantic.unknown_fields,
            location={"path": path, "line_start": hit.line_start, "line_end": hit.line_end},
            confidence_level=semantic.confidence_level,
            finding_status=semantic.finding_status,
            review_status=semantic.review_status,
            evidence_type=evidence_types[0],
            evidence_types=semantic.evidence_types,
            excerpt_digest=excerpt_digest(hit.excerpt),
            excerpt_length=len(hit.excerpt),
            degraded=hit.degraded,
            limitations=tuple(dict.fromkeys(limitations)),
        )


def _unique_id(candidate: str, used: set[str]) -> str:
    """Disambiguate two identical hits on one line (``f(x); f(y)``)."""
    if candidate not in used:
        used.add(candidate)
        return candidate
    suffix = 2
    while f"{candidate}-{suffix}" in used:
        suffix += 1
    unique = f"{candidate}-{suffix}"
    used.add(unique)
    return unique


def _record(bucket: list[str], message: str) -> None:
    if len(bucket) < MAX_RECORDED_PROBLEMS:
        bucket.append(message)
