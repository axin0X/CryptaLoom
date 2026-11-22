"""Tests for the domain data contracts and their invariants.

The invariants under test are the ones that keep future findings honest:
confidence is not risk, status is not confidence, and a rule cannot exist
without a negative fixture.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from cryptaloom.core.enums import (
    ConfidenceLevel,
    DependencyKind,
    EvidenceType,
    FindingStatus,
    GraphRelation,
    MatchKind,
    PolicyProfile,
    ReviewStatus,
    RuleType,
    ScanStatus,
    SourceLanguage,
    ValidationStatus,
)
from cryptaloom.core.models import (
    Evidence,
    GraphEdge,
    PlatformInfo,
    RuleDefinition,
    SourceLocation,
    StandardReference,
    ValidationRun,
)


class TestConfidenceAndStatusSeparation:
    @pytest.mark.parametrize(
        ("status", "confidence"),
        [
            (FindingStatus.CANDIDATE, ConfidenceLevel.C4),
            (FindingStatus.TEST_VALIDATED, ConfidenceLevel.C3),
            (FindingStatus.CONFIRMED_STATIC, ConfidenceLevel.C0),
            (FindingStatus.RUNTIME_OBSERVED, ConfidenceLevel.C2),
            (FindingStatus.UNKNOWN, ConfidenceLevel.C3),
        ],
    )
    def test_incompatible_pairs_are_rejected(
        self,
        make_asset: Any,
        status: FindingStatus,
        confidence: ConfidenceLevel,
    ) -> None:
        with pytest.raises(ValidationError, match="requires confidence"):
            make_asset(finding_status=status, confidence_level=confidence)

    @pytest.mark.parametrize(
        ("status", "confidence"),
        [
            (FindingStatus.CANDIDATE, ConfidenceLevel.C0),
            (FindingStatus.CONFIRMED_STATIC, ConfidenceLevel.C2),
            (FindingStatus.CONFIGURED, ConfidenceLevel.C1),
            (FindingStatus.RUNTIME_OBSERVED, ConfidenceLevel.C4),
            (FindingStatus.TEST_VALIDATED, ConfidenceLevel.C4),
        ],
    )
    def test_documented_pairs_are_accepted(
        self,
        make_asset: Any,
        status: FindingStatus,
        confidence: ConfidenceLevel,
    ) -> None:
        asset = make_asset(finding_status=status, confidence_level=confidence)
        assert asset.confidence_level is confidence
        assert asset.finding_status is status

    def test_suppressed_keeps_original_evidence_strength(self, make_asset: Any) -> None:
        """Suppression is a workflow decision, not an evidence downgrade."""
        asset = make_asset(
            finding_status=FindingStatus.SUPPRESSED, confidence_level=ConfidenceLevel.C4
        )
        assert asset.confidence_level.rank == 4

    def test_confirmed_flag_excludes_candidates(self, make_asset: Any) -> None:
        assert not make_asset(
            finding_status=FindingStatus.CANDIDATE, confidence_level=ConfidenceLevel.C1
        ).is_confirmed
        assert make_asset(
            finding_status=FindingStatus.CONFIRMED_STATIC,
            confidence_level=ConfidenceLevel.C3,
        ).is_confirmed

    def test_confidence_rank_orders_levels(self) -> None:
        assert [level.rank for level in ConfidenceLevel] == [0, 1, 2, 3, 4]


class TestEvidence:
    def test_digest_is_required(self, make_evidence: Any) -> None:
        with pytest.raises(ValidationError):
            make_evidence(excerpt_digest="not-a-digest")

    def test_evidence_is_redacted_by_default(self, make_evidence: Any) -> None:
        """Storage must default to redacted: raw snippets are opt-in, never default."""
        assert make_evidence().redacted is True

    def test_evidence_rejects_unknown_fields(self, make_evidence: Any) -> None:
        """No free-form smuggled field can bypass the redaction contract."""
        with pytest.raises(ValidationError, match="extra_forbidden"):
            make_evidence(raw_excerpt="BEGIN PRIVATE KEY")

    def test_evidence_rejects_location_outside_project(self, make_evidence: Any) -> None:
        with pytest.raises(ValidationError):
            make_evidence(location={"path": "C:/secrets/key.pem", "line_start": 1})

    def test_evidence_requires_timezone(self, make_evidence: Any) -> None:
        with pytest.raises(ValidationError, match="timezone-aware"):
            make_evidence(collected_at=datetime(2026, 11, 20, 9, 0))

    def test_evidence_keeps_limitations(self, make_evidence: Any) -> None:
        evidence = make_evidence(limitations=["call site only; runtime not observed"])
        assert evidence.limitations == ("call site only; runtime not observed",)

    def test_evidence_serialises_without_source_text(self, make_evidence: Any) -> None:
        dumped = make_evidence().model_dump(mode="json")
        assert "excerpt_digest" in dumped
        assert "excerpt" not in dumped


class TestSourceLocation:
    @pytest.mark.parametrize("path", ["/etc/passwd", "C:/Windows/win.ini", "\\\\server\\share\\x"])
    def test_absolute_paths_are_rejected(self, path: str) -> None:
        with pytest.raises(ValidationError):
            SourceLocation(path=path, line_start=1)

    def test_parent_reference_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match=r"must not contain '\.\.'"):
            SourceLocation(path="src/../../etc/passwd", line_start=1)

    def test_line_range_is_validated(self) -> None:
        with pytest.raises(ValidationError, match="line_end"):
            SourceLocation(path="a.py", line_start=10, line_end=9)
        with pytest.raises(ValidationError):
            SourceLocation(path="a.py", line_start=0)


class TestScanRun:
    def test_terminal_status_requires_finished_at(self, make_scan_run: Any) -> None:
        with pytest.raises(ValidationError, match="requires finished_at"):
            make_scan_run(status=ScanStatus.COMPLETED, finished_at=None)

    def test_running_scan_may_stay_open(self, make_scan_run: Any) -> None:
        run = make_scan_run(status=ScanStatus.RUNNING, finished_at=None)
        assert not run.is_terminal

    def test_finish_cannot_precede_start(self, make_scan_run: Any, base_time: datetime) -> None:
        with pytest.raises(ValidationError, match="finished_at"):
            make_scan_run(finished_at=base_time - timedelta(seconds=1))

    def test_negative_summary_counter_is_rejected(self, make_scan_run: Any) -> None:
        with pytest.raises(ValidationError, match="must not be negative"):
            make_scan_run(summary={"assets": -1})

    def test_partial_scan_is_terminal_and_keeps_errors(self, make_scan_run: Any) -> None:
        run = make_scan_run(
            status=ScanStatus.PARTIAL,
            errors=("src/vendor/blob.bin: unsupported encoding",),
        )
        assert run.is_terminal
        assert run.errors


class TestProject:
    def test_updated_at_cannot_precede_created_at(
        self, make_project: Any, base_time: datetime
    ) -> None:
        with pytest.raises(ValidationError, match="updated_at"):
            make_project(updated_at=base_time - timedelta(seconds=1))

    def test_default_scan_config_is_restrictive(self, make_project: Any) -> None:
        config = make_project().scan_config
        assert config.follow_symlinks is False
        assert config.max_file_size_bytes > 0

    def test_platform_info_is_optional_but_typed(self, make_project: Any) -> None:
        project = make_project(platform_info=PlatformInfo.current())
        assert project.platform_info is not None
        assert project.platform_info.python_version.startswith("3.")


class TestRuleDefinition:
    def _payload(self, **overrides: object) -> dict[str, object]:
        payload: dict[str, object] = {
            "rule_id": "crypto.api.demo.sign",
            "rule_version": 1,
            "rule_type": RuleType.API_DETECTION,
            "language": SourceLanguage.PYTHON,
            "symbols": ("demo.sign",),
            "match_kind": MatchKind.QUALIFIED_CALL,
            "evidence_requirements": (EvidenceType.AST_CALL,),
            "limitations": ("constructing a context does not prove the call runs",),
            "references": ({"identifier": "DEMO-1", "title": "Demo reference"},),
            "tests": {
                "positive": ("pos.py",),
                "negative": ("neg.py",),
                "boundary": ("wrapped.py",),
            },
        }
        payload.update(overrides)
        return payload

    def test_valid_rule_is_accepted(self) -> None:
        rule = RuleDefinition.model_validate(self._payload())
        assert rule.rule_version == 1

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"symbols": ()}, "at least one symbol"),
            ({"tests": {"negative": ("neg.py",), "boundary": ("bound.py",)}}, "positive fixture"),
            ({"tests": {"positive": ("pos.py",), "boundary": ("bound.py",)}}, "negative fixture"),
            ({"tests": {"positive": ("pos.py",), "negative": ("neg.py",)}}, "boundary fixture"),
            ({"evidence_requirements": ()}, "evidence requirements"),
            ({"limitations": ()}, "cannot prove"),
        ],
    )
    def test_quality_gate_rejects_incomplete_rules(
        self, overrides: dict[str, object], message: str
    ) -> None:
        with pytest.raises(ValidationError, match=message):
            RuleDefinition.model_validate(self._payload(**overrides))

    def test_rule_version_must_be_positive(self) -> None:
        with pytest.raises(ValidationError):
            RuleDefinition.model_validate(self._payload(rule_version=0))

    def test_python_rules_may_not_match_bare_names(self) -> None:
        """A bare ``sign`` rule would match every object in any project."""
        with pytest.raises(ValidationError, match="qualified_call"):
            RuleDefinition.model_validate(self._payload(match_kind=MatchKind.CALL))

    def test_c_rules_may_not_claim_qualified_names(self) -> None:
        with pytest.raises(ValidationError, match="no namespace"):
            RuleDefinition.model_validate(
                self._payload(language=SourceLanguage.C, match_kind=MatchKind.QUALIFIED_CALL)
            )

    def test_default_match_kind_follows_the_language(self) -> None:
        """Non-detection rules have no matching contract, so the property falls back."""
        registry_rule = RuleDefinition.model_validate(
            {
                "rule_id": "crypto.library.demo",
                "rule_version": 1,
                "rule_type": RuleType.LIBRARY,
                "language": SourceLanguage.C,
                "library_entry": {
                    "library_id": "demo",
                    "name": "Demo",
                    "ecosystem": "system_library",
                },
            }
        )
        assert registry_rule.effective_match_kind is MatchKind.CALL

    def test_detection_rules_must_declare_match_kind(self) -> None:
        payload = self._payload()
        del payload["match_kind"]
        with pytest.raises(ValidationError, match="match_kind"):
            RuleDefinition.model_validate(payload)

    def test_detection_rules_must_cite_a_reference(self) -> None:
        with pytest.raises(ValidationError, match="reference"):
            RuleDefinition.model_validate(self._payload(references=()))


class TestOtherContracts:
    def test_reference_url_must_be_http(self) -> None:
        with pytest.raises(ValidationError, match="http"):
            StandardReference(identifier="X", title="Y", url="ftp://example.org")

    def test_dependency_kinds_are_distinguishable(self) -> None:
        assert len(set(DependencyKind)) == 4
        assert DependencyKind.DIRECT != DependencyKind.TRANSITIVE

    def test_validation_passed_requires_finished_at(self, base_time: datetime) -> None:
        with pytest.raises(ValidationError, match="requires finished_at"):
            ValidationRun(
                validation_id="val_0123456789abcdef01234567",
                test_type="signature_roundtrip",
                status=ValidationStatus.PASSED,
                environment="windows-11 / python 3.13",
                started_at=base_time,
            )

    def test_policy_profiles_are_independent(self) -> None:
        assert PolicyProfile.PQC != PolicyProfile.GUOMI
        assert "+" in PolicyProfile.PQC_AND_GUOMI

    def test_review_status_default_is_unreviewed(self, make_asset: Any) -> None:
        assert make_asset().review_status is ReviewStatus.UNREVIEWED

    def test_graph_provided_library_edge_needs_manifest_evidence(self) -> None:
        payload = {
            "edge_id": "edg_0123456789abcdef01234567",
            "project_id": "prj_0123456789abcdef01234567",
            "source_id": "nod_0123456789abcdef01234567",
            "target_id": "nod_89abcdef0123456789abcdef",
            "relation": GraphRelation.PROVIDES_LIBRARY,
            "evidence_type": EvidenceType.DEPENDENCY_MANIFEST,
            "source_uri": "requirements.txt",
            "first_seen_scan_id": "scn_0123456789abcdef01234567",
            "last_seen_scan_id": "scn_0123456789abcdef01234567",
        }
        with pytest.raises(ValidationError, match="dependency manifest"):
            GraphEdge.model_validate({**payload, "evidence_type": EvidenceType.AST_CALL})
        with pytest.raises(ValidationError, match="only API/algorithm"):
            GraphEdge.model_validate({**payload, "rule_id": "crypto.api.python.demo"})

    def test_models_roundtrip_through_json(self, make_evidence: Any) -> None:
        original = make_evidence()
        restored = Evidence.model_validate_json(original.model_dump_json())
        assert restored == original

    def test_timestamps_are_utc_aware(self, make_project: Any) -> None:
        assert make_project().created_at.tzinfo is UTC
