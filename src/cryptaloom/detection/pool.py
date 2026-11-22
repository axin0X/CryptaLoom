"""Process-pool entry points for file analysis.

Only module-level functions live here. ``multiprocessing`` with the ``spawn``
start method must import this module in the child process; a closure or a bound
method that carries the registry would be pickled per task and would also make
the worker depend on the parent's object graph.

The registry is pickled once per worker in the initializer. Workers return
:class:`~cryptaloom.detection.models.FileAnalysis` objects; the main process
is the only writer to SQLite.
"""

from __future__ import annotations

from pathlib import Path

from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.detection.models import FileAnalysis
from cryptaloom.discovery.walker import ScanEntry
from cryptaloom.rules.registry import RuleRegistry

_WORKER_ENGINE: DetectionEngine | None = None


def initialize_worker(registry: RuleRegistry, version: str, max_findings: int) -> None:
    """Create the per-process engine once, not once per file."""
    global _WORKER_ENGINE
    _WORKER_ENGINE = DetectionEngine(registry, version=version, max_findings=max_findings)


def analyze_file(payload: tuple[str, ScanEntry, str]) -> FileAnalysis:
    """Analyse one file and return a picklable result.

    A worker exception is turned into a per-file error instead of killing the
    whole scan: one unreadable file must not hide the other 5,000 results.
    """
    root, entry, scan_id = payload
    if _WORKER_ENGINE is None:  # pragma: no cover - initializer always runs
        return FileAnalysis(
            path=entry.path,
            read_ok=False,
            errors=[f"{entry.path}: worker engine was not initialised"],
        )
    try:
        return _WORKER_ENGINE.analyze_entry(Path(root), entry, scan_id=scan_id)
    except Exception as exc:
        return FileAnalysis(
            path=entry.path,
            read_ok=False,
            errors=[f"{entry.path}: worker failed: {type(exc).__name__}: {exc}"],
        )


def analyze_files(payloads: list[tuple[str, ScanEntry, str]]) -> list[FileAnalysis]:
    """Analyse a batch of files in one task and return results in input order.

    v1.1.6: submitting one task per file made the spawn pool pay a full IPC
    round-trip (pickle ScanEntry in, pickle FileAnalysis out) for every tiny
    file, so for many small files the parallel path was slower and far heavier
    than serial. Batching amortises that overhead across files while keeping
    per-file error isolation: a single bad file still rides back as an error
    result and never hides its neighbours. Results stay in submission order so
    the parent's finding-limit and absorb semantics are unchanged.
    """
    return [analyze_file(payload) for payload in payloads]
