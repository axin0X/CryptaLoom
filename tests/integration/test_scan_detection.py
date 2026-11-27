"""Scan service with detection wired: persistence, counters and status.

This is the integration point where "the detector found something" becomes "the
database has a row the UI can show". The assertions deliberately compare the
scan summary against the findings table, because a summary that disagrees with
its own rows is worse than no summary.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from cryptaloom.core.enums import ScanStatus
from cryptaloom.core.errors import ConflictError
from cryptaloom.services import scans as scans_module
from cryptaloom.services.scans import ScanService


@pytest.fixture
def crypto_project(tmp_path: Path) -> Path:
    """A project with one Python and one C crypto call, plus a broken file."""
    root = tmp_path / "cryptoapp"
    (root / "py").mkdir(parents=True)
    (root / "native").mkdir()

    (root / "py" / "digest.py").write_text(
        "import hashlib\nimport hmac\n\n"
        "def fingerprint(data):\n"
        "    return hashlib.md5(data).hexdigest()\n\n"
        "def tag(key, msg):\n"
        "    return hmac.new(key, msg, 'sha256').digest()\n",
        encoding="utf-8",
    )
    (root / "native" / "sign.c").write_text(
        "#include <openssl/evp.h>\n\n"
        "int sign(EVP_MD_CTX *ctx, unsigned char *sig, size_t *len)\n"
        "{\n"
        "    EVP_DigestSignInit(ctx, NULL, EVP_sha256(), NULL, NULL);\n"
        "    return EVP_DigestSignFinal(ctx, sig, len);\n"
        "}\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    return root


@pytest.fixture
def cpp_header_project(tmp_path: Path) -> Path:
    """A C++ header using an ABI export macro, discovered as ``.h``.

    This is the end-to-end version of the detector unit test: discovery
    classifies the file as C, and only the engine's header flag enables the
    C++ fallback that can parse the template/class syntax.
    """
    root = tmp_path / "cppheader"
    root.mkdir()
    (root / "digest.h").write_text(
        "#include <openssl/evp.h>\n\n"
        "template <typename T>\n"
        "class Foundation_API Digest {\n"
        " public:\n"
        "  void init(EVP_MD_CTX* ctx) {\n"
        "    EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr);\n"
        "  }\n"
        "};\n",
        encoding="utf-8",
    )
    return root


class TestDetectionIsPersisted:
    def test_findings_land_in_the_database(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        stored = repos["findings"].for_scan(run.scan_id, limit=100)
        rule_ids = sorted(finding.rule_id for finding in stored)

        assert run.status is ScanStatus.COMPLETED
        # Two calls in sign.c resolve to the same rule, so this asserts the
        # multiset rather than the set: collapsing them would hide a detector
        # that only ever reports one hit per rule.
        assert rule_ids == [
            "crypto.api.c.openssl.digest_sign",
            "crypto.api.c.openssl.digest_sign",
            "crypto.api.python.hashlib.md5",
            "crypto.api.python.hmac.digest",
        ]

    def test_every_finding_has_a_location_and_evidence(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        for finding in repos["findings"].for_scan(run.scan_id):
            assert finding.location.path in {"py/digest.py", "native/sign.c"}
            assert finding.location.line_start >= 1
            assert finding.excerpt_digest.startswith("sha256:")
            assert finding.excerpt_length > 0
            assert finding.rule_pack_id

    def test_confirmed_and_candidate_counts_match_the_rows(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        counts = repos["findings"].counts_by_status(run.scan_id)
        assert run.summary["findings_confirmed"] == counts.get("confirmed_static", 0)
        assert run.summary["findings_candidate"] == counts.get("candidate", 0)
        assert run.summary["findings_total"] == sum(counts.values())
        assert run.summary["findings_total"] == repos["findings"].count_for_scan(run.scan_id)

    def test_rule_pack_versions_are_recorded_on_the_scan(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        stored = repos["scans"].get(run.scan_id)
        assert stored.rule_pack_versions
        assert all(version.count(".") == 2 for version in stored.rule_pack_versions.values())

    def test_scanned_paths_are_filled(
        self, project_service, scan_service, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        assert run.scope is not None
        assert "py/digest.py" in run.scope.scanned_paths
        assert "native/sign.c" in run.scope.scanned_paths

    def test_worker_pid_records_the_scanning_process(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        stored = repos["scans"].get(run.scan_id)
        assert stored.worker_pid == os.getpid()


#: Python 2 source: ``ast.parse`` rejects it, so the detector has to fall back
#: to identifier tokens and every hit it produces must be marked degraded.
LEGACY_PYTHON = 'import hashlib\nprint "x", hashlib.md5(b"x")\n'


@pytest.fixture
def legacy_project(project_service, tmp_path: Path) -> str:
    """A registered project whose only source file has a syntax error."""
    root = tmp_path / "legacy"
    root.mkdir()
    (root / "old.py").write_text(LEGACY_PYTHON, encoding="utf-8")
    return project_service.add(root).project_id


class TestDetectionStatus:
    def test_clean_project_completes(
        self, project_service, scan_service, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.COMPLETED
        assert run.summary["files_parse_failed"] == 0

    def test_unparsable_file_makes_the_scan_partial(self, scan_service, legacy_project) -> None:
        run = scan_service.run_sync(legacy_project)

        assert run.status is ScanStatus.PARTIAL
        assert run.summary["files_parse_failed"] == 1
        assert any("old.py" in error for error in run.errors)

    def test_degraded_findings_are_counted_and_flagged(
        self, scan_service, repos, legacy_project
    ) -> None:
        run = scan_service.run_sync(legacy_project)
        findings = repos["findings"].for_scan(run.scan_id)

        assert run.summary["findings_degraded"] == 1
        assert findings[0].degraded is True
        assert findings[0].finding_status.value == "candidate"
        assert findings[0].confidence_level.value == "C0"


class TestCppHeaderFallback:
    def test_cpp_header_is_parsed_and_detected(
        self, project_service, scan_service, repos, cpp_header_project: Path
    ) -> None:
        project = project_service.add(cpp_header_project)
        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.COMPLETED
        assert run.summary["files_analyzed"] == 1
        assert run.summary["files_parsed"] == 1
        assert run.summary["files_parse_failed"] == 0
        findings = repos["findings"].for_scan(run.scan_id)
        assert [finding.rule_id for finding in findings] == ["crypto.api.c.openssl.digest"]


class TestRescans:
    def test_two_scans_keep_separate_findings(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        first = scan_service.run_sync(project.project_id)
        second = scan_service.run_sync(project.project_id)

        assert first.scan_id != second.scan_id
        assert repos["findings"].count_for_scan(first.scan_id) == 4
        assert repos["findings"].count_for_scan(second.scan_id) == 4
        # Finding ids are derived from the scan id, so a rescan never collides
        # with the previous run's rows.
        first_ids = {finding.finding_id for finding in repos["findings"].for_scan(first.scan_id)}
        second_ids = {finding.finding_id for finding in repos["findings"].for_scan(second.scan_id)}
        assert first_ids.isdisjoint(second_ids)


class TestDetectionDisabled:
    def test_service_without_a_registry_still_scans_files(
        self, repos, project_service, sample_tree
    ) -> None:
        """The minimal behaviour must still be reachable for callers that want it."""
        service = ScanService(repos["projects"], repos["scans"], version="0.1.0-test")
        project = project_service.add(sample_tree)

        run = service.run_sync(project.project_id)

        assert service.detection_enabled is False
        assert service.rules_evaluated == 0
        assert run.status is ScanStatus.COMPLETED
        assert "findings_total" not in run.summary
        assert run.rule_pack_versions == {}


class TestCrossProcessSafety:
    def test_cancelling_another_process_scan_is_a_conflict(
        self, project_service, scan_service, repos, monkeypatch, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        queued = scan_service.create(project.project_id)
        # A pid we do not own, reported as live. Faking liveness keeps the test
        # hermetic: spawning a real child would make the assertion depend on
        # process scheduling instead of on the guard under test.
        repos["scans"].set_worker_pid(queued.scan_id, os.getpid() + 1)
        monkeypatch.setattr(scans_module, "process_is_alive", lambda _pid: True)

        with pytest.raises(ConflictError, match="owned by running process"):
            scan_service.cancel(queued.scan_id)

    def test_cancelling_a_dead_processes_scan_succeeds(
        self, project_service, scan_service, repos, monkeypatch, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        queued = scan_service.create(project.project_id)
        repos["scans"].set_worker_pid(queued.scan_id, os.getpid() + 1)
        monkeypatch.setattr(scans_module, "process_is_alive", lambda _pid: False)

        cancelled = scan_service.cancel(queued.scan_id)

        assert cancelled.status is ScanStatus.CANCELLED
        assert any("cancelled before a worker" in error for error in cancelled.errors)

    def test_recovery_leaves_a_live_workers_scan_alone(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        queued = scan_service.create(project.project_id)
        # Our own pid is genuinely alive, so no monkeypatching is needed here.
        repos["scans"].set_worker_pid(queued.scan_id, os.getpid())

        recovered = scan_service.recover_interrupted()

        assert queued.scan_id not in recovered
        assert repos["scans"].get(queued.scan_id).status is ScanStatus.QUEUED

    def test_recovery_fails_an_orphan(
        self, project_service, scan_service, repos, crypto_project: Path
    ) -> None:
        project = project_service.add(crypto_project)
        queued = scan_service.create(project.project_id)

        recovered = scan_service.recover_interrupted()

        assert queued.scan_id in recovered
        assert repos["scans"].get(queued.scan_id).status is ScanStatus.FAILED
