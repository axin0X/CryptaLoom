"""v1.1.7: unified coverage statistics share one result source across formats.

The scan summary is the single source of truth; JSON/HTML/SARIF reports and the
Web UI all read the same numbers. Unsupported languages and parse failures are
counted separately from successful analysis, and unknown-usage findings are
broken out from confirmed/candidate hits.
"""

from __future__ import annotations

import pytest

from cryptaloom.core.enums import ScanStatus
from cryptaloom.services.assets import AssetService
from cryptaloom.services.inventory import GraphService
from cryptaloom.services.reports import ReportService, build_sarif, render_html


@pytest.fixture
def mixed_tree(tmp_path):
    """Supported + unsupported + broken sources, plus an unknown-usage call."""
    root = tmp_path / "mixed"
    root.mkdir()
    (root / "digest.py").write_text(
        "import hashlib\n\n\ndef d(data):\n    return hashlib.sha256(data).hexdigest()\n",
        encoding="utf-8",
    )
    (root / "keygen.py").write_text(
        "from cryptography.hazmat.primitives.asymmetric import ec\n\n\n"
        "def k():\n    return ec.generate_private_key(ec.SECP256R1())\n",
        encoding="utf-8",
    )
    (root / "broken.py").write_text("def f(:\n    pass\n", encoding="utf-8")
    (root / "front.js").write_text("const x = require('crypto');\n", encoding="utf-8")
    (root / "sign.c").write_text(
        "#include <openssl/evp.h>\n\nint s(void) { return EVP_sha256() != 0; }\n",
        encoding="utf-8",
    )
    return root


def _report_service(repos) -> ReportService:
    return ReportService(
        repos["projects"],
        repos["scans"],
        repos["findings"],
        AssetService(repos["projects"], repos["findings"], repos["assets"]),
        GraphService(repos["projects"], repos["graph"]),
        version="0.1.0-test",
    )


class TestUnifiedCoverage:
    def test_summary_separates_unsupported_parse_and_unknown(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        # A parse failure downgrades the run to PARTIAL, which is still terminal.
        assert run.status in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}

        # JS is a recognised source language but not analysed -> unsupported,
        # never silently counted as a successful scan.
        assert run.summary["files_unsupported"] >= 1
        assert run.summary["files_parse_failed"] >= 1
        # ec.generate_private_key has usage=unknown by design (operation axis).
        assert run.summary["findings_unknown"] >= 1
        assert run.summary["findings_confirmed"] >= 1
        # analysed files exclude the unsupported JS file.
        assert run.summary["files_analyzed"] < run.summary["files_scanned"]

    def test_json_html_sarif_share_identical_statistics(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        reports = _report_service(repos)
        payload = reports.build(run.scan_id)
        stats = payload["coverage"]["statistics"]

        # JSON statistics are derived from the same summary the scan persisted.
        assert stats["eligible"] == run.summary["files_scanned"]
        assert stats["scanned"] == run.summary["files_analyzed"]
        assert stats["parsed"] == run.summary["files_parsed"]
        assert stats["parse_failed"] == run.summary["files_parse_failed"]
        assert stats["unsupported"] == run.summary["files_unsupported"]
        assert stats["skipped"] == run.summary["files_skipped"]
        breakdown = payload["coverage"]["findings_breakdown"]
        assert breakdown["confirmed"] == run.summary["findings_confirmed"]
        assert breakdown["candidate"] == run.summary["findings_candidate"]
        assert breakdown["unknown"] == run.summary["findings_unknown"]

        # SARIF carries the identical coverage block (no re-derivation).
        sarif = build_sarif(payload)
        properties = sarif["runs"][0]["properties"]
        assert properties["coverage"]["statistics"] == stats
        assert properties["coverage"]["findings_breakdown"] == breakdown

        # HTML renders the unified statistics and the honest caveat.
        html = render_html(payload)
        assert "统一覆盖统计" in html
        assert "unsupported（不支持语言）" in html
        assert "未发现密码调用不代表代码中不存在密码学" in html
