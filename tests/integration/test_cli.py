"""CLI behaviour exercised in-process.

The E2E suite proves the installed entry point works as a subprocess; this suite
covers the command bodies themselves, including exit codes and output wording,
so a behaviour change fails in a second rather than after a process start-up.
"""

from __future__ import annotations

import io
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from cryptaloom import __version__
from cryptaloom.cli.main import (
    EXIT_FAILURE,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_SCAN_INCOMPLETE,
    EXIT_USAGE,
    _configure_output,
    main,
)

#: ``(exit code, stdout, stderr)`` for one CLI invocation.
type Outcome = tuple[int, str, str]
type Cli = Callable[..., Outcome]
GRAPH_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "dependency" / "project"
DEMO_ROOT = Path(__file__).resolve().parents[2] / "examples" / "demo-project"
MINIMAL_RULE_PACK = (
    Path(__file__).resolve().parents[2]
    / "rules"
    / "_examples"
    / "minimal-python-pack"
    / "rule-pack.yaml"
)


class _Runner:
    """Call the real ``main`` with a pinned data directory and captured output."""

    def __init__(self, data_dir, capsys: pytest.CaptureFixture[str]) -> None:
        self._data_dir = data_dir
        self._capsys = capsys

    def __call__(self, *args: str) -> Outcome:
        code = main(["--data-dir", str(self._data_dir), *args])
        captured = self._capsys.readouterr()
        return code, captured.out, captured.err


@pytest.fixture
def make_cli(capsys) -> Callable[..., _Runner]:
    """Build a runner for any data directory (used to simulate broken ones)."""

    def factory(data_dir) -> _Runner:
        return _Runner(data_dir, capsys)

    return factory


@pytest.fixture
def cli(make_cli, data_dir) -> _Runner:
    return make_cli(data_dir)


@pytest.fixture
def added(cli: _Runner, sample_tree) -> dict:
    """A project registered through the CLI, returned as the JSON payload."""
    code, out, _ = cli("project", "add", str(sample_tree), "--json")
    assert code == EXIT_OK, out
    return json.loads(out)


class TestEntryPoint:
    def test_version_flag_returns_zero(self, capsys) -> None:
        assert main(["--version"]) == EXIT_OK
        assert capsys.readouterr().out.strip() == f"cryptaloom {__version__}"

    def test_bare_invocation_prints_help(self, capsys) -> None:
        assert main([]) == EXIT_OK
        assert "usage: cryptaloom" in capsys.readouterr().out

    def test_unknown_command_returns_usage_error(self, capsys) -> None:
        assert main(["nope"]) == EXIT_USAGE
        assert "invalid choice" in capsys.readouterr().err


class TestDoctor:
    def test_reports_a_healthy_environment(self, cli, data_dir) -> None:
        code, out, _ = cli("doctor")
        assert code == EXIT_OK, out
        assert "no blocking problems detected" in out
        assert str(data_dir) in out
        assert "languages" in out
        assert "optional tools" in out
        assert "next: cryptaloom project add" in out
        assert (data_dir / "cryptaloom.sqlite3").is_file()

    def test_unusable_data_directory_is_reported_not_raised(self, make_cli, tmp_path) -> None:
        blocked = tmp_path / "blocked"
        blocked.write_text("not a directory", encoding="utf-8")

        code, out, _ = make_cli(blocked)("doctor")

        # Every section still reports; the command diagnoses instead of dying.
        assert code == EXIT_FAILURE
        assert "NOT writable" in out
        assert "database      ERROR" in out
        assert "excluded dirs" in out
        assert "problems:" in out


class TestDemoProject:
    def test_demo_matches_documented_baseline(self, cli, tmp_path) -> None:
        added = cli("project", "add", str(DEMO_ROOT), "--json")
        assert added[0] == EXIT_OK, added[2]
        project = json.loads(added[1])

        scanned = cli("scan", project["project_id"], "--json")
        assert scanned[0] == EXIT_OK, scanned[2]
        scan = json.loads(scanned[1])
        summary = scan["summary"]
        assert summary["files_scanned"] == 5
        assert summary["files_parsed"] == 5
        assert summary["findings_total"] == 27
        assert summary["findings_confirmed"] == 26
        assert summary["findings_candidate"] == 1
        assert summary["findings_unknown"] == 8
        assert summary["assets_total"] == 27

        report_path = tmp_path / "demo.json"
        reported = cli("report", scan["scan_id"], "--format", "json", "--output", str(report_path))
        assert reported[0] == EXIT_OK, reported[2]
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        items = payload["asset_inventory"]["items"]
        assert {item["algorithm_id"] for item in items} >= {
            "aes",
            "ec",
            "rsa",
            "sm2",
            "sm3",
            "sm4",
            "unknown",
        }
        assert {item["finding_status"] for item in items} >= {"confirmed_static", "candidate"}
        assert any(
            location["path"].endswith("candidate.cpp")
            for item in items
            for location in item["source_locations"]
        )
        assert not any(
            location["path"].endswith("negative.py")
            for item in items
            for location in item["source_locations"]
        )


class TestRulesValidate:
    def test_builtin_packs_validate(self, cli) -> None:
        code, out, err = cli("rules", "validate")
        assert code == EXIT_OK, err
        assert "validated 30 rule packs" in out
        assert "443 rules" in out

    def test_minimal_template_and_fixtures_validate(self, cli) -> None:
        code, out, err = cli(
            "rules",
            "validate",
            str(MINIMAL_RULE_PACK),
            "--fixtures-root",
            str(MINIMAL_RULE_PACK.parents[3]),
        )
        assert code == EXIT_OK, err
        assert "validated 1 rule packs" in out
        assert "example.python.hashlib_sha256" in out

    def test_missing_boundary_is_rejected(self, cli, tmp_path) -> None:
        payload = yaml.safe_load(MINIMAL_RULE_PACK.read_text(encoding="utf-8"))
        payload["rule_pack_id"] = "example.invalid.no_boundary"
        payload["rules"][0]["rule_id"] = "example.invalid.no_boundary.rule"
        del payload["rules"][0]["tests"]["boundary"]
        pack_path = tmp_path / "invalid.yaml"
        pack_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")

        code, _, err = cli("rules", "validate", str(pack_path))
        assert code == EXIT_USAGE
        assert "boundary" in err

    def test_declared_fixture_missing_under_root_is_rejected(self, cli, tmp_path) -> None:
        code, _, err = cli(
            "rules",
            "validate",
            str(MINIMAL_RULE_PACK),
            "--fixtures-root",
            str(tmp_path),
        )
        assert code == EXIT_USAGE
        assert "positive fixture not found" in err
        assert "negative fixture not found" in err
        assert "boundary fixture not found" in err

    def test_duplicate_rule_id_across_packs_is_rejected(self, cli, tmp_path) -> None:
        base = yaml.safe_load(MINIMAL_RULE_PACK.read_text(encoding="utf-8"))
        rule_id = "example.duplicate.shared_rule"
        for index, pack_id in enumerate(("example.duplicate.one", "example.duplicate.two")):
            payload = dict(base)
            payload["rule_pack_id"] = pack_id
            payload["rules"] = [dict(base["rules"][0])]
            payload["rules"][0]["rule_id"] = rule_id
            (tmp_path / f"pack-{index}.yaml").write_text(
                yaml.safe_dump(payload, sort_keys=False), encoding="utf-8"
            )

        code, _, err = cli("rules", "validate", str(tmp_path))
        assert code == EXIT_USAGE
        assert "defined in both" in err


class TestProjectCommands:
    def test_add_prints_a_human_summary(self, cli, sample_tree) -> None:
        code, out, _ = cli("project", "add", str(sample_tree))
        assert code == EXIT_OK
        assert "project added" in out
        assert "root" in out
        assert "(defaults only)" in out

    def test_add_accepts_extra_exclusions(self, cli, sample_tree) -> None:
        code, out, _ = cli("project", "add", str(sample_tree), "--exclude", "vendor")
        assert code == EXIT_OK
        assert "vendor" in out

    def test_list_without_projects_suggests_the_next_step(self, cli) -> None:
        code, out, _ = cli("project", "list")
        assert code == EXIT_OK
        assert "no projects yet" in out

    def test_list_shows_each_project(self, cli, added) -> None:
        code, out, _ = cli("project", "list")
        assert code == EXIT_OK
        assert added["project_id"] in out
        assert added["root_path"] in out

    def test_duplicate_add_is_a_conflict(self, cli, added, sample_tree) -> None:
        code, _, err = cli("project", "add", str(sample_tree))
        assert code == EXIT_NOT_FOUND
        assert "already registered" in err

    def test_add_of_a_file_is_a_usage_error(self, cli, sample_tree) -> None:
        code, _, err = cli("project", "add", str(sample_tree / "requirements.txt"))
        assert code == EXIT_USAGE
        assert "not a directory" in err

    def test_remove_unknown_project_is_a_not_found(self, cli) -> None:
        code, _, err = cli("project", "remove", "prj_000000000000000000000000")
        assert code == EXIT_NOT_FOUND
        assert "not found" in err


class TestScanAndReport:
    def test_scan_prints_detection_summary(self, cli, added) -> None:
        code, out, _ = cli("scan", added["project_id"], "--quiet")

        assert code == EXIT_OK, out
        assert "status=completed" in out
        assert "files scanned  3" in out
        assert "languages      c, python" in out
        # Two of the three scanned entries are source files; requirements.txt is
        # a manifest, so "scanned" (3) and "analysed" (2) legitimately differ.
        assert "files analysed 2" in out
        assert "findings       0 confirmed, 0 candidate" in out
        assert "assets" not in out

    def test_scan_json_reports_findings_as_measured(self, cli, added) -> None:
        code, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        payload = json.loads(out)

        assert code == EXIT_OK
        assets = payload["assets"]
        assert assets["available"] is True
        assert assets["measured"]["findings_total"] == 0
        assert assets["note"]
        assert payload["rule_pack_versions"]
        assert payload["scope"]["file_count"] == 3
        assert payload["summary"]["bytes_scanned"] == payload["scope"]["total_bytes"]

    def test_partial_scan_exits_with_a_distinct_code(self, cli, tmp_path) -> None:
        """A truncated traversal is not success and must not look like it."""
        root = tmp_path / "deep"
        nested = root
        for _ in range(70):  # deeper than the default max_depth of 64
            nested = nested / "d"
        nested.mkdir(parents=True)
        (nested / "x.py").write_text("x", encoding="utf-8")

        _, out, _ = cli("project", "add", str(root), "--json")
        project = json.loads(out)

        code, out, _ = cli("scan", project["project_id"], "--quiet")

        assert code == EXIT_SCAN_INCOMPLETE
        assert "status=partial" in out
        assert "warnings:" in out

    def test_report_renders_text_and_json(self, cli, added) -> None:
        _, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        scan_id = json.loads(out)["scan_id"]

        code, text, _ = cli("report", scan_id)
        assert code == EXIT_OK
        assert "CryptaLoom coverage report" in text
        assert "detection:" in text
        assert "findings total  0" in text
        assert "检测命中与去重资产分开统计" in text

        code, raw, _ = cli("report", scan_id, "--format", "json")
        assert code == EXIT_OK
        assert json.loads(raw)["scan_id"] == scan_id

    def test_report_can_be_written_to_disk(self, cli, added, tmp_path) -> None:
        _, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        scan_id = json.loads(out)["scan_id"]
        target = tmp_path / "report.json"

        code, out, _ = cli("report", scan_id, "--format", "json", "--output", str(target))

        assert code == EXIT_OK
        assert "report written to" in out
        assert json.loads(target.read_text(encoding="utf-8"))["scan_id"] == scan_id

    def test_json_report_limit_is_effective_and_disclosed(self, cli, tmp_path) -> None:
        root = tmp_path / "limited-report"
        root.mkdir()
        (root / "hash.py").write_text(
            'import hashlib\nhashlib.sha256(b"a")\nhashlib.sha256(b"b")\n',
            encoding="utf-8",
        )
        _, project_out, _ = cli("project", "add", str(root), "--json")
        project = json.loads(project_out)
        _, scan_out, _ = cli("scan", project["project_id"], "--json", "--quiet")
        scan_id = json.loads(scan_out)["scan_id"]

        code, raw, _ = cli("report", scan_id, "--format", "json", "--limit", "1")

        assert code == EXIT_OK
        report = json.loads(raw)
        assert report["coverage"]["findings_total"] == 2
        assert report["coverage"]["findings_exported"] == 1
        assert report["coverage"]["findings_truncated"] is True
        assert len(report["findings"]) == 1

    def test_text_report_does_not_truncate_when_limit_equals_total(self, cli, tmp_path) -> None:
        root = tmp_path / "exact-text-limit"
        root.mkdir()
        (root / "hash.py").write_text(
            'import hashlib\nhashlib.sha256(b"a")\nhashlib.sha256(b"b")\n',
            encoding="utf-8",
        )
        _, project_out, _ = cli("project", "add", str(root), "--json")
        project = json.loads(project_out)
        _, scan_out, _ = cli("scan", project["project_id"], "--json", "--quiet")
        scan_id = json.loads(scan_out)["scan_id"]

        code, text, _ = cli("report", scan_id, "--limit", "2")

        assert code == EXIT_OK
        assert "truncated at" not in text

    def test_report_can_export_html(self, cli, added, tmp_path) -> None:
        _, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        scan_id = json.loads(out)["scan_id"]
        target = tmp_path / "report.html"

        code, out, _ = cli("report", scan_id, "--format", "html", "--output", str(target))

        assert code == EXIT_OK
        assert "report written to" in out
        html = target.read_text(encoding="utf-8")
        assert "CryptaLoom 密码资产报告" in html
        assert "资产清单" in html
        assert "PQC" in html

    def test_report_can_export_sarif(self, cli, added, tmp_path) -> None:
        _, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        scan_id = json.loads(out)["scan_id"]
        target = tmp_path / "report.sarif"

        code, out, _ = cli("report", scan_id, "--format", "sarif", "--output", str(target))

        assert code == EXIT_OK
        assert "report written to" in out
        sarif = json.loads(target.read_text(encoding="utf-8"))
        assert sarif["version"] == "2.1.0"
        assert sarif["runs"][0]["properties"]["scan_id"] == scan_id

    def test_unknown_scan_is_a_not_found(self, cli) -> None:
        code, _, err = cli("report", "scn_000000000000000000000000")
        assert code == EXIT_NOT_FOUND
        assert "not found" in err

    def test_failed_scan_prints_its_errors(self, cli, tmp_path) -> None:
        root = tmp_path / "gone"
        root.mkdir()
        _, out, _ = cli("project", "add", str(root), "--json")
        project = json.loads(out)
        root.rmdir()

        code, out, _ = cli("scan", project["project_id"], "--quiet")

        assert code == EXIT_SCAN_INCOMPLETE
        assert "status=failed" in out
        assert "errors:" in out


class TestDataCommands:
    def test_path_prints_both_locations(self, cli, data_dir) -> None:
        code, out, _ = cli("data", "path")
        assert code == EXIT_OK
        assert str(data_dir) in out
        assert "cryptaloom.sqlite3" in out

    def test_clear_refuses_without_confirmation(self, cli, added) -> None:
        code, _, err = cli("data", "clear")
        assert code == EXIT_USAGE
        assert "refusing" in err
        # Nothing was destroyed.
        assert json.loads(cli("project", "list", "--json")[1])

    def test_clear_with_confirmation_empties_the_database(self, cli, added) -> None:
        code, out, _ = cli("data", "clear", "--yes")
        assert code == EXIT_OK
        assert "deleted projects, scans and settings" in out
        assert json.loads(cli("project", "list", "--json")[1]) == []

    def test_clear_can_purge_the_file(self, cli, added, data_dir) -> None:
        code, out, _ = cli("data", "clear", "--yes", "--purge-file")
        assert code == EXIT_OK
        assert "removed database file" in out
        assert not (data_dir / "cryptaloom.sqlite3").exists()

    def test_backup_and_restore_round_trip_with_safety_copy(self, cli, added, tmp_path) -> None:
        backup = tmp_path / "manual-backup.db"
        code, out, _ = cli("data", "backup", "--output", str(backup))
        assert code == EXIT_OK
        assert "backup written to" in out
        assert backup.is_file()

        assert cli("data", "clear", "--yes")[0] == EXIT_OK
        assert json.loads(cli("project", "list", "--json")[1]) == []

        code, _, err = cli("data", "restore", str(backup))
        assert code == EXIT_USAGE
        assert "refusing" in err

        code, out, _ = cli("data", "restore", str(backup), "--yes")
        assert code == EXIT_OK
        assert "previous database backed up to" in out
        assert "restored database from" in out
        projects = json.loads(cli("project", "list", "--json")[1])
        assert [item["project_id"] for item in projects] == [added["project_id"]]

    def test_restore_missing_backup_is_not_found(self, cli, tmp_path) -> None:
        code, _, err = cli("data", "restore", str(tmp_path / "missing.db"), "--yes")
        assert code == EXIT_NOT_FOUND
        assert "backup file not found" in err

    def test_clear_and_restore_refuse_a_live_scan(self, cli, added, data_dir, tmp_path) -> None:
        import os
        from datetime import UTC, datetime

        from cryptaloom.core.config import AppPaths
        from cryptaloom.core.enums import ScanStatus
        from cryptaloom.core.models import ScanRun
        from cryptaloom.storage.db import Database
        from cryptaloom.storage.repositories import ScanRepository

        backup = tmp_path / "guard-backup.db"
        assert cli("data", "backup", "--output", str(backup))[0] == EXIT_OK

        scans = ScanRepository(Database.for_paths(AppPaths.resolve(data_dir)))
        run = ScanRun(
            scan_id="scn_555555555555555555555555",
            project_id=added["project_id"],
            status="running",
            started_at=datetime.now(UTC),
            scanner_version="0.1.0-test",
            worker_pid=os.getpid(),
        )
        scans.create(run)

        code, _, err = cli("data", "clear", "--yes")
        assert code == EXIT_FAILURE
        assert "queued or running" in err
        code, _, err = cli("data", "restore", str(backup), "--yes")
        assert code == EXIT_FAILURE
        assert "queued or running" in err
        # Nothing was destroyed while the scan was live.
        assert json.loads(cli("project", "list", "--json")[1])

        run.finished_at = datetime.now(UTC)
        run.status = ScanStatus.CANCELLED
        scans.update(run)
        assert cli("data", "clear", "--yes")[0] == EXIT_OK

    def test_clear_recovers_a_zombie_running_row_first(self, cli, added, data_dir) -> None:
        from datetime import UTC, datetime

        from cryptaloom.core.config import AppPaths
        from cryptaloom.core.models import ScanRun
        from cryptaloom.storage.db import Database
        from cryptaloom.storage.repositories import ScanRepository

        scans = ScanRepository(Database.for_paths(AppPaths.resolve(data_dir)))
        scans.create(
            ScanRun(
                scan_id="scn_666666666666666666666666",
                project_id=added["project_id"],
                status="running",
                started_at=datetime.now(UTC),
                scanner_version="0.1.0-test",
                worker_pid=None,
            )
        )
        # A crashed worker must not block maintenance forever: recovery fails
        # the orphaned row, then the clear proceeds.
        code, out, _ = cli("data", "clear", "--yes")
        assert code == EXIT_OK
        assert "deleted projects, scans and settings" in out


class TestOutputEncoding:
    def test_a_legacy_code_page_stream_is_switched_to_utf8(self, monkeypatch) -> None:
        """The command must not die on a non-UTF-8 console (Windows cp1252/cp936)."""
        buffer = io.BytesIO()
        stdout = io.TextIOWrapper(buffer, encoding="cp1252")
        monkeypatch.setattr(sys, "stdout", stdout)
        monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))

        _configure_output()

        assert stdout.encoding.replace("-", "").lower() == "utf8"
        stdout.write("密码资产")
        stdout.flush()
        assert buffer.getvalue() == "密码资产".encode()

    def test_a_utf8_stream_is_left_alone(self, monkeypatch) -> None:
        stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        monkeypatch.setattr(sys, "stdout", stream)
        monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding="utf-8"))

        _configure_output()  # must be a no-op, not an exception

        assert stream.encoding.replace("-", "").lower() == "utf8"


class TestGraphCommand:
    def test_graph_show_reports_counts_and_edges(self, cli, added) -> None:
        cli("scan", added["project_id"], "--quiet")
        code, out, _ = cli("graph", "show", added["project_id"])
        assert code == EXIT_OK
        assert "graph prj_" in out
        assert "nodes" in out
        assert "edges" in out
        assert "relation  depends_on" in out

        code, raw, _ = cli("graph", "show", added["project_id"], "--json")
        payload = json.loads(raw)
        assert code == EXIT_OK
        assert payload["built_from_scan"].startswith("scn_")
        assert payload["counts"]["nodes"] > 0
        assert payload["counts"]["edges"] > 0
        assert any(node["kind"] == "package" for node in payload["nodes"])

    def test_graph_impact_reports_directed_callees(self, cli, tmp_path) -> None:
        (tmp_path / "app.py").write_text(
            "import hashlib\n"
            "def hash_it(data, algorithm):\n"
            "    return hashlib.new(algorithm, data)\n"
            "def caller(data):\n"
            "    return hash_it(data, 'md5')\n",
            encoding="utf-8",
        )
        _, raw, _ = cli("project", "add", str(tmp_path), "--json")
        project_id = json.loads(raw)["project_id"]
        cli("scan", project_id, "--quiet")
        _, raw, _ = cli(
            "graph", "show", project_id, "--json", "--kind", "function", "--nodes", "50"
        )
        graph = json.loads(raw)
        caller = next(node for node in graph["nodes"] if node["label"].endswith(".caller"))

        code, out, _ = cli(
            "graph", "impact", project_id, caller["node_id"], "--direction", "callees"
        )
        assert code == EXIT_OK
        assert "impact" in out
        assert "calls_function" in out

        code, raw, _ = cli(
            "graph",
            "impact",
            project_id,
            caller["node_id"],
            "--direction",
            "callees",
            "--json",
        )
        assert code == EXIT_OK
        payload = json.loads(raw)
        assert payload["direction"] == "callees"
        assert any(node["label"].endswith(".hash_it") for node in payload["nodes"])

        code, _, err = cli("graph", "impact", project_id, "nod_missing")
        assert code == EXIT_NOT_FOUND
        assert "does not exist" in err

    def test_graph_trace_reaches_source_and_library_from_algorithm(self, cli) -> None:
        _, raw, _ = cli("project", "add", str(GRAPH_FIXTURES), "--json")
        project_id = json.loads(raw)["project_id"]
        cli("scan", project_id, "--quiet")
        _, raw, _ = cli("graph", "show", project_id, "--json")
        graph = json.loads(raw)
        algorithm = next(node for node in graph["nodes"] if node["kind"] == "algorithm")

        code, out, _ = cli(
            "graph",
            "trace",
            project_id,
            algorithm["node_id"],
            "--depth",
            "3",
        )
        assert code == EXIT_OK
        assert f"focus       {algorithm['node_id']}" in out
        assert "algorithm" in out
        assert "source_file" in out
        assert "library" in out

        code, raw, _ = cli(
            "graph",
            "trace",
            project_id,
            algorithm["node_id"],
            "--depth",
            "3",
            "--json",
        )
        assert code == EXIT_OK
        payload = json.loads(raw)
        assert payload["focus_node_id"] == algorithm["node_id"]
        assert payload["depth"] == 3
        assert {"algorithm", "api", "source_file", "library"} <= {
            node["kind"] for node in payload["nodes"]
        }

        code, _, err = cli("graph", "trace", project_id, "nod_missing")
        assert code == EXIT_NOT_FOUND
        assert "does not exist" in err

    def test_graph_show_is_project_scoped_and_filterable(self, cli, added) -> None:
        _, out, _ = cli("scan", added["project_id"], "--json", "--quiet")
        scan_id = json.loads(out)["scan_id"]
        code, raw, _ = cli(
            "graph", "show", added["project_id"], "--json", "--kind", "package", "--edges", "5"
        )
        assert code == EXIT_OK
        payload = json.loads(raw)
        assert payload["built_from_scan"] == scan_id
        assert all(node["kind"] == "package" for node in payload["nodes"])
        assert len(payload["edges"]) <= 5


class TestServe:
    def test_serve_prints_endpoints_and_hands_off_to_uvicorn(
        self, cli, data_dir, monkeypatch
    ) -> None:
        """The banner is the user's only map of what just started."""
        import uvicorn

        started: dict[str, object] = {}

        def fake_run(self) -> None:
            started["host"] = self.config.host
            started["port"] = self.config.port
            started["has_app"] = self.config.app is not None

        monkeypatch.setattr(uvicorn.Server, "run", fake_run)

        code, out, _ = cli("serve", "--port", "8799")

        assert code == EXIT_OK
        assert "http://127.0.0.1:8799/api/health" in out
        assert "press Ctrl+C to stop" in out
        assert str(data_dir) in out
        assert started == {"host": "127.0.0.1", "port": 8799, "has_app": True}

    def test_non_loopback_host_is_refused(self, cli, monkeypatch) -> None:
        import uvicorn

        started: list[object] = []
        monkeypatch.setattr(uvicorn.Server, "run", lambda self: started.append(self))

        # Binding to all interfaces is exactly the case under test.
        code, _out, err = cli("serve", "--host", "0.0.0.0", "--no-ui")  # noqa: S104

        assert code == EXIT_USAGE
        assert "refusing --host 0.0.0.0" in err
        assert "no authentication" in err
        assert "127.0.0.0/8" in err
        assert started == []


class TestRulesCommand:
    """``rules list`` is the user's only view of what the scanner knows."""

    def test_list_prints_every_pack(self, cli) -> None:
        code, out, _ = cli("rules", "list")

        assert code == EXIT_OK
        assert "rule packs: 30" in out
        assert "rules: 443 (enabled 443)" in out
        assert "symbols: 590" in out
        assert "api_detection 362   algorithms 51   libraries 30" in out
        assert "crypto.api.java.jca" in out
        assert "crypto.api.java.provider_bc" in out
        assert "crypto.api.c.gmssl" in out
        assert "crypto.api.c.mbedtls" in out
        assert "crypto.api.c.libsodium" in out
        assert "crypto.api.c.wolfssl" in out
        assert "crypto.api.python.pynacl" in out
        assert "crypto.api.python.stdlib" in out
        assert "crypto.algorithms" in out
        assert "crypto.libraries" in out

    def test_json_output_is_complete_enough_to_audit(self, cli) -> None:
        code, out, _ = cli("rules", "list", "--json")
        payload = json.loads(out)

        assert code == EXIT_OK
        assert payload["stats"]["rules"] == len(payload["items"])
        assert payload["stats"]["symbols"] == sum(len(item["symbols"]) for item in payload["items"])
        by_type: dict[str, list[dict[str, object]]] = {}
        for item in payload["items"]:
            by_type.setdefault(str(item["rule_type"]), []).append(item)
        assert set(by_type) == {"api_detection", "algorithm_registry", "library"}
        assert len(by_type["algorithm_registry"]) == payload["stats"]["algorithm_registry_rules"]
        assert len(by_type["library"]) == payload["stats"]["library_rules"]

        # Registry entries are facts, not matchers: they carry entries instead
        # of fixtures and must not pretend to have a detection contract.
        for item in by_type["algorithm_registry"]:
            assert item["algorithm_entry"]
            assert item["symbols"] == []
        for item in by_type["library"]:
            assert item["library_entry"]
            assert item["symbols"] == []

        for item in by_type["api_detection"]:
            assert item["match_kind"] in {
                "qualified_call",
                "call",
                "type_reference",
                "java_method",
            }
            # Every detection rule must show its evidence, not just claim it.
            assert item["tests"]["positive"]
            assert item["tests"]["negative"]
            assert item["tests"]["boundary"]
            assert item["limitations"]

    def test_verbose_lists_symbols_and_fixtures(self, cli) -> None:
        code, out, _ = cli("rules", "list", "--verbose")

        assert code == EXIT_OK
        assert "match_kind: qualified_call" in out
        assert "match_kind: call" in out
        assert "symbols: hashlib.md5" in out
        assert "positive: tests/fixtures/detection/python/stdlib_positive.py" in out
        # A rule with several boundary fixtures prints them on one joined line.
        assert "tests/fixtures/detection/python/stdlib_syntax_error.py" in out
