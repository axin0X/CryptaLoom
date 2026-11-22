"""SARIF 2.1.0 export contract tests (v1.0)."""

from __future__ import annotations

import json
from typing import Any

from cryptaloom.services.reports import build_sarif


def _finding(
    *,
    finding_id: str,
    rule_id: str,
    path: str,
    line: int,
    line_end: int | None = None,
    algorithm: str = "sha256",
    usage: str = "digest",
    operation: str = "digest",
) -> dict[str, Any]:
    return {
        "finding_id": finding_id,
        "scan_id": "scn_0123456789abcdef01234567",
        "rule_id": rule_id,
        "rule_pack_id": "core-python",
        "rule_version": 1,
        "language": "python",
        "library": "hashlib",
        "symbol": "hashlib.sha256",
        "scope": "run",
        "algorithm": algorithm,
        "usage": usage,
        "operation": operation,
        "parameters": [],
        "semantic_basis": ["ast_call"],
        "unknown_fields": [],
        "location": {
            "path": path,
            "line_start": line,
            "line_end": line_end,
            "symbol": "run",
        },
        "confidence_level": "C2",
        "finding_status": "confirmed_static",
        "review_status": "unreviewed",
        "evidence_type": "ast_call",
        "evidence_types": ["ast_call"],
        "excerpt_digest": "sha256:" + "0" * 64,
        "excerpt_length": 20,
        "degraded": False,
        "limitations": [],
    }


def test_sarif_has_stable_rules_and_note_results() -> None:
    payload = {
        "report_schema": "cryptaloom.report/v1",
        "generator": {"name": "CryptaLoom", "version": "1.0.0"},
        "project_id": "prj_0123456789abcdef01234567",
        "scan_id": "scn_0123456789abcdef01234567",
        "status": "completed",
        "findings": [
            _finding(
                finding_id="fnd_a",
                rule_id="py-hashlib-sha256",
                path="src/app.py",
                line=10,
                line_end=12,
            ),
            _finding(
                finding_id="fnd_b",
                rule_id="py-hashlib-sha256",
                path="src/other.py",
                line=7,
            ),
            _finding(
                finding_id="fnd_c",
                rule_id="py-hashlib-md5",
                path="src/legacy file.py",
                line=3,
                algorithm="md5",
            ),
        ],
        "limitations": ["静态命中不代表运行时执行。"],
        "coverage": {"findings_total": 3, "findings_exported": 3, "findings_truncated": False},
    }

    sarif = build_sarif(payload)
    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"].endswith("sarif-2.1.0.json")
    run = sarif["runs"][0]
    assert run["tool"]["driver"]["name"] == "CryptaLoom"
    assert run["tool"]["driver"]["version"] == "1.0.0"
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == [
        "py-hashlib-md5",
        "py-hashlib-sha256",
    ]
    assert len(run["results"]) == 3
    assert all(result["level"] == "note" for result in run["results"])
    assert run["invocations"][0]["executionSuccessful"] is True

    first = next(item for item in run["results"] if item["properties"]["finding_id"] == "fnd_a")
    assert first["ruleId"] == "py-hashlib-sha256"
    assert first["ruleIndex"] == 1
    assert first["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "src/app.py"
    region = first["locations"][0]["physicalLocation"]["region"]
    assert region == {"startLine": 10, "endLine": 12}
    assert first["partialFingerprints"]["cryptaloomFinding/v1"] == "fnd_a"

    spaced = next(item for item in run["results"] if item["properties"]["finding_id"] == "fnd_c")
    uri = spaced["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "src/legacy%20file.py"
    assert "%SRCROOT%" in run["originalUriBaseIds"]
    assert run["properties"]["coverage"]["findings_truncated"] is False


def test_sarif_marks_failed_execution_and_preserves_limitations() -> None:
    payload = {
        "generator": {"version": "1.0.0"},
        "project_id": "prj_0123456789abcdef01234567",
        "scan_id": "scn_0123456789abcdef01234567",
        "status": "failed",
        "findings": [],
        "limitations": ["扫描失败时不发布资产快照。"],
        "coverage": {"findings_total": 0, "findings_exported": 0, "findings_truncated": False},
    }

    run = build_sarif(payload)["runs"][0]
    assert run["invocations"][0]["executionSuccessful"] is False
    assert run["results"] == []
    assert run["tool"]["driver"]["rules"] == []
    assert run["properties"]["limitations"] == ["扫描失败时不发布资产快照。"]
    assert json.loads(json.dumps(run))["properties"]["scan_status"] == "failed"
