"""End-to-end tests: real subprocesses, real HTTP, real files on disk.

These are the only tests that exercise the installed entry point the way a user
does - ``python -m cryptaloom ...`` - so they catch wiring failures that
in-process tests cannot: a broken console script, an argparse table that drifts
from the handlers, or a server that starts but never answers.

Nothing is mocked. The data directory is a temporary one, so the developer's own
database is never touched.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e


@dataclass(frozen=True, slots=True)
class CliResult:
    returncode: int
    stdout: str
    stderr: str


def _env(data_dir: Path, **overrides: str) -> dict[str, str]:
    environment = dict(os.environ)
    environment["CRYPTALOOM_DATA_DIR"] = str(data_dir)
    # Deliberately does NOT force PYTHONIOENCODING: the child must cope with
    # whatever code page the host gives it, exactly like a real user. Forcing
    # UTF-8 here once hid a UnicodeEncodeError that only appeared on Windows CI.
    environment.pop("PYTHONIOENCODING", None)
    # Keep subprocess output deterministic regardless of the host's proxy setup.
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        environment.pop(key, None)
    environment.update(overrides)
    return environment


def run_cli(data_dir: Path, *args: str, timeout: float = 120.0) -> CliResult:
    """Invoke ``python -m cryptaloom`` and capture its output."""
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", "cryptaloom", "--data-dir", str(data_dir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_env(data_dir),
        timeout=timeout,
        check=False,
    )
    return CliResult(completed.returncode, completed.stdout, completed.stderr)


def _scan_payload(result: CliResult) -> dict:
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _request(port: int, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """Minimal HTTP client that deliberately ignores proxy environment variables."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if payload else {}
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read().decode("utf-8")
        return response.status, json.loads(raw) if raw else {}
    finally:
        connection.close()


@pytest.fixture
def registered(data_dir, sample_tree) -> tuple[Path, dict]:
    """A project registered through the real CLI."""
    result = run_cli(data_dir, "project", "add", str(sample_tree), "--name", "sample", "--json")
    assert result.returncode == 0, result.stderr
    return data_dir, json.loads(result.stdout)


class TestVersionAndDoctor:
    def test_version_exits_zero(self, data_dir) -> None:
        result = run_cli(data_dir, "--version")
        assert result.returncode == 0
        assert result.stdout.startswith("cryptaloom ")

    def test_no_arguments_prints_help_and_exits_zero(self, data_dir) -> None:
        result = run_cli(data_dir)
        assert result.returncode == 0
        assert "usage: cryptaloom" in result.stdout

    def test_unknown_command_is_a_usage_error(self, data_dir) -> None:
        result = run_cli(data_dir, "frobnicate")
        assert result.returncode == 2
        assert "invalid choice" in result.stderr

    def test_doctor_reports_the_real_data_directory(self, data_dir) -> None:
        result = run_cli(data_dir, "doctor")
        assert result.returncode == 0, result.stderr
        assert str(data_dir) in result.stdout
        assert "schema" in result.stdout
        assert "no blocking problems detected" in result.stdout
        assert (data_dir / "cryptaloom.sqlite3").is_file()


class TestProjectCommands:
    def test_add_list_and_remove_round_trip(self, data_dir, sample_tree) -> None:
        added = run_cli(data_dir, "project", "add", str(sample_tree), "--json")
        assert added.returncode == 0, added.stderr
        project = json.loads(added.stdout)
        assert project["project_id"].startswith("prj_")
        assert project["name"] == sample_tree.name

        listed = run_cli(data_dir, "project", "list", "--json")
        assert listed.returncode == 0
        assert [item["project_id"] for item in json.loads(listed.stdout)] == [project["project_id"]]

        removed = run_cli(data_dir, "project", "remove", project["project_id"])
        assert removed.returncode == 0
        assert json.loads(run_cli(data_dir, "project", "list", "--json").stdout) == []

    def test_listing_an_empty_database_explains_the_next_step(self, data_dir) -> None:
        result = run_cli(data_dir, "project", "list")
        assert result.returncode == 0
        assert "no projects yet" in result.stdout

    def test_duplicate_path_conflicts_with_exit_code_4(self, registered, sample_tree) -> None:
        data_dir, _ = registered
        again = run_cli(data_dir, "project", "add", str(sample_tree))
        assert again.returncode == 4
        assert "already registered" in again.stderr

    def test_missing_path_is_reported_as_a_usage_error(self, data_dir, tmp_path) -> None:
        result = run_cli(data_dir, "project", "add", str(tmp_path / "nope"))
        assert result.returncode == 2
        assert "does not exist" in result.stderr

    def test_removing_an_unknown_project_exits_4(self, data_dir) -> None:
        result = run_cli(data_dir, "project", "remove", "prj_000000000000000000000000")
        assert result.returncode == 4


class TestScanAndReport:
    def test_scan_reports_real_coverage(self, registered) -> None:
        data_dir, project = registered

        result = run_cli(data_dir, "scan", project["project_id"], "--json", "--quiet")
        payload = _scan_payload(result)

        assert payload["status"] == "completed"
        assert payload["summary"]["files_scanned"] == 3
        assert payload["scope"]["languages"] == ["c", "python"]
        # Detection is wired in v0.2, so the block is available and measured.
        assert payload["assets"]["available"] is True
        assert payload["assets"]["measured"]["findings_total"] == 0
        assert payload["assets"]["note"]

    def test_report_reads_the_stored_scan(self, registered) -> None:
        data_dir, project = registered
        scan = _scan_payload(run_cli(data_dir, "scan", project["project_id"], "--json", "--quiet"))

        text = run_cli(data_dir, "report", scan["scan_id"])
        assert text.returncode == 0, text.stderr
        assert "detection:" in text.stdout
        assert "findings total  0" in text.stdout
        assert "命中来自静态分析" in text.stdout

        as_json = run_cli(data_dir, "report", scan["scan_id"], "--format", "json")
        assert json.loads(as_json.stdout)["scan_id"] == scan["scan_id"]

    def test_report_can_be_written_to_a_file(self, registered, tmp_path) -> None:
        data_dir, project = registered
        scan = _scan_payload(run_cli(data_dir, "scan", project["project_id"], "--json", "--quiet"))
        target = tmp_path / "out" / "report.json"
        target.parent.mkdir()

        result = run_cli(
            data_dir, "report", scan["scan_id"], "--format", "json", "--output", str(target)
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(target.read_text(encoding="utf-8"))["scan_id"] == scan["scan_id"]

    def test_scan_of_unknown_project_exits_4(self, data_dir) -> None:
        result = run_cli(data_dir, "scan", "prj_000000000000000000000000")
        assert result.returncode == 4
        assert "not found" in result.stderr

    def test_report_of_unknown_scan_exits_4(self, data_dir) -> None:
        result = run_cli(data_dir, "report", "scn_000000000000000000000000")
        assert result.returncode == 4


class TestDataCommands:
    def test_path_prints_both_locations(self, data_dir) -> None:
        result = run_cli(data_dir, "data", "path")
        assert result.returncode == 0
        assert str(data_dir) in result.stdout
        assert "cryptaloom.sqlite3" in result.stdout

    def test_clear_requires_confirmation(self, registered) -> None:
        data_dir, _ = registered
        refused = run_cli(data_dir, "data", "clear")
        assert refused.returncode == 2
        assert "refusing" in refused.stderr
        assert json.loads(run_cli(data_dir, "project", "list", "--json").stdout)

        cleared = run_cli(data_dir, "data", "clear", "--yes")
        assert cleared.returncode == 0, cleared.stderr
        assert json.loads(run_cli(data_dir, "project", "list", "--json").stdout) == []

    def test_clear_can_purge_the_file(self, registered) -> None:
        data_dir, _ = registered
        db_path = data_dir / "cryptaloom.sqlite3"
        assert db_path.is_file()

        result = run_cli(data_dir, "data", "clear", "--yes", "--purge-file")
        assert result.returncode == 0, result.stderr
        assert not db_path.exists()


@pytest.fixture
def served(registered, tmp_path) -> Iterator[tuple[int, Path, subprocess.Popen[str]]]:
    """Run ``cryptaloom serve`` and wait until the API answers."""
    data_dir, _ = registered
    port = _free_port()
    log = tmp_path / "serve.log"
    with log.open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable,
                "-m",
                "cryptaloom",
                "--data-dir",
                str(data_dir),
                "serve",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
            env=_env(data_dir),
        )
        try:
            _wait_for_health(port, process, log)
            yield port, data_dir, process
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                process.kill()
                process.wait(timeout=5)


def _wait_for_health(port: int, process: subprocess.Popen[str], log: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise AssertionError(f"serve exited early ({process.returncode}):\n{log.read_text()}")
        try:
            status, payload = _request(port, "GET", "/api/health")
        except OSError:
            time.sleep(0.1)
            continue
        if status == 200:
            assert payload["status"] == "ok"
            return
        time.sleep(0.1)
    raise AssertionError(f"serve did not become healthy within 30s:\n{log.read_text()}")


class TestOutputEncoding:
    """Non-ASCII output must survive a legacy console code page.

    The scan payload contains a Chinese asset-disclosure reason. On Windows a
    redirected stream is encoded with the ANSI code page, so printing it used to
    raise UnicodeEncodeError and kill the command - in the very workflow the
    docs recommend (`scan --json > scan.json`).
    """

    @pytest.mark.parametrize("code_page", ["cp1252", "cp936", "ascii"])
    def test_json_survives_a_legacy_code_page(self, registered, code_page: str) -> None:
        data_dir, project = registered
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable,
                "-m",
                "cryptaloom",
                "--data-dir",
                str(data_dir),
                "scan",
                project["project_id"],
                "--json",
                "--quiet",
            ],
            capture_output=True,
            env=_env(data_dir, PYTHONIOENCODING=code_page),
            timeout=120,
            check=False,
        )

        assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
        payload = json.loads(completed.stdout.decode("utf-8"))
        assert payload["status"] == "completed"
        # The Chinese note must round-trip intact, not be replaced or dropped.
        assert "密码资产" in payload["assets"]["note"]

    def test_redirected_report_stays_utf8(self, registered, tmp_path) -> None:
        data_dir, project = registered
        scan = _scan_payload(run_cli(data_dir, "scan", project["project_id"], "--json", "--quiet"))
        target = tmp_path / "report.json"

        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable,
                "-m",
                "cryptaloom",
                "--data-dir",
                str(data_dir),
                "report",
                scan["scan_id"],
                "--format",
                "json",
                "--output",
                str(target),
            ],
            capture_output=True,
            env=_env(data_dir, PYTHONIOENCODING="cp1252"),
            timeout=120,
            check=False,
        )

        assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
        written = json.loads(target.read_text(encoding="utf-8"))
        assert written["scan_id"] == scan["scan_id"]


class TestServe:
    def test_server_answers_health_and_serves_the_api(self, served) -> None:
        port, data_dir, _ = served

        status, payload = _request(port, "GET", "/api/health")
        assert status == 200
        assert payload["db_path"].endswith("cryptaloom.sqlite3")
        assert str(data_dir) in payload["data_dir"]

    def test_a_scan_started_over_http_reaches_a_terminal_state(self, served) -> None:
        port, _, _ = served
        # Reuse the project the fixture registered, so the scan is bounded.
        status, projects = _request(port, "GET", "/api/projects")
        assert status == 200
        assert len(projects) == 1
        project = projects[0]

        status, started = _request(port, "POST", f"/api/projects/{project['project_id']}/scans")
        assert status == 202, started

        deadline = time.monotonic() + 20
        run = started
        while time.monotonic() < deadline:
            _, run = _request(port, "GET", f"/api/scans/{started['scan_id']}")
            if run["status"] in {"completed", "partial", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert run["status"] in {"completed", "partial"}

    def test_shutdown_endpoint_stops_the_process(self, served) -> None:
        port, _, process = served
        status, payload = _request(port, "POST", "/api/admin/shutdown")
        assert status == 200
        assert payload["ok"] is True
        assert process.wait(timeout=20) == 0
