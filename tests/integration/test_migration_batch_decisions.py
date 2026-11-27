"""Batch task decisions: one request, one transaction, explicit task list."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths


def _client(tmp_path: Path) -> TestClient:
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="1.3.0-test")
    return TestClient(app, base_url="http://127.0.0.1")


def _scanned(tmp_path: Path, client: TestClient) -> str:
    root = tmp_path / "batch-project"
    root.mkdir()
    (root / "crypto_usage.py").write_text(
        "from cryptography.hazmat.primitives import hashes\n"
        "from cryptography.hazmat.primitives.asymmetric import padding, rsa\n"
        "def sign(data: bytes) -> bytes:\n"
        "    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
        "    return key.sign(\n"
        "        data,\n"
        "        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),\n"
        "        hashes.SHA256(),\n"
        "    )\n",
        encoding="utf-8",
    )
    created = client.post("/api/projects", json={"root_path": str(root), "name": "batch"})
    assert created.status_code == 201, created.text
    project_id = created.json()["project_id"]
    started = client.post(f"/api/projects/{project_id}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            assert scan["status"] == "completed", scan
            return project_id
        time.sleep(0.02)
    raise AssertionError("scan did not finish")


def _plan(client: TestClient, project_id: str) -> dict[str, object]:
    response = client.post(
        f"/api/projects/{project_id}/migration-plans",
        json={"profile": "pqc+guomi", "plan_version": 1},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _tasks(client: TestClient, project_id: str) -> list[dict[str, object]]:
    snapshot = client.get(f"/api/projects/{project_id}/migration-plans/1/snapshot")
    assert snapshot.status_code == 200, snapshot.text
    return snapshot.json()["plan"]["tasks"]


def _batch(client: TestClient, project_id: str, body: dict[str, object]) -> dict[str, object]:
    response = client.post(
        f"/api/projects/{project_id}/migration-plans/1/decisions/batch",
        json=body,
    )
    return {"status": response.status_code, "body": response.json()}


def test_batch_accepts_every_task_in_one_request(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        project_id = _scanned(tmp_path, client)
        _plan(client, project_id)
        task_ids = [task["task_id"] for task in _tasks(client, project_id)]
        assert task_ids

        result = _batch(
            client,
            project_id,
            {
                "task_ids": task_ids,
                "decision": "accepted",
                "reason": "batch accept for review",
                "owner": "test-owner",
                "status": "not_started",
            },
        )
        assert result["status"] == 200, result["body"]
        assert result["body"]["applied"] == len(task_ids)
        assert result["body"]["decisions_total"] == len(task_ids)

        page = client.get(f"/api/projects/{project_id}/migration-plans/1").json()
        assert len(page["decisions"]) == len(task_ids)
        assert all(item["decision"] == "accepted" for item in page["decisions"])


def test_batch_keeps_decided_at_and_overwrites_other_fields(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        project_id = _scanned(tmp_path, client)
        _plan(client, project_id)
        tasks = _tasks(client, project_id)
        first, second = tasks[0]["task_id"], tasks[1]["task_id"]

        decided = client.put(
            f"/api/projects/{project_id}/migration-plans/1/tasks/{first}/decision",
            json={
                "decision": "accepted",
                "reason": "initial decision",
                "owner": "first-owner",
                "status": "not_started",
            },
        )
        assert decided.status_code == 200, decided.text
        original_decided_at = decided.json()["decision"]["decided_at"]

        result = _batch(
            client,
            project_id,
            {
                "task_ids": [first, second],
                "decision": "accepted",
                "reason": "batch overwrite",
                "owner": "batch-owner",
                "status": "in_progress",
            },
        )
        assert result["status"] == 200, result["body"]
        assert result["body"]["applied"] == 2

        page = client.get(f"/api/projects/{project_id}/migration-plans/1").json()
        decisions = {item["task_id"]: item for item in page["decisions"]}
        assert decisions[first]["owner"] == "batch-owner"
        assert decisions[first]["reason"] == "batch overwrite"
        assert decisions[first]["status"] == "in_progress"
        assert decisions[first]["decided_at"] == original_decided_at
        assert decisions[second]["owner"] == "batch-owner"


def test_batch_rejects_unknown_task_and_empty_list(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        project_id = _scanned(tmp_path, client)
        _plan(client, project_id)

        unknown = _batch(
            client,
            project_id,
            {
                "task_ids": ["task_not_in_plan"],
                "decision": "accepted",
                "reason": "unknown task",
                "owner": "test-owner",
                "status": "not_started",
            },
        )
        assert unknown["status"] == 404, unknown["body"]

        empty = _batch(
            client,
            project_id,
            {
                "task_ids": [],
                "decision": "accepted",
                "reason": "empty list",
                "owner": "test-owner",
                "status": "not_started",
            },
        )
        assert empty["status"] == 422, empty["body"]


def test_batch_enforces_reject_status_rule(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        project_id = _scanned(tmp_path, client)
        _plan(client, project_id)
        task_ids = [task["task_id"] for task in _tasks(client, project_id)[:2]]

        invalid = _batch(
            client,
            project_id,
            {
                "task_ids": task_ids,
                "decision": "rejected",
                "reason": "reject but not not_applicable",
                "owner": "test-owner",
                "status": "not_started",
            },
        )
        assert invalid["status"] == 422, invalid["body"]
