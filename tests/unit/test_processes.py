"""PID liveness: the signal crash recovery uses to tell orphan from owner.

The three "not alive" cases (no pid, non-positive pid, our own pid) are cheap
and deterministic. The interesting one is a pid that belonged to a process which
has really exited: that is the only way to exercise the platform branch, so it
spawns a short-lived child instead of faking the answer.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from cryptaloom.core.processes import process_is_alive


class TestUnusablePids:
    def test_none_is_not_alive(self) -> None:
        assert process_is_alive(None) is False

    @pytest.mark.parametrize("pid", [0, -1, -9999])
    def test_non_positive_pids_are_not_alive(self, pid: int) -> None:
        assert process_is_alive(pid) is False


class TestRealProcesses:
    def test_our_own_pid_is_alive(self) -> None:
        assert process_is_alive(os.getpid()) is True

    def test_an_exited_child_is_not_alive(self) -> None:
        child = subprocess.Popen(
            [sys.executable, "-c", "pass"],
        )
        pid = child.pid
        assert child.wait(timeout=30) == 0

        assert process_is_alive(pid) is False

    def test_a_running_child_is_alive(self) -> None:
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
        )
        try:
            assert process_is_alive(proc.pid) is True
        finally:
            proc.kill()
            proc.wait(timeout=10)
