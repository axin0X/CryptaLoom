"""API request/response contracts.

These models are the public surface the Web UI and any script depend on. They
are intentionally narrower than the domain models: a client may not set
``project_id`` or ``started_at``, because those are server-generated facts.
"""

from __future__ import annotations

from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from cryptaloom.core.enums import PolicyProfile, ReviewStatus
from cryptaloom.core.models import ScanConfig
from cryptaloom.migration.models import BlockerResolvedBy, DecisionOutcome, TaskStatus
from cryptaloom.policies.guomi import GuomiAssessmentContext
from cryptaloom.policies.pqc import PQCAssessmentContext


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HealthResponse(ApiModel):
    status: str
    service: str = "cryptaloom"
    version: str
    py_version: str
    platform: str
    data_dir: str
    db_path: str
    schema_version: int


class ProjectCreateRequest(ApiModel):
    root_path: str = Field(min_length=1)
    name: str | None = Field(default=None, max_length=200)
    scan_config: ScanConfig | None = None


class ProjectUpdateRequest(ApiModel):
    """Only human-facing identity fields; scans and config have their own routes."""

    name: str | None = Field(default=None, max_length=200)
    root_path: str | None = Field(default=None, min_length=1, max_length=4096)


class RestoreResponse(ApiModel):
    ok: bool
    detail: str
    pre_restore_path: str
    schema_version: int
    recovered_scans: list[str] = Field(default_factory=list)


class ProjectScanConfigRequest(ApiModel):
    scan_config: ScanConfig


class ScanCreateRequest(ApiModel):
    """Per-scan overrides. Currently always empty; the field stays so clients can
    send it without breaking."""

    note: str | None = Field(default=None, max_length=200)


class AssetReviewRequest(ApiModel):
    asset_ids: list[str] = Field(min_length=1, max_length=500)
    review_status: ReviewStatus


class SettingUpdateRequest(ApiModel):
    key: str = Field(min_length=1, max_length=64)
    value: Any


class ClearDataRequest(ApiModel):
    """Clearing is destructive, so it requires an explicit flag."""

    confirm: bool = False


class ActionResponse(ApiModel):
    ok: bool
    detail: str


class DualAssessmentRequest(ApiModel):
    """Requested target profile plus its independent optional contexts."""

    profile: PolicyProfile = PolicyProfile.PQC_AND_GUOMI
    pqc_context: PQCAssessmentContext | None = None
    guomi_context: GuomiAssessmentContext | None = None

    @model_validator(mode="after")
    def _check_profile_contexts(self) -> Self:
        if self.profile is PolicyProfile.PQC and self.guomi_context is not None:
            raise ValueError("guomi_context is not valid for the pqc profile")
        if self.profile is PolicyProfile.GUOMI and self.pqc_context is not None:
            raise ValueError("pqc_context is not valid for the guomi profile")
        return self


class MigrationPlanCreateRequest(DualAssessmentRequest):
    plan_version: int = Field(default=1, ge=1, le=1_000_000)


class TaskDecisionRequest(ApiModel):
    decision: DecisionOutcome
    reason: str = Field(min_length=3, max_length=1000)
    owner: str = Field(min_length=1, max_length=120)
    status: TaskStatus

    @model_validator(mode="after")
    def _check_decision_status(self) -> Self:
        if self.decision is DecisionOutcome.ACCEPTED and self.status is TaskStatus.NOT_APPLICABLE:
            raise ValueError("accepted task cannot be not_applicable")
        if (
            self.decision is DecisionOutcome.REJECTED
            and self.status is not TaskStatus.NOT_APPLICABLE
        ):
            raise ValueError("rejected task must use status not_applicable")
        return self


class BatchTaskDecisionRequest(TaskDecisionRequest):
    """Apply the same decision to an explicit list of plan tasks."""

    task_ids: list[str] = Field(min_length=1, max_length=5_000)


class BlockerCloseRequest(ApiModel):
    """Clear one evidence blocker with a passed run or a manual statement."""

    resolved_by: BlockerResolvedBy
    run_id: str | None = Field(default=None, min_length=1, max_length=128)
    note: str | None = Field(default=None, max_length=1000)
    owner: str = Field(min_length=1, max_length=120)

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        if self.resolved_by is BlockerResolvedBy.VALIDATION_RUN and self.run_id is None:
            raise ValueError("validation_run closure requires run_id")
        if self.resolved_by is BlockerResolvedBy.MANUAL:
            if self.note is None or len(self.note.strip()) < 10:
                raise ValueError("manual closure requires a note of at least 10 characters")
            if self.run_id is not None:
                raise ValueError("manual closure must not reference run_id")
        return self


class ValidationRunRequest(ApiModel):
    """Explicit authorization and scan inputs for one validation execution."""

    adapter: str = Field(
        default="auto",
        pattern=r"^(auto|openssl|gmssl|tongsuo|liboqs)$",
    )
    before_scan_id: str | None = Field(default=None, min_length=1, max_length=128)
    after_scan_id: str | None = Field(default=None, min_length=1, max_length=128)
    refresh_tools: bool = False
    network_authorized: bool = False
    network_host: str | None = Field(default=None, min_length=1, max_length=253)
    network_port: int | None = Field(default=None, ge=1, le=65535)
    network_server_name: str | None = Field(default=None, min_length=1, max_length=253)

    @model_validator(mode="after")
    def _check_network(self) -> Self:
        if self.before_scan_id is not None and self.after_scan_id is None:
            raise ValueError("before_scan_id requires after_scan_id")
        if self.after_scan_id is not None and self.before_scan_id is None:
            raise ValueError("after_scan_id requires before_scan_id")
        if self.network_authorized:
            if self.network_host is None or self.network_port is None:
                raise ValueError("network_authorized=true requires network_host and network_port")
        else:
            if self.network_host is not None or self.network_port is not None:
                raise ValueError("network_host/port require network_authorized=true")
            if self.network_server_name is not None:
                raise ValueError("network_server_name requires network_authorized=true")
        return self


class ScanComparisonRequest(ApiModel):
    before_scan_id: str = Field(min_length=1, max_length=128)
    after_scan_id: str = Field(min_length=1, max_length=128)
    plan_version: int | None = Field(default=None, ge=1, le=1_000_000)
