"""Unit tests for the detection benchmark scoring logic (v1.1.3).

The metric functions are exercised on hand-built buckets so the expected
numerators/denominators are known exactly, independent of the engine.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "benchmark_detection.py"


@pytest.fixture(scope="module")
def bench():
    spec = importlib.util.spec_from_file_location("benchmark_detection", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["benchmark_detection"] = module
    spec.loader.exec_module(module)
    return module


def _site(
    bench,
    sid,
    line,
    expected="crypto",
    kind="positive",
    usage="message_digest",
    library="hashlib",
    usage_det=True,
    lib_det=True,
    match="sha256",
    path="a.py",
):
    return bench.Site(
        sample_id="s",
        path=path,
        language="python",
        site_id=sid,
        line=line,
        match_symbol=match,
        expected=expected,
        kind=kind,
        usage=usage,
        library=library,
        usage_determinable=usage_det,
        library_determinable=lib_det,
        rationale="test",
    )


def _pred(
    bench,
    line,
    symbol="hashlib.sha256",
    status="confirmed_static",
    usage="message_digest",
    library="hashlib",
    confidence="C2",
    path="a.py",
    rule_id="r1",
    end=None,
):
    return bench.Prediction(
        path=path,
        symbol=symbol,
        rule_id=rule_id,
        line_start=line,
        line_end=end or line,
        status=status,
        confidence=confidence,
        usage=usage,
        library=library,
    )


class TestScoring:
    def test_recall_precision_and_candidate_handling(self, bench):
        sites = [
            _site(bench, "A", 10),  # confirmed TP
            _site(bench, "B", 20, usage="mac", match="new"),  # candidate-only TP
            _site(bench, "C", 30),  # missed
            _site(
                bench,
                "NEG",
                40,
                expected="non_crypto",
                kind="negative",
                usage=None,
                library=None,
                usage_det=None,
                lib_det=None,
            ),
        ]
        preds = [
            _pred(bench, 10),  # A confirmed
            _pred(
                bench,
                20,
                symbol="hmac.new",
                status="candidate",
                usage="unknown",
                library="hmac",
                confidence="C1",
                rule_id="r2",
            ),  # B candidate
            _pred(bench, 40, rule_id="r3"),  # confirmed FP on negative
            _pred(bench, 40, status="candidate", confidence="C1", rule_id="r4"),  # candidate FP
            _pred(bench, 99, rule_id="r5"),  # unmatched confirmed FP
        ]
        bucket = bench.Bucket(sites=sites, predictions=preds, files=[])
        res = bench.score_bucket(bucket)

        assert res["sites"]["crypto"] == 3
        assert res["sites"]["confirmed_tp"] == 1
        assert res["sites"]["candidate_tp"] == 1
        assert res["sites"]["missed"] == 1
        assert res["confirmed_recall"] == {"numerator": 1, "denominator": 3, "value": 0.3333}
        assert res["candidate_inclusive_recall"]["numerator"] == 2
        assert res["candidate_inclusive_recall"]["denominator"] == 3
        # confirmed predictions: A, NEG-confirmed, unmatched = 3; FP = 2
        assert res["predictions"]["confirmed"] == 3
        assert res["predictions"]["confirmed_false_positives"] == 2
        assert res["confirmed_precision"]["numerator"] == 1
        assert res["confirmed_precision"]["denominator"] == 3
        # candidate FP never enters confirmed precision
        assert res["predictions"]["candidate_false_positives"] == 1
        assert res["predictions"]["candidate"] == 2
        assert res["candidate_rate"] == {"numerator": 2, "denominator": 5, "value": 0.4}

    def test_semantic_and_library_accuracy(self, bench):
        sites = [
            _site(bench, "A", 10, usage="message_digest", library="hashlib"),
            _site(bench, "B", 20, usage="mac", library="hmac", match="new"),
            _site(bench, "D", 30, usage="unknown", usage_det=False),  # not evaluable
        ]
        preds = [
            _pred(bench, 10),
            _pred(bench, 20, symbol="hmac.new", usage="unknown", library="hmac", rule_id="r2"),
            _pred(bench, 30, usage="unknown", rule_id="r3"),
        ]
        res = bench.score_bucket(bench.Bucket(sites=sites, predictions=preds, files=[]))
        # A correct, B wrong (unknown != mac); D excluded from the semantic
        # denominator (usage not determinable) but still library-evaluable.
        assert res["semantic_accuracy"] == {"numerator": 1, "denominator": 2, "value": 0.5}
        assert res["library_attribution_accuracy"] == {
            "numerator": 3,
            "denominator": 3,
            "value": 1.0,
        }
        assert res["confirmed_unknown_rate"]["numerator"] == 2  # B and D are unknown
        assert res["confirmed_unknown_rate"]["denominator"] == 3
        confusion = {(c["truth"], c["predicted"]): c["count"] for c in res["usage_confusion"]}
        assert confusion[("mac", "unknown")] == 1
        assert len(res["semantic_errors"]) == 1

    def test_best_prediction_prefers_confirmed(self, bench):
        sites = [_site(bench, "A", 10, usage="mac", library="hmac", match="new")]
        preds = [
            _pred(
                bench,
                10,
                symbol="hmac.new",
                status="candidate",
                usage="unknown",
                library="hmac",
                confidence="C1",
                rule_id="r2",
            ),
            _pred(bench, 10, symbol="hmac.new", usage="mac", library="hmac", rule_id="r1"),
        ]
        res = bench.score_bucket(bench.Bucket(sites=sites, predictions=preds, files=[]))
        assert res["sites"]["confirmed_tp"] == 1
        assert res["semantic_accuracy"]["numerator"] == 1

    def test_same_line_symbol_disambiguation(self, bench):
        sites = [
            _site(bench, "outer", 5, match="HMAC"),
            _site(bench, "inner", 5, match="EVP_sha256", kind="boundary"),
        ]
        preds = [
            _pred(bench, 5, symbol="HMAC", rule_id="r1"),
            _pred(bench, 5, symbol="EVP_sha256", rule_id="r2"),
        ]
        matched, unmatched = bench.match_predictions(sites, preds)
        assert not unmatched
        assert [p.rule_id for p in matched["outer"]] == ["r1"]
        assert [p.rule_id for p in matched["inner"]] == ["r2"]

    def test_parse_coverage_counts_relaxed_separately(self, bench):
        files = [
            bench.FileStat(path="a.py", language="python"),
            bench.FileStat(path="b.c", language="c", relaxed=True),
            bench.FileStat(path="c.c", language="c", parse_ok=False),
        ]
        res = bench.score_bucket(bench.Bucket(sites=[], predictions=[], files=files))
        assert res["files"]["supported"] == 3
        assert res["files"]["parsed_strict"] == 1
        assert res["files"]["parsed_relaxed"] == 1
        assert res["files"]["parse_failed"] == 1
        assert res["files"]["parse_coverage"]["numerator"] == 2
        assert res["files"]["strict_parse_coverage"]["numerator"] == 1


class TestAnnotations:
    def test_both_splits_load_and_validate(self, bench):
        dev_sites, dev_files = bench.load_annotations("development")
        held_sites, held_files = bench.load_annotations("heldout")
        assert len(dev_sites) > 50
        assert len(held_sites) > 30
        assert len(dev_files) == 14
        assert len(held_files) == 8
        dev_paths = {f.path for f in dev_files}
        held_paths = {f.path for f in held_files}
        assert dev_paths.isdisjoint(held_paths)

    def test_every_crypto_site_has_rationale_and_truth(self, bench):
        for split in ("development", "heldout"):
            sites, _ = bench.load_annotations(split)
            for site in sites:
                assert site.rationale
                if site.expected == "crypto":
                    assert site.usage
                    assert site.match_symbol

    def test_review_status_is_single_review(self, bench):
        import json

        for split in ("development", "heldout"):
            for lang in ("python", "c", "cpp"):
                doc = json.loads(
                    (bench.BENCH_ROOT / "annotations" / split / f"{lang}.json").read_text(
                        encoding="utf-8"
                    )
                )
                assert doc["review"] == "single_review"
