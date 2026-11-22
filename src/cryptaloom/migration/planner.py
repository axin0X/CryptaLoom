"""Deterministic migration task DAG and impact graph construction."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Literal, cast

from cryptaloom.core.enums import PolicyProfile
from cryptaloom.core.ids import stable_id
from cryptaloom.core.models import CryptoAsset
from cryptaloom.migration.loader import load_migration_pack
from cryptaloom.migration.models import (
    BlockerKind,
    ConflictSeverity,
    DifferenceDimension,
    DualAssetAssessment,
    DualProjectAssessment,
    ImpactEdge,
    ImpactGraph,
    ImpactNode,
    MigrationPlan,
    MigrationRulePack,
    PlanConflict,
    PlanSummary,
    PlanTask,
    PlanTaskSource,
    TaskBlocker,
    TaskDependencyEdge,
    TaskKind,
    TaskPhase,
    TaskTarget,
    TaskTrace,
)
from cryptaloom.policies.guomi import GuomiAssessment
from cryptaloom.policies.pqc import PQCAssessment

_MAX_IMPACT_NODES = 2000
_MAX_IMPACT_EDGES = 4000

_PQC_ACTIONABLE = {"migration_recommended", "context_review", "needs_review"}
_GUOMI_ACTIONABLE = {"guomi_candidate", "needs_review"}

_DIMENSION_LABELS = {
    DifferenceDimension.CANDIDATE: "候选方案",
    DifferenceDimension.INTERFACE: "接口",
    DifferenceDimension.CERTIFICATE: "证书",
    DifferenceDimension.PROTOCOL: "协议",
    DifferenceDimension.KEY_MANAGEMENT: "密钥管理",
    DifferenceDimension.DATA_FORMAT: "数据格式",
    DifferenceDimension.DEPLOYMENT: "部署",
}


def _unique_text(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in items if item))


class MigrationPlanner:
    def __init__(self, pack: MigrationRulePack | None = None) -> None:
        self.pack = pack if pack is not None else load_migration_pack()

    def build(
        self,
        *,
        project_id: str,
        plan_version: int,
        dual: DualProjectAssessment,
        assets: Mapping[str, CryptoAsset],
        generated_at: datetime,
    ) -> MigrationPlan:
        plan_id = stable_id("mplan", project_id, str(plan_version))
        tasks: list[PlanTask] = []
        for item in dual.items:
            asset = assets[item.asset_id]
            tasks.extend(self._asset_tasks(plan_id, plan_version, item, asset))
        tasks = self._sort_tasks(tasks)
        edges = self._edges(tasks)
        topo = self._topological_order(tasks)
        tasks = sorted(tasks, key=lambda task: topo.index(task.task_id))
        impact = self._impact_graph(plan_id, assets, tasks)
        conflicts = [
            conflict
            for item in dual.items
            if item.comparison is not None
            for conflict in item.comparison.conflicts
        ]
        unknowns = [
            item.asset_id
            for item in dual.items
            if item.comparison is not None and item.comparison.unknowns
        ]
        mixed_count = sum(
            len(item.comparison.mixed_schemes) for item in dual.items if item.comparison is not None
        )
        actionable_assets = len(
            {task.asset_id for task in tasks if task.kind is not TaskKind.COMBINED_REVIEW}
        )
        summary = PlanSummary(
            assets_total=dual.total,
            comparable_assets=(dual.total if dual.profile is PolicyProfile.PQC_AND_GUOMI else 0),
            actionable_assets=actionable_assets,
            tasks_total=len(tasks),
            tasks_by_target={
                target.value: sum(task.target is target for task in tasks) for target in TaskTarget
            },
            tasks_by_phase={
                phase.value: sum(task.phase is phase for task in tasks) for phase in TaskPhase
            },
            conflicts_blocking=sum(
                conflict.severity is ConflictSeverity.BLOCKING for conflict in conflicts
            ),
            conflicts_review=sum(
                conflict.severity is ConflictSeverity.REVIEW for conflict in conflicts
            ),
            unknown_assets=len(unknowns),
            mixed_schemes=mixed_count,
            impact_components=impact.component_count,
        )
        limitations = (
            "计划是静态编排与人工决策清单，不修改代码、配置、证书或密钥；"
            "任务接受不等于迁移完成，执行与验证留待后续阶段。",
            "PQC 与 Guomi 的 verdict、候选和限制分别保留；任务不会把两者合并成新的算法结论。",
            "混合方案只有在规则包有明确协议依据时才生成联合评审任务；该任务也不会自动启用方案。",
            "计划版本一旦生成即不可变；人工决策按计划版本和任务 ID 持久化，"
            "重新扫描不会改写历史快照。",
            "影响范围图来自已发现资产的 component/library/protocol/source 线索，"
            "不证明这些组件实际调用了该算法。",
        )
        draft = MigrationPlan(
            plan_id=plan_id,
            project_id=project_id,
            plan_version=plan_version,
            profile=dual.profile,
            migration_rule_pack_id=self.pack.rule_pack_id,
            migration_rule_pack_version=self.pack.rule_pack_version,
            pqc_context_scope=dual.pqc_context_scope,
            guomi_context_scope=dual.guomi_context_scope,
            generated_at=generated_at,
            input_digest="sha256:" + "0" * 64,
            assessment=dual,
            tasks=tuple(tasks),
            edges=edges,
            topological_order=tuple(topo),
            impact_graph=impact,
            summary=summary,
            limitations=limitations,
        )
        return draft.model_copy(update={"input_digest": draft.computed_input_digest})

    def _asset_tasks(
        self,
        plan_id: str,
        plan_version: int,
        item: DualAssetAssessment,
        asset: CryptoAsset,
    ) -> list[PlanTask]:
        pqc = item.pqc
        guomi = item.guomi
        comparison = item.comparison
        pqc_actionable = pqc is not None and self._pqc_actionable(pqc)
        guomi_actionable = guomi is not None and self._guomi_actionable(guomi)
        if not pqc_actionable and not guomi_actionable:
            return []

        tasks: list[PlanTask] = []
        review_by_target: dict[TaskTarget, PlanTask] = {}
        design_by_target: dict[TaskTarget, PlanTask] = {}
        handoff_by_target: dict[TaskTarget, PlanTask] = {}
        shared_id = stable_id("task", plan_id, asset.asset_id, "shared", "context", "prereq")
        if comparison is not None and comparison.shared_prerequisites and pqc and guomi:
            shared_blockers = self._shared_blockers(shared_id, item)
            tasks.append(
                PlanTask(
                    task_id=shared_id,
                    plan_version=plan_version,
                    asset_id=asset.asset_id,
                    target=TaskTarget.SHARED,
                    phase=TaskPhase.CONTEXT,
                    kind=TaskKind.SHARED_PREREQUISITE,
                    title="确认 PQC 与 Guomi 的共同前置条件",
                    description=(
                        "在两条路径上共同确认："
                        + "；".join(
                            prerequisite.description
                            for prerequisite in comparison.shared_prerequisites
                        )
                        + "。这是前置评审，不是自动变更。"
                    ),
                    source=self._source(
                        asset,
                        [pqc, guomi],
                    ),
                    blockers=shared_blockers,
                )
            )

        for target, assessment in ((TaskTarget.PQC, pqc), (TaskTarget.GUOMI, guomi)):
            if assessment is None:
                continue
            actionable = pqc_actionable if target is TaskTarget.PQC else guomi_actionable
            if not actionable:
                continue
            review_id = stable_id("task", plan_id, asset.asset_id, target.value, "review")
            design_id = stable_id("task", plan_id, asset.asset_id, target.value, "design")
            handoff_id = stable_id("task", plan_id, asset.asset_id, target.value, "handoff")
            can_share = shared_id in {task.task_id for task in tasks}
            review = PlanTask(
                task_id=review_id,
                plan_version=plan_version,
                asset_id=asset.asset_id,
                target=target,
                phase=TaskPhase.REVIEW,
                kind=TaskKind.CANDIDATE_REVIEW,
                title=f"评审 {target.value.upper()} 候选与未知项",
                description=self._review_description(assessment),
                source=self._source(asset, [assessment]),
                depends_on=(shared_id,) if can_share else (),
                blockers=self._review_blockers(review_id, assessment),
            )
            tasks.append(review)
            review_by_target[target] = review
            design = PlanTask(
                task_id=design_id,
                plan_version=plan_version,
                asset_id=asset.asset_id,
                target=target,
                phase=TaskPhase.DESIGN,
                kind=TaskKind.DESIGN,
                title=f"设计 {target.value.upper()} 接口、证书与协议变更（人工）",
                description=(
                    f"依据 {target.value.upper()} 规则 "
                    f"{assessment.rule.rule_id} 设计人工变更方案；"
                    "不得自动生成代码、配置或参数选择。"
                ),
                source=self._source(asset, [assessment]),
                depends_on=(review_id,),
                blockers=self._design_blockers(design_id, assessment, item),
            )
            tasks.append(design)
            design_by_target[target] = design
            handoff = PlanTask(
                task_id=handoff_id,
                plan_version=plan_version,
                asset_id=asset.asset_id,
                target=target,
                phase=TaskPhase.HANDOFF,
                kind=TaskKind.HANDOFF,
                title=f"人工实施前评审与回滚准备（{target.value.upper()}）",
                description=(
                    "由负责人确认变更窗口、回滚、互操作和验证计划；本任务只记录人工决定，"
                    "不执行代码或配置修改。"
                ),
                source=self._source(asset, [assessment]),
                depends_on=(design_id,),
                blockers=self._handoff_blockers(handoff_id, assessment, item),
            )
            tasks.append(handoff)
            handoff_by_target[target] = handoff

        if (
            comparison is not None
            and comparison.conflicts
            and pqc is not None
            and guomi is not None
            and len(review_by_target) == 2
        ):
            gate_id = stable_id("task", plan_id, asset.asset_id, "shared", "conflict-gate")
            conflict_blockers = self._conflict_blockers(gate_id, comparison.conflicts)
            tasks.append(
                PlanTask(
                    task_id=gate_id,
                    plan_version=plan_version,
                    asset_id=asset.asset_id,
                    target=TaskTarget.SHARED,
                    phase=TaskPhase.REVIEW,
                    kind=TaskKind.CONFLICT_GATE,
                    title="解决 PQC 与 Guomi 的编排冲突",
                    description=(
                        "显式处理以下冲突后再决定组合路径："
                        + "；".join(conflict.description for conflict in comparison.conflicts)
                    ),
                    source=self._source(
                        asset,
                        [pqc, guomi],
                    ),
                    depends_on=tuple(
                        review_by_target[target].task_id
                        for target in (TaskTarget.PQC, TaskTarget.GUOMI)
                    ),
                    blockers=conflict_blockers,
                )
            )

        proof_ids: list[str] = []
        if (
            comparison is not None
            and comparison.mixed_schemes
            and pqc is not None
            and guomi is not None
            and len(review_by_target) == 2
        ):
            for scheme in comparison.mixed_schemes:
                proof_id = stable_id(
                    "task", plan_id, asset.asset_id, "shared", "proof", scheme.scheme_id
                )
                proof_ids.append(proof_id)
                tasks.append(
                    PlanTask(
                        task_id=proof_id,
                        plan_version=plan_version,
                        asset_id=asset.asset_id,
                        target=TaskTarget.SHARED,
                        phase=TaskPhase.REVIEW,
                        kind=TaskKind.PROTOCOL_PROOF,
                        title=f"补齐混合方案证据：{scheme.pattern.value}",
                        description=(
                            "该任务只收集安全证明与协议适配证据："
                            + "；".join(scheme.required_security_evidence)
                            + "。没有这些证据不得启用混合方案。"
                        ),
                        source=self._source(
                            asset,
                            [pqc, guomi],
                            impacted_components=_unique_text(
                                [
                                    *(
                                        component
                                        for assessment in (pqc, guomi)
                                        if assessment is not None
                                        for component in assessment.impacted_components
                                    )
                                ]
                            ),
                        ),
                        depends_on=tuple(
                            review_by_target[target].task_id
                            for target in (TaskTarget.PQC, TaskTarget.GUOMI)
                        ),
                        blockers=(
                            TaskBlocker(
                                blocker_id=stable_id("block", proof_id, "mixed-proof"),
                                kind=BlockerKind.PROTOCOL_PROOF,
                                description=(
                                    "必须提交组合器定义、协议 profile、密钥派生、身份绑定、"
                                    "失败关闭与互操作证据；标准引用本身不等于安全证明。"
                                ),
                                rule_ids=(
                                    assessment.rule.rule_id
                                    for assessment in (pqc, guomi)
                                    if assessment is not None
                                ),
                                required_evidence=scheme.required_security_evidence,
                            ),
                            *self._manual_blocker(proof_id),
                        ),
                    )
                )

        if (
            comparison is not None
            and comparison.mixed_schemes
            and pqc is not None
            and guomi is not None
            and len(handoff_by_target) == 2
            and proof_ids
        ):
            combined_id = stable_id("task", plan_id, asset.asset_id, "shared", "combined-review")
            gate_candidates = [
                task.task_id
                for task in tasks
                if task.kind is TaskKind.CONFLICT_GATE and task.asset_id == asset.asset_id
            ]
            combined_blockers = [
                TaskBlocker(
                    blocker_id=stable_id("block", combined_id, scheme.scheme_id, "protocol"),
                    kind=BlockerKind.PROTOCOL_PROOF,
                    description=(
                        f"{scheme.pattern.value} 的混合方案没有自动启用依据；"
                        "只有联合评审通过后才可进入单独变更流程。"
                    ),
                    rule_ids=tuple(
                        assessment.rule.rule_id
                        for assessment in (pqc, guomi)
                        if assessment is not None
                    ),
                    required_evidence=scheme.required_security_evidence,
                )
                for scheme in comparison.mixed_schemes
            ]
            tasks.append(
                PlanTask(
                    task_id=combined_id,
                    plan_version=plan_version,
                    asset_id=asset.asset_id,
                    target=TaskTarget.SHARED,
                    phase=TaskPhase.HANDOFF,
                    kind=TaskKind.COMBINED_REVIEW,
                    title="联合评审混合方案（禁止自动启用）",
                    description=(
                        "对双目标组合路径做最终人工评审；单目标计划不受此任务影响，"
                        "组合启用必须另行具备协议和安全证据。"
                    ),
                    source=self._source(
                        asset,
                        [pqc, guomi],
                    ),
                    depends_on=(
                        *proof_ids,
                        *(
                            handoff_by_target[target].task_id
                            for target in (TaskTarget.PQC, TaskTarget.GUOMI)
                        ),
                        *gate_candidates,
                    ),
                    blockers=(
                        *combined_blockers,
                        *self._manual_blocker(combined_id),
                    ),
                )
            )
        return tasks

    def _pqc_actionable(self, assessment: PQCAssessment) -> bool:
        return bool(assessment.candidates) or assessment.verdict in _PQC_ACTIONABLE

    def _guomi_actionable(self, assessment: GuomiAssessment) -> bool:
        return bool(assessment.candidates) or assessment.verdict in _GUOMI_ACTIONABLE

    def _source(
        self,
        asset: CryptoAsset,
        assessments: list[PQCAssessment | GuomiAssessment],
        *,
        impacted_components: tuple[str, ...] | None = None,
    ) -> PlanTaskSource:
        traces: list[TaskTrace] = []
        impacted: list[str] = []
        for assessment in assessments:
            if isinstance(assessment, PQCAssessment):
                profile = "pqc"
                candidate_ids_for_trace = tuple(
                    candidate.algorithm_id for candidate in assessment.candidates
                )
            else:
                profile = "guomi"
                candidate_ids_for_trace = tuple(
                    candidate.algorithm_id for candidate in assessment.candidates
                )
            traces.append(
                TaskTrace(
                    profile=profile,
                    assessment_id=assessment.assessment_id,
                    rule_id=assessment.rule.rule_id,
                    rule_version=assessment.rule.rule_version,
                    rule_pack_id=assessment.rule_pack_id,
                    rule_pack_version=assessment.rule_pack_version,
                    candidate_ids=candidate_ids_for_trace,
                )
            )
            impacted.extend(assessment.impacted_components)
        return PlanTaskSource(
            asset_id=asset.asset_id,
            algorithm_id=asset.algorithm_id,
            usage_type=asset.usage_type,
            component_id=asset.component_id,
            library_id=asset.library_id,
            protocol_id=asset.protocol_id,
            traces=tuple(traces),
            impacted_components=impacted_components or _unique_text(impacted),
        )

    def _review_description(self, assessment: PQCAssessment | GuomiAssessment) -> str:
        if isinstance(assessment, PQCAssessment):
            candidates = ", ".join(candidate.algorithm_id for candidate in assessment.candidates)
        else:
            candidates = ", ".join(candidate.algorithm_id for candidate in assessment.candidates)
        if candidates:
            return (
                f"评审 {candidates} 的适用前提、接口和协议影响；规则 {assessment.rule.rule_id} "
                "不表示替换指令，也不选择参数集。"
            )
        return (
            f"规则 {assessment.rule.rule_id} 没有候选，但结论为 {assessment.verdict}；"
            "须补齐上下文并记录人工决定。"
        )

    def _shared_blockers(self, task_id: str, item: DualAssetAssessment) -> tuple[TaskBlocker, ...]:
        unknowns = _unique_text(
            [
                *(item.pqc.unknowns if item.pqc is not None else ()),
                *(item.guomi.unknowns if item.guomi is not None else ()),
            ]
        )
        blockers = [*self._manual_blocker(task_id)]
        if unknowns:
            blockers.append(
                TaskBlocker(
                    blocker_id=stable_id("block", task_id, "unknown"),
                    kind=BlockerKind.UNKNOWN_FACT,
                    description="共同前置仍缺事实：" + "、".join(unknowns),
                    required_evidence=unknowns,
                )
            )
        return tuple(blockers)

    def _review_blockers(
        self, task_id: str, assessment: PQCAssessment | GuomiAssessment
    ) -> tuple[TaskBlocker, ...]:
        blockers = [*self._manual_blocker(task_id)]
        if assessment.unknowns:
            blockers.append(
                TaskBlocker(
                    blocker_id=stable_id("block", task_id, "unknown"),
                    kind=BlockerKind.UNKNOWN_FACT,
                    description="评估仍含未知事实：" + "、".join(assessment.unknowns),
                    rule_ids=(assessment.rule.rule_id,),
                    required_evidence=assessment.unknowns,
                )
            )
        return tuple(blockers)

    def _design_blockers(
        self, task_id: str, assessment: PQCAssessment | GuomiAssessment, item: DualAssetAssessment
    ) -> tuple[TaskBlocker, ...]:
        blockers = [*self._review_blockers(task_id, assessment)]
        if item.comparison is not None:
            for conflict in item.comparison.conflicts:
                if conflict.severity is ConflictSeverity.BLOCKING:
                    blockers.append(self._conflict_blocker(task_id, conflict))
        return tuple(blockers)

    def _handoff_blockers(
        self, task_id: str, assessment: PQCAssessment | GuomiAssessment, item: DualAssetAssessment
    ) -> tuple[TaskBlocker, ...]:
        blockers = [*self._review_blockers(task_id, assessment)]
        if item.comparison is not None:
            for conflict in item.comparison.conflicts:
                blockers.append(self._conflict_blocker(task_id, conflict))
        return tuple(blockers)

    def _conflict_blockers(
        self, task_id: str, conflicts: tuple[PlanConflict, ...]
    ) -> tuple[TaskBlocker, ...]:
        blockers = [*self._manual_blocker(task_id)]
        for conflict in conflicts:
            blockers.append(self._conflict_blocker(task_id, conflict))
        return tuple(blockers)

    @staticmethod
    def _conflict_blocker(task_id: str, conflict: PlanConflict) -> TaskBlocker:
        return TaskBlocker(
            blocker_id=stable_id("block", task_id, conflict.conflict_id),
            kind=BlockerKind.CONFLICT,
            description=conflict.description,
            rule_ids=(*conflict.pqc_rule_ids, *conflict.guomi_rule_ids),
            required_evidence=(conflict.resolution,),
        )

    @staticmethod
    def _manual_blocker(task_id: str) -> tuple[TaskBlocker, ...]:
        return (
            TaskBlocker(
                blocker_id=stable_id("block", task_id, "manual-decision"),
                kind=BlockerKind.MANUAL_DECISION,
                description="尚未记录人工接受/拒绝、理由、负责人和状态。",
                required_evidence=("decision", "reason", "owner", "status"),
            ),
        )

    @staticmethod
    def _edges(tasks: list[PlanTask]) -> tuple[TaskDependencyEdge, ...]:
        return tuple(
            TaskDependencyEdge(
                edge_id=stable_id("edge", dependency, task.task_id, "depends_on"),
                source_task_id=dependency,
                target_task_id=task.task_id,
            )
            for task in tasks
            for dependency in task.depends_on
        )

    @staticmethod
    def _topological_order(tasks: list[PlanTask]) -> list[str]:
        dependencies = {task.task_id: set(task.depends_on) for task in tasks}
        remaining = set(dependencies)
        order: list[str] = []
        while remaining:
            ready = sorted(task_id for task_id in remaining if not dependencies[task_id])
            if not ready:
                raise ValueError("migration task DAG contains a cycle")
            for task_id in ready:
                order.append(task_id)
                remaining.remove(task_id)
                for dependent in remaining:
                    dependencies[dependent].discard(task_id)
        return order

    @staticmethod
    def _sort_tasks(tasks: list[PlanTask]) -> list[PlanTask]:
        return sorted(tasks, key=lambda task: (task.phase.value, task.target.value, task.task_id))

    @staticmethod
    def _impact_graph(
        plan_id: str,
        assets: Mapping[str, CryptoAsset],
        tasks: list[PlanTask],
    ) -> ImpactGraph:
        nodes: list[ImpactNode] = []
        edges: list[ImpactEdge] = []
        seen: set[str] = set()
        asset_ids = sorted({task.asset_id for task in tasks if task.asset_id in assets})
        truncated = False
        component_ids: set[str] = set()

        def add_node(node: ImpactNode) -> bool:
            nonlocal truncated
            if node.node_id in seen:
                return True
            if len(nodes) >= _MAX_IMPACT_NODES:
                truncated = True
                return False
            seen.add(node.node_id)
            nodes.append(node)
            if node.kind not in {"asset", "task"}:
                component_ids.add(node.node_id)
            return True

        def add_edge(edge: ImpactEdge) -> None:
            nonlocal truncated
            if len(edges) >= _MAX_IMPACT_EDGES:
                truncated = True
                return
            if edge.source_id in seen and edge.target_id in seen:
                edges.append(edge)

        for asset_id in asset_ids:
            asset = assets[asset_id]
            asset_node = ImpactNode(
                node_id=stable_id("imp", plan_id, "asset", asset_id),
                kind="asset",
                label=f"{asset.algorithm_id} / {asset.usage_type.value}",
                asset_id=asset_id,
            )
            add_node(asset_node)
            for component in sorted(
                {
                    component
                    for task in tasks
                    if task.asset_id == asset_id
                    for component in task.source.impacted_components
                }
            ):
                kind, _, key = component.partition(":")
                if kind not in {"component", "library", "protocol", "source"} or not key:
                    continue
                node_kind = cast(Literal["component", "library", "protocol", "source"], kind)
                component_node = ImpactNode(
                    node_id=stable_id("imp", plan_id, kind, key),
                    kind=node_kind,
                    label=key,
                    asset_id=asset_id,
                )
                add_node(component_node)
                add_edge(
                    ImpactEdge(
                        edge_id=stable_id(
                            "iedge",
                            asset_node.node_id,
                            component_node.node_id,
                            "affects",
                        ),
                        source_id=asset_node.node_id,
                        target_id=component_node.node_id,
                        relation="affects",
                    )
                )
        for task in tasks:
            asset_node_id = stable_id("imp", plan_id, "asset", task.asset_id)
            task_node = ImpactNode(
                node_id=stable_id("imp", plan_id, "task", task.task_id),
                kind="task",
                label=task.title,
                asset_id=task.asset_id,
                task_id=task.task_id,
                target=task.target.value,
            )
            if add_node(task_node):
                add_edge(
                    ImpactEdge(
                        edge_id=stable_id("iedge", asset_node_id, task_node.node_id, "has_task"),
                        source_id=asset_node_id,
                        target_id=task_node.node_id,
                        relation="has_task",
                    )
                )
        return ImpactGraph(
            nodes=tuple(nodes),
            edges=tuple(edges),
            truncated=truncated,
            asset_count=len(asset_ids),
            component_count=len(component_ids),
            limitation=(
                "影响范围图来自已发现资产及其 component/library/protocol/source 线索；"
                "它表示计划关联范围，不证明运行时实际调用或部署。"
            ),
        )
