"""Detection benchmark runner for CryptaLoom (v1.1.3).

Scores the detection engine against hand-annotated call sites. Truth comes
from ``benchmarks/annotations`` (single-review, synthetic corpus); the runner
never derives truth from engine output.

Metrics (every ratio is emitted with its numerator and denominator):
  * parse coverage             parsed supported files / supported files
  * confirmed recall           crypto sites with a confirmed match / crypto sites
  * candidate-inclusive recall crypto sites with any match / crypto sites
  * confirmed precision        confirmed matches on crypto sites / confirmed predictions
  * candidate rate             candidate predictions / all predictions
  * semantic accuracy          correct usage on evaluable matched sites
  * library attribution        correct library on evaluable matched sites
  * unknown rate               usage-unknown among confirmed crypto matches

Candidate predictions on negative sites are reported separately and never
count against confirmed precision.

Usage:
    python scripts/benchmark_detection.py --split all --output bench.json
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
from cryptaloom.detection.c_detector import detect_c  # noqa: E402
from cryptaloom.detection.engine import DetectionEngine  # noqa: E402
from cryptaloom.detection.python_detector import detect_python  # noqa: E402
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry  # noqa: E402
from cryptaloom.rules.registry import build_runtime_registry  # noqa: E402

BENCH_ROOT = REPO_ROOT / "benchmarks"
SCHEMA = "cryptaloom.detection-benchmark/v1"
EXPECTED = {"crypto", "non_crypto", "out_of_scope"}
KINDS = {"positive", "negative", "boundary"}
LANG_MAP = {
    "python": SourceLanguage.PYTHON,
    "c": SourceLanguage.C,
    "cpp": SourceLanguage.CPP,
}


@dataclass
class Site:
    sample_id: str
    path: str
    language: str
    site_id: str
    line: int
    match_symbol: str
    expected: str
    kind: str
    usage: str | None
    library: str | None
    usage_determinable: bool | None
    library_determinable: bool | None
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
    library: str | None
    unknown_fields: tuple[str, ...] = ()
    semantic_basis: tuple[str, ...] = ()

    @property
    def confirmed(self) -> bool:
        return self.status == FindingStatus.CONFIRMED_STATIC.value


@dataclass
class FileStat:
    path: str
    language: str
    read_ok: bool = True
    parse_ok: bool = True
    relaxed: bool = False
    parse_error: str | None = None


@dataclass
class Bucket:
    """One (split, language) scoring bucket; ``language='all'`` aggregates."""

    sites: list[Site] = field(default_factory=list)
    predictions: list[Prediction] = field(default_factory=list)
    files: list[FileStat] = field(default_factory=list)


def load_annotations(split: str) -> tuple[list[Site], list[FileStat]]:
    """Read and validate annotation files; return sites and file shells."""
    sites: list[Site] = []
    files: list[FileStat] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for lang in LANG_MAP:
        doc_path = BENCH_ROOT / "annotations" / split / f"{lang}.json"
        doc = json.loads(doc_path.read_text(encoding="utf-8"))
        if doc.get("benchmark_schema") != SCHEMA:
            raise ValueError(f"{doc_path}: unsupported schema {doc.get('benchmark_schema')!r}")
        if doc.get("split") != split or doc.get("language") != lang:
            raise ValueError(f"{doc_path}: split/language mismatch")
        if doc.get("review") not in {"single_review", "dual_review"}:
            raise ValueError(f"{doc_path}: review must be single_review or dual_review")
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
            files.append(FileStat(path=rel, language=lang))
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
                if cs["expected"] == "crypto":
                    if not truth.get("usage"):
                        raise ValueError(f"{doc_path}: crypto site {sid} missing truth.usage")
                    if (
                        cs["usage_determinable"]
                        and truth["usage"] != "unknown"
                        and not truth.get("library")
                    ):
                        raise ValueError(f"{doc_path}: {sid} missing truth.library")
                sites.append(
                    Site(
                        sample_id=sample["sample_id"],
                        path=rel,
                        language=lang,
                        site_id=sid,
                        line=line,
                        match_symbol=cs["match_symbol"],
                        expected=cs["expected"],
                        kind=cs["kind"],
                        usage=truth.get("usage"),
                        library=truth.get("library"),
                        usage_determinable=cs.get("usage_determinable"),
                        library_determinable=cs.get("library_determinable"),
                        rationale=cs["rationale"],
                    )
                )
    return sites, files


def _tail(symbol: str) -> str:
    return symbol.rsplit(".", 1)[-1]


def run_engine(files: list[FileStat]) -> list[Prediction]:
    """Analyse every annotated file serially; fill parse stats in place."""
    registry = build_runtime_registry()
    engine = DetectionEngine(registry, version=__version__)
    root = BENCH_ROOT
    predictions: list[Prediction] = []
    by_path = {f.path: f for f in files}
    rules = {lang: registry.detection_rules(lang_enum) for lang, lang_enum in LANG_MAP.items()}
    for rel, stat in sorted(by_path.items()):
        path = root / rel
        text = path.read_bytes().decode("utf-8-sig")
        lang_enum = LANG_MAP[stat.language]
        # Parse classification straight from the detector: strict vs relaxed.
        if lang_enum is SourceLanguage.PYTHON:
            result = detect_python(text, rules[stat.language])
        else:
            result = detect_c(
                text,
                rules[stat.language],
                lang_enum,
                header=rel.lower().endswith(".h"),
            )
        stat.parse_ok = result.parse_ok
        stat.relaxed = result.parse_ok and result.preprocessor_relaxed
        stat.parse_error = result.parse_error
        entry = ScanEntry(path=rel, entry_type=ENTRY_SOURCE, language=lang_enum.value)
        analysis = engine.analyze_entry(root, entry, scan_id="benchmark")
        stat.read_ok = analysis.read_ok
        for finding in analysis.findings:
            loc = finding.location
            predictions.append(
                Prediction(
                    path=rel,
                    symbol=finding.symbol,
                    rule_id=finding.rule_id,
                    line_start=loc.line_start,
                    line_end=loc.line_end or loc.line_start,
                    status=finding.finding_status.value,
                    confidence=finding.confidence_level.value,
                    usage=finding.usage.value,
                    library=finding.library,
                    unknown_fields=tuple(finding.unknown_fields),
                    semantic_basis=finding.semantic_basis,
                )
            )
    return predictions


def match_predictions(
    sites: list[Site], predictions: list[Prediction]
) -> tuple[dict[str, list[Prediction]], list[Prediction]]:
    """Map site_id -> matched predictions; return unmatched predictions."""
    matched: dict[str, list[Prediction]] = {s.site_id: [] for s in sites}
    unmatched: list[Prediction] = []
    sites_by_path: dict[str, list[Site]] = {}
    for site in sites:
        sites_by_path.setdefault(site.path, []).append(site)
    for pred in predictions:
        candidates = [
            s
            for s in sites_by_path.get(pred.path, [])
            if pred.line_start <= s.line <= pred.line_end
        ]
        by_symbol = [s for s in candidates if _tail(s.match_symbol) == _tail(pred.symbol)]
        chosen = by_symbol if by_symbol else (candidates if len(candidates) == 1 else [])
        if not chosen:
            unmatched.append(pred)
            continue
        for site in chosen:
            matched[site.site_id].append(pred)
    return matched, unmatched


def _best(preds: list[Prediction]) -> Prediction:
    # confirmed first, then the highest confidence level, then rule id for
    # deterministic tie-breaking.
    return sorted(
        preds,
        key=lambda p: (not p.confirmed, -int(p.confidence[1:]), p.rule_id),
    )[0]


def _ratio(num: int, den: int) -> dict[str, Any]:
    return {
        "numerator": num,
        "denominator": den,
        "value": round(num / den, 4) if den else None,
    }


def score_bucket(bucket: Bucket) -> dict[str, Any]:
    sites = bucket.sites
    preds = bucket.predictions
    matched, unmatched = match_predictions(sites, preds)
    crypto = [s for s in sites if s.expected == "crypto"]
    negative = [s for s in sites if s.expected == "non_crypto"]

    confirmed_tp = candidate_tp = missed = 0
    kind_counts: dict[str, Counter[str]] = {k: Counter() for k in KINDS}
    missed_sites: list[dict[str, Any]] = []
    semantic_eval = semantic_ok = 0
    library_eval = library_ok = 0
    confusion: Counter[tuple[str, str]] = Counter()
    semantic_errors: list[dict[str, Any]] = []
    library_errors: list[dict[str, Any]] = []
    confirmed_crypto_matches = 0
    confirmed_unknown = 0
    unknown_reasons: Counter[str] = Counter()

    for site in crypto:
        preds_here = matched[site.site_id]
        if not preds_here:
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
        best = _best(preds_here)
        if best.confirmed:
            confirmed_tp += 1
            kind_counts[site.kind]["confirmed"] += 1
        else:
            candidate_tp += 1
            kind_counts[site.kind]["candidate"] += 1
        if site.usage_determinable and site.usage and site.usage != "unknown":
            semantic_eval += 1
            confusion[(site.usage, best.usage)] += 1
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
        if best.confirmed:
            confirmed_crypto_matches += 1
            if best.usage == "unknown":
                confirmed_unknown += 1
                reason = (
                    "; ".join(best.semantic_basis) or ",".join(best.unknown_fields) or "unspecified"
                )
                unknown_reasons[reason] += 1

    confirmed_preds = [p for p in preds if p.confirmed]
    candidate_preds = [p for p in preds if not p.confirmed]
    neg_ids = {s.site_id for s in negative}

    def is_fp(pred: Prediction) -> bool:
        if pred in unmatched:
            return True
        return any(pred in matched[sid] for sid in neg_ids if matched[sid])

    confirmed_fp = sum(1 for p in confirmed_preds if is_fp(p))
    candidate_fp = sum(1 for p in candidate_preds if is_fp(p))
    fp_details = [
        {
            "path": p.path,
            "line": p.line_start,
            "symbol": p.symbol,
            "rule_id": p.rule_id,
            "status": p.status,
        }
        for p in preds
        if is_fp(p)
    ]

    total_files = len(bucket.files)
    parsed_strict = sum(1 for f in bucket.files if f.read_ok and f.parse_ok and not f.relaxed)
    parsed_relaxed = sum(1 for f in bucket.files if f.read_ok and f.parse_ok and f.relaxed)
    parse_failed = sum(1 for f in bucket.files if f.read_ok and not f.parse_ok)

    return {
        "files": {
            "supported": total_files,
            "parsed_strict": parsed_strict,
            "parsed_relaxed": parsed_relaxed,
            "parse_failed": parse_failed,
            "read_failed": sum(1 for f in bucket.files if not f.read_ok),
            "parse_coverage": _ratio(parsed_strict + parsed_relaxed, total_files),
            "strict_parse_coverage": _ratio(parsed_strict, total_files),
        },
        "sites": {
            "crypto": len(crypto),
            "non_crypto": len(negative),
            "out_of_scope": sum(1 for s in sites if s.expected == "out_of_scope"),
            "confirmed_tp": confirmed_tp,
            "candidate_tp": candidate_tp,
            "missed": missed,
            "by_kind": {k: dict(v) for k, v in kind_counts.items()},
        },
        "predictions": {
            "total": len(preds),
            "confirmed": len(confirmed_preds),
            "candidate": len(candidate_preds),
            "confirmed_false_positives": confirmed_fp,
            "candidate_false_positives": candidate_fp,
        },
        "confirmed_recall": _ratio(confirmed_tp, len(crypto)),
        "candidate_inclusive_recall": _ratio(confirmed_tp + candidate_tp, len(crypto)),
        "confirmed_precision": _ratio(len(confirmed_preds) - confirmed_fp, len(confirmed_preds)),
        "candidate_rate": _ratio(len(candidate_preds), len(preds)),
        "semantic_accuracy": _ratio(semantic_ok, semantic_eval),
        "library_attribution_accuracy": _ratio(library_ok, library_eval),
        "confirmed_unknown_rate": _ratio(confirmed_unknown, confirmed_crypto_matches),
        "usage_confusion": [
            {"truth": t, "predicted": p, "count": n} for (t, p), n in sorted(confusion.items())
        ],
        "unknown_reasons": dict(unknown_reasons),
        "missed_sites": missed_sites,
        "semantic_errors": semantic_errors,
        "library_errors": library_errors,
        "false_positives": fp_details,
    }


def _lang_of(path: str) -> str:
    if path.endswith(".py"):
        return "python"
    if path.endswith(".cpp"):
        return "cpp"
    return "c"


def run(split: str) -> dict[str, Any]:
    sites, files = load_annotations(split)
    predictions = run_engine(files)
    buckets: dict[str, Bucket] = {}
    for lang in LANG_MAP:
        buckets[lang] = Bucket(
            sites=[s for s in sites if s.language == lang],
            predictions=[p for p in predictions if _lang_of(p.path) == lang],
            files=[f for f in files if f.language == lang],
        )
    buckets["all"] = Bucket(sites=sites, predictions=predictions, files=files)
    return {
        "benchmark_schema": SCHEMA,
        "engine_version": __version__,
        "split": split,
        "review": "single_review",
        "results": {name: score_bucket(bucket) for name, bucket in buckets.items()},
    }


def print_summary(payload: dict[str, Any]) -> None:
    print(
        f"CryptaLoom detection benchmark - split={payload['split']} "
        f"engine={payload['engine_version']}"
    )
    for name, res in payload["results"].items():
        f = res["files"]
        s = res["sites"]
        print(
            f"\n[{name}] files={f['supported']} "
            f"parsed={f['parsed_strict']}+{f['parsed_relaxed']} relaxed, "
            f"failed={f['parse_failed']}"
        )
        print(
            f"  crypto sites={s['crypto']} confirmed_tp={s['confirmed_tp']} "
            f"candidate_tp={s['candidate_tp']} missed={s['missed']}"
        )
        for key in (
            "confirmed_recall",
            "candidate_inclusive_recall",
            "confirmed_precision",
            "candidate_rate",
            "semantic_accuracy",
            "library_attribution_accuracy",
            "confirmed_unknown_rate",
        ):
            r = res[key]
            value = "n/a" if r["value"] is None else f"{r['value']:.4f}"
            print(f"  {key:32s} {value}  ({r['numerator']}/{r['denominator']})")
        pc = f["parse_coverage"]
        value = "n/a" if pc["value"] is None else f"{pc['value']:.4f}"
        print(f"  {'parse_coverage':32s} {value}  ({pc['numerator']}/{pc['denominator']})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "heldout", "all"], default="all")
    parser.add_argument("--output", type=Path, help="write the full JSON result here")
    args = parser.parse_args()

    splits = ["development", "heldout"] if args.split == "all" else [args.split]
    combined: dict[str, Any] = {"splits": {}}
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
