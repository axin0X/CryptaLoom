#!/usr/bin/env python3
"""Regenerate the packaged benchmark coverage snapshot.

Reads an archived benchmark result (``docs/reports/benchmarks/*.json``) plus
the annotation corpus metadata, and writes
``src/cryptaloom/detection/benchmark_status.json`` — the snapshot that
JSON/HTML/SARIF reports and the Web UI display as "benchmark coverage status".

Run this whenever a new benchmark archive is committed:

    python scripts/update_benchmark_status.py \
        --archive docs/reports/benchmarks/v1.1.7-after.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "cryptaloom" / "detection" / "benchmark_status.json"
METRICS = (
    "confirmed_recall",
    "candidate_inclusive_recall",
    "confirmed_precision",
    "semantic_accuracy",
    "library_attribution_accuracy",
)


def _corpus_metadata() -> dict[str, Any]:
    kinds: set[str] = set()
    licenses: set[str] = set()
    reviews: set[str] = set()
    for path in sorted((ROOT / "benchmarks" / "annotations").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        reviews.add(data["review"])
        for sample in data["samples"]:
            kinds.add(sample["origin"]["kind"])
            licenses.add(sample["origin"]["license"])
    return {
        "kind": ",".join(sorted(kinds)),
        "license": ",".join(sorted(licenses)),
        "review": ",".join(sorted(reviews)),
    }


def _split_status(split: dict[str, Any]) -> dict[str, Any]:
    results = split["results"]["all"]
    sites = results["sites"]
    status: dict[str, Any] = {
        "samples": results["files"]["supported"],
        "annotated_sites": sites["crypto"] + sites["non_crypto"] + sites["out_of_scope"],
        "crypto_sites": sites["crypto"],
        "parse_coverage": results["files"]["parse_coverage"],
    }
    for metric in METRICS:
        status[metric] = results[metric]
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        default=str(ROOT / "docs" / "reports" / "benchmarks" / "v1.1.7-after.json"),
        help="archived benchmark result JSON to snapshot",
    )
    args = parser.parse_args()
    archive = Path(args.archive).resolve()
    data = json.loads(archive.read_text(encoding="utf-8"))
    splits = data["splits"]
    corpus = _corpus_metadata()
    payload = {
        "schema": "cryptaloom.benchmark-status/v1",
        "generated_from": archive.relative_to(ROOT).as_posix(),
        "engine_version": splits["development"]["engine_version"],
        "review": corpus["review"],
        "corpus": {"kind": corpus["kind"], "license": corpus["license"]},
        "languages": [lang for lang in splits["development"]["results"] if lang != "all"],
        "splits": {name: _split_status(split) for name, split in splits.items()},
        "note": (
            "合成语料、单人复核（single_review）的最新归档快照，不是每次扫描的实时测量；"
            "指标口径见 benchmarks/README.md。candidate 不自动等于误报。"
        ),
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
