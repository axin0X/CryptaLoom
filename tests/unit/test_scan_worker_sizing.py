"""Regression tests for measurement-driven auto-worker sizing and batching.

The 600-file synthetic baseline showed auto=8 workers was ~1.8x slower and ~4x
heavier than serial because each spawn worker re-imports the package and
unpickles the registry before doing trivial per-file work. These tests pin the
fix: auto mode sizes the pool by source bytes (many tiny files stay serial),
explicit workers still parallelise, and batching keeps parallel results
identical to serial.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import build_runtime_registry


def _entries(tmp_path: Path, count: int, size_bytes: int) -> list[ScanEntry]:
    entries: list[ScanEntry] = []
    for index in range(count):
        path = tmp_path / f"m{index:04d}.py"
        path.write_text("import hashlib\nhashlib.sha256(b'x')\n", encoding="utf-8")
        entries.append(
            ScanEntry(
                path=path.name,
                entry_type="source",
                language="python",
                size_bytes=size_bytes,
            )
        )
    return entries


def _engine() -> DetectionEngine:
    return DetectionEngine(build_runtime_registry(), version="1.1.6-test")


def test_auto_stays_serial_for_many_tiny_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = _engine()
    entries = _entries(tmp_path, 40, size_bytes=600)  # 24 KB total, well under 2 MB/worker
    calls: dict[str, int] = {"serial": 0, "parallel": 0}
    real_serial = engine._run_serial
    real_parallel = engine._run_parallel

    def serial(*a: object, **k: object) -> object:
        calls["serial"] += 1
        return real_serial(*a, **k)

    def parallel(*a: object, **k: object) -> object:
        calls["parallel"] += 1
        return real_parallel(*a, **k)

    monkeypatch.setattr(engine, "_run_serial", serial)
    monkeypatch.setattr(engine, "_run_parallel", parallel)
    engine.run(tmp_path, entries, scan_id="scn_tiny", workers=0)
    assert calls == {"serial": 1, "parallel": 0}


def test_auto_parallelises_for_large_source_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = _engine()
    entries = _entries(tmp_path, 40, size_bytes=200_000)  # 8 MB total -> several workers
    calls: dict[str, int] = {"serial": 0, "parallel": 0}
    real_parallel = engine._run_parallel

    def parallel(*a: object, **k: object) -> object:
        calls["parallel"] += 1
        return real_parallel(*a, **k)

    monkeypatch.setattr(engine, "_run_parallel", parallel)
    engine.run(tmp_path, entries, scan_id="scn_big", workers=0)
    assert calls["parallel"] == 1


def test_explicit_workers_override_auto_threshold(tmp_path: Path) -> None:
    engine = _engine()
    entries = _entries(tmp_path, 40, size_bytes=600)
    serial = engine.run(tmp_path, entries, scan_id="scn_s", workers=1)
    parallel = engine.run(tmp_path, entries, scan_id="scn_p", workers=2)
    assert [(f.symbol, f.location.line_start) for f in parallel.findings] == [
        (f.symbol, f.location.line_start) for f in serial.findings
    ]
    assert parallel.files_analyzed == serial.files_analyzed == 40
    assert parallel.files_parsed == serial.files_parsed
