"""Deterministic aggregation of findings into project-level crypto assets.

A finding is one rule match in one scan.  An asset is the same normalized call
site observed over time.  Identity deliberately excludes the line number,
source text and parameter values: a harmless line shift, an edited literal
argument or a scan that can only resolve parameters later must update the same
asset, not fork a duplicate.  The line-shift-stable identity is (path,
enclosing scope, symbol, algorithm, usage, operation, library, occurrence
index).  The occurrence index is computed per scan inside that bucket, so two
identical calls in one function stay distinct without depending on line
numbers.

Two calls to the same algorithm at different locations remain different assets
because their enclosing scope or occurrence index differs.
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptaloom.core.enums import ConfidenceLevel, FindingStatus, ReviewStatus
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset, Finding, SourceLocation

# Higher values win when several scans disagree about the same call site.  The
# confidence rank is considered first; this list only breaks ties at one level.
_STATUS_PRIORITY: dict[FindingStatus, int] = {
    FindingStatus.UNKNOWN: 0,
    FindingStatus.CANDIDATE: 1,
    FindingStatus.CONFIGURED: 2,
    FindingStatus.CONFIRMED_STATIC: 3,
    FindingStatus.RUNTIME_OBSERVED: 4,
    FindingStatus.TEST_VALIDATED: 5,
    FindingStatus.SUPPRESSED: -1,
}


@dataclass(frozen=True, slots=True)
class AssetAggregate:
    """One asset and the finding ids that prove it."""

    asset: CryptoAsset
    finding_ids: tuple[str, ...]


def _base_identity(finding: Finding) -> tuple[str, ...]:
    """Properties that identify a family of calls in one enclosing scope."""
    scope = finding.scope or f"line:{finding.location.line_start}"
    return (
        finding.algorithm,
        finding.usage.value,
        finding.operation.value,
        finding.library or "",
        finding.location.path,
        finding.symbol,
        scope,
    )


def _occurrence_indexes(findings: list[Finding]) -> dict[str, int]:
    """Rank identical calls inside one scan and one scope.

    Line numbers are used only to order observations *within a scan*; the
    resulting ordinal is what enters the asset key.  A later scan that shifts
    every line by a constant offset therefore produces the same ordinals.
    """
    buckets: dict[tuple[str, tuple[str, ...]], list[Finding]] = {}
    for finding in findings:
        buckets.setdefault((finding.scan_id, _base_identity(finding)), []).append(finding)
    indexes: dict[str, int] = {}
    for bucket in buckets.values():
        ordered = sorted(
            bucket,
            key=lambda item: (
                item.location.line_start,
                item.excerpt_digest,
                item.finding_id,
            ),
        )
        for index, finding in enumerate(ordered):
            indexes[finding.finding_id] = index
    return indexes


def _locations(findings: list[Finding]) -> tuple[SourceLocation, ...]:
    """Return current locations, not every historical line where the call lived."""
    if not findings:
        return ()
    latest_scan_id = findings[-1].scan_id
    current = [finding for finding in findings if finding.scan_id == latest_scan_id]
    seen: set[tuple[str, int, int | None]] = set()
    result: list[SourceLocation] = []
    for finding in current:
        location = finding.location
        key = (location.path, location.line_start, location.line_end)
        if key in seen:
            continue
        seen.add(key)
        result.append(location)
    return tuple(result)


def aggregate_assets(project_id: str, findings: list[Finding]) -> list[AssetAggregate]:
    """Merge repeated observations without erasing candidate/unknown evidence.

    ``findings`` must be ordered by scan time.  The first and last scan ids are
    therefore observations, not max/min values of random identifiers.
    """
    groups: dict[tuple[str, ...], list[Finding]] = {}
    ordinals = _occurrence_indexes(findings)
    for finding in findings:
        group_key = (
            *_base_identity(finding),
            str(ordinals[finding.finding_id]),
        )
        groups.setdefault(group_key, []).append(finding)

    aggregates: list[AssetAggregate] = []
    for key, matches in groups.items():
        # The latest observation wins ties, so an unknown field that a later
        # scan resolved is cleared instead of being resurrected from the first
        # scan. ``matches`` is already ordered by scan time.
        representative = max(
            enumerate(matches),
            key=lambda pair: (
                pair[1].confidence_level.rank,
                _STATUS_PRIORITY[pair[1].finding_status],
                pair[0],
            ),
        )[1]
        # Unknown fields describe the best current observation.  A field that
        # an earlier scan could not resolve must not keep the asset in
        # needs_review after a later scan proved it.
        unknown_fields = tuple(sorted(set(representative.unknown_fields)))
        limitations = tuple(sorted({message for item in matches for message in item.limitations}))
        review_status = ReviewStatus.NEEDS_REVIEW if unknown_fields else ReviewStatus.UNREVIEWED
        parameters = {
            parameter.name: parameter.value
            for parameter in representative.parameters
            if parameter.value is not None
        }
        asset = CryptoAsset(
            asset_id=stable_id("ast", project_id, *key),
            algorithm_id=representative.algorithm,
            usage_type=representative.usage,
            operation=representative.operation,
            parameters=parameters,
            library_id=representative.library,
            project_id=project_id,
            source_locations=_locations(matches),
            confidence_level=representative.confidence_level,
            finding_status=representative.finding_status,
            review_status=review_status,
            first_seen_scan_id=matches[0].scan_id,
            last_seen_scan_id=matches[-1].scan_id,
            finding_count=len(matches),
            unknown_fields=unknown_fields,
            limitations=limitations,
        )
        aggregates.append(
            AssetAggregate(
                asset=asset,
                finding_ids=tuple(dict.fromkeys(item.finding_id for item in matches)),
            )
        )
    return sorted(
        aggregates,
        key=lambda item: (
            item.asset.algorithm_id,
            item.asset.source_locations[0].path if item.asset.source_locations else "",
            item.asset.asset_id,
        ),
    )


def strongest_confidence(assets: list[CryptoAsset]) -> ConfidenceLevel | None:
    """Small helper used by report summaries; no assets means no claim."""
    return (
        max(assets, key=lambda item: item.confidence_level.rank).confidence_level
        if assets
        else None
    )
