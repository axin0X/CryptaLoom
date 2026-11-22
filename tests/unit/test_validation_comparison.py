"""Before/after scan comparison: five categories and conservative fallbacks."""

from __future__ import annotations

from datetime import UTC, datetime

from cryptaloom.core.enums import (
    ConfidenceLevel,
    FindingStatus,
    ScanStatus,
    UsageType,
)
from cryptaloom.core.models import CryptoAsset, ScanRun, SourceLocation
from cryptaloom.validation.comparison import ScanComparisonEngine

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def _asset(asset_id: str, algorithm: str, usage: UsageType, path: str) -> CryptoAsset:
    return CryptoAsset(
        asset_id=asset_id,
        algorithm_id=algorithm,
        usage_type=usage,
        source_locations=(SourceLocation(path=path, line_start=1),),
        confidence_level=ConfidenceLevel.C3,
        finding_status=FindingStatus.CONFIRMED_STATIC,
    )


def _scan(scan_id: str, status: ScanStatus) -> ScanRun:
    return ScanRun(
        scan_id=scan_id,
        project_id="prj_test",
        status=status,
        started_at=NOW,
        finished_at=NOW,
        scanner_version="test",
    )


def test_classifies_migrated_remaining_removed_and_new() -> None:
    before = [
        _asset("a_rsa", "rsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py"),
        _asset("a_ecdsa", "ecdsa", UsageType.DIGITAL_SIGNATURE, "src/other.py"),
        _asset("a_aes", "aes", UsageType.SYMMETRIC_ENCRYPTION, "src/cipher.py"),
        _asset("a_md5", "md5", UsageType.MESSAGE_DIGEST, "src/hash.py"),
    ]
    after = [
        _asset("b_mldsa", "ml-dsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py"),
        _asset("a_ecdsa", "ecdsa", UsageType.DIGITAL_SIGNATURE, "src/other.py"),
        _asset("b_mldsa2", "ml-dsa-65", UsageType.DIGITAL_SIGNATURE, "src/hash.py"),
        _asset("b_new", "sm2", UsageType.DIGITAL_SIGNATURE, "src/new.py"),
    ]
    comparison = ScanComparisonEngine(clock=lambda: NOW).compare(
        before_scan=_scan("scan_before", ScanStatus.COMPLETED),
        after_scan=_scan("scan_after", ScanStatus.COMPLETED),
        before_assets=before,
        after_assets=after,
        before_paths={},
        after_paths={"src/sign.py", "src/other.py", "src/cipher.py", "src/hash.py", "src/new.py"},
        target_families=("ml-dsa", "sm2"),
    )
    assert comparison.coverage_complete is True
    assert [pair.source.asset_id for pair in comparison.migrated] == ["a_rsa", "a_md5"]
    assert [pair.target.algorithm_id for pair in comparison.migrated] == ["ml-dsa", "ml-dsa-65"]
    assert [item.asset_id for item in comparison.remaining] == ["a_ecdsa"]
    assert [item.asset_id for item in comparison.removed] == ["a_aes"]
    assert [item.asset_id for item in comparison.new] == ["b_new"]
    assert comparison.uncovered == ()
    assert comparison.counts == {
        "migrated": 2,
        "remaining": 1,
        "uncovered": 0,
        "new": 1,
        "removed": 1,
    }


def test_incomplete_after_scan_degrades_disappeared_assets_to_uncovered() -> None:
    before = [
        _asset("a_rsa", "rsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py"),
        _asset("a_ecdsa", "ecdsa", UsageType.DIGITAL_SIGNATURE, "src/other.py"),
    ]
    after = [
        _asset("b_mldsa", "ml-dsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py"),
        _asset("a_ecdsa", "ecdsa", UsageType.DIGITAL_SIGNATURE, "src/other.py"),
    ]
    comparison = ScanComparisonEngine(clock=lambda: NOW).compare(
        before_scan=_scan("scan_before", ScanStatus.COMPLETED),
        after_scan=_scan("scan_after", ScanStatus.PARTIAL),
        before_assets=before,
        after_assets=after,
        before_paths={},
        after_paths={"src/sign.py", "src/other.py"},
        target_families=("ml-dsa",),
    )
    assert comparison.coverage_complete is False
    assert comparison.migrated == ()
    assert [item.asset_id for item in comparison.uncovered] == ["a_rsa"]
    assert [item.asset_id for item in comparison.remaining] == ["a_ecdsa"]
    assert any("uncovered" in item for item in comparison.limitations)


def test_asset_outside_after_scan_scope_is_uncovered_not_migrated() -> None:
    before = [_asset("a_rsa", "rsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py")]
    after = [_asset("b_mldsa", "ml-dsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py")]
    comparison = ScanComparisonEngine(clock=lambda: NOW).compare(
        before_scan=_scan("scan_before", ScanStatus.COMPLETED),
        after_scan=_scan("scan_after", ScanStatus.COMPLETED),
        before_assets=before,
        after_assets=after,
        before_paths={},
        after_paths={"src/other.py"},
        target_families=("ml-dsa",),
    )
    assert comparison.migrated == ()
    assert [item.asset_id for item in comparison.uncovered] == ["a_rsa"]
    assert comparison.coverage_complete is True


def test_missing_target_family_does_not_claim_migration() -> None:
    before = [_asset("a_rsa", "rsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py")]
    after = [_asset("b_ecdsa", "ecdsa", UsageType.DIGITAL_SIGNATURE, "src/sign.py")]
    comparison = ScanComparisonEngine(clock=lambda: NOW).compare(
        before_scan=_scan("scan_before", ScanStatus.COMPLETED),
        after_scan=_scan("scan_after", ScanStatus.COMPLETED),
        before_assets=before,
        after_assets=after,
        before_paths={},
        after_paths={"src/sign.py"},
        target_families=("ml-dsa",),
    )
    assert comparison.migrated == ()
    assert [item.asset_id for item in comparison.removed] == ["a_rsa"]
    assert [item.asset_id for item in comparison.new] == ["b_ecdsa"]
