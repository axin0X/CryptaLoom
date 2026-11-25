"""Measure Java detection yield on pinned real-world source jars.

This is deliberately *not* an annotated precision/recall benchmark.  It records
what the current engine actually finds on unmodified, real Java sources: parse
coverage, finding volume, rule/library/usage distribution, and the exact
findings so a before/after run can be diffed.  Precision is checked separately
on a sampled subset; this runner must never label a count as accuracy.

The source jars are fetched into ``benchmarks/corpus-cache/java`` (gitignored)
by ``scripts/fetch_java_real_corpus.py``.  Only the pinned URLs, versions,
SHA-256 digests and split labels are committed in
``benchmarks/corpus/real-java.json``.

Usage:
    python scripts/benchmark_java_real.py \
        --output docs/reports/benchmarks/java-real-baseline.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from cryptaloom import __version__  # noqa: E402
from cryptaloom.core.enums import FindingStatus, SourceLanguage  # noqa: E402
from cryptaloom.detection.engine import DetectionEngine  # noqa: E402
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry  # noqa: E402
from cryptaloom.rules.registry import build_runtime_registry  # noqa: E402

CORPUS_ROOT = REPO_ROOT / "benchmarks" / "corpus-cache" / "java"
MANIFEST = REPO_ROOT / "benchmarks" / "corpus" / "real-java.json"
SCHEMA = "cryptaloom.java-real-corpus/v1"


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 4) if denominator else None,
    }


def _entries(source_root: Path) -> list[ScanEntry]:
    entries: list[ScanEntry] = []
    for path in sorted(source_root.rglob("*.java")):
        try:
            size = path.stat().st_size
        except OSError:
            size = None
        relative = path.relative_to(source_root).as_posix()
        entries.append(
            ScanEntry(
                path=relative,
                entry_type=ENTRY_SOURCE,
                language=SourceLanguage.JAVA.value,
                size_bytes=size,
            )
        )
    return entries


def _finding_row(finding: Any) -> dict[str, Any]:
    return {
        "path": finding.location.path,
        "line": finding.location.line_start,
        "rule_id": finding.rule_id,
        "symbol": finding.symbol,
        "status": finding.finding_status.value,
        "confidence": finding.confidence_level.value,
        "library": finding.library,
        "algorithm": finding.algorithm,
        "usage": finding.usage.value,
        "unknown_fields": list(finding.unknown_fields),
    }


def run_project(
    project: dict[str, Any],
    *,
    engine: DetectionEngine,
    cache_root: Path,
) -> dict[str, Any]:
    source_root = cache_root / f"{project['id']}-{project['version']}" / "src"
    if not source_root.is_dir():
        return {
            "project": project,
            "error": f"source directory missing: {source_root}",
        }

    entries = _entries(source_root)
    report = engine.run(
        source_root,
        entries,
        scan_id=f"java-real-{project['id']}",
        workers=0,
    )
    rows = [_finding_row(finding) for finding in report.findings]
    confirmed = sum(1 for row in rows if row["status"] == FindingStatus.CONFIRMED_STATIC.value)
    result = {
        "project": project,
        "files": {
            "java": len(entries),
            "analyzed": report.files_analyzed,
            "parsed": report.files_parsed,
            "parse_failed": report.files_parse_failed,
            "parse_coverage": _ratio(report.files_parsed, report.files_analyzed),
        },
        "findings": {
            "total": len(rows),
            "confirmed": confirmed,
            "candidate": len(rows) - confirmed,
            "by_rule": dict(Counter(row["rule_id"] for row in rows).most_common()),
            "by_library": dict(Counter(str(row["library"]) for row in rows).most_common()),
            "by_usage": dict(Counter(row["usage"] for row in rows).most_common()),
            "unknown_fields": dict(
                Counter(field for row in rows for field in row["unknown_fields"]).most_common()
            ),
        },
        "errors": report.errors[:20],
        "warnings": report.warnings[:20],
        "finding_rows": rows,
    }
    return result


def run(output: Path | None) -> dict[str, Any]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA:
        raise ValueError(f"{MANIFEST}: unsupported schema {manifest.get('schema')!r}")
    cache_root = CORPUS_ROOT
    engine = DetectionEngine(build_runtime_registry(), version=__version__)

    projects: list[dict[str, Any]] = []
    aggregate_rows: list[dict[str, Any]] = []
    for project in manifest["projects"]:
        result = run_project(project, engine=engine, cache_root=cache_root)
        projects.append(result)
        if "finding_rows" in result:
            aggregate_rows.extend(
                {**row, "project": project["id"], "split": project["split"]}
                for row in result["finding_rows"]
            )

    total_files = sum(item.get("files", {}).get("analyzed", 0) for item in projects)
    total_parsed = sum(item.get("files", {}).get("parsed", 0) for item in projects)
    total_failed = sum(item.get("files", {}).get("parse_failed", 0) for item in projects)
    total_findings = len(aggregate_rows)
    total_confirmed = sum(
        1 for row in aggregate_rows if row["status"] == FindingStatus.CONFIRMED_STATIC.value
    )

    payload = {
        "schema": SCHEMA,
        "engine_version": __version__,
        "corpus": {
            "root": "benchmarks/corpus-cache/java",
            "source": "Maven Central -sources.jar, pinned in benchmarks/corpus/real-java.json",
            "projects": [
                {
                    "id": item["project"]["id"],
                    "version": item["project"]["version"],
                    "sha256": item["project"]["sha256"],
                    "split": item["project"]["split"],
                    "license": item["project"]["license"],
                }
                for item in projects
            ],
        },
        "summary": {
            "files": {
                "java": sum(item.get("files", {}).get("java", 0) for item in projects),
                "analyzed": total_files,
                "parsed": total_parsed,
                "parse_failed": total_failed,
                "parse_coverage": _ratio(total_parsed, total_files),
            },
            "findings": {
                "total": total_findings,
                "confirmed": total_confirmed,
                "candidate": total_findings - total_confirmed,
                "by_library": dict(
                    Counter(str(row["library"]) for row in aggregate_rows).most_common()
                ),
                "by_usage": dict(Counter(row["usage"] for row in aggregate_rows).most_common()),
                "by_unknown_field": dict(
                    Counter(
                        field for row in aggregate_rows for field in row["unknown_fields"]
                    ).most_common()
                ),
            },
        },
        "projects": projects,
        "findings": aggregate_rows,
    }
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {output}")
    return payload


def print_summary(payload: dict[str, Any]) -> None:
    summary = payload["summary"]
    files = summary["files"]
    findings = summary["findings"]
    print(
        f"CryptaLoom Java real corpus - engine={payload['engine_version']} "
        f"files={files['analyzed']} parsed={files['parsed']} "
        f"parse_coverage={files['parse_coverage']['value']}"
    )
    print(
        f"  findings={findings['total']} confirmed={findings['confirmed']} "
        f"candidate={findings['candidate']}"
    )
    for item in payload["projects"]:
        if "error" in item:
            print(f"  {item['project']['id']}: ERROR {item['error']}")
            continue
        files = item["files"]
        found = item["findings"]
        print(
            f"  {item['project']['id']:28s} files={files['analyzed']:5d} "
            f"parsed={files['parsed']:5d} findings={found['total']:5d} "
            f"confirmed={found['confirmed']:5d}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write the full JSON result here")
    args = parser.parse_args()
    payload = run(args.output)
    print_summary(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
