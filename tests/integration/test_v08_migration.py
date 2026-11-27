"""v0.8 dual-target assessment, migration plan and decision contracts."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths
from cryptaloom.migration.models import (
    AssetComparison,
    DualProjectAssessmentPage,
    MigrationPlanPage,
    MigrationPlanView,
)


def _client(tmp_path: Path) -> TestClient:
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="0.8.0-test")
    return TestClient(app, base_url="http://127.0.0.1")


def _scan(client: TestClient, root: Path) -> dict[str, object]:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "migration"})
    assert created.status_code == 201, created.text
    project = created.json()
    started = client.post(f"/api/projects/{project['project_id']}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            return {"project": project, "scan": scan}
        time.sleep(0.02)
    raise AssertionError("scan did not finish")


def _scanned(tmp_path: Path, client: TestClient) -> dict[str, object]:
    root = tmp_path / "migration-project"
    root.mkdir()
    (root / "crypto_usage.py").write_text(
        "import hashlib\n"
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import padding, rsa\n"
        "hashlib.md5(b'x')\n"
        "def sign(data: bytes) -> bytes:\n"
        "    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
        "    return key.sign(\n"
        "        data,\n"
        "        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),\n"
        "        hashes.SHA256(),\n"
        "    )\n",
        encoding="utf-8",
    )
    return _scan(client, root)


def test_dual_assessment_keeps_both_verdicts_separate(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        response = client.post(
            f"/api/projects/{project_id}/assessments/combined",
            json={
                "profile": "pqc+guomi",
                "pqc_context": {
                    "deployment_protocol": "TLS 1.3",
                    "data_confidentiality_years": 10,
                },
                "guomi_context": {
                    "deployment_protocol": "TLCP 1.1",
                    "target_runtime": "gmssl",
                },
            },
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        page = DualProjectAssessmentPage.model_validate(payload)
        assert page.profile.value == "pqc+guomi"
        assert page.total >= 1
        assert page.returned == len(page.items)
        assert payload["pqc_context_scope"] == "provided"
        assert payload["guomi_context_scope"] == "provided"
        assert payload["compliance_claimed"] is False

        signature = next(
            item for item in page.items if item.asset.usage_type.value == "digital_signature"
        )
        assert signature.pqc is not None
        assert signature.guomi is not None
        comparison = signature.comparison
        assert isinstance(comparison, AssetComparison)
        assert {difference.dimension.value for difference in comparison.differences} == {
            "candidate",
            "interface",
            "certificate",
            "protocol",
            "key_management",
            "data_format",
            "deployment",
        }
        assert all(
            difference.pqc_summary or difference.guomi_summary
            for difference in comparison.differences
        )
        assert comparison.outcome.value in {
            "complementary",
            "alternative",
            "hybrid_review",
            "single_target",
            "already_multi_target",
            "no_action",
            "unknown",
        }
        assert comparison.shared_prerequisites
        assert comparison.conflicts
        assert all(
            conflict.severity.value in {"blocking", "review"} for conflict in comparison.conflicts
        )
        assert comparison.mixed_schemes
        for scheme in comparison.mixed_schemes:
            assert scheme.status == "review_required"
            assert scheme.automatic_activation is False
            assert scheme.safe_to_enable is False
            assert scheme.protocol_basis
            assert scheme.required_security_evidence
            assert scheme.protocol_requirements
            assert scheme.limitations


def test_dual_assessment_rejects_cross_profile_context(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        response = client.post(
            f"/api/projects/{project_id}/assessments/combined",
            json={
                "profile": "pqc",
                "guomi_context": {"target_runtime": "gmssl"},
            },
        )
        assert response.status_code == 422, response.text


def test_migration_plan_dag_is_traceable_and_decisions_persist(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        response = client.post(
            f"/api/projects/{project_id}/migration-plans",
            json={"plan_version": 1, "profile": "pqc+guomi"},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        page = MigrationPlanPage.model_validate(payload)
        assert page.plan_id.startswith("mplan_")
        assert page.plan_status.value in {
            "needs_decision",
            "decision_in_progress",
            "decisions_recorded",
            "blocked_by_evidence",
        }
        assert page.summary.tasks_total == page.total
        assert len(page.task_states) == len(page.items)
        snapshot_response = client.get(f"/api/projects/{project_id}/migration-plans/1/snapshot")
        assert snapshot_response.status_code == 200, snapshot_response.text
        plan = MigrationPlanView.model_validate(snapshot_response.json()).plan
        assert plan.input_digest == page.input_digest
        assert plan.topological_order
        assert {task.task_id for task in plan.tasks} == set(plan.topological_order)
        positions = {task_id: index for index, task_id in enumerate(plan.topological_order)}
        for task in plan.tasks:
            assert task.source.asset_id == task.asset_id
            assert task.source.traces
            assert all(trace.assessment_id for trace in task.source.traces)
            assert all(trace.rule_id for trace in task.source.traces)
            for dependency in task.depends_on:
                assert positions[dependency] < positions[task.task_id]
        assert plan.impact_graph.nodes
        assert (
            any(node.kind == "task" for node in plan.impact_graph.nodes)
            or plan.impact_graph.truncated
        )

        stored = client.get(f"/api/projects/{project_id}/migration-plans/1")
        assert stored.status_code == 200, stored.text
        assert stored.json()["input_digest"] == plan.input_digest
        listed = client.get(f"/api/projects/{project_id}/migration-plans")
        assert listed.status_code == 200, listed.text
        assert [entry["plan_version"] for entry in listed.json()] == [1]

        target = next(
            task
            for task in page.items
            if task.target.value == "pqc" and task.kind.value == "candidate_review"
        )
        accepted = client.put(
            (f"/api/projects/{project_id}/migration-plans/1/tasks/{target.task_id}/decision"),
            json={
                "decision": "accepted",
                "reason": "owner accepts candidate review",
                "owner": "alice",
                "status": "not_started",
            },
        )
        assert accepted.status_code == 200, accepted.text
        accepted_body = accepted.json()
        assert accepted_body["decision"]["task_id"] == target.task_id
        assert accepted_body["decision"]["owner"] == "alice"
        assert accepted_body["plan_status"] in {
            "decision_in_progress",
            "decisions_recorded",
            "blocked_by_evidence",
        }

        rejected_target = next(
            task
            for task in page.items
            if task.task_id != target.task_id and task.kind.value == "handoff"
        )
        rejected = client.put(
            (
                f"/api/projects/{project_id}/migration-plans/1/tasks/"
                f"{rejected_target.task_id}/decision"
            ),
            json={
                "decision": "rejected",
                "reason": "owner rejects this handoff path",
                "owner": "bob",
                "status": "not_applicable",
            },
        )
        assert rejected.status_code == 200, rejected.text
        assert rejected.json()["task_state"]["effective_status"] == "not_applicable"

        state = client.get(f"/api/projects/{project_id}/migration-plans/1").json()
        decisions = {item["task_id"]: item for item in state["decisions"]}
        assert decisions[target.task_id]["owner"] == "alice"
        assert decisions[rejected_target.task_id]["decision"] == "rejected"
        assert state["plan_status"] in {
            "decision_in_progress",
            "decisions_recorded",
            "blocked_by_evidence",
        }

        report = client.get(
            f"/api/projects/{project_id}/migration-plans/1/report",
            params={"format": "json"},
        )
        assert report.status_code == 200, report.text
        report_payload = report.json()
        assert report_payload["report_schema"] == "cryptaloom.migration-report/v1"
        assert report_payload["controls"]["automatic_code_change"] is False
        assert report_payload["controls"]["automatic_config_change"] is False
        assert report_payload["controls"]["automatic_mixed_scheme_activation"] is False
        html = client.get(
            f"/api/projects/{project_id}/migration-plans/1/report",
            params={"format": "html"},
        )
        assert html.status_code == 200, html.text
        assert "text/html" in html.headers["content-type"]
        assert "迁移路线报告" in html.text


def test_migration_plan_and_decisions_survive_app_restart(tmp_path: Path) -> None:
    with _client(tmp_path) as first:
        scanned = _scanned(tmp_path, first)
        project_id = scanned["project"]["project_id"]
        created = first.post(
            f"/api/projects/{project_id}/migration-plans",
            json={"plan_version": 1, "profile": "pqc+guomi"},
        )
        assert created.status_code == 200, created.text
        page = MigrationPlanPage.model_validate(created.json())
        target = next(task for task in page.items if task.kind.value == "candidate_review")
        accepted = first.put(
            (f"/api/projects/{project_id}/migration-plans/1/tasks/{target.task_id}/decision"),
            json={
                "decision": "accepted",
                "reason": "persist across restart",
                "owner": "restart-owner",
                "status": "not_started",
            },
        )
        assert accepted.status_code == 200, accepted.text
        digest = page.input_digest

    with _client(tmp_path) as second:
        listed = second.get(f"/api/projects/{project_id}/migration-plans")
        assert listed.status_code == 200, listed.text
        assert [entry["plan_version"] for entry in listed.json()] == [1]
        stored = second.get(f"/api/projects/{project_id}/migration-plans/1")
        assert stored.status_code == 200, stored.text
        assert stored.json()["input_digest"] == digest
        decisions = {item["task_id"]: item for item in stored.json()["decisions"]}
        assert decisions[target.task_id]["owner"] == "restart-owner"
        assert decisions[target.task_id]["decision"] == "accepted"


def test_migration_plan_is_immutable_per_version(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        first = client.post(
            f"/api/projects/{project_id}/migration-plans",
            json={"plan_version": 1, "profile": "pqc+guomi"},
        )
        assert first.status_code == 200, first.text
        first_plan = first.json()
        assert first_plan["plan_version"] == 1

        repeated = client.post(
            f"/api/projects/{project_id}/migration-plans",
            json={"plan_version": 1, "profile": "pqc+guomi"},
        )
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["input_digest"] == first_plan["input_digest"]
        assert repeated.json()["plan_id"] == first_plan["plan_id"]

        second = client.post(
            f"/api/projects/{project_id}/migration-plans",
            json={"plan_version": 2, "profile": "pqc"},
        )
        assert second.status_code == 200, second.text
        assert second.json()["profile"] == "pqc"
        assert second.json()["input_digest"] != first_plan["input_digest"]

        first_again = client.get(f"/api/projects/{project_id}/migration-plans/1")
        assert first_again.json()["input_digest"] == first_plan["input_digest"]
        assert first_again.json()["profile"] == "pqc+guomi"
        report = client.get(
            f"/api/projects/{project_id}/migration-plans/2/report",
            params={"format": "json"},
        )
        assert report.status_code == 200, report.text
        assert json.loads(report.text)["plan"]["profile"] == "pqc"
