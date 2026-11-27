"""Dual-target assessment and persisted migration-plan orchestration."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from cryptaloom.core.enums import PolicyProfile
from cryptaloom.core.errors import ConflictError, NotFoundError
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset
from cryptaloom.migration.comparison import DualComparisonEngine
from cryptaloom.migration.models import (
    BatchDecisionResponse,
    BlockerClosure,
    BlockerKind,
    BlockerResolvedBy,
    BlockerUpdateResponse,
    DecisionOutcome,
    DecisionUpdateResponse,
    DualAssetAssessment,
    DualProjectAssessment,
    DualProjectAssessmentPage,
    MigrationPlan,
    MigrationPlanPage,
    MigrationPlanView,
    PlanDecision,
    PlanStatus,
    PlanTask,
    TaskBlocker,
    TaskDecisionState,
    TaskStatus,
)
from cryptaloom.migration.planner import MigrationPlanner
from cryptaloom.policies.guomi import GuomiAssessmentContext
from cryptaloom.policies.pqc import PQCAssessmentContext
from cryptaloom.services.assets import AssetService
from cryptaloom.services.guomi import GuomiService
from cryptaloom.services.pqc import PQCService
from cryptaloom.storage.db import StorageError
from cryptaloom.storage.repositories import (
    MigrationPlanRepository,
    ProjectRepository,
    ValidationRunRepository,
)
from cryptaloom.validation.models import ValidationRunRecord, ValidationStatus, ValidationTestType

ASSESSMENT_LIMITATION = (
    "双目标编排层分别保留 PQC 与 Guomi 的 verdict、候选和限制；差异、共享前置、"
    "冲突和混合方案评审不会把两类方案合并成新的安全结论。混合方案没有自动启用路径。"
)

PLAN_LIMITATION = (
    "迁移计划是静态编排与人工决策记录，不修改代码、配置、证书或密钥；"
    "接受任务不等于迁移完成。证据阻塞可引用通过的协议握手运行（只覆盖协议证明）"
    "或提交人工声明解除；解除只说明有人提交了依据，不代表迁移完成或安全结论。"
)


class MigrationService:
    def __init__(
        self,
        projects: ProjectRepository,
        assets: AssetService,
        pqc: PQCService,
        guomi: GuomiService,
        plans: MigrationPlanRepository,
        comparison: DualComparisonEngine | None = None,
        planner: MigrationPlanner | None = None,
        runs: ValidationRunRepository | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._projects = projects
        self._assets = assets
        self._pqc = pqc
        self._guomi = guomi
        self._plans = plans
        self._runs = runs
        self._comparison = comparison if comparison is not None else DualComparisonEngine()
        self._planner = planner if planner is not None else MigrationPlanner()
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def comparison_engine(self) -> DualComparisonEngine:
        return self._comparison

    @property
    def planner(self) -> MigrationPlanner:
        return self._planner

    # -- dual assessment -------------------------------------------------
    def assess_project(
        self,
        project_id: str,
        *,
        profile: PolicyProfile = PolicyProfile.PQC_AND_GUOMI,
        pqc_context: PQCAssessmentContext | None = None,
        guomi_context: GuomiAssessmentContext | None = None,
        pqc_context_provided: bool = False,
        guomi_context_provided: bool = False,
    ) -> DualProjectAssessment:
        self._projects.get(project_id)
        return self.assess_snapshot(
            project_id,
            self._assets.for_project(project_id),
            profile=profile,
            pqc_context=pqc_context,
            guomi_context=guomi_context,
            pqc_context_provided=pqc_context_provided,
            guomi_context_provided=guomi_context_provided,
        )

    def assess_snapshot(
        self,
        project_id: str,
        assets: Iterable[CryptoAsset],
        *,
        profile: PolicyProfile = PolicyProfile.PQC_AND_GUOMI,
        pqc_context: PQCAssessmentContext | None = None,
        guomi_context: GuomiAssessmentContext | None = None,
        pqc_context_provided: bool = False,
        guomi_context_provided: bool = False,
    ) -> DualProjectAssessment:
        ordered = sorted(assets, key=lambda asset: asset.asset_id)
        effective_pqc = pqc_context if pqc_context is not None else PQCAssessmentContext()
        effective_guomi = guomi_context if guomi_context is not None else GuomiAssessmentContext()
        pqc_scope = (
            "provided"
            if profile in {PolicyProfile.PQC, PolicyProfile.PQC_AND_GUOMI} and pqc_context_provided
            else "default"
            if profile in {PolicyProfile.PQC, PolicyProfile.PQC_AND_GUOMI}
            else "not_selected"
        )
        guomi_scope = (
            "provided"
            if profile in {PolicyProfile.GUOMI, PolicyProfile.PQC_AND_GUOMI}
            and guomi_context_provided
            else "default"
            if profile in {PolicyProfile.GUOMI, PolicyProfile.PQC_AND_GUOMI}
            else "not_selected"
        )
        items: list[DualAssetAssessment] = []
        outcome_counts: dict[str, int] = {}
        conflict_counts: dict[str, int] = {}
        mixed_count = 0
        for asset in ordered:
            pqc = (
                self._pqc.evaluate(asset, effective_pqc)
                if profile in {PolicyProfile.PQC, PolicyProfile.PQC_AND_GUOMI}
                else None
            )
            guomi = (
                self._guomi.evaluate(asset, effective_guomi)
                if profile in {PolicyProfile.GUOMI, PolicyProfile.PQC_AND_GUOMI}
                else None
            )
            comparison = None
            if pqc is not None and guomi is not None:
                dual = self._comparison.compare(asset, pqc, guomi)
                comparison = dual.comparison
                if comparison is not None:
                    outcome_counts[comparison.outcome.value] = (
                        outcome_counts.get(comparison.outcome.value, 0) + 1
                    )
                    for conflict in comparison.conflicts:
                        conflict_counts[conflict.severity.value] = (
                            conflict_counts.get(conflict.severity.value, 0) + 1
                        )
                    mixed_count += len(comparison.mixed_schemes)
            else:
                assessment = pqc if pqc is not None else guomi
                if assessment is None:
                    raise RuntimeError("no assessment available for the asset")
                dual = DualAssetAssessment(
                    dual_id=stable_id(
                        "dual",
                        asset.asset_id,
                        profile.value,
                        assessment.assessment_id,
                    ),
                    asset_id=asset.asset_id,
                    asset=asset,
                    profile=profile,
                    pqc=pqc,
                    guomi=guomi,
                    comparison=None,
                    limitations=(ASSESSMENT_LIMITATION,),
                )
            items.append(dual)
        return DualProjectAssessment(
            project_id=project_id,
            profile=profile,
            pqc_rule_pack_id=(
                self._pqc.engine.pack.rule_pack_id
                if profile in {PolicyProfile.PQC, PolicyProfile.PQC_AND_GUOMI}
                else None
            ),
            pqc_rule_pack_version=(
                self._pqc.engine.pack.rule_pack_version
                if profile in {PolicyProfile.PQC, PolicyProfile.PQC_AND_GUOMI}
                else None
            ),
            guomi_rule_pack_id=(
                self._guomi.engine.pack.rule_pack_id
                if profile in {PolicyProfile.GUOMI, PolicyProfile.PQC_AND_GUOMI}
                else None
            ),
            guomi_rule_pack_version=(
                self._guomi.engine.pack.rule_pack_version
                if profile in {PolicyProfile.GUOMI, PolicyProfile.PQC_AND_GUOMI}
                else None
            ),
            pqc_context_scope=pqc_scope,
            guomi_context_scope=guomi_scope,
            total=len(items),
            items=tuple(items),
            outcome_counts=dict(sorted(outcome_counts.items())),
            conflict_counts=dict(sorted(conflict_counts.items())),
            mixed_scheme_count=mixed_count,
            limitation=ASSESSMENT_LIMITATION,
        )

    def page_assessment(
        self,
        assessment: DualProjectAssessment,
        *,
        limit: int,
        offset: int,
    ) -> DualProjectAssessmentPage:
        return DualProjectAssessmentPage(
            project_id=assessment.project_id,
            profile=assessment.profile,
            pqc_rule_pack_id=assessment.pqc_rule_pack_id,
            pqc_rule_pack_version=assessment.pqc_rule_pack_version,
            guomi_rule_pack_id=assessment.guomi_rule_pack_id,
            guomi_rule_pack_version=assessment.guomi_rule_pack_version,
            pqc_context_scope=assessment.pqc_context_scope,
            guomi_context_scope=assessment.guomi_context_scope,
            total=assessment.total,
            returned=len(assessment.items[offset : offset + limit]),
            limit=limit,
            offset=offset,
            items=assessment.items[offset : offset + limit],
            outcome_counts=assessment.outcome_counts,
            conflict_counts=assessment.conflict_counts,
            mixed_scheme_count=assessment.mixed_scheme_count,
            limitation=assessment.limitation,
        )

    # -- plans -----------------------------------------------------------
    def create_plan(
        self,
        project_id: str,
        *,
        plan_version: int,
        profile: PolicyProfile = PolicyProfile.PQC_AND_GUOMI,
        pqc_context: PQCAssessmentContext | None = None,
        guomi_context: GuomiAssessmentContext | None = None,
        pqc_context_provided: bool = False,
        guomi_context_provided: bool = False,
    ) -> MigrationPlanView:
        self._projects.get(project_id)
        assets = {asset.asset_id: asset for asset in self._assets.for_project(project_id)}
        candidate_plan = self._build_plan(
            project_id,
            plan_version=plan_version,
            profile=profile,
            assets=assets,
            pqc_context=pqc_context,
            guomi_context=guomi_context,
            pqc_context_provided=pqc_context_provided,
            guomi_context_provided=guomi_context_provided,
        )
        existing = self._plans.find(project_id, plan_version)
        if existing is not None:
            if existing.input_digest != candidate_plan.input_digest:
                raise ConflictError(
                    f"migration plan {plan_version} already exists with different inputs; "
                    "choose a new plan version"
                )
            return self.view(existing)
        stored = self._plans.add(candidate_plan)
        return self.view(stored)

    def _build_plan(
        self,
        project_id: str,
        *,
        plan_version: int,
        profile: PolicyProfile,
        assets: dict[str, CryptoAsset],
        pqc_context: PQCAssessmentContext | None,
        guomi_context: GuomiAssessmentContext | None,
        pqc_context_provided: bool,
        guomi_context_provided: bool,
    ) -> MigrationPlan:
        assessment = self.assess_snapshot(
            project_id,
            assets.values(),
            profile=profile,
            pqc_context=pqc_context,
            guomi_context=guomi_context,
            pqc_context_provided=pqc_context_provided,
            guomi_context_provided=guomi_context_provided,
        )
        return self._planner.build(
            project_id=project_id,
            plan_version=plan_version,
            dual=assessment,
            assets=assets,
            generated_at=self._clock(),
        )

    def get_plan(self, project_id: str, plan_version: int) -> MigrationPlanView:
        plan = self._plans.get(project_id, plan_version)
        return self.view(plan)

    def list_plans(self, project_id: str) -> tuple[dict[str, object], ...]:
        self._projects.get(project_id)
        return tuple(
            {
                "plan_id": item.plan_id,
                "plan_version": item.plan_version,
                "profile": item.profile,
                "input_digest": item.input_digest,
                "generated_at": item.generated_at.isoformat(),
                "summary": item.summary,
            }
            for item in self._plans.list_for_project(project_id)
        )

    def view(self, plan: MigrationPlan) -> MigrationPlanView:
        if plan.input_digest != plan.computed_input_digest:
            raise StorageError(
                f"migration plan {plan.project_id}/{plan.plan_version} input digest "
                "does not match its stored snapshot"
            )
        decisions = self._plans.decisions(plan.project_id, plan.plan_version)
        closures = self._plans.closures(plan.project_id, plan.plan_version)
        tasks = plan.tasks
        states = self._task_states(tasks, decisions, closures)
        status = self._plan_status(states, decisions, tasks)
        plan_with_decisions = plan.model_copy(update={"decisions": decisions})
        return MigrationPlanView(
            plan=plan_with_decisions,
            plan_status=status,
            task_states=states,
            decisions=decisions,
        )

    def page_plan(
        self,
        view: MigrationPlanView,
        *,
        limit: int,
        offset: int,
    ) -> MigrationPlanPage:
        plan = view.plan
        selected = plan.tasks[offset : offset + limit]
        selected_ids = {task.task_id for task in selected}
        states = tuple(state for state in view.task_states if state.task_id in selected_ids)
        decisions = view.decisions
        summary = plan.summary.model_copy(
            update={
                "decisions_accepted": sum(
                    decision.decision is DecisionOutcome.ACCEPTED for decision in decisions
                ),
                "decisions_rejected": sum(
                    decision.decision is DecisionOutcome.REJECTED for decision in decisions
                ),
            }
        )
        return MigrationPlanPage(
            plan_id=plan.plan_id,
            project_id=plan.project_id,
            plan_version=plan.plan_version,
            profile=plan.profile,
            plan_status=view.plan_status,
            generated_at=plan.generated_at,
            input_digest=plan.input_digest,
            migration_rule_pack_id=plan.migration_rule_pack_id,
            migration_rule_pack_version=plan.migration_rule_pack_version,
            pqc_rule_pack_id=plan.assessment.pqc_rule_pack_id,
            pqc_rule_pack_version=plan.assessment.pqc_rule_pack_version,
            guomi_rule_pack_id=plan.assessment.guomi_rule_pack_id,
            guomi_rule_pack_version=plan.assessment.guomi_rule_pack_version,
            pqc_context_scope=plan.pqc_context_scope,
            guomi_context_scope=plan.guomi_context_scope,
            summary=summary,
            total=len(plan.tasks),
            returned=len(selected),
            limit=limit,
            offset=offset,
            items=selected,
            task_states=states,
            decisions=decisions,
            blockers_open=sum(
                1
                for state in view.task_states
                for blocker in state.active_blockers
                if blocker.kind is not BlockerKind.MANUAL_DECISION
            ),
            blockers_closed=sum(len(state.resolved_blockers) for state in view.task_states),
            limitations=plan.limitations,
        )

    def decide(
        self,
        project_id: str,
        plan_version: int,
        task_id: str,
        *,
        decision: DecisionOutcome,
        reason: str,
        owner: str,
        status: TaskStatus,
    ) -> DecisionUpdateResponse:
        plan = self._plans.get(project_id, plan_version)
        task = next((item for item in plan.tasks if item.task_id == task_id), None)
        if task is None:
            raise NotFoundError(
                f"task {task_id!r} is not part of migration plan {project_id}/{plan_version}"
            )
        existing = self._plans.decision(project_id, plan_version, task_id)
        now = self._clock()
        decided_at = now if existing is None else existing.decided_at
        record = PlanDecision(
            decision_id=stable_id("dec", project_id, str(plan_version), task_id),
            project_id=project_id,
            plan_id=plan.plan_id,
            plan_version=plan_version,
            task_id=task_id,
            decision=decision,
            reason=reason,
            owner=owner,
            status=status,
            decided_at=decided_at,
            updated_at=now,
        )
        self._plans.upsert_decision(record)
        decisions = self._plans.decisions(project_id, plan_version)
        closures = self._plans.closures(project_id, plan_version)
        states = self._task_states(plan.tasks, decisions, closures)
        state = next(item for item in states if item.task_id == task_id)
        return DecisionUpdateResponse(
            decision=record,
            task_state=state,
            plan_status=self._plan_status(states, decisions, plan.tasks),
        )

    def decide_batch(
        self,
        project_id: str,
        plan_version: int,
        task_ids: tuple[str, ...],
        *,
        decision: DecisionOutcome,
        reason: str,
        owner: str,
        status: TaskStatus,
    ) -> BatchDecisionResponse:
        """Record the same decision for several tasks in one transaction."""
        plan = self._plans.get(project_id, plan_version)
        ids = list(dict.fromkeys(task_ids))
        if not ids:
            raise ConflictError("a batch decision requires at least one task id")
        known = {task.task_id for task in plan.tasks}
        missing = [task_id for task_id in ids if task_id not in known]
        if missing:
            preview = ", ".join(repr(item) for item in missing[:5])
            raise NotFoundError(
                f"tasks {preview} are not part of migration plan {project_id}/{plan_version}"
            )
        existing = {
            item.task_id: item for item in self._plans.decisions(project_id, plan_version)
        }
        now = self._clock()
        records = tuple(
            PlanDecision(
                decision_id=stable_id("dec", project_id, str(plan_version), task_id),
                project_id=project_id,
                plan_id=plan.plan_id,
                plan_version=plan_version,
                task_id=task_id,
                decision=decision,
                reason=reason,
                owner=owner,
                status=status,
                decided_at=existing[task_id].decided_at if task_id in existing else now,
                updated_at=now,
            )
            for task_id in ids
        )
        applied = self._plans.upsert_decisions(records)
        decisions = self._plans.decisions(project_id, plan_version)
        closures = self._plans.closures(project_id, plan_version)
        states = self._task_states(plan.tasks, decisions, closures)
        return BatchDecisionResponse(
            applied=applied,
            decisions_total=len(decisions),
            plan_status=self._plan_status(states, decisions, plan.tasks),
        )

    def close_blocker(
        self,
        project_id: str,
        plan_version: int,
        task_id: str,
        blocker_id: str,
        *,
        resolved_by: BlockerResolvedBy,
        run_id: str | None = None,
        note: str | None = None,
        owner: str,
    ) -> BlockerUpdateResponse:
        """Clear one evidence blocker with a run reference or manual statement."""
        plan = self._plans.get(project_id, plan_version)
        task = next((item for item in plan.tasks if item.task_id == task_id), None)
        if task is None:
            raise NotFoundError(
                f"task {task_id!r} is not part of migration plan {project_id}/{plan_version}"
            )
        blocker = next((item for item in task.blockers if item.blocker_id == blocker_id), None)
        if blocker is None:
            raise NotFoundError(f"blocker {blocker_id!r} is not part of task {task_id!r}")
        if blocker.kind is BlockerKind.MANUAL_DECISION:
            raise ConflictError(
                "manual_decision blockers are cleared by recording a task decision, not a closure"
            )
        now = self._clock()
        run_digest: str | None = None
        run_status: str | None = None
        if resolved_by is BlockerResolvedBy.VALIDATION_RUN:
            if blocker.kind is not BlockerKind.PROTOCOL_PROOF:
                raise ConflictError(
                    "a validation run can only clear protocol_proof blockers; "
                    "unknown facts and conflicts require a manual closure with a note"
                )
            if run_id is None:
                raise ConflictError("validation_run closure requires run_id")
            if self._runs is None:  # pragma: no cover - API/CLI always inject it
                raise ConflictError("validation runs are not available in this service")
            run = self._runs.get(run_id)
            if (
                run.project_id != project_id
                or run.plan_version != plan_version
                or run.task_id != task_id
            ):
                raise ConflictError(
                    f"validation run {run_id!r} does not belong to this plan task"
                )
            if run.status is not ValidationStatus.PASSED:
                raise ConflictError(
                    f"validation run {run_id!r} is {run.status.value}; "
                    "only a passed run clears a blocker"
                )
            if run.test_type is not ValidationTestType.PROTOCOL_HANDSHAKE:
                raise ConflictError(
                    "only a protocol-handshake run can clear a protocol_proof blocker"
                )
            note_text = note or (
                f"引用验证运行 {run.run_id}（{run.test_type.value}，{run.status.value}）"
            )
            run_digest = run.log_digest
            run_status = run.status.value
        else:
            note_text = (note or "").strip()
            if len(note_text) < 10:
                raise ConflictError("manual closure requires a note of at least 10 characters")
        existing = self._plans.closure(project_id, plan_version, task_id, blocker_id)
        created_at = now if existing is None else existing.created_at
        closure = BlockerClosure(
            closure_id=stable_id("bclose", project_id, str(plan_version), task_id, blocker_id),
            project_id=project_id,
            plan_id=plan.plan_id,
            plan_version=plan_version,
            task_id=task_id,
            blocker_id=blocker_id,
            resolved_by=resolved_by,
            run_id=run_id,
            run_digest=run_digest,
            run_status=run_status,
            note=note_text,
            owner=owner,
            created_at=created_at,
            updated_at=now,
        )
        self._plans.upsert_closure(closure)
        return self._blocker_response(plan, closure.task_id, closure)

    def reopen_blocker(
        self,
        project_id: str,
        plan_version: int,
        task_id: str,
        blocker_id: str,
    ) -> BlockerUpdateResponse:
        """Delete a stored closure so the blocker blocks again."""
        plan = self._plans.get(project_id, plan_version)
        task = next((item for item in plan.tasks if item.task_id == task_id), None)
        if task is None:
            raise NotFoundError(
                f"task {task_id!r} is not part of migration plan {project_id}/{plan_version}"
            )
        blocker = next((item for item in task.blockers if item.blocker_id == blocker_id), None)
        if blocker is None:
            raise NotFoundError(f"blocker {blocker_id!r} is not part of task {task_id!r}")
        if blocker.kind is BlockerKind.MANUAL_DECISION:
            raise ConflictError("manual_decision blockers are cleared by task decisions")
        if not self._plans.delete_closure(project_id, plan_version, task_id, blocker_id):
            raise NotFoundError(f"blocker {blocker_id!r} has no stored closure")
        return self._blocker_response(plan, task_id)

    def auto_close_for_validation_run(self, run: ValidationRunRecord) -> None:
        """Auto-clear protocol-proof blockers after a passed handshake run.

        Deliberately narrow: only ``protocol_proof`` blockers, only a
        ``protocol_handshake`` run, only status ``passed``. Unknown facts and
        conflicts always need an explicit manual statement. Hook failures are
        swallowed so a recorded validation run is never invalidated by the
        migration side.
        """
        if run.status is not ValidationStatus.PASSED:
            return
        if run.test_type is not ValidationTestType.PROTOCOL_HANDSHAKE:
            return
        try:
            plan = self._plans.get(run.project_id, run.plan_version)
            task = next((item for item in plan.tasks if item.task_id == run.task_id), None)
            if task is None:
                return
            now = self._clock()
            for blocker in task.blockers:
                if blocker.kind is not BlockerKind.PROTOCOL_PROOF:
                    continue
                existing = self._plans.closure(
                    run.project_id, run.plan_version, run.task_id, blocker.blocker_id
                )
                created_at = now if existing is None else existing.created_at
                closure = BlockerClosure(
                    closure_id=stable_id(
                        "bclose",
                        run.project_id,
                        str(run.plan_version),
                        run.task_id,
                        blocker.blocker_id,
                    ),
                    project_id=run.project_id,
                    plan_id=plan.plan_id,
                    plan_version=run.plan_version,
                    task_id=run.task_id,
                    blocker_id=blocker.blocker_id,
                    resolved_by=BlockerResolvedBy.VALIDATION_RUN,
                    run_id=run.run_id,
                    run_digest=run.log_digest,
                    run_status=run.status.value,
                    note=(
                        f"自动引用通过的协议握手运行 {run.run_id}；"
                        "只覆盖协议证明项，不等于迁移完成。"
                    ),
                    owner="cryptaloom:validation",
                    created_at=created_at,
                    updated_at=now,
                )
                self._plans.upsert_closure(closure)
        except Exception:  # pragma: no cover - hook boundary, never fail the run
            return

    def _blocker_response(
        self,
        plan: MigrationPlan,
        task_id: str,
        closure: BlockerClosure | None = None,
    ) -> BlockerUpdateResponse:
        decisions = self._plans.decisions(plan.project_id, plan.plan_version)
        closures = self._plans.closures(plan.project_id, plan.plan_version)
        states = self._task_states(plan.tasks, decisions, closures)
        state = next(item for item in states if item.task_id == task_id)
        return BlockerUpdateResponse(
            closure=closure,
            task_state=state,
            plan_status=self._plan_status(states, decisions, plan.tasks),
        )

    def _task_states(
        self,
        tasks: tuple[PlanTask, ...],
        decisions: tuple[PlanDecision, ...],
        closures: tuple[BlockerClosure, ...] = (),
    ) -> tuple[TaskDecisionState, ...]:
        by_task = {decision.task_id: decision for decision in decisions}
        by_id = {task.task_id: task for task in tasks}
        by_blocker = {
            (closure.task_id, closure.blocker_id): closure for closure in closures
        }
        rejected = {
            decision.task_id
            for decision in decisions
            if decision.decision is DecisionOutcome.REJECTED
        }

        def rejected_ancestors(task_id: str, seen: set[str]) -> tuple[str, ...]:
            task = by_id.get(task_id)
            if task is None:
                return ()
            found: list[str] = []
            for dependency in task.depends_on:
                if dependency in rejected and dependency not in seen:
                    found.append(dependency)
                for ancestor in rejected_ancestors(dependency, seen | {dependency}):
                    if ancestor not in found:
                        found.append(ancestor)
            return tuple(found)

        states: list[TaskDecisionState] = []
        for task in tasks:
            record = by_task.get(task.task_id)
            unmet = tuple(
                dependency
                for dependency in task.depends_on
                if dependency not in by_task
                or by_task[dependency].decision is not DecisionOutcome.ACCEPTED
            )
            ancestors = rejected_ancestors(task.task_id, set())
            active: list[TaskBlocker] = []
            resolved: list[TaskBlocker] = []
            task_closures: list[BlockerClosure] = []
            for blocker in task.blockers:
                if blocker.kind is BlockerKind.MANUAL_DECISION:
                    if record is None:
                        active.append(blocker)
                    continue
                closure = by_blocker.get((task.task_id, blocker.blocker_id))
                if closure is None:
                    active.append(blocker)
                else:
                    resolved.append(blocker)
                    task_closures.append(closure)
            state_status = self._effective_status(record, unmet, tuple(active))
            states.append(
                TaskDecisionState(
                    task_id=task.task_id,
                    decision=record,
                    effective_status=state_status,
                    unmet_dependencies=unmet,
                    rejected_ancestors=ancestors,
                    active_blockers=tuple(active),
                    resolved_blockers=tuple(resolved),
                    blocker_closures=tuple(task_closures),
                )
            )
        return tuple(states)

    @staticmethod
    def _effective_status(
        decision: PlanDecision | None,
        unmet: tuple[str, ...],
        active_blockers: tuple[TaskBlocker, ...],
    ) -> TaskStatus:
        if decision is not None and decision.decision is DecisionOutcome.REJECTED:
            return TaskStatus.NOT_APPLICABLE
        if decision is not None and decision.status is TaskStatus.DONE:
            if unmet or active_blockers:
                return TaskStatus.BLOCKED
            return TaskStatus.DONE
        if unmet:
            return TaskStatus.BLOCKED
        if active_blockers:
            return TaskStatus.BLOCKED
        if decision is None:
            return TaskStatus.NOT_STARTED
        return decision.status

    @staticmethod
    def _plan_status(
        states: tuple[TaskDecisionState, ...],
        decisions: tuple[PlanDecision, ...],
        tasks: tuple[PlanTask, ...],
    ) -> PlanStatus:
        evidence_blocked = any(
            blocker.kind is not BlockerKind.MANUAL_DECISION
            for state in states
            for blocker in state.active_blockers
        )
        if evidence_blocked:
            return PlanStatus.BLOCKED_BY_EVIDENCE
        if not tasks or not decisions:
            return PlanStatus.NEEDS_DECISION
        if len(decisions) < len(tasks):
            return PlanStatus.DECISION_IN_PROGRESS
        return PlanStatus.DECISIONS_RECORDED


__all__ = ["ASSESSMENT_LIMITATION", "PLAN_LIMITATION", "MigrationService"]
