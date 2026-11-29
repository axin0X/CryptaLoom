"""Optional libclang backend for C/C++ cross-translation-unit call resolution.

This module is deliberately optional. The core install does not depend on
libclang; when the native library or the ``clang`` Python bindings are missing,
:func:`clang_available` returns ``False`` and the scanner keeps its conservative
tree-sitter behaviour (cross-file calls stay ``unresolved``). When a project
ships a ``compile_commands.json`` compilation database AND libclang is importable,
the backend parses each translation unit with its real compile context (include
paths, macros, ``static``/``inline`` semantics) and resolves cross-file calls by
clang USR, never by bare name matching.

Boundaries (see docs/detection-boundaries.md and ADR-0026):

* It only *parses* translation units; it never compiles, links or runs the
  scanned project, and it never executes a build tool to produce the database.
* Without a compilation database it does nothing — it does not fall back to
  same-name cross-file matching.
* Parsing is bounded (translation-unit and cursor caps) and deterministic
  (commands sorted by path, stable USRs). A translation unit that fails to parse
  contributes what it can and records a limitation; it never aborts the scan.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import re
import shlex
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cryptaloom.detection.symbols import normalise_path

__all__ = [
    "ClangCrossTUIndex",
    "ClangDefinition",
    "CompileCommand",
    "build_clang_index",
    "clang_available",
    "load_compile_commands",
]

#: Hard caps so a hostile or enormous compilation database cannot exhaust memory
#: or wall time. They are intentionally generous for normal projects.
MAX_TRANSLATION_UNITS = 4000
MAX_CURSORS_PER_TU = 400_000

#: Libclang parsing is memory-heavy, so the cross-TU stage gets a lower ceiling
#: than the tree-sitter file-analysis pool. Four workers kept the Crypto++ gate
#: within the same peak-memory envelope as the serial run on the reference
#: Windows host; explicit ``workers=N`` is still capped here for the same reason.
MAX_CLANG_WORKERS = 4
#: Auto mode stays serial below this many selected translation units: spawning
#: interpreters and loading libclang costs more than it saves on small projects.
CLANG_PARALLEL_MIN_TUS = 32
#: One worker per this many translation units in auto mode, so a project just
#: over the threshold does not immediately fan out to the maximum.
CLANG_TUS_PER_WORKER = 24

#: Arguments that drive code generation / output rather than parsing. They are
#: stripped before handing the command line to libclang so parsing never writes
#: artefacts or attempts to compile.
_OUTPUT_FLAGS = {"-o", "-MF", "-MT", "-MQ", "-MD", "-MMD", "-MP", "-c", "-S", "-E"}


def clang_available() -> bool:
    """Return whether the optional libclang bindings can be imported."""
    try:
        import clang.cindex  # noqa: F401
    except Exception:
        return False
    return True


@dataclass(frozen=True, slots=True)
class CompileCommand:
    """One entry of a ``compile_commands.json`` database, normalised."""

    file: str
    directory: str
    arguments: tuple[str, ...]
    #: Absolute source path resolved at load time. ``file`` is normalised for
    #: the tree-sitter index, while ``directory`` is the compiler working
    #: directory (often a build dir), so the two cannot be rejoined blindly.
    source: str = ""


@dataclass(frozen=True, slots=True)
class ClangDefinition:
    """A function definition proven by clang, keyed by its USR."""

    usr: str
    path: str
    line: int
    name: str


_WINDOWS_PATH = re.compile(r"[A-Za-z]:[\\/]")
_COMPILER_NAMES = {
    "cc",
    "gcc",
    "g++",
    "c++",
    "clang",
    "clang++",
    "clang-cl",
    "cl",
    "ccache",
    "sccache",
    "distcc",
}


def _split_command(command: str) -> tuple[str, ...] | None:
    """Split a compilation-database ``command`` string into arguments.

    CMake writes a Windows command line when the host is Windows: backslashes
    are path separators, not escapes. ``shlex`` in POSIX mode would eat them
    (``C:\\Users\\x`` becomes ``C:Usersx``), while its non-POSIX mode keeps
    quotes and mis-splits ``-I"C:\\Program Files\\x"``. Detecting a drive
    letter and doubling backslashes before a POSIX split preserves the paths
    and still handles quoted spaces correctly. Non-Windows commands are split
    as-is.
    """
    text = command.replace("\\", "\\\\") if _WINDOWS_PATH.search(command) else command
    try:
        return tuple(shlex.split(text, posix=True))
    except ValueError:
        return None


def _is_compiler_token(token: str) -> bool:
    """Return whether a token names a compiler/wrapper rather than a flag."""
    name = re.split(r"[\\/]", token)[-1].lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name in _COMPILER_NAMES


def load_compile_commands(path: Path, root: Path | None = None) -> list[CompileCommand]:
    """Parse a compilation database into normalised commands.

    Both the ``arguments`` array form and the ``command`` string form are
    accepted. Entry paths are resolved against their ``directory``. When
    ``root`` is given (the scan root), the stored ``file`` is made relative to
    it so it matches the tree-sitter index; otherwise it is made relative to
    the command's own directory. Malformed entries are skipped rather than
    raising.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return []
    if not isinstance(raw, list):
        return []
    base_root = root.resolve() if root is not None else None
    commands: list[CompileCommand] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        file_value = entry.get("file")
        directory_value = entry.get("directory")
        if not isinstance(file_value, str) or not isinstance(directory_value, str):
            continue
        if isinstance(entry.get("arguments"), list):
            arguments = tuple(str(arg) for arg in entry["arguments"])
        elif isinstance(entry.get("command"), str):
            parsed_arguments = _split_command(entry["command"])
            if parsed_arguments is None:
                continue
            arguments = parsed_arguments
        else:
            continue
        directory = Path(directory_value)
        file_path = Path(file_value)
        if not file_path.is_absolute():
            file_path = directory / file_path
        try:
            resolved = file_path.resolve()
        except OSError, ValueError:
            resolved = file_path
        relative: Path = file_path
        for candidate_base in (base_root, directory.resolve()):
            if candidate_base is None:
                continue
            try:
                relative = resolved.relative_to(candidate_base)
            except ValueError, OSError:
                continue
            break
        commands.append(
            CompileCommand(
                file=normalise_path(str(relative)),
                directory=str(directory),
                arguments=arguments,
                source=str(resolved),
            )
        )
    commands.sort(key=lambda command: command.file)
    return commands


def _parse_arguments(command: CompileCommand) -> list[str]:
    """Strip the compiler, source file, warning flags and output flags.

    Only parsing context (include paths, ``-D`` macros, language standard) is
    kept. Warning flags are dropped wholesale: they do not affect the AST, and
    a GCC-only flag such as ``-Wlogical-op`` is an unknown option to libclang;
    with the database's ``-Werror`` it would abort the parse.
    """
    source = Path(command.file).name
    arguments = list(command.arguments)
    while arguments and _is_compiler_token(arguments[0]):
        arguments.pop(0)
    cleaned: list[str] = []
    skip_next = False
    for arg in arguments:
        if skip_next:
            skip_next = False
            continue
        if arg in _OUTPUT_FLAGS:
            if arg in {"-o", "-MF", "-MT", "-MQ"}:
                skip_next = True
            continue
        if arg.startswith("-W"):
            continue
        if arg == source or arg.endswith(("/" + source, "\\" + source)):
            continue
        cleaned.append(arg)
    return cleaned


@dataclass(slots=True)
class ClangCrossTUIndex:
    """Cross-translation-unit definitions and call references proven by clang."""

    definitions: dict[str, ClangDefinition] = field(default_factory=dict)
    #: (normalised path, line, callee short name) -> callee USR.
    calls: dict[tuple[str, int, str], str] = field(default_factory=dict)
    translation_units_parsed: int = 0
    #: Parse invocations that raised or returned no translation unit at all.
    translation_units_failed: int = 0
    #: Parsed, but with at least one clang error diagnostic (for example a
    #: missing system header). Definitions found before the error are still
    #: recorded; this counter tells the reader the context was imperfect.
    translation_units_with_errors: int = 0
    limitations: tuple[str, ...] = ()

    def resolve(self, path: str, line: int, callee_name: str) -> ClangDefinition | None:
        """Return the clang-proven definition for a call site, if any."""
        usr = self.calls.get((normalise_path(path), line, callee_name))
        if usr is None:
            return None
        return self.definitions.get(usr)


@dataclass(frozen=True, slots=True)
class _TUParseResult:
    """Serializable result of parsing one translation unit in a worker process."""

    definitions: dict[str, ClangDefinition]
    calls: dict[tuple[str, int, str], str]
    parsed: bool
    failed: bool = False
    with_errors: bool = False


def _parse_tu(command: CompileCommand, max_cursors: int = MAX_CURSORS_PER_TU) -> _TUParseResult:
    """Parse one translation unit and return only plain, picklable data.

    Each call creates its own ``Index``. libclang index objects are not shared
    across process boundaries; returning dictionaries also avoids pickling
    native cursors or translation units.
    """
    try:
        import clang.cindex as cindex

        absolute = (
            Path(command.source) if command.source else Path(command.directory) / command.file
        )
        args = _parse_arguments(command)
        clang_index = cindex.Index.create()
        tu = clang_index.parse(
            str(absolute),
            args=args,
            options=cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD,
        )
    except Exception:
        return _TUParseResult({}, {}, parsed=False, failed=True)
    if tu is None:
        return _TUParseResult({}, {}, parsed=False, failed=True)

    local = ClangCrossTUIndex(translation_units_parsed=1)
    if any(diagnostic.severity >= cindex.Diagnostic.Error for diagnostic in tu.diagnostics):
        local.translation_units_with_errors = 1
    _walk_tu(tu.cursor, command.file, str(absolute), cindex, local, max_cursors)
    return _TUParseResult(
        definitions=local.definitions,
        calls=local.calls,
        parsed=True,
        with_errors=bool(local.translation_units_with_errors),
    )


def _clang_worker_count(selected_count: int, workers: int | None) -> int:
    """Choose a conservative process count for the cross-TU stage."""
    if selected_count <= 1 or workers == 1:
        return 1
    if workers is not None and workers >= 2:
        return min(workers, selected_count, MAX_CLANG_WORKERS)
    if selected_count < CLANG_PARALLEL_MIN_TUS:
        return 1
    cpu_count = max(1, os.cpu_count() or 1)
    by_tus = max(2, selected_count // CLANG_TUS_PER_WORKER)
    return max(1, min(MAX_CLANG_WORKERS, cpu_count, by_tus))


def _merge_tu_result(index: ClangCrossTUIndex, result: _TUParseResult) -> None:
    """Merge one worker result in the same order as the serial parser."""
    index.translation_units_parsed += int(result.parsed)
    index.translation_units_failed += int(result.failed)
    index.translation_units_with_errors += int(result.with_errors)
    for usr, definition in result.definitions.items():
        index.definitions.setdefault(usr, definition)
    for key, usr in result.calls.items():
        index.calls.setdefault(key, usr)


def _build_parallel_clang_index(
    selected: list[CompileCommand],
    *,
    max_cursors: int,
    workers: int,
) -> ClangCrossTUIndex:
    """Parse selected TUs in separate processes and merge in sorted order."""
    index = ClangCrossTUIndex()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as executor:
        futures = [executor.submit(_parse_tu, command, max_cursors) for command in selected]
        for future in futures:
            try:
                result = future.result()
            except Exception:
                # A worker that dies must not abort the whole scan. The failed
                # TU contributes no edges, matching the serial error path.
                index.translation_units_failed += 1
                continue
            _merge_tu_result(index, result)
    return index


def build_clang_index(
    commands: list[CompileCommand],
    source_paths: set[str],
    *,
    max_tus: int = MAX_TRANSLATION_UNITS,
    max_cursors: int = MAX_CURSORS_PER_TU,
    workers: int | None = None,
) -> ClangCrossTUIndex:
    """Parse each translation unit and collect cross-TU definitions and calls.

    ``source_paths`` restricts parsing to files the scanner actually analysed
    (normalised project-relative paths). Only C/C++ compile commands whose file
    is in that set are parsed. The result is deterministic: commands are sorted
    by path and USRs are stable across runs.

    ``workers`` is ``None``/``0`` for auto, ``1`` for the in-process serial path,
    or ``2..MAX_CLANG_WORKERS`` for an explicit process count. Auto mode stays
    serial below :data:`CLANG_PARALLEL_MIN_TUS`, then scales conservatively.
    """
    index = ClangCrossTUIndex()
    if not clang_available():
        index.limitations = ("libclang_not_available",)
        return index
    limitations: list[str] = []
    selected = sorted(
        (command for command in commands if command.file in source_paths),
        key=lambda command: command.file,
    )
    if len(selected) > max_tus:
        limitations.append("compile_commands_truncated")
        selected = selected[:max_tus]

    worker_count = _clang_worker_count(len(selected), workers)
    if worker_count > 1:
        index = _build_parallel_clang_index(
            selected,
            max_cursors=max_cursors,
            workers=worker_count,
        )
        index.limitations = tuple(limitations)
        return index

    import clang.cindex as cindex

    clang_index = cindex.Index.create()
    for command in selected:
        absolute = (
            Path(command.source) if command.source else Path(command.directory) / command.file
        )
        args = _parse_arguments(command)
        try:
            tu = clang_index.parse(
                str(absolute),
                args=args,
                options=cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD,
            )
        except Exception:
            index.translation_units_failed += 1
            continue
        if tu is None:
            index.translation_units_failed += 1
            continue
        index.translation_units_parsed += 1
        if any(diagnostic.severity >= cindex.Diagnostic.Error for diagnostic in tu.diagnostics):
            index.translation_units_with_errors += 1
        _walk_tu(tu.cursor, command.file, str(absolute), cindex, index, max_cursors)

    index.limitations = tuple(limitations)
    return index


def _walk_tu(
    cursor: Any,
    source_path: str,
    main_file: str,
    cindex: Any,
    index: ClangCrossTUIndex,
    max_cursors: int,
) -> None:
    """Visit one translation unit, recording definitions and call references."""
    visited = 0
    stack = [cursor]
    function_decl = cindex.CursorKind.FUNCTION_DECL
    call_expr = cindex.CursorKind.CALL_EXPR
    expected = normalise_path(main_file)
    while stack:
        node = stack.pop()
        visited += 1
        if visited > max_cursors:
            return
        location = node.location
        file_name = location.file.name if location.file else None
        if file_name and normalise_path(file_name) == expected:
            if node.kind == function_decl and node.is_definition():
                usr = node.get_usr()
                if usr and usr not in index.definitions:
                    index.definitions[usr] = ClangDefinition(
                        usr=usr,
                        path=source_path,
                        line=location.line,
                        name=node.spelling,
                    )
            elif node.kind == call_expr:
                referenced = node.referenced
                if referenced is not None:
                    usr = referenced.get_usr()
                    if usr:
                        key = (source_path, location.line, referenced.spelling)
                        index.calls.setdefault(key, usr)
        stack.extend(node.get_children())
