"""Optional libclang cross-translation-unit call resolution (V1.3.2).

The clang-backed tests are skipped when the optional libclang bindings are not
installed; the conservative tree-sitter behaviour is tested unconditionally so
the core guarantee (no bare-name cross-file linking) holds with or without the
backend.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.detection.call_resolver import resolve_calls
from cryptaloom.detection.clang_index import (
    CompileCommand,
    _parse_arguments,
    build_clang_index,
    clang_available,
    load_compile_commands,
)
from cryptaloom.detection.project_index import build_symbol_index
from cryptaloom.detection.symbol_extractors import extract_c
from cryptaloom.detection.symbols import ResolutionStatus

requires_clang = pytest.mark.skipif(
    not clang_available(), reason="optional libclang bindings not installed"
)

_HELPER_H = "int helper(int value);\n"
_B_C = '#include "helper.h"\nint helper(int value) { return value + 1; }\n'
_A_C = '#include "helper.h"\nint public_api(int value) { return helper(value); }\n'


def _write_project(root: Path) -> Path:
    (root / "helper.h").write_text(_HELPER_H, encoding="utf-8")
    (root / "b.c").write_text(_B_C, encoding="utf-8")
    (root / "a.c").write_text(_A_C, encoding="utf-8")
    database = root / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {
                    "directory": str(root),
                    "file": "a.c",
                    "arguments": ["clang", "-I", str(root), "-c", "a.c", "-o", "a.o"],
                },
                {
                    "directory": str(root),
                    "file": "b.c",
                    "arguments": ["clang", "-I", str(root), "-c", "b.c", "-o", "b.o"],
                },
            ]
        ),
        encoding="utf-8",
    )
    return database


def _index(root: Path):
    file_a = extract_c(_A_C, "a.c", SourceLanguage.C)
    file_b = extract_c(_B_C, "b.c", SourceLanguage.C)
    return build_symbol_index([file_a, file_b])


def test_cross_tu_stays_unresolved_without_clang_index() -> None:
    """The core guarantee holds even when the backend is absent."""
    file_a = extract_c(_A_C, "a.c", SourceLanguage.C)
    file_b = extract_c(_B_C, "b.c", SourceLanguage.C)
    index = build_symbol_index([file_a, file_b])
    resolution = resolve_calls(index)
    call = next(c for c in resolution.callsites if c.callee_expression == "helper")
    assert call.resolution_status is ResolutionStatus.UNRESOLVED
    assert call.resolution_reason == "cross_translation_unit_not_supported"
    assert call.target_symbol_key is None


def test_load_compile_commands_arguments_and_command_forms(tmp_path: Path) -> None:
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {"directory": str(tmp_path), "file": "a.c", "arguments": ["clang", "-c", "a.c"]},
                {"directory": str(tmp_path), "file": "b.c", "command": "clang -c b.c -o b.o"},
            ]
        ),
        encoding="utf-8",
    )
    commands = load_compile_commands(database)
    assert [command.file for command in commands] == ["a.c", "b.c"]
    assert commands[1].arguments == ("clang", "-c", "b.c", "-o", "b.o")


def test_load_compile_commands_resolves_against_scan_root(tmp_path: Path) -> None:
    """CMake-style absolute entry paths must map back to scan-root paths."""
    src = tmp_path / "library"
    src.mkdir()
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {
                    "directory": str(tmp_path / "build"),
                    "file": str(src / "aes.c"),
                    "arguments": ["clang", "-I", str(tmp_path / "include"), "-c"],
                }
            ]
        ),
        encoding="utf-8",
    )
    commands = load_compile_commands(database, src)
    assert [command.file for command in commands] == ["aes.c"]
    # Without a root the entry stays relative to its own directory instead.
    fallback = load_compile_commands(database)
    assert fallback[0].file.endswith("aes.c")


def test_load_compile_commands_windows_command_form(tmp_path: Path) -> None:
    """CMake's Windows command string keeps backslashes and quoted spaces."""
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {
                    "directory": r"C:\build",
                    "file": r"C:\src\a.c",
                    "command": (
                        r"C:\msys64\ucrt64\bin\gcc.exe "
                        r'-I"C:\Program Files\inc" -Wlogical-op -std=c99 '
                        r"-c C:\src\a.c -o C:\build\a.o"
                    ),
                }
            ]
        ),
        encoding="utf-8",
    )
    commands = load_compile_commands(database)
    assert commands[0].arguments[0] == r"C:\msys64\ucrt64\bin\gcc.exe"
    assert commands[0].arguments[1] == r"-IC:\Program Files\inc"
    assert commands[0].arguments[-1] == r"C:\build\a.o"


def test_parse_arguments_strips_compiler_warnings_and_source() -> None:
    command = CompileCommand(
        file="a.c",
        directory=r"C:\build",
        arguments=(
            r"C:\msys64\ucrt64\bin\gcc.exe",
            r"-IC:\src\include",
            "-Werror",
            "-Wlogical-op",
            "-std=c99",
            r"C:\src\a.c",
            "-o",
            r"C:\build\a.o",
        ),
    )
    assert _parse_arguments(command) == [r"-IC:\src\include", "-std=c99"]


def test_load_compile_commands_missing_or_malformed(tmp_path: Path) -> None:
    assert load_compile_commands(tmp_path / "absent.json") == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_compile_commands(bad) == []


@requires_clang
def test_clang_parses_cmake_style_entry_with_separate_build_dir(tmp_path: Path) -> None:
    """A real CMake entry has an absolute ``file`` and a build ``directory``."""
    src = tmp_path / "library"
    src.mkdir()
    build = tmp_path / "build"
    build.mkdir()
    (src / "helper.h").write_text(_HELPER_H, encoding="utf-8")
    (src / "b.c").write_text(_B_C, encoding="utf-8")
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {
                    "directory": str(build),
                    "file": str(src / "b.c"),
                    "arguments": ["clang", "-I", str(src), "-c", str(src / "b.c")],
                }
            ]
        ),
        encoding="utf-8",
    )
    commands = load_compile_commands(database, src)
    assert commands[0].file == "b.c"
    assert Path(commands[0].source) == src / "b.c"
    clang_index = build_clang_index(commands, {"b.c"})
    assert clang_index.translation_units_parsed == 1
    definition = next(item for item in clang_index.definitions.values() if item.name == "helper")
    assert definition.path == "b.c"


@requires_clang
def test_clang_resolves_cross_tu_call_by_usr(tmp_path: Path) -> None:
    database = _write_project(tmp_path)
    commands = load_compile_commands(database)
    clang_index = build_clang_index(commands, {"a.c", "b.c"})
    assert clang_index.translation_units_parsed == 2
    index = _index(tmp_path)
    resolution = resolve_calls(index, clang_index)
    call = next(c for c in resolution.callsites if c.callee_expression == "helper")
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert call.resolution_reason == "clang_cross_translation_unit"
    target = index.get(call.target_symbol_key)
    assert target is not None
    assert target.name == "helper"
    assert target.path == "b.c"
    assert (call.caller_symbol_key, call.target_symbol_key) in resolution.edges


@requires_clang
def test_clang_index_is_deterministic(tmp_path: Path) -> None:
    database = _write_project(tmp_path)
    commands = load_compile_commands(database)
    first = build_clang_index(commands, {"a.c", "b.c"})
    second = build_clang_index(commands, {"a.c", "b.c"})
    assert first.definitions == second.definitions
    assert first.calls == second.calls


@requires_clang
def test_clang_parallel_matches_serial(tmp_path: Path) -> None:
    """A process-pool run must produce exactly the same index as the serial path."""
    database = _write_project(tmp_path)
    commands = load_compile_commands(database)
    serial = build_clang_index(commands, {"a.c", "b.c"}, workers=1)
    parallel = build_clang_index(commands, {"a.c", "b.c"}, workers=2)
    assert parallel.definitions == serial.definitions
    assert parallel.calls == serial.calls
    assert parallel.translation_units_parsed == serial.translation_units_parsed == 2
    assert parallel.translation_units_failed == serial.translation_units_failed == 0
    assert parallel.translation_units_with_errors == serial.translation_units_with_errors
    assert parallel.limitations == serial.limitations


@requires_clang
def test_clang_does_not_link_unproven_lookalike(tmp_path: Path) -> None:
    """A call whose callee is not in the database stays unresolved."""
    database = _write_project(tmp_path)
    commands = load_compile_commands(database)
    # Only parse b.c: a.c's call to helper has no proven translation unit.
    clang_index = build_clang_index(commands, {"b.c"})
    index = _index(tmp_path)
    resolution = resolve_calls(index, clang_index)
    call = next(c for c in resolution.callsites if c.callee_expression == "helper")
    assert call.resolution_status is ResolutionStatus.UNRESOLVED
    assert call.resolution_reason == "cross_translation_unit_not_supported"


@requires_clang
def test_clang_resolves_cpp_cross_tu_call(tmp_path: Path) -> None:
    (tmp_path / "helper.hpp").write_text(
        "namespace acme { int helper(int value); }\n", encoding="utf-8"
    )
    (tmp_path / "b.cpp").write_text(
        '#include "helper.hpp"\nnamespace acme { int helper(int value) { return value; } }\n',
        encoding="utf-8",
    )
    (tmp_path / "a.cpp").write_text(
        '#include "helper.hpp"\nint caller(int value) { return acme::helper(value); }\n',
        encoding="utf-8",
    )
    database = tmp_path / "compile_commands.json"
    database.write_text(
        json.dumps(
            [
                {
                    "directory": str(tmp_path),
                    "file": "a.cpp",
                    "arguments": ["clang++", "-I", str(tmp_path), "a.cpp"],
                },
                {
                    "directory": str(tmp_path),
                    "file": "b.cpp",
                    "arguments": ["clang++", "-I", str(tmp_path), "b.cpp"],
                },
            ]
        ),
        encoding="utf-8",
    )
    commands = load_compile_commands(database)
    clang_index = build_clang_index(commands, {"a.cpp", "b.cpp"})
    file_a = extract_c(
        '#include "helper.hpp"\nint caller(int value) { return acme::helper(value); }\n',
        "a.cpp",
        SourceLanguage.CPP,
    )
    file_b = extract_c(
        '#include "helper.hpp"\nnamespace acme { int helper(int value) { return value; } }\n',
        "b.cpp",
        SourceLanguage.CPP,
    )
    index = build_symbol_index([file_a, file_b])
    resolution = resolve_calls(index, clang_index)
    call = next(c for c in resolution.callsites if "helper" in c.callee_expression)
    assert call.resolution_status is ResolutionStatus.RESOLVED
    assert call.resolution_reason == "clang_cross_translation_unit"
    target = index.get(call.target_symbol_key)
    assert target is not None
    assert target.path == "b.cpp"
