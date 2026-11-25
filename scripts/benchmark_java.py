"""Java-only detection benchmark and acceptance report (v1.4.6).

This runner deliberately keeps Java metrics in their own output object.  It
does not merge Java with the Python/C/C++ buckets of
``benchmark_detection.py``; a language-specific weak spot must remain visible.

It scores:
  * parse coverage for Java source files;
  * call-site recall and precision (confirmed and candidate-inclusive);
  * semantic usage accuracy on statically determinable sites;
  * library attribution and Provider attribution separately;
  * avoidable semantic unknown rate.

The corpus is synthetic and single-reviewed, so the result is a regression
measurement, not an independently validated accuracy claim.

Usage:
    python scripts/benchmark_java.py --split all \
        --output docs/reports/benchmarks/java-latest.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from cryptaloom import __version__  # noqa: E402
from cryptaloom.core.enums import FindingStatus, SourceLanguage  # noqa: E402
from cryptaloom.detection.engine import DetectionEngine  # noqa: E402
from cryptaloom.detection.java_detector import detect_java  # noqa: E402
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry  # noqa: E402
from cryptaloom.rules.registry import build_runtime_registry  # noqa: E402

BENCH_ROOT = REPO_ROOT / "benchmarks"
SCHEMA = "cryptaloom.java-detection-benchmark/v1"
EXPECTED = {"crypto", "non_crypto", "out_of_scope"}
KINDS = {"positive", "negative", "boundary"}


@dataclass
class Site:
    sample_id: str
    path: str
    site_id: str
    line: int
    match_symbol: str
    expected: str
    kind: str
    usage: str | None
    library: str | None
    provider: str | None
    usage_determinable: bool
    library_determinable: bool
    provider_determinable: bool
    rationale: str


@dataclass
class Prediction:
    path: str
    symbol: str
    rule_id: str
    line_start: int
    line_end: int
    status: str
    confidence: str
    usage: str
    algorithm: str
    library: str | None
    provider: str | None
    unknown_fields: tuple[str, ...]
    semantic_basis: tuple[str, ...]

    @property
    def confirmed(self) -> bool:
        return self.status == FindingStatus.CONFIRMED_STATIC.value


@dataclass
class FileStat:
    path: str
    parse_ok: bool = True
    parse_error: str | None = None


@dataclass
class Bucket:
    sites: list[Site] = field(default_factory=list)
    predictions: list[Prediction] = field(default_factory=list)
    files: list[FileStat] = field(default_factory=list)


def load_annotations(split: str) -> tuple[list[Site], list[FileStat]]:
    doc_path = BENCH_ROOT / "annotations" / split / "java.json"
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    if doc.get("benchmark_schema") != SCHEMA:
        raise ValueError(f"{doc_path}: unsupported schema {doc.get('benchmark_schema')!r}")
    if doc.get("split") != split or doc.get("language") != "java":
        raise ValueError(f"{doc_path}: split/language mismatch")
    if doc.get("review") not in {"single_review", "dual_review"}:
        raise ValueError(f"{doc_path}: review must be single_review or dual_review")

    sites: list[Site] = []
    files: list[FileStat] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for sample in doc["samples"]:
        rel = sample["path"]
        if rel in seen_paths:
            raise ValueError(f"{doc_path}: duplicate sample path {rel}")
        seen_paths.add(rel)
        path = BENCH_ROOT / rel
        if not path.is_file():
            raise ValueError(f"{doc_path}: sample file missing: {rel}")
        origin = sample.get("origin") or {}
        for key in ("kind", "license", "note"):
            if not origin.get(key):
                raise ValueError(f"{doc_path}: sample {rel} origin missing {key}")
        text_lines = path.read_text(encoding="utf-8").splitlines()
        files.append(FileStat(path=rel))
        for cs in sample["callsites"]:
            sid = cs["site_id"]
            if sid in seen_ids:
                raise ValueError(f"{doc_path}: duplicate site id {sid}")
            seen_ids.add(sid)
            if cs["expected"] not in EXPECTED or cs["kind"] not in KINDS:
                raise ValueError(f"{doc_path}: bad expected/kind for {sid}")
            line = cs["line"]
            if not 1 <= line <= len(text_lines):
                raise ValueError(f"{doc_path}: {sid} line {line} out of range")
            if cs["anchor"] not in text_lines[line - 1]:
                raise ValueError(f"{doc_path}: {sid} anchor not on line {line}")
            if not cs.get("rationale"):
                raise ValueError(f"{doc_path}: {sid} missing rationale")
            truth = cs.get("truth") or {}
            sites.append(
                Site(
                    sample_id=sample["sample_id"],
                    path=rel,
                    site_id=sid,
                    line=line,
                    match_symbol=cs["match_symbol"],
                    expected=cs["expected"],
                    kind=cs["kind"],
                    usage=truth.get("usage"),
                    library=truth.get("library"),
                    provider=truth.get("provider"),
                    usage_determinable=bool(cs.get("usage_determinable")),
                    library_determinable=bool(cs.get("library_determinable")),
                    provider_determinable=bool(cs.get("provider_determinable")),
                    rationale=cs["rationale"],
                )
            )
    return sites, files


def run_engine(files: list[FileStat]) -> list[Prediction]:
    registry = build_runtime_registry()
    engine = DetectionEngine(registry, version=__version__)
    rules = registry.detection_rules(SourceLanguage.JAVA)
    predictions: list[Prediction] = []
    for stat in files:
        path = BENCH_ROOT / stat.path
        text = path.read_bytes().decode("utf-8-sig")
        result = detect_java(text, rules)
        stat.parse_ok = result.parse_ok
        stat.parse_error = result.parse_error
        entry = ScanEntry(path=stat.path, entry_type=ENTRY_SOURCE, language="java")
        analysis = engine.analyze_entry(BENCH_ROOT, entry, scan_id="java-benchmark")
        for finding in analysis.findings:
            parameters = {parameter.name: str(parameter.value) for parameter in finding.parameters}
            predictions.append(
                Prediction(
                    path=stat.path,
                    symbol=finding.symbol,
                    rule_id=finding.rule_id,
                    line_start=finding.location.line_start,
                    line_end=finding.location.line_end or finding.location.line_start,
                    status=finding.finding_status.value,
                    confidence=finding.confidence_level.value,
                    usage=finding.usage.value,
                    algorithm=finding.algorithm,
                    library=finding.library,
                    provider=parameters.get("provider"),
                    unknown_fields=tuple(finding.unknown_fields),
                    semantic_basis=tuple(finding.semantic_basis),
                )
            )
    return predictions


def _tail(symbol: str) -> str:
    return symbol.rsplit(".", 1)[-1]


def match_predictions(
    sites: list[Site], predictions: list[Prediction]
) -> tuple[dict[str, list[Prediction]], list[Prediction]]:
    matched: dict[str, list[Prediction]] = {site.site_id: [] for site in sites}
    unmatched: list[Prediction] = []
    by_path: dict[str, list[Site]] = {}
    for site in sites:
        by_path.setdefault(site.path, []).append(site)
    for prediction in predictions:
        candidates = [
            site
            for site in by_path.get(prediction.path, [])
            if prediction.line_start <= site.line <= prediction.line_end
        ]
        by_symbol = [
            site for site in candidates if _tail(site.match_symbol) == _tail(prediction.symbol)
        ]
        chosen = by_symbol if by_symbol else (candidates if len(candidates) == 1 else [])
        if not chosen:
            unmatched.append(prediction)
            continue
        for site in chosen:
            matched[site.site_id].append(prediction)
    return matched, unmatched


def _best(predictions: list[Prediction]) -> Prediction:
    return sorted(
        predictions,
        key=lambda prediction: (
            not prediction.confirmed,
            -int(prediction.confidence[1:]),
            prediction.rule_id,
        ),
    )[0]


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 4) if denominator else None,
    }


def score(bucket: Bucket) -> dict[str, Any]:
    matched, unmatched = match_predictions(bucket.sites, bucket.predictions)
    crypto = [site for site in bucket.sites if site.expected == "crypto"]
    negatives = [site for site in bucket.sites if site.expected == "non_crypto"]

    confirmed_tp = candidate_tp = missed = 0
    semantic_eval = semantic_ok = 0
    library_eval = library_ok = 0
    provider_eval = provider_ok = 0
    avoidable_eval = avoidable_unknown = 0
    semantic_errors: list[dict[str, Any]] = []
    library_errors: list[dict[str, Any]] = []
    provider_errors: list[dict[str, Any]] = []
    missed_sites: list[dict[str, Any]] = []
    kind_counts: dict[str, Counter[str]] = {kind: Counter() for kind in KINDS}
    unknown_reasons: Counter[str] = Counter()

    for site in crypto:
        here = matched[site.site_id]
        if not here:
            missed += 1
            kind_counts[site.kind]["missed"] += 1
            missed_sites.append(
                {
                    "site_id": site.site_id,
                    "path": site.path,
                    "line": site.line,
                    "kind": site.kind,
                    "rationale": site.rationale,
                }
            )
            continue
        best = _best(here)
        if best.confirmed:
            confirmed_tp += 1
            kind_counts[site.kind]["confirmed"] += 1
        else:
            candidate_tp += 1
            kind_counts[site.kind]["candidate"] += 1
            unknown_reasons["; ".join(best.semantic_basis) or "candidate"] += 1

        if site.usage_determinable and site.usage and site.usage != "unknown":
            semantic_eval += 1
            avoidable_eval += 1
            if best.usage == site.usage:
                semantic_ok += 1
            else:
                semantic_errors.append(
                    {
                        "site_id": site.site_id,
                        "path": site.path,
                        "line": site.line,
                        "truth_usage": site.usage,
                        "predicted_usage": best.usage,
                        "rule_id": best.rule_id,
                    }
                )
            if best.usage == "unknown":
                avoidable_unknown += 1
        if site.library_determinable and site.library:
            library_eval += 1
            if best.library == site.library:
                library_ok += 1
            else:
                library_errors.append(
                    {
                        "site_id": site.site_id,
                        "path": site.path,
                        "line": site.line,
                        "truth_library": site.library,
                        "predicted_library": best.library,
                        "rule_id": best.rule_id,
                    }
                )
        if site.provider_determinable and site.provider:
            provider_eval += 1
            if best.provider == site.provider:
                provider_ok += 1
            else:
                provider_errors.append(
                    {
                        "site_id": site.site_id,
                        "path": site.path,
                        "line": site.line,
                        "truth_provider": site.provider,
                        "predicted_provider": best.provider,
                        "rule_id": best.rule_id,
                    }
                )

    def is_false_positive(prediction: Prediction) -> bool:
        if prediction in unmatched:
            return True
        negative_ids = {site.site_id for site in negatives}
        return any(prediction in matched[site_id] for site_id in negative_ids)

    false_positives = [
        {
            "path": prediction.path,
            "line": prediction.line_start,
            "symbol": prediction.symbol,
            "rule_id": prediction.rule_id,
            "status": prediction.status,
        }
        for prediction in bucket.predictions
        if is_false_positive(prediction)
    ]
    confirmed_predictions = [
        prediction for prediction in bucket.predictions if prediction.confirmed
    ]
    candidate_predictions = [
        prediction for prediction in bucket.predictions if not prediction.confirmed
    ]
    total_files = len(bucket.files)
    parsed = sum(1 for file in bucket.files if file.parse_ok)
    parse_failed = sum(1 for file in bucket.files if not file.parse_ok)

    return {
        "language": "java",
        "files": {
            "supported": total_files,
            "parsed": parsed,
            "parse_failed": parse_failed,
            "parse_coverage": _ratio(parsed, total_files),
            "parse_errors": [
                {"path": file.path, "error": file.parse_error}
                for file in bucket.files
                if not file.parse_ok
            ],
        },
        "sites": {
            "crypto": len(crypto),
            "non_crypto": len(negatives),
            "out_of_scope": sum(1 for site in bucket.sites if site.expected == "out_of_scope"),
            "confirmed_tp": confirmed_tp,
            "candidate_tp": candidate_tp,
            "missed": missed,
            "by_kind": {kind: dict(counts) for kind, counts in kind_counts.items()},
        },
        "predictions": {
            "total": len(bucket.predictions),
            "confirmed": len(confirmed_predictions),
            "candidate": len(candidate_predictions),
            "false_positives": len(false_positives),
        },
        "detection_recall": _ratio(confirmed_tp + candidate_tp, len(crypto)),
        "confirmed_recall": _ratio(confirmed_tp, len(crypto)),
        "detection_precision": _ratio(
            len(bucket.predictions) - len(false_positives), len(bucket.predictions)
        ),
        "confirmed_precision": _ratio(
            len(confirmed_predictions)
            - sum(1 for item in false_positives if item["status"] == "confirmed_static"),
            len(confirmed_predictions),
        ),
        "semantic_accuracy": _ratio(semantic_ok, semantic_eval),
        "library_attribution_accuracy": _ratio(library_ok, library_eval),
        "provider_attribution_accuracy": _ratio(provider_ok, provider_eval),
        "avoidable_unknown_rate": _ratio(avoidable_unknown, avoidable_eval),
        "missed_sites": missed_sites,
        "semantic_errors": semantic_errors,
        "library_errors": library_errors,
        "provider_errors": provider_errors,
        "false_positives": false_positives,
        "unknown_reasons": dict(unknown_reasons),
    }


def run(split: str) -> dict[str, Any]:
    sites, files = load_annotations(split)
    predictions = run_engine(files)
    bucket = Bucket(sites=sites, predictions=predictions, files=files)
    return {
        "benchmark_schema": SCHEMA,
        "engine_version": __version__,
        "split": split,
        "language": "java",
        "review": "single_review",
        "results": {"java": score(bucket)},
    }


def print_summary(payload: dict[str, Any]) -> None:
    result = payload["results"]["java"]
    print(
        f"CryptaLoom Java benchmark - split={payload['split']} engine={payload['engine_version']}"
    )
    files = result["files"]
    print(
        f"  files={files['supported']} parsed={files['parsed']} failed={files['parse_failed']} "
        f"parse_coverage={files['parse_coverage']['value']}"
    )
    sites = result["sites"]
    print(
        f"  crypto_sites={sites['crypto']} missed={sites['missed']} "
        f"confirmed_tp={sites['confirmed_tp']} candidate_tp={sites['candidate_tp']}"
    )
    for key in (
        "detection_recall",
        "confirmed_recall",
        "detection_precision",
        "confirmed_precision",
        "semantic_accuracy",
        "library_attribution_accuracy",
        "provider_attribution_accuracy",
        "avoidable_unknown_rate",
    ):
        ratio = result[key]
        value = "n/a" if ratio["value"] is None else f"{ratio['value']:.4f}"
        print(f"  {key:32s} {value}  ({ratio['numerator']}/{ratio['denominator']})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "heldout", "all"], default="all")
    parser.add_argument("--output", type=Path, help="write the full JSON result here")
    args = parser.parse_args()

    splits = ["development", "heldout"] if args.split == "all" else [args.split]
    combined: dict[str, Any] = {"benchmark_schema": SCHEMA, "splits": {}}
    for split in splits:
        payload = run(split)
        combined["splits"][split] = payload
        print_summary(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"\nwrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
