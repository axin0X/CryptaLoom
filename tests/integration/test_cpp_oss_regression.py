"""Fixed real-project C++ regression: Poco master at a pinned commit.

This test intentionally does not run by default: it needs a shallow clone of
Poco and scans roughly 49 MB of source. CI runs it on a schedule with
``CRYPTALOOM_POCO_DIR`` set; locally:

    git init release-test/poco-latest
    git -C release-test/poco-latest remote add origin https://github.com/pocoproject/poco.git
    git -C release-test/poco-latest fetch --depth 1 origin 97157f4fa4dc2cb4918153c7d76aa958676af230
    git -C release-test/poco-latest checkout --detach FETCH_HEAD
    $env:CRYPTALOOM_POCO_DIR = "release-test/poco-latest"
    python -m pytest -q -m slow tests/integration/test_cpp_oss_regression.py

Thresholds are deliberately below the current measured value (7,180 parsed /
7,628 analysed at the time of writing), so a small corpus change does not
produce noise while a parser regression still fails the test.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

POCO_COMMIT = "97157f4fa4dc2cb4918153c7d76aa958676af230"
POCO_VERSION = "1.15.4"


def _poco_dir() -> Path | None:
    value = os.environ.get("CRYPTALOOM_POCO_DIR")
    if not value:
        return None
    root = Path(value)
    if not (root / "Foundation" / "include" / "Poco" / "Version.h").is_file():
        pytest.skip(f"CRYPTALOOM_POCO_DIR does not look like Poco: {root}")
    return root


@pytest.mark.slow
def test_poco_master_parse_coverage(project_service, scan_service, repos) -> None:
    root = _poco_dir()
    if root is None:
        pytest.skip("set CRYPTALOOM_POCO_DIR to run the Poco regression")

    version_header = root / "Foundation" / "include" / "Poco" / "Version.h"
    text = version_header.read_text(encoding="utf-8")
    assert "POCO_VERSION 0x010F0400" in text, POCO_VERSION

    project = project_service.add(root)
    run = scan_service.run_sync(project.project_id)
    summary = run.summary

    analyzed = summary["files_analyzed"]
    parsed = summary["files_parsed"]
    failed = summary["files_parse_failed"]
    # Measured values go to the run log (CI uses `pytest -s`) so the hosted
    # baseline can be archived without re-running the scan locally.
    print(
        f"poco parse coverage: parsed={parsed} analyzed={analyzed} failed={failed} "
        f"ratio={parsed / analyzed:.4f} findings={summary['findings_total']}"
    )
    assert analyzed >= 7_600
    assert parsed >= 7_000
    assert failed <= 600
    assert parsed / analyzed >= 0.90
    assert summary["findings_total"] >= 50

    findings = repos["findings"].for_scan(run.scan_id, limit=200)
    assert any(
        finding.rule_id == "crypto.api.c.openssl.digest"
        and finding.location.path == "Crypto/src/DigestEngine.cpp"
        for finding in findings
    ), "expected the known OpenSSL digest call in Poco Crypto/src/DigestEngine.cpp"
