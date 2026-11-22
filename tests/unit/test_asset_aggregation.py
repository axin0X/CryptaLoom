"""Aggregation boundaries between findings and project-level crypto assets."""

from __future__ import annotations

from cryptaloom.core.enums import (
    ArgumentKind,
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    OperationType,
    ReviewStatus,
    SourceLanguage,
    UsageType,
)
from cryptaloom.core.hashing import excerpt_digest
from cryptaloom.core.models import ExtractedParameter, Finding, SourceLocation
from cryptaloom.inventory.assets import aggregate_assets

PROJECT = "prj_0123456789abcdef01234567"


def _finding(
    finding_id: str,
    scan_id: str,
    *,
    algorithm: str = "sha256",
    usage: UsageType = UsageType.MESSAGE_DIGEST,
    operation: OperationType = OperationType.HASH,
    path: str = "src/hash.py",
    line: int = 4,
    scope: str = "digest_00",
    excerpt: str = "context = hashes.Hash(hashes.SHA256())",
    parameter: str = "sha256",
    confidence: ConfidenceLevel = ConfidenceLevel.C2,
    status: FindingStatus = FindingStatus.CONFIRMED_STATIC,
    unknown_fields: tuple[str, ...] = (),
) -> Finding:
    return Finding(
        finding_id=finding_id,
        scan_id=scan_id,
        rule_id="crypto.api.python.hashlib.digest",
        rule_pack_id="builtin.python",
        rule_version=1,
        language=SourceLanguage.PYTHON,
        library="hashlib",
        symbol="hashlib.new",
        scope=scope,
        algorithm=algorithm,
        usage=usage,
        operation=operation,
        parameters=(
            ExtractedParameter(name="algorithm", value=parameter, kind=ArgumentKind.LITERAL),
        ),
        unknown_fields=unknown_fields,
        review_status=ReviewStatus.NEEDS_REVIEW if unknown_fields else ReviewStatus.UNREVIEWED,
        location=SourceLocation(path=path, line_start=line),
        confidence_level=confidence,
        finding_status=status,
        evidence_type=EvidenceType.AST_CALL,
        evidence_types=(EvidenceType.AST_CALL,),
        excerpt_digest=excerpt_digest(excerpt),
        excerpt_length=20,
    )


def test_same_call_site_across_scans_becomes_one_asset() -> None:
    first = _finding("fnd_1", "scn_first")
    second = _finding("fnd_2", "scn_second")

    result = aggregate_assets(PROJECT, [first, second])

    assert len(result) == 1
    asset = result[0].asset
    assert asset.finding_count == 2
    assert asset.first_seen_scan_id == "scn_first"
    assert asset.last_seen_scan_id == "scn_second"
    assert result[0].finding_ids == ("fnd_1", "fnd_2")
    assert asset.confidence_level is ConfidenceLevel.C2


def test_usage_and_scope_changes_do_not_merge() -> None:
    findings = [
        _finding("fnd_1", "scn_1"),
        _finding("fnd_2", "scn_1", usage=UsageType.MAC, operation=OperationType.MAC),
        _finding("fnd_3", "scn_1", scope="digest_01", line=9),
        _finding("fnd_4", "scn_2", parameter="sha512"),
    ]

    result = aggregate_assets(PROJECT, findings)

    # fnd_1 and fnd_4 are the same call site with an updated parameter value:
    # parameters are observations, not identity. The other two are distinct.
    assert len(result) == 3
    merged = next(item for item in result if "fnd_1" in item.finding_ids)
    assert set(merged.finding_ids) == {"fnd_1", "fnd_4"}


def test_line_shift_and_parameter_uncertainty_keep_one_asset() -> None:
    unknown = _finding(
        "fnd_1",
        "scn_1",
        confidence=ConfidenceLevel.C0,
        status=FindingStatus.CANDIDATE,
        parameter="",
        unknown_fields=("algorithm",),
    )
    moved_confirmed = _finding("fnd_2", "scn_2", line=7)

    result = aggregate_assets(PROJECT, [unknown, moved_confirmed])

    assert len(result) == 1
    asset = result[0].asset
    assert asset.finding_count == 2
    assert asset.source_locations[0].line_start == 7
    assert asset.unknown_fields == ()
    assert asset.parameters == {"algorithm": "sha256"}
    assert asset.review_status is ReviewStatus.UNREVIEWED


def test_candidate_does_not_hide_a_later_confirmed_observation() -> None:
    candidate = _finding(
        "fnd_1",
        "scn_1",
        confidence=ConfidenceLevel.C0,
        status=FindingStatus.CANDIDATE,
        unknown_fields=("operation",),
    )
    confirmed = _finding("fnd_2", "scn_2")

    asset = aggregate_assets(PROJECT, [candidate, confirmed])[0].asset

    assert asset.confidence_level is ConfidenceLevel.C2
    assert asset.finding_status is FindingStatus.CONFIRMED_STATIC
    assert asset.unknown_fields == ()
    assert asset.review_status is ReviewStatus.UNREVIEWED
