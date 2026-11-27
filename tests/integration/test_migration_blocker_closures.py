"""Evidence-blocker closures: manual statements, run refs and plan status."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths


def _client(tmp_path: Path) -> TestClient:
    app = create_app(AppPaths.resolve(tmp_path / "data"), version="1.3.0-test")
    return TestClient(app, base_url="http://127.0.0.1")


def _scan(client: TestClient, root: Path) -> dict[str, object]:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "closures"})
    assert created.status_code == 201, created.text
    project = created.json()
    started = client.post(f"/api/projects/{project['project_id']}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            assert scan["status"] == "completed", scan
            return {"project": project, "scan": scan}
        time.sleep(0.02)
    raise AssertionError("scan did not finish")


def _scanned(tmp_path: Path, client: TestClient) -> dict[str, object]:
    root = tmp_path / "closure-project"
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
    return _scan(client, root)


def _plan(client: TestClient, project_id: str) -> dict[str, object]:
    response = client.post(
        f"/api/projects/{project_id}/migration-plans",
        json={"profile": "pqc+guomi", "plan_version": 1},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _page(client: TestClient, project_id: str) -> dict[str, object]:
    response = client.get(f"/api/projects/{project_id}/migration-plans/1")
    assert response.status_code == 200, response.text
    return response.json()


def _state(page: dict[str, object], task_id: str) -> dict[str, object]:
    states = page["task_states"]
    assert isinstance(states, list)
    return next(item for item in states if item["task_id"] == task_id)


def _accept_all(client: TestClient, project_id: str, page: dict[str, object]) -> None:
    for task in page["items"]:
        response = client.put(
            f"/api/projects/{project_id}/migration-plans/1/tasks/{task['task_id']}/decision",
            json={
                "decision": "accepted",
                "reason": "accept for closure test",
                "owner": "test-owner",
                "status": "not_started",
            },
        )
        assert response.status_code == 200, response.text


def test_manual_closure_unblocks_task_and_done_respects_evidence(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        page = _plan(client, project_id)
        _accept_all(client, project_id, page)

        target = next(
            state
            for state in _page(client, project_id)["task_states"]
            if any(blocker["kind"] != "manual_decision" for blocker in state["active_blockers"])
        )
        evidence = [
            blocker
            for blocker in target["active_blockers"]
            if blocker["kind"] != "manual_decision"
        ]
        assert evidence

        done = client.put(
            f"/api/projects/{project_id}/migration-plans/1/tasks/{target['task_id']}/decision",
            json={
                "decision": "accepted",
                "reason": "mark done before evidence",
                "owner": "test-owner",
                "status": "done",
            },
        )
        assert done.status_code == 200, done.text
        # A done decision must not skip evidence blockers.
        assert done.json()["task_state"]["effective_status"] == "blocked"

        for blocker in evidence:
            closed = client.post(
                (
                    f"/api/projects/{project_id}/migration-plans/1/tasks/{target['task_id']}"
                    f"/blockers/{blocker['blocker_id']}/close"
                ),
                json={
                    "resolved_by": "manual",
                    "note": "补齐该项证据，见内部评审记录第 2 节",
                    "owner": "test-owner",
                },
            )
            assert closed.status_code == 200, closed.text

        page_after = _page(client, project_id)
        state = _state(page_after, target["task_id"])
        assert state["effective_status"] == "done"
        assert state["active_blockers"] == []
        assert len(state["blocker_closures"]) == len(evidence)
        assert page_after["blockers_closed"] >= len(evidence)

    with _client(tmp_path) as client:
        page_after_restart = _page(client, project_id)
        stored = _state(page_after_restart, target["task_id"])
        assert stored["effective_status"] == "done"
        assert len(stored["blocker_closures"]) == len(evidence)

        reopened = client.delete(
            f"/api/projects/{project_id}/migration-plans/1/tasks/{target['task_id']}"
            f"/blockers/{evidence[0]['blocker_id']}/close"
        )
        assert reopened.status_code == 200, reopened.text
        state = _state(_page(client, project_id), target["task_id"])
        assert state["effective_status"] == "blocked"


def test_validation_run_closure_rules_and_manual_note_floor(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        page = _plan(client, project_id)
        state = next(
            item
            for item in page["task_states"]
            if any(blocker["kind"] == "unknown_fact" for blocker in item["active_blockers"])
        )
        unknown = next(
            blocker for blocker in state["active_blockers"] if blocker["kind"] == "unknown_fact"
        )
        url = (
            f"/api/projects/{project_id}/migration-plans/1/tasks/{state['task_id']}"
            f"/blockers/{unknown['blocker_id']}/close"
        )

        wrong_source = client.post(
            url,
            json={
                "resolved_by": "validation_run",
                "run_id": "vrun_missing",
                "owner": "test-owner",
            },
        )
        assert wrong_source.status_code == 409, wrong_source.text
        assert "protocol_proof" in wrong_source.json()["detail"]

        short_note = client.post(
            url,
            json={"resolved_by": "manual", "note": "太短", "owner": "test-owner"},
        )
        assert short_note.status_code == 422, short_note.text

        manual = client.post(
            url,
            json={
                "resolved_by": "manual",
                "note": "用途已确认为消息摘要，证据见资产评审记录第 3 节",
                "owner": "test-owner",
            },
        )
        assert manual.status_code == 200, manual.text
        assert manual.json()["closure"]["resolved_by"] == "manual"
        assert manual.json()["closure"]["run_id"] is None
        assert state["task_id"] == manual.json()["task_state"]["task_id"]
        assert manual.json()["task_state"]["effective_status"] in {
            "blocked",
            "not_started",
            "in_progress",
        }


def test_validation_run_reference_rejects_unpassed_runs(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        page = _plan(client, project_id)
        proof_state = next(
            (
                item
                for item in page["task_states"]
                if any(blocker["kind"] == "protocol_proof" for blocker in item["active_blockers"])
            ),
            None,
        )
        if proof_state is None:
            pytest.skip("fixture produced no mixed-scheme protocol proof task")
        proof = next(
            blocker
            for blocker in proof_state["active_blockers"]
            if blocker["kind"] == "protocol_proof"
        )
        run_response = client.post(
            (
                f"/api/projects/{project_id}/validation-plans/1/tasks/"
                f"{proof_state['task_id']}/run"
            ),
            json={},
        )
        assert run_response.status_code == 200, run_response.text
        run = run_response.json()
        assert run["status"] != "passed"

        closed = client.post(
            (
                f"/api/projects/{project_id}/migration-plans/1/tasks/{proof_state['task_id']}"
                f"/blockers/{proof['blocker_id']}/close"
            ),
            json={"resolved_by": "validation_run", "run_id": run["run_id"], "owner": "test-owner"},
        )
        assert closed.status_code == 409, closed.text
        assert "passed" in closed.json()["detail"]
