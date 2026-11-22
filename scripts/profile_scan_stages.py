"""Stage-level scan profiler for CryptaLoom (v1.1.6).

Times the major pipeline phases separately on a synthetic project so the
bottleneck is visible: walker discovery, detection (parser + rule engine),
asset aggregation (dedup) and graph build. Report generation is measured by
``benchmark_scan.py`` (``report_s``); this script focuses on the scan side.
It never executes the generated project and never writes to a database.

Example:
    .\\.venv\\Scripts\\python.exe scripts/profile_scan_stages.py --files 600 --workers 1
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptaloom.core.ids import new_id
from cryptaloom.core.models import Project
from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import discover
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.inventory.graph import GraphBuilder
from cryptaloom.rules.registry import build_runtime_registry

FILLER = "\n".join(f"VALUE_{index} = {index}" for index in range(12))


def make_project(root: Path, files: int) -> None:
    root.mkdir(parents=True)
    for index in range(files):
        body = (
            "from hashlib import sha256\n"
            "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
            f"\n{FILLER}\n"
            f"def digest_{index}(payload: bytes) -> bytes:\n"
            "    return sha256(payload).digest()\n"
            f"\n{FILLER}\n"
            f"def encrypt_{index}(key: bytes, nonce: bytes, payload: bytes) -> bytes:\n"
            "    return AESGCM(key).encrypt(nonce, payload, None)\n"
        )
        (root / f"module_{index:04d}.py").write_text(body, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=600)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="cryptaloom-profile-"))
    project_root = temp_root / "project"
    try:
        make_project(project_root, args.files)
        now = datetime.now(UTC)
        project = Project(
            project_id=new_id("prj"),
            name="profile",
            root_path=str(project_root),
            created_at=now,
            updated_at=now,
        )

        started = time.perf_counter()
        discovery = discover(project_root)
        walker_s = time.perf_counter() - started

        engine = DetectionEngine(build_runtime_registry(), version="profile")
        started = time.perf_counter()
        detection = engine.run(
            project_root, discovery.entries, scan_id="scn_profile", workers=args.workers
        )
        detection_s = time.perf_counter() - started

        started = time.perf_counter()
        aggregates = aggregate_assets(project.project_id, detection.findings)
        dedup_s = time.perf_counter() - started

        source_paths = [e.path for e in discovery.entries if e.entry_type == "source"]
        started = time.perf_counter()
        graph = GraphBuilder(build_runtime_registry()).build(
            project,
            scan_id="scn_profile",
            source_paths=source_paths,
            manifest_paths=[],
            findings=detection.findings,
        )
        graph_s = time.perf_counter() - started

        result: dict[str, Any] = {
            "files_generated": args.files,
            "workers": args.workers,
            "walker_s": round(walker_s, 4),
            "detection_s": round(detection_s, 4),
            "asset_dedup_s": round(dedup_s, 4),
            "graph_s": round(graph_s, 4),
            "files_scanned": discovery.files_scanned,
            "files_analyzed": detection.files_analyzed,
            "files_parsed": detection.files_parsed,
            "findings_total": len(detection.findings),
            "assets_total": len(aggregates),
            "graph_nodes": len(graph.nodes),
            "graph_edges": len(graph.edges),
        }
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
        print(rendered)
        if args.output:
            args.output.write_text(rendered + "\n", encoding="utf-8")
        return 0
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
