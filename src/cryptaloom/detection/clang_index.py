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
import shlex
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


@dataclass(frozen=True, slots=True)
class ClangDefinition:
    """A function definition proven by clang, keyed by its USR."""

    usr: str
    path: str
    line: int
    name: str


def load_compile_commands(path: Path) -> list[CompileCommand]:
    """Parse a compilation database into normalised commands.

    Both the ``arguments`` array form and the ``command`` string form are
    accepted. File paths are resolved against their ``directory`` and stored as
    project-relative POSIX paths so they line up with the tree-sitter index.
    Malformed entries are skipped rather than raising.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return []
    if not isinstance(raw, list):
        return []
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
            try:
                arguments = tuple(shlex.split(entry["command"], posix=True))
            except ValueError:
                continue
        else:
            continue
        directory = Path(directory_value)
        file_path = Path(file_value)
        if not file_path.is_absolute():
            file_path = directory / file_path
        try:
            resolved = file_path.resolve()
            base = directory.resolve()
            relative = resolved.relative_to(base)
        except ValueError, OSError:
            relative = file_path
        commands.append(
            CompileCommand(
                file=normalise_path(str(relative)),
                directory=str(directory),
                arguments=arguments,
            )
        )
    commands.sort(key=lambda command: command.file)
    return commands


def _parse_arguments(command: CompileCommand) -> list[str]:
    """Strip the source file and output flags, keep parsing context only."""
    source = Path(command.file).name
    cleaned: list[str] = []
    skip_next = False
    for arg in command.arguments:
        if skip_next:
            skip_next = False
            continue
        if arg in _OUTPUT_FLAGS:
            if arg in {"-o", "-MF", "-MT", "-MQ"}:
                skip_next = True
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
    translation_units_failed: int = 0
    limitations: tuple[str, ...] = ()

    def resolve(self, path: str, line: int, callee_name: str) -> ClangDefinition | None:
        """Return the clang-proven definition for a call site, if any."""
        usr = self.calls.get((normalise_path(path), line, callee_name))
        if usr is None:
            return None
        return self.definitions.get(usr)


def build_clang_index(
    commands: list[CompileCommand],
    source_paths: set[str],
    *,
    max_tus: int = MAX_TRANSLATION_UNITS,
    max_cursors: int = MAX_CURSORS_PER_TU,
) -> ClangCrossTUIndex:
    """Parse each translation unit and collect cross-TU definitions and calls.

    ``source_paths`` restricts parsing to files the scanner actually analysed
    (normalised project-relative paths). Only C/C++ compile commands whose file
    is in that set are parsed. The result is deterministic: commands are sorted
    by path and USRs are stable across runs.
    """
    index = ClangCrossTUIndex()
    if not clang_available():
        index.limitations = ("libclang_not_available",)
        return index
    import clang.cindex as cindex

    clang_index = cindex.Index.create()
    limitations: list[str] = []
    selected = [command for command in commands if command.file in source_paths]
    if len(selected) > max_tus:
        limitations.append("compile_commands_truncated")
        selected = selected[:max_tus]

    for command in selected:
        absolute = Path(command.directory) / command.file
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
            index.translation_units_failed += 1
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
