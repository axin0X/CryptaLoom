"""Packaged benchmark coverage snapshot (v1.1.7 audit remediation).

The detection benchmark corpus lives in ``benchmarks/`` and is measured by
``scripts/benchmark_detection.py``; it is not re-run per scan. This module
exposes a small, versioned snapshot of the latest archived benchmark run so
JSON/HTML/SARIF reports and the Web UI can display the benchmark coverage
status alongside the rule coverage. The snapshot is regenerated with
``scripts/update_benchmark_status.py`` whenever a new benchmark archive is
committed; it is a labelled snapshot, never a live measurement.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_STATUS_PATH = Path(__file__).resolve().parent / "benchmark_status.json"

BENCHMARK_STATUS_SCHEMA = "cryptaloom.benchmark-status/v1"


@lru_cache(maxsize=1)
def benchmark_status() -> dict[str, Any]:
    """Return the packaged benchmark coverage snapshot.

    Raises ``FileNotFoundError`` if the snapshot is missing from the install;
    the wheel/sdist packaging tests guard against that.
    """
    with _STATUS_PATH.open(encoding="utf-8") as stream:
        payload: dict[str, Any] = json.load(stream)
    return payload
