"""Validation API contract: plan, run persistence and explicit degradation."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths
from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.validation.adapters.base import AdapterOutcome, ValidationAdapter
from cryptaloom.validation.adapters.runner import digest_text
from cryptaloom.validation.models import (
    CommandOutcome,
    CommandRecord,
    ScanAssetRef,
    ScanComparison,
    ScanMigrationPair,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationCheck,
    ValidationTestType,
)

NOW = datetime(2026, 11, 22, tzinfo=UTC)


class FakeDetector:
    def __init__(self, capabilities: tuple[ToolCapability, ...]) -> None:
        self.capabilities = capabilities

    def detect(self, *, refresh: bool = False) -> tuple[ToolCapability, ...]:
        return self.capabilities


class FakeAdapter(ValidationAdapter):
    def __init__(self, capability: ToolCapability) -> None:
        self.adapter_id = capability.adapter_id
        self.capability = capability

    def run(self, request) -> AdapterOutcome:
        cases = tuple(
            case.format(
                family=request.target.target_family,
                parameter_set=request.target.parameter_set,
            )
            for case in request.template.covered_cases
        )
        checks = tuple(
            ValidationCheck(
                check_id=f"fake_check_{index}",
                description=f"check {index}",
                passed=True,
                observed="fake adapter observed pass",
            )
            for index in range(5)
        )
        command = CommandRecord(
            purpose="fake crypto command",
            argv=("fake-tool", "sign"),
            exit_code=0,
            expected_exit_code=0,
            outcome=CommandOutcome.SUCCESS,
            stdout_digest=digest_text("fake stdout"),
            stderr_digest=digest_text(""),
            stdout_summary="fake stdout",
        )
        return AdapterOutcome(
            adapter_id=self.adapter_id,
            status=ValidationStatus.PASSED,
            capability=self.capability,
            checks=checks,
            commands=(command,),
            result_summary="fake adapter passed in the recorded test environment",
            log_digest=digest_text("fake log"),
            covered_cases=cases,
        )


def _capability(adapter_id: ValidationAdapterId) -> ToolCapability:
    if adapter_id is ValidationAdapterId.OPENSSL:
        return ToolCapability(
            adapter_id=adapter_id,
            display_name="OpenSSL",
            executable="/fake/openssl",
            version="OpenSSL 3.5.0 fake",
            status=ToolStatus.AVAILABLE,
            signature_algorithms=("ML-DSA-65", "RSA", "SM2"),
            kem_algorithms=("ML-KEM-768",),
            supported_tests=(
                ValidationTestType.SIGNATURE,
                ValidationTestType.ENCRYPTION,
                ValidationTestType.KEM,
                ValidationTestType.PROTOCOL_HANDSHAKE,
            ),
            detected_at=NOW,
        )
    return ToolCapability(
        adapter_id=adapter_id,
        display_name=adapter_id.value,
        status=ToolStatus.MISSING,
        limitations=(f"{adapter_id.value} not installed",),
        detected_at=NOW,
    )


def _capabilities(*, available: bool = True) -> tuple[ToolCapability, ...]:
    values = [
        _capability(ValidationAdapterId.OPENSSL)
        if available
        else ToolCapability(
            adapter_id=ValidationAdapterId.OPENSSL,
            display_name="OpenSSL",
            status=ToolStatus.MISSING,
            limitations=("OpenSSL not installed",),
            detected_at=NOW,
        )
    ]
    values.extend(
        _capability(adapter_id)
        for adapter_id in (
            ValidationAdapterId.GMSSL,
            ValidationAdapterId.TONGSUO,
            ValidationAdapterId.LIBOQS,
        )
    )
    return tuple(values)


def _client(
    tmp_path: Path,
    *,
    available: bool = True,
) -> TestClient:
    detector = FakeDetector(_capabilities(available=available))
    app = create_app(
        AppPaths.resolve(tmp_path / "data"),
        version="0.9.0-test",
        validation_detector=detector,
        validation_adapter_factory=FakeAdapter,
    )
    return TestClient(app, base_url="http://127.0.0.1")


def _scan(client: TestClient, root: Path) -> dict[str, object]:
    created = client.post("/api/projects", json={"root_path": str(root), "name": "validation"})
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
    root = tmp_path / "validation-project"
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
    payload = response.json()
    assert payload["total"] >= 1
    return payload


def _validation_plan(client: TestClient, project_id: str) -> dict[str, object]:
    response = client.get(f"/api/projects/{project_id}/validation-plans/1")
    assert response.status_code == 200, response.text
    return response.json()


class FakeComparison:
    """Returns a deterministic migrated pair for the requested validation asset."""

    def __init__(self, asset_id: str, family: str) -> None:
        self.asset_id = asset_id
        self.family = family

    def compare(self, **kwargs) -> ScanComparison:
        source = ScanAssetRef(
            asset_id=self.asset_id,
            algorithm_id="rsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            paths=("crypto_usage.py",),
        )
        target = ScanAssetRef(
            asset_id="ast_after_mldsa",
            algorithm_id="ml-dsa",
            usage_type=UsageType.DIGITAL_SIGNATURE,
            paths=("crypto_usage.py",),
        )
        return ScanComparison(
            before_scan_id=kwargs["before_scan"].scan_id,
            after_scan_id=kwargs["after_scan"].scan_id,
            before_status="completed",
            after_status="completed",
            migrated=(
                ScanMigrationPair(
                    source=source,
                    target=target,
                    shared_paths=("crypto_usage.py",),
                ),
            ),
            coverage_complete=True,
            computed_at=NOW,
        )


def _rescan(client: TestClient, project_id: str) -> dict[str, object]:
    started = client.post(f"/api/projects/{project_id}/scans")
    assert started.status_code == 202, started.text
    scan_id = started.json()["scan_id"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        scan = client.get(f"/api/scans/{scan_id}").json()
        if scan["status"] in {"completed", "partial", "failed", "cancelled"}:
            assert scan["status"] == "completed", scan
            return scan
        time.sleep(0.02)
    raise AssertionError("rescan did not finish")


def _signature_task(plan: dict[str, object]) -> dict[str, object]:
    tasks = plan["tasks"]
    assert isinstance(tasks, list)
    task = next(
        item
        for item in tasks
        if item["test_type"] == "signature"
        and item["target"] is not None
        and item["target"]["target_family"] == "ml-dsa"
    )
    return task


def test_validation_plan_and_run_persist_environment_commands_and_scope(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        plan = _plan(client, project_id)
        validation = _validation_plan(client, project_id)
        assert validation["summary"]["total"] == plan["summary"]["tasks_total"]
        assert (
            sum(validation["summary"]["status_counts"].values()) == validation["summary"]["total"]
        )
        assert (
            sum(validation["summary"]["evidence_counts"].values()) == validation["summary"]["total"]
        )
        assert any(item["status"] == "not_started" for item in validation["tasks"])
        assert any(item["status"] == "not_applicable" for item in validation["tasks"])

        task = _signature_task(validation)
        assert task["template_id"] == "signature-roundtrip-v1"
        assert task["scope"]["covered_cases"]
        assert task["scope"]["system_security_claimed"] is False

        response = client.post(
            f"/api/projects/{project_id}/validation-plans/1/tasks/{task['validation_task_id']}/run",
            json={},
        )
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["status"] == "passed"
        assert run["evidence_status"] == "partial"
        assert len(run["checks"]) == 5
        assert all(check["passed"] is True for check in run["checks"])
        assert len(run["commands"]) == 1
        assert run["commands"][0]["exit_code"] == 0
        assert run["commands"][0]["outcome"] == "success"
        assert run["input"]["input_revision"] == "signature-message-v1"
        assert run["environment"]["tools"][0]["status"] == "available"
        assert run["scope"]["system_security_claimed"] is False
        assert any("partial" in item for item in run["limitations"])
        assert run["log_digest"].startswith("sha256:")

        detail = client.get(
            f"/api/projects/{project_id}/validation-plans/1/tasks/{task['validation_task_id']}"
        ).json()
        assert detail["task"]["run_count"] == 1
        assert detail["task"]["latest_run_id"] == run["run_id"]
        runs = client.get(f"/api/projects/{project_id}/validation-plans/1/runs").json()
        assert len(runs) == 1
        stored = client.get(f"/api/validation-runs/{run['run_id']}").json()
        assert stored["run_id"] == run["run_id"]

        report = client.get(f"/api/projects/{project_id}/validation-plans/1/report").json()
        assert report["plan_version"] == 1
        assert len(report["runs"]) == 1
        assert report["limitations"]


def test_evidence_passed_requires_complete_scan_and_migrated_target(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        _plan(client, project_id)
        validation = _validation_plan(client, project_id)
        task = _signature_task(validation)
        before_id = scanned["scan"]["scan_id"]
        after = _rescan(client, project_id)

        client.app.state.validation._comparison = FakeComparison(
            task["asset_id"], task["target"]["target_family"]
        )
        response = client.post(
            f"/api/projects/{project_id}/validation-plans/1/tasks/{task['validation_task_id']}/run",
            json={"before_scan_id": before_id, "after_scan_id": after["scan_id"]},
        )
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["status"] == "passed"
        assert run["evidence_status"] == "passed"
        assert run["comparison"]["coverage_complete"] is True
        assert run["comparison"]["migrated"][0]["source"]["asset_id"] == task["asset_id"]
        assert run["comparison"]["migrated"][0]["target"]["algorithm_id"] == "ml-dsa"


def test_missing_external_tool_degrades_to_not_applicable_without_commands(
    tmp_path: Path,
) -> None:
    with _client(tmp_path, available=False) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        _plan(client, project_id)
        validation = _validation_plan(client, project_id)
        task = _signature_task(validation)
        assert task["status"] == "not_started"

        response = client.post(
            f"/api/projects/{project_id}/validation-plans/1/tasks/{task['validation_task_id']}/run",
            json={},
        )
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["status"] == "not_applicable"
        assert run["evidence_status"] == "not_applicable"
        assert run["commands"] == []
        assert run["checks"] == []
        assert any("不可用" in item for item in run["limitations"])
        assert "not_applicable" in run["result_summary"]


def test_passed_handshake_run_auto_clears_protocol_proof_blocker(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        scanned = _scanned(tmp_path, client)
        project_id = scanned["project"]["project_id"]
        _plan(client, project_id)
        page = client.get(f"/api/projects/{project_id}/migration-plans/1").json()
        proof_state = next(
            (
                state
                for state in page["task_states"]
                if any(
                    blocker["kind"] == "protocol_proof" for blocker in state["active_blockers"]
                )
            ),
            None,
        )
        if proof_state is None:
            pytest.skip("fixture produced no mixed-scheme protocol proof task")

        run_response = client.post(
            (
                f"/api/projects/{project_id}/validation-plans/1/tasks/"
                f"{proof_state['task_id']}/run"
            ),
            json={
                "network_authorized": True,
                "network_host": "127.0.0.1",
                "network_port": 8443,
            },
        )
        assert run_response.status_code == 200, run_response.text
        run = run_response.json()
        assert run["status"] == "passed"

        after = next(
            state
            for state in client.get(
                f"/api/projects/{project_id}/migration-plans/1"
            ).json()["task_states"]
            if state["task_id"] == proof_state["task_id"]
        )
        assert not any(blocker["kind"] == "protocol_proof" for blocker in after["active_blockers"])
        assert any(
            closure["resolved_by"] == "validation_run" and closure["run_id"] == run["run_id"]
            for closure in after["blocker_closures"]
        )
