"""Validation orchestration: task derivation, adapter selection and evidence."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from cryptaloom.core.enums import ScanStatus, ValidationStatus
from cryptaloom.core.errors import ConfigurationError, NotFoundError
from cryptaloom.core.ids import new_id, stable_id
from cryptaloom.core.models import CryptoAsset, PlatformInfo, ScanRun
from cryptaloom.inventory.assets import aggregate_assets
from cryptaloom.migration.models import MigrationPlan, PlanTask
from cryptaloom.storage.repositories import (
    FindingRepository,
    MigrationPlanRepository,
    ProjectRepository,
    ScanRepository,
    ValidationRunRepository,
)
from cryptaloom.validation.adapters.base import AdapterOutcome, AdapterRequest, ValidationAdapter
from cryptaloom.validation.adapters.gmssl import GmSSLAdapter
from cryptaloom.validation.adapters.liboqs import LiboqsAdapter
from cryptaloom.validation.adapters.openssl import OpenSSLAdapter
from cryptaloom.validation.adapters.runner import CommandRunner, digest_bytes, digest_text
from cryptaloom.validation.comparison import ScanComparisonEngine, default_target_families
from cryptaloom.validation.models import (
    NetworkTarget,
    ScanComparison,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationCheck,
    ValidationEnvironment,
    ValidationInput,
    ValidationPlanSummary,
    ValidationPlanView,
    ValidationReport,
    ValidationRunRecord,
    ValidationScope,
    ValidationTarget,
    ValidationTaskDetail,
    ValidationTaskView,
    ValidationTestType,
)
from cryptaloom.validation.templates import (
    ENCRYPTION_TEMPLATE,
    FAMILY_PARAMETER_SETS,
    HANDSHAKE_TEMPLATE,
    KEM_TEMPLATE,
    SIGNATURE_TEMPLATE,
    FunctionalTestTemplate,
    target_family,
    template_for,
)
from cryptaloom.validation.tools import ToolDetector

GENERAL_LIMITATIONS = (
    "验证结论只适用于记录的环境、工具版本和明确列出的用例；不是全系统安全结论。",
    "迁移证据只由运行记录和扫描差异更新；人工计划决定不等于迁移完成。",
    "外部工具缺失、算法不支持或未提供迁移前后扫描时，任务会降级为 "
    "not_applicable/partial 或 not_started。",
    "协议握手只发送到调用方明确授权的目标；未授权目标不会发起网络探测。",
)

_TASK_KIND_REASON = {
    "shared_prerequisite": "共同前置条件是人工评审任务，没有适用的算法功能测试。",
    "conflict_gate": "冲突门是人工编排任务，没有适用的算法功能测试。",
    "design": "设计任务不执行代码或配置修改，没有适用的功能测试。",
    "handoff": "交接任务只记录人工评审和回滚准备，没有适用的功能测试。",
    "combined_review": "混合方案联合评审需要人工证明，不适用单算法功能测试。",
}


class ValidationService:
    def __init__(
        self,
        projects: ProjectRepository,
        plans: MigrationPlanRepository,
        scans: ScanRepository,
        findings: FindingRepository,
        runs: ValidationRunRepository,
        detector: ToolDetector | None = None,
        comparison: ScanComparisonEngine | None = None,
        runner: CommandRunner | None = None,
        adapter_factory: Callable[[ToolCapability], ValidationAdapter] | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
        evidence_listener: Callable[[ValidationRunRecord], None] | None = None,
    ) -> None:
        self._projects = projects
        self._plans = plans
        self._scans = scans
        self._findings = findings
        self._runs = runs
        self._detector = detector or ToolDetector()
        self._comparison = comparison or ScanComparisonEngine(clock=clock)
        self._runner = runner or CommandRunner()
        self._adapter_factory = adapter_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or new_id
        self._evidence_listener = evidence_listener

    # -- read surfaces ----------------------------------------------------
    def tools(self, *, refresh: bool = False) -> tuple[ToolCapability, ...]:
        return self._detector.detect(refresh=refresh)

    def view(
        self, project_id: str, plan_version: int, *, refresh_tools: bool = False
    ) -> ValidationPlanView:
        self._projects.get(project_id)
        plan = self._plans.get(project_id, plan_version)
        capabilities = self.tools(refresh=refresh_tools)
        tasks = [self._task_view(plan, task, capabilities) for task in plan.tasks]
        summary = self._summary(tasks)
        latest_scopes = [
            run.scope
            for task in tasks
            if task.latest_run_id is not None
            for run in (self._runs.get(task.latest_run_id),)
        ]
        covered = tuple(
            dict.fromkeys(case for scope in latest_scopes for case in scope.covered_cases)
        )
        not_covered = tuple(
            dict.fromkeys(case for scope in latest_scopes for case in scope.not_covered)
        )
        if not latest_scopes:
            not_covered = ("尚无验证运行；状态为 not_started，不推断任何安全结论。",)
        return ValidationPlanView(
            project_id=project_id,
            plan_id=plan.plan_id,
            plan_version=plan.plan_version,
            generated_at=self._clock(),
            tasks=tuple(tasks),
            summary=summary,
            tools=capabilities,
            scope=ValidationScope(covered_cases=covered, not_covered=not_covered),
            limitations=GENERAL_LIMITATIONS,
        )

    def task_detail(self, project_id: str, plan_version: int, task_id: str) -> ValidationTaskDetail:
        plan = self._plans.get(project_id, plan_version)
        capabilities = self.tools()
        matching = self._resolve_plan_task(plan, task_id, capabilities)
        view = self._task_view(plan, matching, capabilities)
        runs = self._runs.runs_for_task(project_id, plan_version, matching.task_id)
        return ValidationTaskDetail(task=view, runs=runs)

    def _resolve_plan_task(
        self,
        plan: MigrationPlan,
        task_id: str,
        capabilities: tuple[ToolCapability, ...],
    ) -> PlanTask:
        """Accept either the plan-task id or the derived validation-task id.

        The public view exposes ``validation_task_id``; the CLI and API must not
        force callers to guess the internal plan-task id.
        """
        direct = next((task for task in plan.tasks if task.task_id == task_id), None)
        if direct is not None:
            return direct
        for task in plan.tasks:
            if self._task_view(plan, task, capabilities).validation_task_id == task_id:
                return task
        raise NotFoundError(
            f"task {task_id!r} is not part of migration plan {plan.project_id}/{plan.plan_version}"
        )

    def runs_for_plan(self, project_id: str, plan_version: int) -> tuple[ValidationRunRecord, ...]:
        self._plans.get(project_id, plan_version)
        return self._runs.runs_for_plan(project_id, plan_version)

    def get_run(self, run_id: str) -> ValidationRunRecord:
        return self._runs.get(run_id)

    def report(self, project_id: str, plan_version: int) -> ValidationReport:
        plan_view = self.view(project_id, plan_version)
        runs = self.runs_for_plan(project_id, plan_version)
        return ValidationReport(
            project_id=project_id,
            plan_id=plan_view.plan_id,
            plan_version=plan_version,
            generated_at=self._clock(),
            plan_view=plan_view,
            runs=runs,
            tools=plan_view.tools,
            limitations=GENERAL_LIMITATIONS + plan_view.limitations,
        )

    # -- task derivation --------------------------------------------------
    def _task_view(
        self,
        plan: MigrationPlan,
        task: PlanTask,
        _capabilities: tuple[ToolCapability, ...],
    ) -> ValidationTaskView:
        candidates = tuple(
            dict.fromkeys(
                candidate for trace in task.source.traces for candidate in trace.candidate_ids
            )
        )
        template = template_for(
            task_kind=task.kind.value,
            usage=task.source.usage_type,
            candidate_families=candidates,
        )
        reason: str | None = None
        target: ValidationTarget | None = None
        family = "none"
        parameter_set = "none"
        if template is None:
            reason = _TASK_KIND_REASON.get(
                task.kind.value,
                f"任务候选 {', '.join(candidates) or '无'} 不属于功能测试模板覆盖范围。",
            )
        else:
            family, parameter_set, target, reason = self._resolve_target(task, template, candidates)

        template_id = template.template_id if template is not None else "not-applicable-v1"
        test_type = template.test_type if template is not None else None
        task_id = stable_id(
            "vtask",
            plan.plan_id,
            task.task_id,
            template_id,
            family,
            parameter_set,
        )
        latest = self._runs.latest_for_task(plan.project_id, plan.plan_version, task.task_id)
        run_count = len(self._runs.runs_for_task(plan.project_id, plan.plan_version, task.task_id))
        if latest is None:
            status = (
                ValidationStatus.NOT_APPLICABLE
                if reason is not None
                else ValidationStatus.NOT_STARTED
            )
            evidence = status
            latest_id = None
        else:
            status = latest.status
            evidence = latest.evidence_status
            latest_id = latest.run_id
        if template is not None and target is not None and reason is None:
            scope = template.scope(target.target_family, target.parameter_set)
        else:
            scope = ValidationScope(
                covered_cases=(),
                not_covered=(reason or "没有适用的功能测试。",),
            )
        limitations = tuple(template.not_covered) if template is not None else ()
        return ValidationTaskView(
            validation_task_id=task_id,
            plan_task_id=task.task_id,
            asset_id=task.asset_id,
            plan_target=task.target.value,
            plan_task_kind=task.kind.value,
            template_id=template_id,
            test_type=test_type,
            target=target,
            status=status,
            evidence_status=evidence,
            latest_run_id=latest_id,
            run_count=run_count,
            reason=reason,
            scope=scope,
            limitations=limitations,
        )

    def _resolve_target(
        self,
        task: PlanTask,
        template: FunctionalTestTemplate,
        candidates: tuple[str, ...],
    ) -> tuple[str, str, ValidationTarget | None, str | None]:
        if template.test_type is ValidationTestType.PROTOCOL_HANDSHAKE:
            target = ValidationTarget(
                asset_id=task.asset_id,
                source_algorithm=task.source.algorithm_id,
                usage_type=task.source.usage_type,
                target_family="tls",
                parameter_set="TLS handshake",
            )
            return "tls", "TLS handshake", target, None
        family = target_family(template=template, candidate_families=candidates)
        if family is None:
            return "none", "none", None, "候选算法族没有可执行的测试模板。"
        parameter_set = FAMILY_PARAMETER_SETS.get(family)
        if parameter_set is None:
            return family, "none", None, f"没有为算法族 {family} 定义参数集。"
        target = ValidationTarget(
            asset_id=task.asset_id,
            source_algorithm=task.source.algorithm_id,
            usage_type=task.source.usage_type,
            target_family=family,
            parameter_set=parameter_set,
        )
        return family, parameter_set, target, None

    def _summary(self, tasks: list[ValidationTaskView]) -> ValidationPlanSummary:
        status_counts = {status.value: 0 for status in ValidationStatus}
        evidence_counts = {status.value: 0 for status in ValidationStatus}
        for task in tasks:
            status_counts[task.status.value] += 1
            evidence_counts[task.evidence_status.value] += 1
        return ValidationPlanSummary(
            total=len(tasks),
            status_counts=status_counts,
            evidence_counts=evidence_counts,
        )

    # -- execution --------------------------------------------------------
    def run_task(
        self,
        project_id: str,
        plan_version: int,
        task_id: str,
        *,
        adapter: str = "auto",
        before_scan_id: str | None = None,
        after_scan_id: str | None = None,
        network_authorized: bool = False,
        network_host: str | None = None,
        network_port: int | None = None,
        network_server_name: str | None = None,
        refresh_tools: bool = False,
    ) -> ValidationRunRecord:
        self._projects.get(project_id)
        plan = self._plans.get(project_id, plan_version)
        capabilities = self.tools(refresh=refresh_tools)
        task = self._resolve_plan_task(plan, task_id, capabilities)
        task_view = self._task_view(plan, task, capabilities)
        started = self._clock()
        run_id = self._id_factory("vrun")
        environment = self._environment(capabilities, started)
        comparison = self._load_comparison(
            project_id,
            plan,
            before_scan_id=before_scan_id,
            after_scan_id=after_scan_id,
        )
        network_target = self._network_target(
            task_view,
            network_authorized=network_authorized,
            host=network_host,
            port=network_port,
            server_name=network_server_name,
        )

        if task_view.reason is not None or task_view.target is None:
            reason = task_view.reason or "没有适用的验证目标。"
            scope = ValidationScope(covered_cases=(), not_covered=(reason,))
            record = ValidationRunRecord(
                run_id=run_id,
                validation_task_id=task_view.validation_task_id,
                project_id=project_id,
                plan_id=plan.plan_id,
                plan_version=plan_version,
                task_id=task.task_id,
                template_id=task_view.template_id,
                test_type=task_view.test_type,
                adapter_id=self._selected_capability(capabilities, task_view).adapter_id,
                target=None,
                status=ValidationStatus.NOT_APPLICABLE,
                evidence_status=ValidationStatus.NOT_APPLICABLE,
                input=None,
                environment=environment,
                scope=scope,
                limitations=(reason,),
                network_target=network_target,
                comparison=comparison,
                result_summary=reason,
                error=None,
                log_digest=digest_text(reason),
                started_at=started,
                finished_at=self._finished_after(started),
            )
            self._runs.add(record)
            self._notify(record)
            return record

        template = self._template_for_view(task_view)
        if template is None or task_view.target is None:  # pragma: no cover - guarded above
            raise ConfigurationError("validation target is missing its template")

        if template.test_type is ValidationTestType.PROTOCOL_HANDSHAKE and network_target is None:
            reason = (
                "协议握手需要调用方显式提供 network_authorized=true 及 host/port；"
                "未授权目标，未执行任何网络操作。"
            )
            scope = ValidationScope(covered_cases=(), not_covered=(reason,))
            record = ValidationRunRecord(
                run_id=run_id,
                validation_task_id=task_view.validation_task_id,
                project_id=project_id,
                plan_id=plan.plan_id,
                plan_version=plan_version,
                task_id=task.task_id,
                template_id=template.template_id,
                test_type=template.test_type,
                adapter_id=self._selected_capability(capabilities, task_view).adapter_id,
                target=task_view.target,
                status=ValidationStatus.NOT_APPLICABLE,
                evidence_status=ValidationStatus.NOT_APPLICABLE,
                input=self._input(template),
                environment=environment,
                scope=scope,
                limitations=(reason,),
                network_target=None,
                comparison=comparison,
                result_summary=reason,
                error=None,
                log_digest=digest_text(reason),
                started_at=started,
                finished_at=self._finished_after(started),
            )
            self._runs.add(record)
            self._notify(record)
            return record

        capability, adapter_instance = self._select_adapter(capabilities, task_view, adapter)
        if adapter != "auto" and capability.status is not ToolStatus.AVAILABLE:
            raise ConfigurationError(
                f"requested adapter {capability.adapter_id.value!r} is "
                f"{capability.status.value}; install it or omit --adapter"
            )
        input = self._input(template)
        if capability.status is not ToolStatus.AVAILABLE or not self._can_run(
            capability, task_view
        ):
            if capability.status is not ToolStatus.AVAILABLE:
                reason = (
                    f"外部工具 {capability.adapter_id.value} 不可用（{capability.status.value}）；"
                    "未执行任何命令，任务降级为 not_applicable。"
                )
            else:
                reason = (
                    f"外部工具 {capability.adapter_id.value} 未报告该用例需要的算法能力；"
                    "未执行命令，任务降级为 not_applicable。"
                )
            scope = ValidationScope(covered_cases=(), not_covered=(reason,))
            record = ValidationRunRecord(
                run_id=run_id,
                validation_task_id=task_view.validation_task_id,
                project_id=project_id,
                plan_id=plan.plan_id,
                plan_version=plan_version,
                task_id=task.task_id,
                template_id=template.template_id,
                test_type=template.test_type,
                adapter_id=capability.adapter_id,
                target=task_view.target,
                status=ValidationStatus.NOT_APPLICABLE,
                evidence_status=ValidationStatus.NOT_APPLICABLE,
                input=input,
                environment=environment,
                scope=scope,
                limitations=(reason, "工具缺失或能力不足是显式降级，不推断通过或失败。"),
                network_target=None,
                comparison=comparison,
                result_summary=reason,
                error=None,
                log_digest=digest_text(reason),
                started_at=started,
                finished_at=self._finished_after(started),
            )
            self._runs.add(record)
            self._notify(record)
            return record
        running = ValidationRunRecord(
            run_id=run_id,
            validation_task_id=task_view.validation_task_id,
            project_id=project_id,
            plan_id=plan.plan_id,
            plan_version=plan_version,
            task_id=task.task_id,
            template_id=template.template_id,
            test_type=template.test_type,
            adapter_id=capability.adapter_id,
            target=task_view.target,
            status=ValidationStatus.RUNNING,
            evidence_status=ValidationStatus.RUNNING,
            input=input,
            environment=environment,
            scope=ValidationScope(covered_cases=(), not_covered=template.not_covered),
            network_target=network_target,
            comparison=comparison,
            result_summary="验证运行中。",
            log_digest=digest_text("running"),
            started_at=started,
        )
        self._runs.add(running)

        try:
            outcome = adapter_instance.run(
                AdapterRequest(
                    template=template,
                    target=task_view.target,
                    input=input,
                    network_target=network_target,
                )
            )
        except Exception as exc:  # pragma: no cover - defensive boundary
            outcome = AdapterOutcome(
                adapter_id=capability.adapter_id,
                status=ValidationStatus.FAILED,
                capability=capability,
                checks=(
                    ValidationCheck(
                        check_id="adapter_execution",
                        description="适配器执行未抛出未处理异常",
                        passed=False,
                        observed=str(exc)[:1000],
                    ),
                ),
                commands=(),
                result_summary=f"适配器执行异常：{exc}"[:1000],
                error=str(exc)[:1000],
                limitations=("适配器异常被记录为失败，不重试或伪造通过。",),
                log_digest=digest_text(str(exc)),
            )

        finished = self._finished_after(started)
        evidence = self._evidence_status(task_view, outcome, comparison)
        scope = self._outcome_scope(template, outcome)
        limitations = self._limitations(template, outcome, comparison, evidence)
        record = ValidationRunRecord(
            run_id=run_id,
            validation_task_id=task_view.validation_task_id,
            project_id=project_id,
            plan_id=plan.plan_id,
            plan_version=plan_version,
            task_id=task.task_id,
            template_id=template.template_id,
            test_type=template.test_type,
            adapter_id=outcome.adapter_id,
            target=task_view.target,
            status=outcome.status,
            evidence_status=evidence,
            input=input,
            environment=environment,
            commands=outcome.commands,
            checks=outcome.checks,
            scope=scope,
            limitations=limitations,
            network_target=network_target,
            comparison=comparison,
            result_summary=outcome.result_summary or "验证完成。",
            error=outcome.error,
            log_digest=outcome.log_digest or digest_text(outcome.result_summary),
            started_at=started,
            finished_at=finished,
        )
        self._runs.update(record)
        self._notify(record)
        return record

    # -- adapter selection -------------------------------------------------
    def _notify(self, record: ValidationRunRecord) -> None:
        """Notify an optional listener after a run is persisted.

        Listener failures are swallowed: a recorded run must remain valid even
        if the migration-side evidence hook fails.
        """
        if self._evidence_listener is None:
            return
        try:
            self._evidence_listener(record)
        except Exception:  # pragma: no cover - listener boundary
            return

    def _select_adapter(
        self,
        capabilities: tuple[ToolCapability, ...],
        task: ValidationTaskView,
        requested: str,
    ) -> tuple[ToolCapability, ValidationAdapter]:
        if task.target is None or task.template_id == "not-applicable-v1":
            capability = self._selected_capability(capabilities, task)
            return capability, self._adapter(capability)
        if requested != "auto":
            try:
                adapter_id = ValidationAdapterId(requested)
            except ValueError as exc:
                raise ConfigurationError(f"unknown validation adapter {requested!r}") from exc
            selected = next((item for item in capabilities if item.adapter_id is adapter_id), None)
            if selected is None:  # pragma: no cover - detector always returns four
                raise NotFoundError(f"no capability record for adapter {requested!r}")
            return selected, self._adapter(selected)
        order = self._adapter_order(task)
        for adapter_id in order:
            candidate = next((item for item in capabilities if item.adapter_id is adapter_id), None)
            if candidate is not None and self._can_run(candidate, task):
                return candidate, self._adapter(candidate)
        fallback = self._selected_capability(capabilities, task)
        return fallback, self._adapter(fallback)

    def _adapter_order(self, task: ValidationTaskView) -> tuple[ValidationAdapterId, ...]:
        family = task.target.target_family.casefold() if task.target else ""
        if task.test_type is ValidationTestType.PROTOCOL_HANDSHAKE:
            return (ValidationAdapterId.OPENSSL, ValidationAdapterId.TONGSUO)
        if family == "sm2":
            return (
                ValidationAdapterId.GMSSL,
                ValidationAdapterId.OPENSSL,
                ValidationAdapterId.TONGSUO,
            )
        if family == "ml-kem":
            return (
                ValidationAdapterId.OPENSSL,
                ValidationAdapterId.TONGSUO,
                ValidationAdapterId.LIBOQS,
            )
        return (
            ValidationAdapterId.OPENSSL,
            ValidationAdapterId.TONGSUO,
            ValidationAdapterId.GMSSL,
            ValidationAdapterId.LIBOQS,
        )

    def _selected_capability(
        self, capabilities: tuple[ToolCapability, ...], task: ValidationTaskView
    ) -> ToolCapability:
        order = self._adapter_order(task)
        for adapter_id in order:
            capability = next(
                (item for item in capabilities if item.adapter_id is adapter_id), None
            )
            if capability is not None and self._can_run(capability, task):
                return capability
        for adapter_id in order:
            capability = next(
                (item for item in capabilities if item.adapter_id is adapter_id), None
            )
            if capability is not None:
                return capability
        return capabilities[0]

    def _can_run(self, capability: ToolCapability, task: ValidationTaskView) -> bool:
        if task.target is None or task.test_type not in capability.supported_tests:
            return False
        family = task.target.target_family.casefold()
        parameter = task.target.parameter_set
        if task.test_type is ValidationTestType.SIGNATURE:
            token = {
                "ml-dsa": parameter,
                "slh-dsa": parameter,
                "sm2": "SM2",
                "rsa": "RSA",
                "ecdsa": "ECDSA",
                "ed25519": "ED25519",
            }.get(family)
            return token is not None and _contains(capability.signature_algorithms, token)
        if task.test_type is ValidationTestType.ENCRYPTION:
            token = {"sm2": "SM2", "rsa": "RSA"}.get(family)
            return token is not None and _contains(capability.signature_algorithms, token)
        if task.test_type is ValidationTestType.KEM:
            return _contains(capability.kem_algorithms, parameter)
        return task.test_type is ValidationTestType.PROTOCOL_HANDSHAKE

    def _adapter(self, capability: ToolCapability) -> ValidationAdapter:
        if self._adapter_factory is not None:
            return self._adapter_factory(capability)
        if capability.adapter_id is ValidationAdapterId.TONGSUO:
            return OpenSSLAdapter(
                capability,
                adapter_id=ValidationAdapterId.TONGSUO,
                runner=self._runner,
            )
        if capability.adapter_id is ValidationAdapterId.OPENSSL:
            return OpenSSLAdapter(capability, runner=self._runner)
        if capability.adapter_id is ValidationAdapterId.GMSSL:
            return GmSSLAdapter(capability, runner=self._runner)
        if capability.adapter_id is ValidationAdapterId.LIBOQS:
            return LiboqsAdapter(capability)
        raise ConfigurationError(f"unsupported adapter {capability.adapter_id.value}")

    # -- inputs, environment, scans --------------------------------------
    def _template_for_view(self, task: ValidationTaskView) -> FunctionalTestTemplate | None:
        if task.target is None:
            return None
        if task.test_type is ValidationTestType.PROTOCOL_HANDSHAKE:
            return HANDSHAKE_TEMPLATE
        for template in (
            SIGNATURE_TEMPLATE,
            ENCRYPTION_TEMPLATE,
            KEM_TEMPLATE,
        ):
            if template.test_type is task.test_type:
                return template
        return None

    @staticmethod
    def _input(template: FunctionalTestTemplate) -> ValidationInput:
        return ValidationInput(
            input_revision=template.input_revision,
            message_digest=digest_bytes(template.message),
            message_length=len(template.message),
        )

    def _environment(
        self, capabilities: tuple[ToolCapability, ...], captured_at: datetime
    ) -> ValidationEnvironment:
        return ValidationEnvironment(
            platform=PlatformInfo.current(),
            captured_at=captured_at,
            tools=capabilities,
            notes=("环境由每次运行捕获；工具能力为当前探测结果。",),
        )

    def _finished_after(self, started: datetime) -> datetime:
        finished = self._clock()
        if finished < started:
            return started
        return finished

    def _network_target(
        self,
        task: ValidationTaskView,
        *,
        network_authorized: bool,
        host: str | None,
        port: int | None,
        server_name: str | None,
    ) -> NetworkTarget | None:
        if task.test_type is not ValidationTestType.PROTOCOL_HANDSHAKE:
            return None
        if not network_authorized:
            return None
        if host is None or port is None:
            raise ConfigurationError(
                "network_authorized=true requires an explicit network host and port"
            )
        return NetworkTarget(host=host, port=port, server_name=server_name)

    def _load_comparison(
        self,
        project_id: str,
        plan: MigrationPlan,
        *,
        before_scan_id: str | None,
        after_scan_id: str | None,
    ) -> ScanComparison | None:
        if before_scan_id is None and after_scan_id is None:
            return None
        if before_scan_id is None or after_scan_id is None:
            raise ConfigurationError("before_scan_id and after_scan_id must be provided together")
        if before_scan_id == after_scan_id:
            raise ConfigurationError("before and after scans must be different")
        before = self._scan_for_project(project_id, before_scan_id)
        after = self._scan_for_project(project_id, after_scan_id)
        if before.status not in {ScanStatus.COMPLETED, ScanStatus.PARTIAL}:
            raise ConfigurationError(
                "before scan must be completed or partial to provide an asset snapshot"
            )
        before_assets = self._assets_for_scan(project_id, before_scan_id)
        after_assets = self._assets_for_scan(project_id, after_scan_id)
        after_paths = self._scans.analysed_paths(after_scan_id)
        families = self._plan_target_families(plan)
        if not families:
            families = default_target_families({asset.usage_type for asset in before_assets})
        comparison = self._comparison.compare(
            before_scan=before,
            after_scan=after,
            before_assets=before_assets,
            after_assets=after_assets,
            before_paths={},
            after_paths=after_paths,
            target_families=families,
        )
        return comparison

    def compare_scans(
        self,
        project_id: str,
        before_scan_id: str,
        after_scan_id: str,
        *,
        plan_version: int | None = None,
    ) -> ScanComparison:
        self._projects.get(project_id)
        before = self._scan_for_project(project_id, before_scan_id)
        after = self._scan_for_project(project_id, after_scan_id)
        before_assets = self._assets_for_scan(project_id, before_scan_id)
        after_assets = self._assets_for_scan(project_id, after_scan_id)
        families: tuple[str, ...] = ()
        if plan_version is not None:
            plan = self._plans.get(project_id, plan_version)
            families = self._plan_target_families(plan)
        if not families:
            families = default_target_families({asset.usage_type for asset in before_assets})
        return self._comparison.compare(
            before_scan=before,
            after_scan=after,
            before_assets=before_assets,
            after_assets=after_assets,
            before_paths={},
            after_paths=self._scans.analysed_paths(after_scan_id),
            target_families=families,
        )

    def _scan_for_project(self, project_id: str, scan_id: str) -> ScanRun:
        scan = self._scans.get(scan_id)
        if scan.project_id != project_id:
            raise NotFoundError(f"scan {scan_id!r} is not part of project {project_id!r}")
        return scan

    def _assets_for_scan(self, project_id: str, scan_id: str) -> list[CryptoAsset]:
        aggregates = aggregate_assets(project_id, self._findings.for_scan_all(scan_id))
        return [aggregate.asset for aggregate in aggregates]

    def _plan_target_families(self, plan: MigrationPlan) -> tuple[str, ...]:
        candidates = tuple(
            candidate.casefold()
            for task in plan.tasks
            for trace in task.source.traces
            for candidate in trace.candidate_ids
            if candidate.casefold() in FAMILY_PARAMETER_SETS
        )
        return tuple(dict.fromkeys(candidates))

    # -- evidence and scope ----------------------------------------------
    def _evidence_status(
        self,
        task: ValidationTaskView,
        outcome: AdapterOutcome,
        comparison: ScanComparison | None,
    ) -> ValidationStatus:
        if outcome.status is ValidationStatus.NOT_APPLICABLE:
            return ValidationStatus.NOT_APPLICABLE
        if outcome.status is ValidationStatus.FAILED:
            return ValidationStatus.FAILED
        if outcome.status is not ValidationStatus.PASSED:
            return ValidationStatus.PARTIAL
        if task.test_type is ValidationTestType.PROTOCOL_HANDSHAKE:
            return ValidationStatus.PARTIAL
        if comparison is None or not comparison.coverage_complete or task.target is None:
            return ValidationStatus.PARTIAL
        target_id = task.target.asset_id
        if any(item.asset_id == target_id for item in comparison.remaining):
            return ValidationStatus.PARTIAL
        if any(item.asset_id == target_id for item in comparison.uncovered):
            return ValidationStatus.PARTIAL
        for pair in comparison.migrated:
            if pair.source.asset_id != target_id:
                continue
            if _algorithm_matches(pair.target.algorithm_id, task.target.target_family):
                return ValidationStatus.PASSED
        return ValidationStatus.PARTIAL

    @staticmethod
    def _outcome_scope(
        template: FunctionalTestTemplate, outcome: AdapterOutcome
    ) -> ValidationScope:
        if outcome.status is ValidationStatus.NOT_APPLICABLE:
            return ValidationScope(
                covered_cases=(),
                not_covered=outcome.limitations or (outcome.result_summary,),
            )
        covered = (
            outcome.covered_cases if outcome.covered_cases is not None else template.covered_cases
        )
        return ValidationScope(
            covered_cases=tuple(case[:200] for case in covered),
            not_covered=tuple(dict.fromkeys((*template.not_covered, *outcome.limitations))),
        )

    @staticmethod
    def _limitations(
        template: FunctionalTestTemplate,
        outcome: AdapterOutcome,
        comparison: ScanComparison | None,
        evidence: ValidationStatus,
    ) -> tuple[str, ...]:
        values = [
            *template.not_covered,
            *outcome.limitations,
            *GENERAL_LIMITATIONS,
        ]
        if comparison is not None:
            values.extend(comparison.limitations)
        if evidence is ValidationStatus.PARTIAL and outcome.status is ValidationStatus.PASSED:
            values.append(
                "功能测试通过但迁移差异缺失、未完成或未确认目标资产，证据只能是 partial。"
            )
        return tuple(dict.fromkeys(item[:200] for item in values))


def _contains(values: tuple[str, ...], token: str) -> bool:
    folded = token.casefold()
    return any(value.casefold() == folded for value in values)


def _algorithm_matches(algorithm: str, family: str) -> bool:
    folded = algorithm.casefold().replace("_", "-")
    family = family.casefold().replace("_", "-")
    return folded == family or folded.startswith(f"{family}-")
