"""Engine-level wiring of the optional clang cross-TU backend (V1.3.2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.detection.clang_index import clang_available
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_builtin_registry

requires_clang = pytest.mark.skipif(
    not clang_available(), reason="optional libclang bindings not installed"
)


def _entry(path: str) -> ScanEntry:
    return ScanEntry(path=path, entry_type="source", language=SourceLanguage.C.value, size_bytes=10)


def _project(root: Path) -> None:
    (root / "helper.h").write_text("int helper(int value);\n", encoding="utf-8")
    (root / "b.c").write_text(
        '#include "helper.h"\nint helper(int value) { return value + 1; }\n', encoding="utf-8"
    )
    (root / "a.c").write_text(
        '#include "helper.h"\nint public_api(int value) { return helper(value); }\n',
        encoding="utf-8",
    )
    (root / "compile_commands.json").write_text(
        json.dumps(
            [
                {
                    "directory": str(root),
                    "file": "a.c",
                    "arguments": ["clang", "-I", str(root), "a.c"],
                },
                {
                    "directory": str(root),
                    "file": "b.c",
                    "arguments": ["clang", "-I", str(root), "b.c"],
                },
            ]
        ),
        encoding="utf-8",
    )


@requires_clang
def test_engine_uses_compile_commands_and_resolves_cross_tu(tmp_path: Path) -> None:
    _project(tmp_path)
    engine = DetectionEngine(build_builtin_registry(), version="0.0.0-test")
    report = engine.run(tmp_path, [_entry("a.c"), _entry("b.c")], scan_id="scn_clang", workers=1)
    assert report.compile_commands_used is True
    assert report.clang_cross_tu_resolved >= 1
    call = next(c for c in report.callsites if c.callee_expression == "helper")
    assert call.resolution_reason == "clang_cross_translation_unit"
    assert call.target_symbol_key is not None


def test_engine_without_database_keeps_cross_tu_unresolved(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "compile_commands.json").unlink()
    engine = DetectionEngine(build_builtin_registry(), version="0.0.0-test")
    report = engine.run(tmp_path, [_entry("a.c"), _entry("b.c")], scan_id="scn_nodb", workers=1)
    assert report.compile_commands_used is False
    assert report.clang_cross_tu_resolved == 0
    call = next(c for c in report.callsites if c.callee_expression == "helper")
    assert call.resolution_reason == "cross_translation_unit_not_supported"
