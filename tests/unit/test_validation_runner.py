"""Bounded command execution: no shell, timeout, exit code, digest and redaction."""

from __future__ import annotations

import sys
from pathlib import Path

from cryptaloom.validation.adapters.runner import CommandRunner
from cryptaloom.validation.models import CommandOutcome


def test_command_runner_records_argv_digests_and_redacts_temp_and_secret(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    runner = CommandRunner(timeout_seconds=10)
    executed = runner.run(
        [
            sys.executable,
            "-c",
            "import sys; print(sys.argv[1]); print(sys.argv[2]); "
            "print('err:' + sys.argv[1] + ':' + sys.argv[2], file=sys.stderr)",
            str(workspace),
            "supersecret",
        ],
        purpose="runner contract",
        temp_dir=str(workspace),
        redact_values=("supersecret",),
    )
    assert executed.succeeded is True
    assert executed.record.exit_code == 0
    assert executed.record.expected_exit_code == 0
    assert executed.record.stdout_digest.startswith("sha256:")
    assert executed.record.stderr_digest.startswith("sha256:")
    assert executed.record.argv[3] == "<tmp>"
    assert executed.record.argv[4] == "<redacted>"
    assert "supersecret" not in " ".join(executed.record.argv)
    assert "supersecret" not in executed.record.stdout_summary
    assert "supersecret" not in executed.record.stderr_summary
    assert "<redacted>" in executed.record.stdout_summary
    assert "<redacted>" in executed.record.stderr_summary
    assert str(workspace) not in executed.record.stdout_summary
    assert str(workspace) not in executed.record.stderr_summary
    assert len(executed.record.stdout_summary) <= 500


def test_command_runner_records_timeout_without_inventing_exit_code() -> None:
    runner = CommandRunner(timeout_seconds=1)
    executed = runner.run(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        purpose="timeout",
        temp_dir=None,
    )
    assert executed.record.outcome is CommandOutcome.TIMEOUT
    assert executed.record.timed_out is True
    assert executed.record.exit_code is None


def test_command_runner_records_launch_failure() -> None:
    runner = CommandRunner(timeout_seconds=5)
    executed = runner.run(
        ["cryptaloom-validation-definitely-missing-binary"],
        purpose="missing executable",
        temp_dir=None,
    )
    assert executed.record.outcome is CommandOutcome.UNEXPECTED_FAILURE
    assert executed.record.exit_code is None
    assert executed.record.stderr_summary


def test_command_runner_marks_expected_failure_only_for_nonzero_exit() -> None:
    runner = CommandRunner(timeout_seconds=10)
    expected = runner.run(
        [sys.executable, "-c", "raise SystemExit(3)"],
        purpose="expected failure",
        expect_failure=True,
        temp_dir=None,
    )
    assert expected.record.outcome is CommandOutcome.EXPECTED_FAILURE
    assert expected.record.exit_code == 3
    unexpected = runner.run(
        [sys.executable, "-c", "raise SystemExit(0)"],
        purpose="expected but succeeded",
        expect_failure=True,
        temp_dir=None,
    )
    assert unexpected.record.outcome is CommandOutcome.UNEXPECTED_FAILURE
