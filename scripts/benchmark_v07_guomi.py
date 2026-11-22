r"""Reproducible v0.7 Guomi assessment scale benchmark.

The benchmark constructs synthetic CryptoAsset records in memory (no files and
no user code are executed), runs the real deterministic Guomi engine, and
compares full-project serialisation with the paged API payload path.

Usage (from the repository root, with the project virtual environment):

    .\.venv\Scripts\python.exe scripts\benchmark_v07_guomi.py
    .\.venv\Scripts\python.exe scripts\benchmark_v07_guomi.py --sizes 1000,5000,20000 --json
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from cryptaloom.adapters.tlcp import parse_tlcp_config
from cryptaloom.core.enums import ConfidenceLevel, FindingStatus, UsageType
from cryptaloom.core.models import CryptoAsset
from cryptaloom.policies.guomi import GuomiAssessmentContext, GuomiEngine, GuomiProjectAssessment

ALGORITHMS = ("rsa", "aes", "sha256", "sm2", "sm3", "sm4", "zuc", "tlcp", "sm9")
USAGES = (
    UsageType.DIGITAL_SIGNATURE,
    UsageType.SYMMETRIC_ENCRYPTION,
    UsageType.MESSAGE_DIGEST,
    UsageType.CERTIFICATE,
    UsageType.MAC,
    UsageType.AEAD,
    UsageType.PROTOCOL,
    UsageType.KEY_ENCAPSULATION,
    UsageType.KEY_EXCHANGE,
)


def _assets(size: int) -> list[CryptoAsset]:
    return [
        CryptoAsset(
            asset_id=f"ast_bench_{index:06d}",
            project_id="benchmark-project",
            component_id=f"component-{index % 17}",
            library_id=f"library-{index % 11}",
            algorithm_id=ALGORITHMS[index % len(ALGORITHMS)],
            usage_type=USAGES[index % len(USAGES)],
            confidence_level=ConfidenceLevel.C2,
            finding_status=FindingStatus.CONFIRMED_STATIC,
        )
        for index in range(size)
    ]


def _best_of(repeats: int, operation) -> float:
    best = float("inf")
    for _ in range(repeats):
        started = time.perf_counter()
        operation()
        best = min(best, time.perf_counter() - started)
    return best


def _project(
    engine: GuomiEngine,
    context: GuomiAssessmentContext,
    items,
) -> GuomiProjectAssessment:
    verdict_counts = dict(Counter(item.verdict for item in items))
    exposure_counts = dict(Counter(item.exposure for item in items))
    return GuomiProjectAssessment(
        project_id="benchmark-project",
        rule_pack_id=engine.pack.rule_pack_id,
        rule_pack_version=engine.pack.rule_pack_version,
        context=context,
        context_digest=context.digest,
        total=len(items),
        items=items,
        verdict_counts=dict(sorted(verdict_counts.items())),
        exposure_counts=dict(sorted(exposure_counts.items())),
        limitation="静态工程证据基准；不构成合规认证。",
    )


def _tlcp_sample(sections: int) -> str:
    lines = [
        "global {",
        "  ssl_protocols TLCPv1.1 TLSv1.3;",
        '  ssl_ciphers "ECC-SM4-SM3:ECDHE-SM2-SM4-SM3";',
        "  ssl_ecdh_curve SM2;",
        "  ssl_certificate C:\\pki\\leaf.pem;",
        "  ssl_certificate_key C:/pki/leaf.key;",
        "  ssl_conf_command Ciphersuites TLS_SM4_GCM_SM3;",
        "}",
    ]
    for index in range(sections):
        lines.extend(
            (
                f"server-{index} {{",
                f"  ssl_certificate C:\\pki\\server-{index}.pem;",
                f"  ssl_certificate_key C:/pki/server-{index}.key;",
                "  ssl_ciphers ECDHE-SM2-SM4-SM3;",
                "  ssl_protocols TLCPv1.1;",
                "}",
            )
        )
    return "\n".join(lines) + "\n"


def run(*, sizes: list[int], repeats: int, page_size: int, tlcp_sections: int) -> dict[str, Any]:
    engine = GuomiEngine()
    context = GuomiAssessmentContext(
        deployment_protocol="TLCP 1.1",
        target_runtime="gmssl",
        key_management_constraints=("hsm", "rotation"),
        data_format_constraints=("der", "legacy-length"),
    )
    results: list[dict[str, Any]] = []
    for size in sizes:
        assets = _assets(size)
        elapsed = _best_of(repeats, lambda assets=assets: engine.evaluate_many(assets, context))
        items = engine.evaluate_many(assets, context)
        verdicts = dict(sorted(Counter(item.verdict for item in items).items()))
        results.append(
            {
                "assets": size,
                "seconds": round(elapsed, 4),
                "assets_per_second": round(size / elapsed, 1),
                "results": len(items),
                "verdicts": verdicts,
            }
        )

    largest = max(sizes)
    largest_items = engine.evaluate_many(_assets(largest), context)
    project = _project(engine, context, largest_items)
    full_dump_seconds = _best_of(
        repeats,
        lambda: project.model_dump(mode="json"),
    )
    page = project.page(limit=page_size, offset=max(0, largest - page_size))
    page_dump_seconds = _best_of(
        repeats,
        lambda: project.page(limit=page_size, offset=max(0, largest - page_size)).model_dump(
            mode="json"
        ),
    )

    tlcp_content = _tlcp_sample(tlcp_sections)
    tlcp_seconds = _best_of(
        repeats,
        lambda: parse_tlcp_config(tlcp_content, source="benchmark.cnf"),
    )

    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "rule_pack": f"{engine.pack.rule_pack_id} {engine.pack.rule_pack_version}",
        "engine": results,
        "serialization": {
            "assets": largest,
            "page_size": page_size,
            "full_project_dump_seconds": round(full_dump_seconds, 4),
            "page_dump_seconds": round(page_dump_seconds, 4),
            "speedup": round(full_dump_seconds / page_dump_seconds, 1)
            if page_dump_seconds
            else None,
            "full_item_count": len(project.items),
            "page_item_count": page.returned,
        },
        "tlcp": {
            "sections": tlcp_sections,
            "bytes": len(tlcp_content.encode("utf-8")),
            "seconds": round(tlcp_seconds, 4),
            "values_per_second": round(
                len(parse_tlcp_config(tlcp_content).values) / tlcp_seconds, 1
            ),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="1000,5000,20000")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--page-size", type=int, default=50)
    parser.add_argument("--tlcp-sections", type=int, default=120)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON only")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    sizes = [int(part) for part in args.sizes.split(",") if part.strip()]
    if not sizes or min(sizes) < 1:
        parser.error("--sizes must contain positive integers")
    if args.repeats < 1:
        parser.error("--repeats must be >= 1")
    if args.page_size < 1:
        parser.error("--page-size must be >= 1")
    if args.tlcp_sections < 0:
        parser.error("--tlcp-sections must be >= 0")

    payload = run(
        sizes=sizes,
        repeats=args.repeats,
        page_size=args.page_size,
        tlcp_sections=args.tlcp_sections,
    )
    if args.output:
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"python {payload['python']}  {payload['platform']}")
        print(f"rule pack {payload['rule_pack']}")
        for item in payload["engine"]:
            print(
                f"  {item['assets']:>6} assets  {item['seconds']:>7.3f}s  "
                f"{item['assets_per_second']:>10,.0f} assets/s  "
                f"{item['verdicts']}"
            )
        serialization = payload["serialization"]
        print(
            f"  page={serialization['page_size']} "
            f"full_dump={serialization['full_project_dump_seconds']:.3f}s "
            f"page_dump={serialization['page_dump_seconds']:.4f}s "
            f"speedup={serialization['speedup']}x"
        )
        print(f"  TLCP sections={payload['tlcp']['sections']} {payload['tlcp']['seconds']:.4f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
