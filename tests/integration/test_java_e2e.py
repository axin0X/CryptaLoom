"""v1.4.6 Java end-to-end: scan, findings, graph and report through the API."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from cryptaloom.api.app import create_app
from cryptaloom.core.config import AppPaths


def _java_project(tmp_path: Path) -> Path:
    root = tmp_path / "java-project"
    source = root / "src" / "main" / "java" / "com" / "example"
    source.mkdir(parents=True)
    (root / "pom.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.example</groupId>
  <artifactId>java-e2e</artifactId>
  <version>1.0.0</version>
  <dependencies>
    <dependency>
      <groupId>org.bouncycastle</groupId>
      <artifactId>bcprov-jdk18on</artifactId>
      <version>1.78.1</version>
    </dependency>
  </dependencies>
</project>
""",
        encoding="utf-8",
    )
    (source / "App.java").write_text(
        """package com.example;

import java.security.MessageDigest;
import java.security.Signature;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;

public final class App {
    private App() {}

    public static byte[] sign(byte[] data) throws Exception {
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(null);
        signature.update(data);
        return signature.sign();
    }

    public static byte[] encrypt(byte[] data, java.security.Key key) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        return cipher.doFinal(data);
    }

    public static byte[] digest(byte[] data) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(data);
    }

    public static byte[] keygen() throws Exception {
        KeyGenerator generator = KeyGenerator.getInstance("AES");
        generator.init(256);
        return generator.generateKey().getEncoded();
    }
}
""",
        encoding="utf-8",
    )
    return root


@pytest.fixture
def java_client(tmp_path: Path) -> Iterator[TestClient]:
    paths = AppPaths.resolve(tmp_path / "data")
    app = create_app(paths, version="1.4.6-test")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def _wait(client: TestClient, scan_id: str, timeout: float = 20.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        payload = client.get(f"/api/scans/{scan_id}").json()
        if payload["status"] in {"completed", "partial", "failed", "cancelled"}:
            return cast("dict[str, Any]", payload)
        time.sleep(0.02)
    raise AssertionError(f"scan {scan_id} did not finish within {timeout}s")


def test_java_scan_findings_graph_and_reports(java_client: TestClient, tmp_path: Path) -> None:
    root = _java_project(tmp_path)
    project = java_client.post(
        "/api/projects", json={"root_path": str(root), "name": "java-e2e"}
    ).json()
    started = java_client.post(f"/api/projects/{project['project_id']}/scans")
    assert started.status_code == 202
    finished = _wait(java_client, started.json()["scan_id"])

    assert finished["status"] == "completed"
    assert "java" in finished["scope"]["languages"]
    assert finished["summary"]["files_scanned"] >= 2

    findings = java_client.get(
        f"/api/scans/{finished['scan_id']}/findings",
        params={"language": "java", "limit": 200},
    ).json()
    assert findings["matched"] >= 6
    items = findings["items"]
    assert {item["language"] for item in items} == {"java"}
    assert any(item["symbol"] == "Signature.sign" for item in items)
    assert any(item["symbol"] == "Cipher.doFinal" for item in items)
    assert all(item["confidence_level"] == "C2" for item in items)

    json_report = java_client.get(
        f"/api/scans/{finished['scan_id']}/report", params={"format": "json"}
    )
    assert json_report.status_code == 200
    report = json.loads(json_report.text)
    assert report["scan_id"] == finished["scan_id"]
    assert report["summary"]["findings_total"] >= 6
    assert report["summary"]["rules_evaluated"] >= 68
    assets = report["asset_inventory"]["items"]
    assert any(
        item["usage_type"] == "symmetric_encryption"
        and item.get("parameters", {}).get("direction") == "encrypt"
        for item in assets
    ), "Java Cipher direction must be exported as direction, not block mode"

    html = java_client.get(f"/api/scans/{finished['scan_id']}/report", params={"format": "html"})
    assert html.status_code == 200
    assert "Cipher.doFinal" in html.text
    assert "direction" in html.text
    assert "&quot;mode&quot;: &quot;encrypt&quot;" not in html.text

    sarif = java_client.get(f"/api/scans/{finished['scan_id']}/report", params={"format": "sarif"})
    assert sarif.status_code == 200
    sarif_payload = json.loads(sarif.text)
    assert sarif_payload["version"] == "2.1.0"
    assert sarif_payload["runs"][0]["results"]

    cbom = java_client.get(f"/api/scans/{finished['scan_id']}/cbom")
    assert cbom.status_code == 200
    cbom_payload = cbom.json()
    assert cbom_payload["bom"]["bomFormat"] == "CycloneDX"
    warning_codes = {warning["code"] for warning in cbom_payload["warnings"]}
    assert "unknown_mode" not in warning_codes
    assert "unmapped_algorithm_family" not in warning_codes
    assert cbom_payload["summary"]["ambiguous_algorithm_families"] > 0
    keygen_component = next(
        component
        for component in cbom_payload["bom"]["components"]
        if component.get("type") == "cryptographic-asset"
        and any(
            prop["name"] == "cryptaloom:operation" and prop["value"] == "key_generation"
            for prop in component.get("properties", [])
        )
    )
    assert keygen_component["cryptoProperties"]["algorithmProperties"]["cryptoFunctions"] == [
        "keygen"
    ]
    assert keygen_component["cryptoProperties"]["algorithmProperties"]["primitive"] == "other"

    graph = java_client.get(f"/api/projects/{project['project_id']}/graph").json()
    package_labels = {node["label"] for node in graph["nodes"] if node["kind"] == "package"}
    assert "bcprov-jdk18on" in package_labels
