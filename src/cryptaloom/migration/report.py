"""Migration route report and impact-graph rendering (JSON + self-contained HTML)."""

# The standalone HTML template intentionally keeps related markup on one line.
# ruff: noqa: E501

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from typing import Any, Literal

from cryptaloom.migration.models import (
    BlockerKind,
    DecisionOutcome,
    MigrationPlanView,
    PlanStatus,
    PlanTask,
    TaskStatus,
)

PlanReportFormat = Literal["json", "html"]
MAX_RENDER_TASKS = 1200
MAX_RENDER_ASSETS = 250


@dataclass(frozen=True, slots=True)
class RenderedMigrationReport:
    text: str
    media_type: str
    extension: str
    payload: dict[str, Any]


class MigrationReportService:
    def __init__(self, *, version: str, clock: Any | None = None) -> None:
        self._version = version
        self._clock = clock or (lambda: datetime.now(UTC))

    def build(self, view: MigrationPlanView) -> dict[str, Any]:
        plan = view.plan
        summary = plan.summary.model_copy(
            update={
                "decisions_accepted": sum(
                    decision.decision is DecisionOutcome.ACCEPTED for decision in view.decisions
                ),
                "decisions_rejected": sum(
                    decision.decision is DecisionOutcome.REJECTED for decision in view.decisions
                ),
            }
        )
        states = {state.task_id: state for state in view.task_states}

        def _task_row(task: PlanTask) -> dict[str, object]:
            state = states[task.task_id]
            decision = state.decision
            return {
                **task.model_dump(mode="json"),
                "decision": (None if decision is None else decision.model_dump(mode="json")),
                "effective_status": state.effective_status.value,
                "unmet_dependencies": list(state.unmet_dependencies),
                "rejected_ancestors": list(state.rejected_ancestors),
                "active_blockers": [
                    blocker.model_dump(mode="json") for blocker in state.active_blockers
                ],
                "resolved_blockers": [
                    blocker.model_dump(mode="json") for blocker in state.resolved_blockers
                ],
                "blocker_closures": [
                    closure.model_dump(mode="json") for closure in state.blocker_closures
                ],
            }

        tasks = [_task_row(task) for task in plan.tasks]
        comparisons = [
            item.comparison.model_dump(mode="json")
            for item in plan.assessment.items
            if item.comparison is not None
        ]
        return {
            "report_schema": "cryptaloom.migration-report/v1",
            "generated_at": self._clock().isoformat(),
            "generator": {"name": "CryptaLoom", "version": self._version},
            "plan": {
                "plan_id": plan.plan_id,
                "project_id": plan.project_id,
                "plan_version": plan.plan_version,
                "profile": plan.profile.value,
                "plan_status": view.plan_status.value,
                "generated_at": plan.generated_at.isoformat(),
                "input_digest": plan.input_digest,
                "migration_rule_pack_id": plan.migration_rule_pack_id,
                "migration_rule_pack_version": plan.migration_rule_pack_version,
                "pqc_context_scope": plan.pqc_context_scope,
                "guomi_context_scope": plan.guomi_context_scope,
            },
            "rule_packs": {
                "pqc": {
                    "id": plan.assessment.pqc_rule_pack_id,
                    "version": plan.assessment.pqc_rule_pack_version,
                },
                "guomi": {
                    "id": plan.assessment.guomi_rule_pack_id,
                    "version": plan.assessment.guomi_rule_pack_version,
                },
            },
            "summary": summary.model_dump(mode="json"),
            "blockers": {
                "open": sum(
                    1
                    for state in view.task_states
                    for blocker in state.active_blockers
                    if blocker.kind is not BlockerKind.MANUAL_DECISION
                ),
                "closed": sum(len(state.resolved_blockers) for state in view.task_states),
            },
            "route": tasks,
            "assessment": plan.assessment.model_dump(mode="json"),
            "comparisons": comparisons,
            "decisions": [decision.model_dump(mode="json") for decision in view.decisions],
            "impact_graph": plan.impact_graph.model_dump(mode="json"),
            "limitations": list(plan.limitations),
            "controls": {
                "automatic_code_change": False,
                "automatic_config_change": False,
                "automatic_mixed_scheme_activation": False,
                "validation_loop_implemented": False,
                "blocker_closure_implemented": True,
                "validation_run_auto_closure": "protocol_proof_only",
            },
        }

    def render(
        self, view: MigrationPlanView, report_format: PlanReportFormat
    ) -> RenderedMigrationReport:
        payload = self.build(view)
        if report_format == "json":
            return RenderedMigrationReport(
                text=json.dumps(payload, ensure_ascii=False, indent=2),
                media_type="application/json; charset=utf-8",
                extension="json",
                payload=payload,
            )
        return RenderedMigrationReport(
            text=_render_html(payload),
            media_type="text/html; charset=utf-8",
            extension="html",
            payload=payload,
        )


def _cell(value: object) -> str:
    if value is None or value == "":
        return "—"
    return escape(str(value))


def _status_label(status: str) -> str:
    return {
        PlanStatus.NEEDS_DECISION.value: "待人工决定",
        PlanStatus.DECISION_IN_PROGRESS.value: "决定记录中",
        PlanStatus.DECISIONS_RECORDED.value: "决定已记录",
        PlanStatus.BLOCKED_BY_EVIDENCE.value: "证据/冲突未闭合",
        TaskStatus.NOT_STARTED.value: "未开始",
        TaskStatus.BLOCKED.value: "阻塞",
        TaskStatus.IN_PROGRESS.value: "进行中",
        TaskStatus.DONE.value: "已完成",
        TaskStatus.NOT_APPLICABLE.value: "不适用",
    }.get(status, status)


def _render_html(payload: dict[str, Any]) -> str:
    plan = payload["plan"]
    summary = payload["summary"]
    tasks = payload["route"]
    comparisons = payload["comparisons"]
    decisions = payload["decisions"]
    impact = payload["impact_graph"]
    limitations = payload["limitations"]
    controls = payload["controls"]
    truncated_tasks = len(tasks) > MAX_RENDER_TASKS
    truncated_assets = len(comparisons) > MAX_RENDER_ASSETS
    shown_tasks = tasks[:MAX_RENDER_TASKS]
    shown_comparisons = comparisons[:MAX_RENDER_ASSETS]
    decision_by_task = {item["task_id"]: item for item in decisions}
    title = f"CryptaLoom 迁移路线报告 · {escape(str(plan['project_id']))} · v{plan['plan_version']}"

    def task_rows() -> str:
        rows: list[str] = []
        for task in shown_tasks:
            decision = decision_by_task.get(task["task_id"])
            decision_text = "—"
            if decision is not None:
                decision_text = (
                    f"{decision['decision']} / {_status_label(decision['status'])}"
                    f"<br><small>{_cell(decision['owner'])}：{_cell(decision['reason'])}</small>"
                )
            blockers = (
                "<br>".join(_cell(item["description"]) for item in task["active_blockers"]) or "—"
            )
            resolved_count = len(task.get("resolved_blockers") or [])
            if resolved_count:
                blockers = f"{blockers}<br><small>已解除 {resolved_count} 项</small>"
            dependencies = (
                "<br>".join(f"<code>{escape(dep)}</code>" for dep in task["depends_on"]) or "—"
            )
            traces = "<br>".join(
                f"{escape(trace['profile'])} · {escape(trace['rule_id'])} v{trace['rule_version']}"
                for trace in task["source"]["traces"]
            )
            rows.append(
                "<tr>"
                f"<td><code>{escape(task['task_id'])}</code></td>"
                f"<td>{_cell(task['target'])}</td>"
                f"<td>{_cell(task['phase'])}</td>"
                f"<td>{escape(task['title'])}<br><small>{_cell(task['asset_id'])}</small></td>"
                f"<td>{_cell(task['effective_status'])}</td>"
                f"<td>{dependencies}</td>"
                f"<td>{traces}</td>"
                f"<td>{blockers}</td>"
                f"<td>{decision_text}</td>"
                "</tr>"
            )
        return "\n".join(rows)

    def comparison_rows() -> str:
        cards: list[str] = []
        for comparison in shown_comparisons:
            options = {option["target"]: option for option in comparison["options"]}
            pqc = options["pqc"]
            guomi = options["guomi"]
            diffs = "<br>".join(
                f"<strong>{_cell(item['dimension'])}</strong>：{_cell(item['difference'])}"
                for item in comparison["differences"]
            )
            shared = (
                "<br>".join(
                    _cell(item["description"]) for item in comparison["shared_prerequisites"]
                )
                or "—"
            )
            conflicts = (
                "<br>".join(
                    f"[{_cell(item['severity'])}] {_cell(item['description'])}"
                    for item in comparison["conflicts"]
                )
                or "—"
            )
            mixed = (
                "<br>".join(
                    f"{_cell(item['pattern'])}：安全证明与协议适配仍待补齐（{len(item['required_security_evidence'])} 项）"
                    for item in comparison["mixed_schemes"]
                )
                or "—"
            )
            cards.append(
                '<div class="asset-card">'
                f"<h4><code>{escape(comparison['asset_id'])}</code> · {_cell(comparison['outcome'])}</h4>"
                '<div class="target-grid">'
                f"<div><h5>PQC</h5><p>{_cell(pqc['verdict'])}<br><small>{_cell(', '.join(c['algorithm_id'] for c in pqc['candidates']) or '无候选')}</small></p></div>"
                f"<div><h5>Guomi</h5><p>{_cell(guomi['verdict'])}<br><small>{_cell(', '.join(c['algorithm_id'] for c in guomi['candidates']) or '无候选')}</small></p></div>"
                "</div>"
                f"<p><strong>差异</strong><br>{diffs}</p>"
                f"<p><strong>共同前置</strong><br>{shared}</p>"
                f"<p><strong>冲突</strong><br>{conflicts}</p>"
                f"<p><strong>混合方案评审</strong><br>{mixed}</p>"
                "</div>"
            )
        return "\n".join(cards)

    def impact_rows() -> str:
        rows: list[str] = []
        nodes = {node["node_id"]: node for node in impact["nodes"]}
        by_asset: dict[str, list[str]] = {}
        tasks_by_asset: dict[str, list[str]] = {}
        for edge in impact["edges"]:
            source = nodes.get(edge["source_id"])
            target = nodes.get(edge["target_id"])
            if source is None or target is None or source["kind"] != "asset":
                continue
            if target["kind"] == "task":
                tasks_by_asset.setdefault(source["asset_id"], []).append(target["label"])
            else:
                by_asset.setdefault(source["asset_id"], []).append(
                    f"{target['kind']}:{target['label']}"
                )
        for asset_id in sorted(set(by_asset) | set(tasks_by_asset)):
            rows.append(
                "<tr>"
                f"<td><code>{escape(asset_id)}</code></td>"
                f"<td>{'<br>'.join(_cell(value) for value in by_asset.get(asset_id, [])) or '—'}</td>"
                f"<td>{'<br>'.join(_cell(value) for value in tasks_by_asset.get(asset_id, [])) or '—'}</td>"
                "</tr>"
            )
        return "\n".join(rows)

    metrics = "".join(
        f'<div class="metric"><span>{escape(label)}</span><strong>{value}</strong></div>'
        for label, value in (
            ("资产总数", summary["assets_total"]),
            ("需决策资产", summary["actionable_assets"]),
            ("任务总数", summary["tasks_total"]),
            ("阻断冲突", summary["conflicts_blocking"]),
            ("评审冲突", summary["conflicts_review"]),
            ("混合方案", summary["mixed_schemes"]),
            ("已接受", summary["decisions_accepted"]),
            ("已拒绝", summary["decisions_rejected"]),
        )
    )
    limitation_items = "".join(f"<li>{_cell(item)}</li>" for item in limitations)
    truncation = ""
    if truncated_tasks or truncated_assets:
        truncation = (
            '<p class="warn">HTML 视图已截断：'
            f"任务 {len(shown_tasks)}/{len(tasks)}，资产比较 {len(shown_comparisons)}/{len(comparisons)}；"
            "完整内容请导出 JSON。</p>"
        )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
:root {{ color-scheme: light; --ink:#172033; --muted:#56637a; --line:#d8dfe9; --panel:#f6f8fb; --accent:#0f566b; --warn:#7a5200; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font:14px/1.6 "Segoe UI", "Noto Sans SC", sans-serif; color:var(--ink); background:#fff; }}
main {{ max-width:1240px; margin:0 auto; padding:32px 24px 64px; }}
h1 {{ margin:0 0 6px; font-size:28px; }} h2 {{ margin-top:36px; border-bottom:2px solid var(--line); padding-bottom:8px; }}
h4 {{ margin:0 0 12px; }} h5 {{ margin:0 0 6px; color:var(--accent); }}
small, .muted {{ color:var(--muted); }}
code {{ font-family:ui-monospace, Consolas, monospace; font-size:12px; }}
.metrics {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px; margin:24px 0; }}
.metric {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px; }}
.metric span {{ display:block; color:var(--muted); font-size:12px; }} .metric strong {{ font-size:22px; }}
table {{ width:100%; border-collapse:collapse; font-size:12px; }}
th, td {{ border:1px solid var(--line); padding:8px; vertical-align:top; text-align:left; }}
th {{ background:var(--panel); position:sticky; top:0; }}
.asset-card {{ border:1px solid var(--line); border-radius:12px; padding:16px; margin:12px 0; background:#fbfcfe; }}
.target-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }} .target-grid > div {{ background:var(--panel); padding:10px; border-radius:8px; }}
.warn {{ background:#fff7e6; border:1px solid #e8c56b; color:var(--warn); padding:10px; border-radius:8px; }}
ul {{ padding-left:20px; }} .footer {{ margin-top:40px; font-size:12px; color:var(--muted); }}
@media (max-width:760px) {{ .target-grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body><main>
<h1>迁移路线报告</h1>
<p class="muted">项目 <code>{escape(str(plan["project_id"]))}</code> · 计划版本 <strong>v{plan["plan_version"]}</strong> · {_cell(plan["profile"])} · 状态 <strong>{_status_label(plan["plan_status"])}</strong></p>
<p class="muted">生成于 {_cell(payload["generated_at"])} · 输入摘要 <code>{escape(str(plan["input_digest"]))}</code> · 计划规则包 <code>{_cell(plan["migration_rule_pack_id"])} {_cell(plan["migration_rule_pack_version"])}</code></p>
<div class="metrics">{metrics}</div>
{truncation}
<h2>双目标并列评估</h2>
<p>PQC 与 Guomi 的 verdict、候选和未知项分别保留；下列比较不构成合并后的安全结论。</p>
{comparison_rows()}

<h2>迁移任务 DAG（拓扑序）</h2>
<p>任务顺序由依赖关系决定；状态与人工决定按计划版本持久化。接受任务不等于迁移完成。</p>
<table><thead><tr><th>任务</th><th>目标</th><th>阶段</th><th>标题 / 资产</th><th>状态</th><th>依赖</th><th>规则追溯</th><th>生效阻塞项</th><th>人工决定</th></tr></thead><tbody>{task_rows()}</tbody></table>

<h2>影响范围图</h2>
<p>按资产关联影响组件与计划任务；这是静态关联，不证明运行调用。图中 {impact["asset_count"]} 个资产、{impact["component_count"]} 个影响组件节点。</p>
<table><thead><tr><th>资产</th><th>影响组件 / 库 / 协议 / 来源</th><th>关联任务</th></tr></thead><tbody>{impact_rows()}</tbody></table>

<h2>控制边界与限制</h2>
<ul>{limitation_items}<li>自动改码：{"是" if controls["automatic_code_change"] else "否"}；自动改配置：{"是" if controls["automatic_config_change"] else "否"}；自动启用混合方案：{"是" if controls["automatic_mixed_scheme_activation"] else "否"}。</li></ul>
<p class="footer">CryptaLoom {escape(str(payload["generator"]["version"]))} · 本报告不构成合规认证、密码产品认证、协议安全证明或迁移完成证明。</p>
</main></body></html>"""
