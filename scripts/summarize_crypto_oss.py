"""Summarize the real-crypto-repository matrix into compact tables."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

MATRIX = Path(sys.argv[1] if len(sys.argv) > 1 else "build/crypto-oss-matrix.json")
d = json.loads(MATRIX.read_text(encoding="utf-8"))

print("PER PROJECT")
print(
    "name\tanalyzed\tparsed\tfail\trate\tfindings\tconfirmed\tcandidate\tprobe_fail\tprobe\tfallback\trelaxed"
)
for p in d["projects"]:
    s = p["scan"]["summary"]
    probe = p["parse_probe"]
    print(
        "\t".join(
            [
                p["repository"]["name"],
                str(s["files_analyzed"]),
                str(s["files_parsed"]),
                str(s["files_parse_failed"]),
                f"{s['files_parsed'] / s['files_analyzed']:.1%}",
                str(s["findings_total"]),
                str(s["findings_confirmed"]),
                str(s["findings_candidate"]),
                str(probe["failures"]),
                str(probe["files"]),
                str(probe["header_cpp_fallbacks"]),
                str(probe.get("conditional_relaxed_files", 0)),
            ]
        )
    )

print("\nBY EXTENSION")
totals: Counter[str] = Counter()
failures: Counter[str] = Counter()
for p in d["projects"]:
    totals.update(p["parse_probe"]["by_suffix"])
    failures.update(p["parse_probe"]["fail_by_suffix"])
for suffix in sorted(totals):
    print(suffix, totals[suffix], failures[suffix], f"{failures[suffix] / totals[suffix]:.1%}")

print("\nCATEGORIES")
categories: Counter[str] = Counter()
tokens: Counter[str] = Counter()
for p in d["projects"]:
    categories.update(p["parse_probe"]["categories"])
    tokens.update(dict(p["parse_probe"]["first_tokens"]))
print(categories)
print(tokens.most_common(25))

print("\nFINDINGS BY LIBRARY")
libraries: Counter[str] = Counter()
statuses: Counter[str] = Counter()
rules: Counter[str] = Counter()
for p in d["projects"]:
    libraries.update(p["scan"]["findings_by_library"])
    statuses.update(p["scan"]["findings_by_status"])
    rules.update(p["scan"]["findings_by_rule"])
print(dict(libraries))
print(dict(statuses))
print(dict(rules))

print("\nSAMPLES")
for p in d["projects"]:
    print("\n##", p["repository"]["name"])
    for sample in p["scan"]["sample_findings"][:5]:
        print(sample)
