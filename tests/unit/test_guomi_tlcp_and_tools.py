"""Tests for TLCP static configuration parsing and external-tool degradation."""

from __future__ import annotations

import subprocess
import sys

from cryptaloom.adapters import guomi_tools, tlcp


def test_openssl_tlcp_config_records_evidence_and_scope() -> None:
    content = """
[server]
ssl_protocols = TLCPv1.1 TLSv1.3
ssl_ciphers = ECC-SM4-SM3 ECDHE-SM2-SM4-SM3
ssl_ecdh_curve = SM2
ssl_certificate = /etc/tlcp/server.pem
ssl_certificate_key = /etc/tlcp/server.key
ssl_verify_client = optional
"""
    report = tlcp.parse_tlcp_config(content, source="openssl.cnf")
    assert report.source == "openssl.cnf"
    assert report.protocols == ("TLCPv1.1 TLSv1.3",)
    assert report.curves == ("SM2",)
    assert report.certificate_paths == ("/etc/tlcp/server.pem",)
    assert report.private_key_paths == ("/etc/tlcp/server.key",)
    assert report.verify_values == ("optional",)
    assert report.has_tlcp_evidence is True
    assert report.section_count >= 1
    assert not report.unknown_keys
    assert "未建立网络连接" in report.scope_note
    assert not any(finding.severity == "warning" for finding in report.findings)


def test_nginx_directives_and_section_stack() -> None:
    content = """
http {
  server {
    ssl_protocols TLCPv1.1 TLSv1.2;
    ssl_ciphers "ECC-SM4-SM3";
    ssl_certificate /pki/leaf.pem;
    ssl_certificate_key /pki/leaf.key;
  }
}
"""
    report = tlcp.parse_tlcp_config(content, source="nginx.conf")
    assert report.protocols == ("TLCPv1.1 TLSv1.2",)
    assert report.ciphers == ("ECC-SM4-SM3",)
    assert report.certificate_paths == ("/pki/leaf.pem",)
    assert report.private_key_paths == ("/pki/leaf.key",)
    assert {value.section for value in report.values if value.key == "protocols"} == {
        "global/http/server"
    }
    assert report.has_tlcp_evidence is True


def test_windows_drive_colon_in_certificate_path_is_not_a_separator() -> None:
    content = (
        "ssl_protocols TLCPv1.1\n"
        "ssl_ciphers ECDHE-SM2-SM4-SM3\n"
        "ssl_certificate C:\\pki\\leaf.pem\n"
        "ssl_certificate_key C:/pki/leaf.key\n"
        "ssl_certificate: D:\\pki\\quoted leaf.pem\n"
    )
    report = tlcp.parse_tlcp_config(content, source="windows.cnf")
    assert report.certificate_paths == (
        "C:\\pki\\leaf.pem",
        "D:\\pki\\quoted leaf.pem",
    )
    assert report.private_key_paths == ("C:/pki/leaf.key",)
    assert all(
        value.raw_key == "ssl_certificate" for value in report.values if value.key == "certificate"
    )


def test_quoted_windows_path_with_spaces_is_preserved() -> None:
    report = tlcp.parse_tlcp_config(
        'ssl_certificate "C:\\Program Files\\TLCP\\leaf.pem";\n'
        'ssl_certificate_key "C:\\Program Files\\TLCP\\leaf.key";\n',
        source="quoted.cnf",
    )
    assert report.certificate_paths == ("C:\\Program Files\\TLCP\\leaf.pem",)
    assert report.private_key_paths == ("C:\\Program Files\\TLCP\\leaf.key",)


def test_deprecated_protocol_and_no_sm_cipher_need_review() -> None:
    report = tlcp.parse_tlcp_config(
        "ssl_protocols TLSv1 TLSv1.2\nssl_ciphers AES128-SHA\nssl_certificate /x.pem\n",
        source="legacy.cnf",
    )
    codes = {finding.code for finding in report.findings}
    assert "tlcp.deprecated_protocol" in codes
    assert "tlcp.no_sm_cipher_evidence" in codes
    assert "tlcp.certificate_without_key" in codes
    assert report.has_tlcp_evidence is False
    assert report.needs_review is True


def test_empty_or_unrecognized_config_degrades_to_needs_review() -> None:
    report = tlcp.parse_tlcp_config("# no settings here\nproxy_timeout = 30\n", source="empty.cnf")
    assert report.values == ()
    assert report.findings[0].code == "tlcp.none_detected"
    assert report.findings[0].severity == "needs_review"


def test_unknown_tls_key_is_retained_but_not_trusted() -> None:
    report = tlcp.parse_tlcp_config(
        "ssl_custom_extension = yes\nssl_protocols = TLSv1.2\n", source="unknown.cnf"
    )
    assert "ssl_custom_extension" in report.unknown_keys
    unknown = next(value for value in report.values if value.raw_key == "ssl_custom_extension")
    assert unknown.known is False
    assert unknown.key == "unknown"
    assert any(finding.code == "tlcp.unknown_protocol" for finding in report.findings) is False


def test_report_identity_is_stable_and_content_bound() -> None:
    one = tlcp.parse_tlcp_config("ssl_protocols = TLSv1.2\n", source="same.cnf")
    two = tlcp.parse_tlcp_config("ssl_protocols = TLSv1.2\n", source="same.cnf")
    assert one.report_id == two.report_id
    different = tlcp.parse_tlcp_config("ssl_protocols = TLSv1.3\n", source="same.cnf")
    assert one.report_id != different.report_id
    assert one.content_sha256.startswith("sha256:")


def test_probe_absent_tool_is_explicit(monkeypatch) -> None:
    monkeypatch.setattr(guomi_tools.shutil, "which", lambda _name: None)
    capability = guomi_tools.probe_tool("gmssl")
    assert capability.status == "absent"
    assert capability.path is None
    assert capability.version is None
    assert capability.capabilities == ()
    assert "未找到" in capability.limitations[0]


def test_probe_available_tool_uses_version_metadata(monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args[0], 0, stdout="GmSSL 3.1.1 (build abcdef12)\n", stderr=""
        )

    monkeypatch.setattr(guomi_tools.subprocess, "run", fake_run)
    monkeypatch.setattr(guomi_tools.shutil, "which", lambda _name: "C:/tools/gmssl.exe")
    capability = guomi_tools.probe_tool("gmssl")
    assert capability.status == "available"
    assert capability.version == "3.1.1"
    assert capability.path == "C:/tools/gmssl.exe"
    assert "sm9" in capability.capabilities
    assert "sm4_aead" in capability.capabilities
    assert "未执行能力测试" in capability.capability_basis


def test_probe_version_output_without_number_is_unknown(monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, stdout="GmSSL unknown build\n", stderr="")

    monkeypatch.setattr(guomi_tools.subprocess, "run", fake_run)
    monkeypatch.setattr(guomi_tools.shutil, "which", lambda _name: "C:/tools/gmssl.exe")
    capability = guomi_tools.probe_tool("gmssl")
    assert capability.status == "version_unknown"
    assert capability.version is None
    assert capability.capabilities == ()
    assert "版本" in capability.limitations[0]


def test_probe_uses_real_python_executable() -> None:
    capability = guomi_tools.probe_tool("python", path=sys.executable)
    assert capability.status == "available"
    assert capability.version is not None
    assert capability.capabilities == ()


def test_probe_explicit_missing_path_is_absent_not_name_fallback(monkeypatch, tmp_path) -> None:
    queried: list[str] = []

    def fake_which(candidate: str) -> None:
        queried.append(candidate)
        return None

    monkeypatch.setattr(guomi_tools.shutil, "which", fake_which)
    missing = tmp_path / "missing-gmssl.exe"
    capability = guomi_tools.probe_tool("gmssl", path=str(missing))
    assert capability.status == "absent"
    assert capability.path is None
    assert queried == []


def test_probe_explicit_bare_name_never_falls_back_to_path(monkeypatch) -> None:
    def fake_which(candidate: str) -> str:
        raise AssertionError(f"explicit path should not invoke PATH lookup: {candidate}")

    monkeypatch.setattr(guomi_tools.shutil, "which", fake_which)
    capability = guomi_tools.probe_tool("gmssl", path="gmssl")
    assert capability.status == "absent"
    assert capability.path is None


def test_probe_existing_path_without_version_execution_is_unknown(monkeypatch, tmp_path) -> None:
    tool = tmp_path / "fake-gmssl"
    tool.write_text("not executable", encoding="utf-8")

    def broken_run(*args, **kwargs):
        raise OSError("cannot execute")

    monkeypatch.setattr(guomi_tools.subprocess, "run", broken_run)
    capability = guomi_tools.probe_tool("gmssl", path=str(tool))
    assert capability.status == "version_unknown"
    assert capability.path == str(tool)
    assert capability.version is None
    assert capability.version_output == ""


def test_report_collects_missing_tools(monkeypatch) -> None:
    monkeypatch.setattr(guomi_tools.shutil, "which", lambda _name: None)
    report = guomi_tools.probe_guomi_tools()
    assert tuple(tool.name for tool in report.tools) == ("gmssl", "tongsuo", "openssl")
    assert report.available == ()
    assert set(report.missing_names) == {"gmssl", "tongsuo", "openssl"}
    assert "absent" in report.describe()
