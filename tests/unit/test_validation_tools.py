"""Tool detection: version/capability probes, cache and explicit degradation."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from cryptaloom.validation import tools as tools_module
from cryptaloom.validation.adapters.runner import ExecutedCommand, digest_text
from cryptaloom.validation.models import (
    CommandOutcome,
    CommandRecord,
    ToolStatus,
    ValidationAdapterId,
    ValidationTestType,
)
from cryptaloom.validation.tools import ToolDetector

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def _absent_module(_name: str) -> None:
    return None


def _absent_executable(_name: str) -> None:
    return None


def _ok(argv: list[str], stdout: str) -> ExecutedCommand:
    record = CommandRecord(
        purpose="probe",
        argv=tuple(argv),
        exit_code=0,
        expected_exit_code=0,
        outcome=CommandOutcome.SUCCESS,
        stdout_digest=digest_text(stdout),
        stderr_digest=digest_text(""),
        stdout_summary=stdout[:500],
    )
    return ExecutedCommand(record, stdout, "", 0, False)


def _failed(argv: list[str], stderr: str) -> ExecutedCommand:
    record = CommandRecord(
        purpose="probe",
        argv=tuple(argv),
        exit_code=1,
        expected_exit_code=0,
        outcome=CommandOutcome.UNEXPECTED_FAILURE,
        stdout_digest=digest_text(""),
        stderr_digest=digest_text(stderr),
        stderr_summary=stderr[:500],
    )
    return ExecutedCommand(record, "", stderr, 1, False)


class FakeProbeRunner:
    def __init__(self, *, version_ok: bool = True, algorithms: bool = True) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.version_ok = version_ok
        self.algorithms = algorithms

    def run(self, argv, **kwargs):
        command = tuple(str(item) for item in argv)
        self.calls.append(command)
        if command[-1] == "version":
            if self.version_ok:
                return _ok(command, "OpenSSL 3.5.0 test\n")
            return _failed(command, "version failed")
        if command[-2:] == ("list", "-signature-algorithms"):
            if not self.algorithms:
                return _failed(command, "unsupported option")
            return _ok(
                command,
                "ML-DSA-65, RSA, SM2, ECDSA, ED25519, SLH-DSA-SHAKE-128s, id-slh-dsa-shake-256f\n",
            )
        if command[-2:] == ("list", "-kem-algorithms"):
            if not self.algorithms:
                return _failed(command, "unsupported option")
            return _ok(command, "ML-KEM-768, X25519\n")
        if command[-2:] == ("pkeyutl", "-help"):
            return _ok(command, "Usage: pkeyutl -sign -verify -encrypt -decrypt\n")
        if command[-2:] == ("s_client", "-help"):
            return _ok(command, "Usage: s_client -connect host:port\n")
        return _failed(command, "unexpected probe")


def _detector(tmp_path: Path, runner) -> ToolDetector:
    executable = tmp_path / "openssl"
    executable.write_text("probe placeholder", encoding="utf-8")
    return ToolDetector(
        executable_overrides={ValidationAdapterId.OPENSSL: str(executable)},
        which=_absent_executable,
        runner=runner,
        environment={"ProgramFiles": str(tmp_path / "absent-program-files")},
        clock=lambda: NOW,
    )


def test_openssl_probe_records_version_and_supported_tests(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(tools_module.importlib.util, "find_spec", _absent_module)
    runner = FakeProbeRunner()
    detector = _detector(tmp_path, runner)

    capabilities = detector.detect()
    openssl = capabilities[0]
    assert openssl.status is ToolStatus.AVAILABLE
    assert openssl.version == "OpenSSL 3.5.0 test"
    assert "ML-DSA-65" in openssl.signature_algorithms
    assert "ML-KEM-768" in openssl.kem_algorithms
    assert set(openssl.supported_tests) == {
        ValidationTestType.SIGNATURE,
        ValidationTestType.KEM,
        ValidationTestType.ENCRYPTION,
        ValidationTestType.PROTOCOL_HANDSHAKE,
    }
    assert any("实际用例" in item for item in openssl.limitations)
    assert all(item.status is ToolStatus.MISSING for item in capabilities[1:])

    calls_before = len(runner.calls)
    detector.detect()
    assert len(runner.calls) == calls_before
    detector.detect(refresh=True)
    assert len(runner.calls) > calls_before


def test_unreadable_algorithm_lists_do_not_advertise_algorithms(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(tools_module.importlib.util, "find_spec", _absent_module)
    detector = _detector(tmp_path, FakeProbeRunner(algorithms=False))
    openssl = detector.detect()[0]
    assert openssl.status is ToolStatus.AVAILABLE
    assert openssl.signature_algorithms == ()
    assert openssl.kem_algorithms == ()
    assert ValidationTestType.SIGNATURE not in openssl.supported_tests
    assert any("不可读" in item for item in openssl.limitations)


def test_version_probe_failure_is_status_error_not_available(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(tools_module.importlib.util, "find_spec", _absent_module)
    detector = _detector(tmp_path, FakeProbeRunner(version_ok=False))
    openssl = detector.detect()[0]
    assert openssl.status is ToolStatus.ERROR
    assert openssl.version is None
    assert openssl.supported_tests == ()
    assert openssl.probe_commands
    assert any("版本命令失败" in item for item in openssl.limitations)


def test_missing_openssl_override_degrades_without_executing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(tools_module.importlib.util, "find_spec", _absent_module)
    runner = FakeProbeRunner()
    detector = ToolDetector(
        executable_overrides={ValidationAdapterId.OPENSSL: str(tmp_path / "absent")},
        which=_absent_executable,
        runner=runner,
        environment={"ProgramFiles": str(tmp_path / "absent-program-files")},
        clock=lambda: NOW,
    )
    openssl = detector.detect()[0]
    assert openssl.status is ToolStatus.MISSING
    assert openssl.executable is None
    assert runner.calls == []
    assert any("未在 PATH" in item for item in openssl.limitations)
