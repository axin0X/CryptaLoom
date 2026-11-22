"""Validation-task, evidence and external-tool contracts (v0.9).

The validation layer closes the loop between a migration plan and observable
evidence. It deliberately keeps three things apart:

* ``status`` describes whether the recorded test cases executed successfully in
  the recorded environment;
* ``evidence_status`` describes whether that evidence, together with a
  before/after scan comparison, proves that an asset was migrated;
* a human ``PlanDecision`` remains a decision, never proof of completion.

A test that passes on one machine proves only the recorded environment and the
listed cases. :class:`ValidationScope` and
:class:`ValidationPlanView` therefore carry an explicit disclosure and a
literal ``system_security_claimed = False``.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.core.hashing import is_digest
from cryptaloom.core.models import (
    AwareDatetime,
    Digest,
    DomainModel,
    Identifier,
    PlatformInfo,
    ShortText,
)

Description = Annotated[str, Field(min_length=1, max_length=1000)]
CommandText = Annotated[str, Field(min_length=1, max_length=500)]


class ValidationTestType(StrEnum):
    """Functional test families supported by the v0.9 engine."""

    SIGNATURE = "signature"
    ENCRYPTION = "encryption"
    KEM = "kem"
    PROTOCOL_HANDSHAKE = "protocol_handshake"


class ValidationAdapterId(StrEnum):
    OPENSSL = "openssl"
    GMSSL = "gmssl"
    TONGSUO = "tongsuo"
    LIBOQS = "liboqs"


class ToolStatus(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    UNSUPPORTED = "unsupported"
    ERROR = "error"


class CommandOutcome(StrEnum):
    SUCCESS = "success"
    EXPECTED_FAILURE = "expected_failure"
    UNEXPECTED_FAILURE = "unexpected_failure"
    TIMEOUT = "timeout"


class ValidationInput(DomainModel):
    """The fixed input revision and digest, never a secret or raw log body."""

    input_revision: ShortText
    message_digest: Digest
    message_length: int = Field(ge=0)

    @model_validator(mode="after")
    def _check_digest(self) -> Self:
        if not is_digest(self.message_digest):
            raise ValueError("validation input digest must be a sha256 digest")
        return self


class ValidationTarget(DomainModel):
    """The concrete candidate under test, not the source asset's algorithm."""

    asset_id: Identifier
    source_algorithm: Identifier
    usage_type: UsageType
    target_family: ShortText
    parameter_set: ShortText


class NetworkTarget(DomainModel):
    """A user-specified handshake target.

    ``authorization`` is ``True`` by construction: no model instance can be
    created for an unauthorized network destination. The service additionally
    rejects any target not supplied explicitly in the request.
    """

    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    server_name: str | None = Field(default=None, min_length=1, max_length=253)
    authorization: Literal[True] = True

    @model_validator(mode="after")
    def _check_host(self) -> Self:
        host = self.host.strip()
        if any(char in host for char in ("/", "\\", " ")) or "://" in host:
            raise ValueError("network target host must be a bare host or IP literal")
        if host.startswith("-"):
            raise ValueError("network target host must not start with '-'")
        if self.server_name is not None and any(
            char in self.server_name for char in ("/", "\\", " ")
        ):
            raise ValueError("server_name must not contain whitespace or path separators")
        return self


class CommandRecord(DomainModel):
    """One executed command with a redacted argument vector.

    Temporary paths are replaced by placeholders before persistence. Output is
    reduced to bounded summaries plus digests; raw keys, ciphertexts, shared
    secrets and full logs never enter the database.
    """

    purpose: ShortText
    argv: tuple[CommandText, ...] = Field(min_length=1, max_length=80)
    exit_code: int | None = None
    expected_exit_code: int | None = None
    outcome: CommandOutcome
    timed_out: bool = False
    stdout_digest: Digest | None = None
    stderr_digest: Digest | None = None
    stdout_summary: str = ""
    stderr_summary: str = ""

    @model_validator(mode="after")
    def _check_output(self) -> Self:
        for digest in (self.stdout_digest, self.stderr_digest):
            if digest is not None and not is_digest(digest):
                raise ValueError("command output digest must be a sha256 digest")
        if self.outcome is CommandOutcome.TIMEOUT and not self.timed_out:
            raise ValueError("a timeout outcome requires timed_out=True")
        if self.timed_out and self.outcome is not CommandOutcome.TIMEOUT:
            raise ValueError("timed_out=True requires a timeout outcome")
        return self


class ValidationCheck(DomainModel):
    """A named, machine-checkable claim about the test execution."""

    check_id: ShortText
    description: ShortText
    passed: bool
    observed: Description

    @model_validator(mode="after")
    def _check_observed(self) -> Self:
        if not self.observed.strip():
            raise ValueError("a validation check must record what was observed")
        return self


class ToolCapability(DomainModel):
    """Detected tool version and algorithm capability, never an assumption."""

    adapter_id: ValidationAdapterId
    display_name: ShortText
    executable: str | None = None
    version: str | None = None
    status: ToolStatus
    signature_algorithms: tuple[ShortText, ...] = ()
    kem_algorithms: tuple[ShortText, ...] = ()
    supported_tests: tuple[ValidationTestType, ...] = ()
    probe_commands: tuple[CommandRecord, ...] = ()
    limitations: tuple[ShortText, ...] = ()
    detected_at: AwareDatetime

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        if self.status is ToolStatus.MISSING and self.executable is not None:
            raise ValueError("a missing tool cannot carry an executable path")
        if self.status is ToolStatus.AVAILABLE and not self.version:
            raise ValueError("an available tool must record its detected version")
        if self.status is not ToolStatus.AVAILABLE and self.supported_tests:
            raise ValueError("a non-available tool cannot advertise supported tests")
        return self


class ValidationEnvironment(DomainModel):
    platform: PlatformInfo
    captured_at: AwareDatetime
    tools: tuple[ToolCapability, ...] = ()
    notes: tuple[ShortText, ...] = ()


class ValidationScope(DomainModel):
    """Exactly what the recorded run does and does not cover."""

    covered_cases: tuple[ShortText, ...] = ()
    not_covered: tuple[ShortText, ...] = ()
    statement: ShortText = "测试通过只描述记录的环境、工具版本和所列用例，不是全系统安全结论。"
    system_security_claimed: Literal[False] = False


class ScanAssetRef(DomainModel):
    """A compact identity reference inside a scan comparison."""

    asset_id: Identifier
    algorithm_id: Identifier
    usage_type: UsageType
    paths: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_paths(self) -> Self:
        if len(set(self.paths)) != len(self.paths):
            raise ValueError("asset comparison paths must be unique")
        return self


class ScanMigrationPair(DomainModel):
    """A source asset that disappeared and a target asset seen at its path.

    The two asset ids differ because asset identity includes the algorithm.
    Matching paths merely makes the pair observable; it does not prove that the
    operator performed the change, which remains a report limitation.
    """

    source: ScanAssetRef
    target: ScanAssetRef
    shared_paths: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_pair(self) -> Self:
        if self.source.asset_id == self.target.asset_id:
            raise ValueError("a migrated pair must link two different asset ids")
        if self.source.algorithm_id.casefold() == self.target.algorithm_id.casefold():
            raise ValueError("a migrated pair must change the algorithm")
        if not set(self.shared_paths).intersection(self.source.paths):
            raise ValueError("migration pair path must exist in the source asset")
        if not set(self.shared_paths).intersection(self.target.paths):
            raise ValueError("migration pair path must exist in the target asset")
        return self


class ScanComparison(DomainModel):
    """Before/after asset diff with an honest ``removed`` category.

    ``removed`` exists because an absent asset in a completed follow-up scan
    proves removal or non-observation, not migration. A migration claim needs a
    target algorithm observed at the same source path.
    """

    before_scan_id: Identifier
    after_scan_id: Identifier
    before_status: ShortText
    after_status: ShortText
    migrated: tuple[ScanMigrationPair, ...] = ()
    remaining: tuple[ScanAssetRef, ...] = ()
    uncovered: tuple[ScanAssetRef, ...] = ()
    new: tuple[ScanAssetRef, ...] = ()
    removed: tuple[ScanAssetRef, ...] = ()
    coverage_complete: bool
    limitations: tuple[ShortText, ...] = ()
    computed_at: AwareDatetime

    @property
    def counts(self) -> dict[str, int]:
        return {
            "migrated": len(self.migrated),
            "remaining": len(self.remaining),
            "uncovered": len(self.uncovered),
            "new": len(self.new),
            "removed": len(self.removed),
        }

    @model_validator(mode="after")
    def _check_comparison(self) -> Self:
        if self.coverage_complete and self.after_status != "completed":
            raise ValueError("coverage_complete requires a completed after scan")
        for category in ("remaining", "uncovered", "new", "removed"):
            ids = [item.asset_id for item in getattr(self, category)]
            if len(set(ids)) != len(ids):
                raise ValueError(f"duplicate asset ids in {category}")
        source_ids = [pair.source.asset_id for pair in self.migrated]
        target_ids = [pair.target.asset_id for pair in self.migrated]
        if len(set(source_ids)) != len(source_ids):
            raise ValueError("duplicate source asset ids in migrated")
        if len(set(target_ids)) != len(target_ids):
            raise ValueError("duplicate target asset ids in migrated")
        before_ids = {
            item.asset_id for item in (*self.remaining, *self.uncovered, *self.removed)
        } | set(source_ids)
        after_ids = {item.asset_id for item in (*self.remaining, *self.new)} | set(target_ids)
        for item in self.remaining:
            if item.asset_id not in before_ids or item.asset_id not in after_ids:
                raise ValueError("remaining assets must be present in both snapshots")
        for item in self.uncovered:
            if item.asset_id not in before_ids:
                raise ValueError("uncovered assets must exist in the before snapshot")
        for item in self.removed:
            if item.asset_id not in before_ids:
                raise ValueError("removed assets must exist in the before snapshot")
        for item in self.new:
            if item.asset_id not in after_ids:
                raise ValueError("new assets must exist in the after snapshot")
        return self


class ValidationRunRecord(DomainModel):
    """Persisted execution evidence for one validation task."""

    run_id: Identifier
    validation_task_id: Identifier
    project_id: Identifier
    plan_id: Identifier
    plan_version: int = Field(ge=1, le=1_000_000)
    task_id: Identifier
    template_id: ShortText
    test_type: ValidationTestType | None
    adapter_id: ValidationAdapterId
    target: ValidationTarget | None
    status: ValidationStatus
    evidence_status: ValidationStatus
    input: ValidationInput | None
    environment: ValidationEnvironment
    commands: tuple[CommandRecord, ...] = ()
    checks: tuple[ValidationCheck, ...] = ()
    scope: ValidationScope
    limitations: tuple[ShortText, ...] = ()
    network_target: NetworkTarget | None = None
    comparison: ScanComparison | None = None
    result_summary: Description
    error: Description | None = None
    log_digest: Digest
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check_lifecycle(self) -> Self:
        if not is_digest(self.log_digest):
            raise ValueError("log_digest must be a sha256 digest")
        if self.status is ValidationStatus.RUNNING:
            if self.finished_at is not None:
                raise ValueError("a running validation must not have finished_at")
            if self.evidence_status is not ValidationStatus.RUNNING:
                raise ValueError("a running validation must have running evidence status")
            return self
        if self.finished_at is None:
            raise ValueError(f"{self.status.value!r} validation requires finished_at")
        if self.finished_at < self.started_at:
            raise ValueError("finished_at must not be earlier than started_at")
        if self.status is ValidationStatus.PASSED:
            if not self.checks or not all(check.passed for check in self.checks):
                raise ValueError("passed validation requires non-empty passing checks")
            if self.error is not None:
                raise ValueError("passed validation must not record an error")
        if self.status is ValidationStatus.FAILED and not (
            self.error is not None or any(not check.passed for check in self.checks)
        ):
            raise ValueError("failed validation requires an error or a failing check")
        if self.status is ValidationStatus.NOT_APPLICABLE:
            if self.checks or self.commands:
                raise ValueError("not_applicable validation must not execute tests")
            if self.evidence_status is not ValidationStatus.NOT_APPLICABLE:
                raise ValueError("not_applicable validation requires not_applicable evidence")
        if (
            self.status is ValidationStatus.PARTIAL
            and not self.checks
            and self.comparison is None
            and self.error is None
        ):
            raise ValueError("partial validation requires checks, comparison or error")
        if self.evidence_status is ValidationStatus.PASSED:
            if self.status is not ValidationStatus.PASSED:
                raise ValueError("passed evidence requires a passed validation")
            if self.target is None:
                raise ValueError("passed evidence requires a concrete validation target")
            if self.comparison is None or not self.comparison.coverage_complete:
                raise ValueError("passed evidence requires a complete scan comparison")
            if not any(
                pair.source.asset_id == self.target.asset_id for pair in self.comparison.migrated
            ):
                raise ValueError("passed evidence requires the target asset to be migrated")
            if any(
                item.asset_id == self.target.asset_id
                for item in (*self.comparison.remaining, *self.comparison.uncovered)
            ):
                raise ValueError(
                    "passed evidence forbids the target asset from remaining or being uncovered"
                )
        if self.evidence_status is ValidationStatus.NOT_STARTED:
            raise ValueError("a persisted validation run cannot have not_started evidence")
        if (
            self.network_target is not None
            and self.test_type is not ValidationTestType.PROTOCOL_HANDSHAKE
        ):
            raise ValueError("only a protocol-handshake run may carry a network target")
        if (
            self.test_type is ValidationTestType.PROTOCOL_HANDSHAKE
            and self.status is not ValidationStatus.NOT_APPLICABLE
            and self.network_target is None
        ):
            raise ValueError("an executed protocol-handshake run requires an authorized target")
        return self


class ValidationTaskView(DomainModel):
    """A validation task generated from a migration-plan task.

    ``status`` is the latest run's execution status, or ``not_started``. For a
    plan task with no applicable functional test, it is ``not_applicable`` and
    ``reason`` explains why; it is never silently omitted.
    """

    validation_task_id: Identifier
    plan_task_id: Identifier
    asset_id: Identifier
    plan_target: ShortText
    plan_task_kind: ShortText
    template_id: ShortText
    test_type: ValidationTestType | None
    target: ValidationTarget | None = None
    status: ValidationStatus
    evidence_status: ValidationStatus
    latest_run_id: Identifier | None = None
    run_count: int = Field(ge=0)
    reason: Description | None = None
    scope: ValidationScope
    limitations: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_state(self) -> Self:
        if self.run_count == 0:
            if self.latest_run_id is not None:
                raise ValueError("a task without runs cannot name a latest run")
            if self.status not in {ValidationStatus.NOT_STARTED, ValidationStatus.NOT_APPLICABLE}:
                raise ValueError("only not_started/not_applicable tasks have no runs")
            if self.status is ValidationStatus.NOT_APPLICABLE and not self.reason:
                raise ValueError("not_applicable validation task requires a reason")
            if self.evidence_status is not self.status:
                raise ValueError("a task without runs must mirror its evidence status")
        elif self.latest_run_id is None:
            raise ValueError("a task with runs must name its latest run")
        return self


class ValidationTaskDetail(DomainModel):
    task: ValidationTaskView
    runs: tuple[ValidationRunRecord, ...] = ()

    @model_validator(mode="after")
    def _check_runs(self) -> Self:
        if any(run.validation_task_id != self.task.validation_task_id for run in self.runs):
            raise ValueError("detail runs must belong to the task")
        return self


class ValidationPlanSummary(DomainModel):
    total: int = Field(ge=0)
    status_counts: dict[str, int] = Field(default_factory=dict)
    evidence_counts: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_counts(self) -> Self:
        counts = (*self.status_counts.values(), *self.evidence_counts.values())
        if any(value < 0 for value in counts):
            raise ValueError("validation summary counts must not be negative")
        if sum(self.status_counts.values()) != self.total:
            raise ValueError("validation status counts must sum to total")
        if sum(self.evidence_counts.values()) != self.total:
            raise ValueError("validation evidence counts must sum to total")
        return self


class ValidationPlanView(DomainModel):
    project_id: Identifier
    plan_id: Identifier
    plan_version: int = Field(ge=1, le=1_000_000)
    generated_at: AwareDatetime
    tasks: tuple[ValidationTaskView, ...]
    summary: ValidationPlanSummary
    tools: tuple[ToolCapability, ...] = ()
    scope: ValidationScope
    limitations: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_tasks(self) -> Self:
        ids = [task.validation_task_id for task in self.tasks]
        if len(set(ids)) != len(ids):
            raise ValueError("validation task ids must be unique")
        if self.summary.total != len(self.tasks):
            raise ValueError("validation summary total does not match tasks")
        return self


class ValidationReport(DomainModel):
    """A JSON report whose scope equals the recorded evidence, no more."""

    project_id: Identifier
    plan_id: Identifier
    plan_version: int = Field(ge=1, le=1_000_000)
    generated_at: AwareDatetime
    plan_view: ValidationPlanView
    runs: tuple[ValidationRunRecord, ...] = ()
    tools: tuple[ToolCapability, ...] = ()
    limitations: tuple[ShortText, ...] = ()
    system_security_claimed: Literal[False] = False
    statement: ShortText = (
        "本报告只记录已经执行和成功比较的用例；未执行、未覆盖或缺少迁移后扫描的路径"
        "不会被推断为安全。"
    )

    @model_validator(mode="after")
    def _check_runs(self) -> Self:
        run_ids = [run.run_id for run in self.runs]
        if len(set(run_ids)) != len(run_ids):
            raise ValueError("validation report run ids must be unique")
        if any(run.project_id != self.project_id for run in self.runs):
            raise ValueError("validation report runs must belong to its project")
        if any(run.plan_id != self.plan_id for run in self.runs):
            raise ValueError("validation report runs must belong to its plan")
        return self
