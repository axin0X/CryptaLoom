"""Persistent asset inventory derived from real scan findings."""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.core.enums import ReviewStatus, ScanStatus


def _project(root: Path) -> Path:
    root.mkdir()
    (root / "digest.py").write_text(
        "import hashlib\n\n"
        "def old(data):\n"
        "    return hashlib.md5(data).hexdigest()\n\n"
        "def current(data):\n"
        "    return hashlib.sha256(data).hexdigest()\n",
        encoding="utf-8",
    )
    return root


def test_rescans_deduplicate_assets_and_preserve_review(
    project_service,
    scan_service,
    asset_service,
    repos,
    tmp_path: Path,
) -> None:
    project = project_service.add(_project(tmp_path / "asset-app"))
    first = scan_service.run_sync(project.project_id)
    second = scan_service.run_sync(project.project_id)

    view = asset_service.query(project_id=project.project_id)
    assert view.total == 2
    assert view.matched == 2
    assert len(view.items) == 2
    assert first.summary["assets_total"] == 2
    assert second.summary["assets_total"] == 2
    assert all(asset.finding_count == 2 for asset in view.items)
    assert {asset.first_seen_scan_id for asset in view.items} == {first.scan_id}
    assert {asset.last_seen_scan_id for asset in view.items} == {second.scan_id}

    asset = next(item for item in view.items if item.algorithm_id == "md5")
    evidence = repos["findings"].for_asset(asset.asset_id)
    assert len(evidence) == 2
    assert {item.scan_id for item in evidence} == {first.scan_id, second.scan_id}

    asset_service.review([asset.asset_id], ReviewStatus.ACCEPTED)
    third = scan_service.run_sync(project.project_id)
    rebuilt = asset_service.get(asset.asset_id)
    assert rebuilt.review_status is ReviewStatus.ACCEPTED
    assert rebuilt.last_seen_scan_id == third.scan_id
    assert rebuilt.finding_count == 3


def test_asset_search_filter_sort_and_pagination(
    project_service,
    scan_service,
    asset_service,
    tmp_path: Path,
) -> None:
    project = project_service.add(_project(tmp_path / "query-app"))
    scan_service.run_sync(project.project_id)

    md5 = asset_service.query(project_id=project.project_id, query="md5")
    assert md5.matched == 1
    assert md5.items[0].algorithm_id == "md5"
    assert md5.total == 2

    by_usage = asset_service.query(project_id=project.project_id, usage="message_digest")
    assert by_usage.matched == 2

    descending = asset_service.query(project_id=project.project_id, sort="algorithm", order="desc")
    assert [item.algorithm_id for item in descending.items] == ["sha256", "md5"]

    page = asset_service.query(project_id=project.project_id, limit=1, offset=1)
    assert len(page.items) == 1
    assert page.matched == 2
    assert page.offset == 1

    summary = asset_service.summary(project.project_id)
    assert summary["total"] == 2
    assert summary["by_algorithm"] == {"md5": 1, "sha256": 1}
    assert summary["by_usage"] == {"message_digest": 2}


def test_finalisation_failure_marks_failed_and_preserves_assets(
    project_service,
    scan_service,
    asset_service,
    repos,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = project_service.add(_project(tmp_path / "finalise-failure"))
    first = scan_service.run_sync(project.project_id)
    before = asset_service.query(project_id=project.project_id)

    def explode(*_args: object, **_kwargs: object) -> int:
        raise RuntimeError("asset projection failed")

    monkeypatch.setattr(repos["assets"], "replace_project", explode)
    failed = scan_service.run_sync(project.project_id)

    assert failed.status is ScanStatus.FAILED
    persisted = repos["scans"].get(failed.scan_id)
    assert persisted.status is ScanStatus.FAILED
    assert persisted.finished_at is not None
    assert any("finalisation failed" in message for message in persisted.errors)
    assert "assets_total" not in persisted.summary
    after = asset_service.query(project_id=project.project_id)
    assert after.total == before.total == 2
    assert {asset.last_seen_scan_id for asset in after.items} == {first.scan_id}


def test_failed_scan_after_detection_does_not_replace_asset_baseline(
    project_service,
    scan_service,
    asset_service,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = project_service.add(_project(tmp_path / "failed-baseline"))
    first = scan_service.run_sync(project.project_id)
    before = asset_service.query(project_id=project.project_id)
    assert before.total == 2
    assert {asset.last_seen_scan_id for asset in before.items} == {first.scan_id}

    builder = scan_service._graph_builder
    assert builder is not None

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("graph projection failed")

    monkeypatch.setattr(builder, "build", explode)
    failed = scan_service.run_sync(project.project_id)

    assert failed.status is ScanStatus.FAILED
    assert "assets_total" not in failed.summary
    after = asset_service.query(project_id=project.project_id)
    assert after.total == before.total == 2
    assert {asset.last_seen_scan_id for asset in after.items} == {first.scan_id}
