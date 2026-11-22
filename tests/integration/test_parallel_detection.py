"""Process-pool parity: the same files must produce the same findings.

The pool exists for throughput only. Any difference in ordering, counts,
semantic fields or parse accounting between ``workers=1`` and ``workers=2`` is
a correctness bug, not a performance trade-off.
"""

from __future__ import annotations

from pathlib import Path

from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.discovery.walker import ENTRY_SOURCE, ScanEntry
from cryptaloom.rules.registry import build_builtin_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY = build_builtin_registry()


def _entries(root: Path) -> list[ScanEntry]:
    entries = []
    for path in sorted(root.iterdir()):
        if path.suffix not in {".py", ".c"}:
            continue
        entries.append(
            ScanEntry(
                path=path.name,
                entry_type=ENTRY_SOURCE,
                language="python" if path.suffix == ".py" else "c",
                size_bytes=path.stat().st_size,
            )
        )
    return entries


def _keys(report) -> list[tuple[str, str, int, str, str, str]]:
    return [
        (
            finding.rule_id,
            finding.location.path,
            finding.location.line_start,
            finding.symbol,
            finding.algorithm,
            finding.operation.value,
        )
        for finding in report.findings
    ]


def test_parallel_and_serial_produce_identical_findings(tmp_path: Path) -> None:
    for index in range(10):
        (tmp_path / f"digest_{index}.py").write_text(
            "import hashlib\n\n"
            f"def digest_{index}():\n"
            "    return hashlib.md5(b'data').hexdigest()\n",
            encoding="utf-8",
        )
        (tmp_path / f"sign_{index}.c").write_text(
            "#include <openssl/evp.h>\n\n"
            f"int sign_{index}(EVP_MD_CTX *ctx)\n"
            "{\n"
            "    return EVP_DigestSignInit(ctx, 0, 0, 0, 0);\n"
            "}\n",
            encoding="utf-8",
        )

    entries = _entries(tmp_path)
    engine = DetectionEngine(REGISTRY, version="0.3.0-test")

    serial = engine.run(tmp_path, entries, scan_id="scn_par", workers=1)
    parallel = engine.run(tmp_path, entries, scan_id="scn_par", workers=2)

    assert _keys(parallel) == _keys(serial)
    assert parallel.files_analyzed == serial.files_analyzed == len(entries)
    assert parallel.files_parsed == serial.files_parsed
    assert parallel.files_parse_failed == serial.files_parse_failed
    assert parallel.degraded_findings == serial.degraded_findings
    assert parallel.rules_evaluated == serial.rules_evaluated
    assert parallel.errors == serial.errors
    assert parallel.warnings == serial.warnings


def test_parallel_path_handles_an_unreadable_file(tmp_path: Path) -> None:
    (tmp_path / "good.py").write_text("import hashlib\nhashlib.md5(b'x')\n", encoding="utf-8")
    (tmp_path / "good.c").write_text(
        "#include <openssl/evp.h>\nint f(void){return EVP_DigestInit_ex(0,0,0);}\n",
        encoding="utf-8",
    )
    entries = _entries(tmp_path)
    missing = ScanEntry(
        path="missing.py",
        entry_type=ENTRY_SOURCE,
        language="python",
        size_bytes=1,
    )

    engine = DetectionEngine(REGISTRY, version="0.3.0-test")
    report = engine.run(tmp_path, [*entries, missing], scan_id="scn_missing", workers=2)

    assert report.files_analyzed == 3
    assert report.files_parsed == 2
    assert any("cannot read file" in error for error in report.errors)
