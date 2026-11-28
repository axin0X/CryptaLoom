"""Unified coverage statistics share one result source across formats.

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


class TestTruncationBreakdown:
    """Audit remediation: `truncated` must come with per-source file counts."""

    def test_walker_counts_dropped_and_depth_limited_entries(self, tmp_path) -> None:
        from cryptaloom.discovery.walker import discover

        root = tmp_path / "tree"
        root.mkdir()
        for index in range(5):
            (root / f"m{index}.py").write_text("import hashlib\n", encoding="utf-8")
        (root / "requirements.txt").write_text("pyyaml\n", encoding="utf-8")

        result = discover(root, max_entries=2)
        assert result.truncated is True
        # Everything is still counted even though only 2 entries are stored.
        assert result.files_scanned == 6
        assert result.manifests_scanned == 1
        assert len(result.entries) == 2
        # Sorted traversal stores m0.py/m1.py; m2–m4 (sources) and the
        # manifest are counted but dropped.
        assert result.entries_dropped_files == 4
        assert result.source_files_dropped == 3
        assert result.entries_dropped_dirs == 0

    def test_walker_counts_depth_limited_dirs(self, tmp_path) -> None:
        from cryptaloom.core.models import ScanConfig
        from cryptaloom.discovery.walker import discover

        root = tmp_path / "deep"
        (root / "a" / "b").mkdir(parents=True)
        (root / "top.py").write_text("import hashlib\n", encoding="utf-8")
        (root / "a" / "b" / "buried.py").write_text("import hashlib\n", encoding="utf-8")

        result = discover(root, ScanConfig(max_depth=1))
        assert result.truncated is True
        assert result.depth_limited_dirs == 1
        # The buried file was never enumerated, so it is not in files_scanned.
        assert result.files_scanned == 1

    def test_report_truncation_block_and_manifest_split(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        (mixed_tree / "requirements.txt").write_text("pyyaml\n", encoding="utf-8")
        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        reports = _report_service(repos)
        coverage = reports.build(run.scan_id)["coverage"]

        stats = coverage["statistics"]
        assert stats["manifests"] == run.summary["files_manifest"] == 1
        assert stats["excluded_dirs"] + stats["excluded_files"] == stats["excluded"]

        trunc = coverage["truncation"]
        assert trunc["scope_truncated"] is False
        assert trunc["source_files_dropped"] == 0
        assert trunc["depth_limited_dirs"] == 0
        assert trunc["findings_dropped"] == 0
        assert trunc["entry_limit"] > 0

        # SARIF carries the identical truncation block.
        sarif = build_sarif(reports.build(run.scan_id))
        assert sarif["runs"][0]["properties"]["coverage"]["truncation"] == trunc

        html = render_html(reports.build(run.scan_id))
        assert "截断分解" in html
        assert "条目上限丢弃的源文件数" in html

    def test_old_scan_without_new_counters_reports_not_recorded(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        # Simulate an older summary: the newer counters were never written.
        for key in (
            "files_manifest",
            "entries_dropped_files",
            "entries_dropped_dirs",
            "source_files_dropped",
            "depth_limited_dirs",
        ):
            run.summary.pop(key, None)
        repos["scans"].update(run)

        coverage = _report_service(repos).build(run.scan_id)["coverage"]
        assert "manifests" not in coverage["statistics"]
        assert coverage["truncation"]["source_files_dropped"] is None
        assert coverage["truncation"]["depth_limited_dirs"] is None


class TestGraphTruncationDisclosure:
    """A stored graph that hit the builder's cap must say so in the report."""

    def test_report_surfaces_stored_graph_truncation(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        from datetime import UTC, datetime

        from cryptaloom.core.enums import GraphNodeKind
        from cryptaloom.core.models import GraphNode

        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        node = GraphNode(
            node_id="nod_truncation_probe",
            project_id=project.project_id,
            kind=GraphNodeKind.PROJECT,
            key=project.project_id,
            label=project.name,
            first_seen_scan_id=run.scan_id,
            last_seen_scan_id=run.scan_id,
        )
        repos["graph"].save(
            project_id=project.project_id,
            scan_id=run.scan_id,
            nodes=[node],
            edges=[],
            built_at=datetime(2026, 1, 1, tzinfo=UTC),
            truncated=True,
        )

        payload = _report_service(repos).build(run.scan_id)
        assert payload["graph"]["truncated"] is True


class TestBenchmarkCoverageStatus:
    """Audit remediation: benchmark status must ship in all four formats."""

    def test_json_and_sarif_carry_the_packaged_snapshot(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        from cryptaloom.detection.benchmark import benchmark_status

        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        reports = _report_service(repos)
        payload = reports.build(run.scan_id)
        assert payload["coverage"]["benchmark"] == benchmark_status()
        sarif = build_sarif(payload)
        assert sarif["runs"][0]["properties"]["coverage"]["benchmark"] == benchmark_status()

    def test_html_renders_benchmark_status(
        self, project_service, scan_service, repos, mixed_tree
    ) -> None:
        project = project_service.add(mixed_tree, name="mixed")
        run = scan_service.run_sync(project.project_id)
        html = render_html(_report_service(repos).build(run.scan_id))
        assert "benchmark 覆盖状态" in html
        # snapshot pinned to benchmarks/runs/v1.2-quality-after.json
        assert "110/118" in html
        assert "55/60" in html
        assert "single_review" in html
