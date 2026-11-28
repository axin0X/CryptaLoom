"""Value objects shared by the detectors and the engine."""

from __future__ import annotations

from dataclasses import dataclass, field

from cryptaloom.core.enums import ArgumentKind
from cryptaloom.core.models import Finding
from cryptaloom.detection.symbols import CallSiteRecord, FileSymbols, FlowFact


@dataclass(frozen=True, slots=True)
class CallArgument:
    """A parsed call argument, before any semantic judgement is applied."""

    position: int
    kind: ArgumentKind
    text: str
    value: str | int | float | bool | None = None
    qualified: str | None = None
    keyword: str | None = None
    unknown_reason: str | None = None
    nested: tuple[CallArgument, ...] = ()
    #: Pre-validated crypto configuration fields carried by one literal. Java
    #: transformations such as ``AES/GCM/NoPadding`` expand to several fields;
    #: only canonical whitelisted tokens are stored here, never the raw text.
    configuration: tuple[tuple[str, str | int], ...] = ()
    #: Static type of the argument when the extractor can prove it (Java
    #: overload narrowing only). ``None`` means unknown and never narrows.
    type_hint: str | None = None


@dataclass(frozen=True, slots=True)
class Hit:
    """One rule match in one file, before it becomes a persisted finding.

    ``degraded`` is set only when the file could not be parsed and the match
    came from identifier tokens instead of a call expression. The engine turns
    such a hit into a ``C0`` candidate and never into a confirmed call.
    """

    rule_id: str
    symbol: str
    line_start: int
    line_end: int
    excerpt: str
    degraded: bool = False
    degraded_reason: str | None = None
    arguments: tuple[CallArgument, ...] = ()
    receiver: str | None = None
    #: Dotted function/class name that contains the call, when the detector can
    #: prove it. Asset identity uses this instead of a line number so harmless
    #: line shifts do not create a second asset.
    scope: str | None = None
    #: Arguments from a proven local factory assignment, used only when a
    #: receiver method call inherits binding context (e.g. an EC curve).
    context: tuple[CallArgument, ...] = ()
    #: Crypto-relevant headers this file includes, recorded as provenance
    #: hints. They never upgrade a bare call into a library-attributed call.
    include_hints: tuple[str, ...] = ()
    #: True when the normal parse failed and the detector recovered the call by
    #: blanking conditional directives. Both branches are then visible at once,
    #: so the engine must keep the hit at candidate confidence even if the
    #: relaxed parse itself is error-free.
    preprocessor_relaxed: bool = False
    #: Imported Java packages/classes relevant to provenance. Unlike C header
    #: hints these are resolved import declarations, not include text guesses.
    import_hints: tuple[str, ...] = ()
    #: True when the match is a reference to a known constructor passed as an
    #: argument (a digest descriptor), not a call expression. The engine adds
    #: IMPORT_REFERENCE evidence and the semantic layer records configuration
    #: rather than an executed operation.
    reference: bool = False
    #: Provenance of a recovered call (macro expansion, function-pointer
    #: assignment). Recorded as a limitation; never upgrades confidence.
    provenance_note: str | None = None
    #: True when the match is a C++ type declaration, not a call. The engine
    #: records TYPE_REFERENCE evidence and keeps the finding at candidate
    #: confidence: the type is used, but construction and execution are unproven.
    type_reference: bool = False


@dataclass(slots=True)
class FileResult:
    """What one detector produced for one file."""

    hits: list[Hit] = field(default_factory=list)
    parse_ok: bool = True
    parse_error: str | None = None
    error_count: int = 0
    notes: list[str] = field(default_factory=list)
    #: Crypto-relevant ``#include`` targets seen in the source, if any.
    includes: tuple[str, ...] = ()
    #: True when ``parse_ok`` was reached only after blanking conditional
    #: directives. It is not the same as a normal clean parse: both ``#if`` and
    #: ``#else`` branches contributed calls, so every hit is candidate-only.
    preprocessor_relaxed: bool = False


@dataclass(slots=True)
class FileAnalysis:
    """Engine output for one file, before the main process persists anything.

    This is the unit a worker process returns. It contains only plain
    dataclasses, strings and Pydantic models, so it crosses a process boundary
    without sharing a database connection or a rule registry.
    """

    path: str
    findings: list[Finding] = field(default_factory=list)
    #: False when the file could not be read; parse counters must not move.
    read_ok: bool = True
    parse_ok: bool = True
    parse_error: str | None = None
    degraded_findings: int = 0
    applied_rules: tuple[str, ...] = ()
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    #: Functions/methods and direct call sites parsed from this file. Plain
    #: dataclasses only, so this survives the worker process boundary.
    symbols: FileSymbols | None = None


@dataclass(slots=True)
class DetectionReport:
    """Aggregate result of analysing every discovered source file."""

    findings: list[Finding] = field(default_factory=list)
    files_analyzed: int = 0
    files_parsed: int = 0
    files_parse_failed: int = 0
    degraded_findings: int = 0
    #: Distinct rules that ran against at least one analysed file. Counting the
    #: loaded set instead would report 72 rules for a Python-only scan, which
    #: no reader can tell apart from "72 rules looked at this Python".
    rules_evaluated: int = 0
    #: Rules the engine could have applied, regardless of the file mix.
    rules_loaded: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    #: Per-file symbol/call DTOs. ``callsites`` below is the project-resolved
    #: view and may differ from the raw values inside these files.
    symbol_files: list[FileSymbols] = field(default_factory=list)
    callsites: list[CallSiteRecord] = field(default_factory=list)
    flow_facts: list[FlowFact] = field(default_factory=list)
    propagation_edges: list[tuple[str, str]] = field(default_factory=list)
    symbols_total: int = 0
    call_sites_total: int = 0
    call_sites_resolved: int = 0
    call_sites_ambiguous: int = 0
    call_sites_unresolved: int = 0
    call_sites_external: int = 0
    call_graph_edges: int = 0
    #: Cross-file C/C++ calls resolved through the optional libclang backend
    #: (only when a compilation database is present). Zero otherwise.
    clang_cross_tu_resolved: int = 0
    #: Whether a ``compile_commands.json`` database was found and used.
    compile_commands_used: bool = False
    symbols_python: int = 0
    symbols_c: int = 0
    symbols_cpp: int = 0
    symbols_java: int = 0
    calls_python_resolved: int = 0
    calls_c_resolved: int = 0
    calls_cpp_resolved: int = 0
    calls_java_resolved: int = 0
    flow_facts_unique: int = 0
    flow_facts_conflict: int = 0
    truncated: bool = False

    def counts_by_status(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self.findings:
            key = finding.finding_status.value
            counts[key] = counts.get(key, 0) + 1
        return counts
