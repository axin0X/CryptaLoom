"""Scan lifecycle: real traversal, persistence, cancellation, recovery."""

from __future__ import annotations

import threading
import time

import pytest

from cryptaloom.core.enums import ScanStatus
from cryptaloom.core.errors import ConflictError, NotFoundError
from cryptaloom.core.models import ScanConfig


def _wait_for_terminal(service, scan_id: str, timeout: float = 10.0):  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = service.get(scan_id)
        if run.status.is_terminal:
            return run
        time.sleep(0.02)
    raise AssertionError(f"scan {scan_id} did not finish within {timeout}s")


class TestRunSync:
    def test_completed_scan_persists_real_counts(
        self, project_service, scan_service, repos, sample_tree
    ) -> None:
        project = project_service.add(sample_tree, name="sample")
        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.COMPLETED
        assert run.scope is not None
        assert run.scope.file_count == 3
        assert run.scope.total_bytes == run.summary["bytes_scanned"]
        assert run.scope.languages == ("c", "python")
        assert run.errors == ()

        counts = repos["scans"].entry_counts(run.scan_id)
        assert counts["source"] == 2
        assert counts["manifest"] == 1
        assert counts["excluded_dir"] == 2

    def test_run_updates_project_timestamp(
        self, project_service, scan_service, repos, sample_tree
    ) -> None:
        project = project_service.add(sample_tree)
        before = repos["projects"].get(project.project_id).updated_at
        time.sleep(0.01)
        scan_service.run_sync(project.project_id)
        assert repos["projects"].get(project.project_id).updated_at > before

    def test_missing_root_fails_with_explicit_error(
        self, project_service, scan_service, tmp_path
    ) -> None:
        target = tmp_path / "gone"
        target.mkdir()
        project = project_service.add(target)
        target.rmdir()

        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.FAILED
        assert run.finished_at is not None
        assert any("does not exist" in message for message in run.errors)

    def test_failure_before_finalise_checkpoint_marks_failed(
        self, project_service, scan_service, sample_tree, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project = project_service.add(sample_tree, name="finalise-abort")

        def abort(*args: object, **kwargs: object) -> None:
            raise RuntimeError("checkpoint unavailable")

        monkeypatch.setattr(scan_service, "_finalise", abort)

        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.FAILED
        assert run.finished_at is not None
        assert any("finalisation aborted: RuntimeError" in message for message in run.errors)

    def test_truncated_scope_is_partial_not_completed(
        self, project_service, scan_service, tmp_path
    ) -> None:
        root = tmp_path / "deep"
        (root / "a" / "b").mkdir(parents=True)
        (root / "a" / "b" / "x.py").write_text("x", encoding="utf-8")
        project = project_service.add(root, scan_config=ScanConfig(max_depth=1))

        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.PARTIAL
        assert run.scope is not None
        assert run.scope.truncated is True
        assert run.warnings

    def test_cancelled_scan_is_recorded_as_cancelled(
        self, project_service, scan_service, sample_tree
    ) -> None:
        project = project_service.add(sample_tree)
        event = threading.Event()
        event.set()

        run = scan_service.run_sync(project.project_id, cancel_event=event)

        assert run.status is ScanStatus.CANCELLED
        assert any("cancelled" in message for message in run.errors)

    def test_unknown_project_raises(self, scan_service) -> None:
        with pytest.raises(NotFoundError):
            scan_service.run_sync("prj_000000000000000000000000")

    def test_unexpected_exception_is_failed_not_completed(
        self,
        project_service,
        scan_service,
        sample_tree,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import cryptaloom.services.scans as scan_module

        def explode(*_args: object, **_kwargs: object) -> None:
            raise ValueError("synthetic analysis failure")

        monkeypatch.setattr(scan_module, "discover", explode)
        project = project_service.add(sample_tree)

        run = scan_service.run_sync(project.project_id)

        assert run.status is ScanStatus.FAILED
        assert run.finished_at is not None
        assert any(
            "unexpected ValueError: synthetic analysis failure" in message for message in run.errors
        )

    def test_progress_callback_is_invoked(self, project_service, scan_service, sample_tree) -> None:
        project = project_service.add(sample_tree)
        seen: list[int] = []
        scan_service.run_sync(project.project_id, on_progress=seen.append)
        assert seen


class TestBackgroundLifecycle:
    def test_start_runs_to_terminal_state(
        self, project_service, scan_service, sample_tree, repos
    ) -> None:
        project = project_service.add(sample_tree)
        created = scan_service.start(project.project_id)
        assert created.status is ScanStatus.QUEUED

        finished = _wait_for_terminal(scan_service, created.scan_id)
        assert finished.status in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}
        assert repos["scans"].entry_counts(created.scan_id)["source"] == 2

    def test_background_thread_supports_a_process_pool(
        self, project_service, scan_service, sample_tree, repos
    ) -> None:
        """A daemon thread may create a spawn pool; Windows must not deadlock."""
        project = project_service.add(sample_tree, scan_config=ScanConfig(workers=2))
        created = scan_service.start(project.project_id)

        finished = _wait_for_terminal(scan_service, created.scan_id, timeout=30.0)
        assert finished.status in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}
        assert repos["scans"].entry_counts(created.scan_id)["source"] == 2

    def test_cancel_of_finished_scan_is_a_conflict(
        self, project_service, scan_service, sample_tree
    ) -> None:
        project = project_service.add(sample_tree)
        run = scan_service.run_sync(project.project_id)
        with pytest.raises(ConflictError, match="already finished"):
            scan_service.cancel(run.scan_id)

    def test_cancel_without_a_worker_marks_the_run_cancelled(
        self, project_service, scan_service, sample_tree
    ) -> None:
        project = project_service.add(sample_tree)
        created = scan_service.create(project.project_id)  # queued, no thread

        cancelled = scan_service.cancel(created.scan_id)

        assert cancelled.status is ScanStatus.CANCELLED
        assert cancelled.finished_at is not None
        assert any("cancelled before a worker" in message for message in cancelled.errors)


class TestRecovery:
    def test_interrupted_runs_are_failed_on_restart(
        self, project_service, scan_service, repos, sample_tree
    ) -> None:
        project = project_service.add(sample_tree)
        queued = scan_service.create(project.project_id)

        recovered = scan_service.recover_interrupted()

        assert queued.scan_id in recovered
        run = repos["scans"].get(queued.scan_id)
        assert run.status is ScanStatus.FAILED
        assert any("interrupted" in message for message in run.errors)

    def test_recovery_is_idempotent(self, project_service, scan_service, sample_tree) -> None:
        project = project_service.add(sample_tree)
        scan_service.create(project.project_id)
        scan_service.recover_interrupted()
        assert scan_service.recover_interrupted() == []
