"""Adapter success/failure flows using deterministic scripted command runners."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from cryptaloom.core.enums import UsageType, ValidationStatus
from cryptaloom.validation.adapters.base import AdapterRequest
from cryptaloom.validation.adapters.gmssl import GmSSLAdapter
from cryptaloom.validation.adapters.liboqs import LiboqsAdapter
from cryptaloom.validation.adapters.openssl import OpenSSLAdapter
from cryptaloom.validation.adapters.runner import (
    ExecutedCommand,
    digest_bytes,
    digest_text,
)
from cryptaloom.validation.models import (
    CommandOutcome,
    CommandRecord,
    NetworkTarget,
    ToolCapability,
    ToolStatus,
    ValidationAdapterId,
    ValidationInput,
    ValidationTarget,
    ValidationTestType,
)
from cryptaloom.validation.templates import (
    ENCRYPTION_TEMPLATE,
    HANDSHAKE_TEMPLATE,
    KEM_TEMPLATE,
    SIGNATURE_TEMPLATE,
)

NOW = datetime(2026, 11, 22, tzinfo=UTC)


def _capability(
    adapter_id: ValidationAdapterId,
    *,
    signature: tuple[str, ...] = (),
    kem: tuple[str, ...] = (),
    supported: tuple[ValidationTestType, ...] = (),
) -> ToolCapability:
    return ToolCapability(
        adapter_id=adapter_id,
        display_name=adapter_id.value,
        executable="/fake/tool",
        version="test-1",
        status=ToolStatus.AVAILABLE,
        signature_algorithms=signature,
        kem_algorithms=kem,
        supported_tests=supported,
        detected_at=NOW,
    )


def _request(
    *,
    family: str,
    parameter_set: str,
    template=SIGNATURE_TEMPLATE,
    network_target: NetworkTarget | None = None,
) -> AdapterRequest:
    usage = (
        UsageType.PROTOCOL
        if template.test_type is ValidationTestType.PROTOCOL_HANDSHAKE
        else UsageType.DIGITAL_SIGNATURE
    )
    return AdapterRequest(
        template=template,
        target=ValidationTarget(
            asset_id="ast_test",
            source_algorithm="rsa",
            usage_type=usage,
            target_family=family,
            parameter_set=parameter_set,
        ),
        input=ValidationInput(
            input_revision=template.input_revision,
            message_digest=digest_bytes(template.message),
            message_length=len(template.message),
        ),
        network_target=network_target,
    )


def _arg(argv: tuple[str, ...], name: str) -> Path | None:
    if name not in argv:
        return None
    index = argv.index(name)
    if index + 1 >= len(argv):
        return None
    return Path(argv[index + 1])


class ScriptedRunner:
    """Create expected output files, then report success or scripted failure."""

    def __init__(
        self,
        *,
        fail_purpose: str | None = None,
        handshake_output: str = "",
    ) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fail_purpose = fail_purpose
        self.handshake_output = handshake_output
        self.plaintext = ENCRYPTION_TEMPLATE.message

    def run(
        self,
        argv,
        *,
        purpose: str,
        expected_exit_code: int | None = None,
        expect_failure: bool = False,
        temp_dir: str | None = None,
        stdin_bytes: bytes | None = None,
        redact_values: tuple[str, ...] = (),
    ) -> ExecutedCommand:
        command = tuple(str(item) for item in argv)
        self.calls.append(command)
        failed = purpose == self.fail_purpose
        if not failed and not expect_failure:
            self._materialise(command, purpose)
        if failed:
            outcome = CommandOutcome.UNEXPECTED_FAILURE
            exit_code = 1
        elif expect_failure:
            outcome = CommandOutcome.EXPECTED_FAILURE
            exit_code = 1
        else:
            outcome = CommandOutcome.SUCCESS
            exit_code = 0
        visible = tuple(_redact(part, temp_dir, redact_values) for part in command)
        stdout = self.handshake_output if "握手" in purpose else "ok"
        stderr = "" if outcome is CommandOutcome.SUCCESS else "scripted failure"
        record = CommandRecord(
            purpose=purpose,
            argv=visible,
            exit_code=exit_code,
            expected_exit_code=1 if expect_failure else expected_exit_code,
            outcome=outcome,
            stdout_digest=digest_text(stdout),
            stderr_digest=digest_text(stderr),
            stdout_summary=stdout[:500],
            stderr_summary=stderr[:500],
        )
        return ExecutedCommand(record, stdout, stderr, exit_code, False)

    def _materialise(self, command: tuple[str, ...], purpose: str) -> None:
        out = _arg(command, "-out")
        secret = _arg(command, "-secret")
        public_out = _arg(command, "-pubout")
        verb = command[1] if len(command) > 1 else ""
        if verb == "sm2keygen":
            if out:
                out.write_bytes(b"private-key")
            if public_out:
                public_out.write_bytes(b"public-key")
            return
        if verb == "genpkey":
            if out:
                out.write_bytes(b"private-key")
            return
        if verb == "pkey":
            if out:
                out.write_bytes(b"public-key")
            return
        if verb in {"sm2sign", "sm2encrypt", "sm2decrypt"}:
            if verb == "sm2sign" and out:
                out.write_bytes(b"signature")
            elif verb == "sm2encrypt" and out:
                out.write_bytes(b"ciphertext")
            elif verb == "sm2decrypt" and out:
                out.write_bytes(self.plaintext if "篡改" not in purpose else b"not-the-plaintext")
            return
        if "-sign" in command and out:
            out.write_bytes(b"signature")
        if "-encrypt" in command and out:
            out.write_bytes(b"ciphertext")
        if "-decrypt" in command and out:
            out.write_bytes(self.plaintext if "篡改" not in purpose else b"not-the-plaintext")
        if "-encap" in command:
            if out:
                out.write_bytes(b"ciphertext")
            if secret:
                secret.write_bytes(b"shared-secret")
        if "-decap" in command and secret:
            secret.write_bytes(b"tampered-secret" if "篡改" in purpose else b"shared-secret")


def _redact(value: str, temp_dir: str | None, secrets: tuple[str, ...]) -> str:
    text = value.replace(temp_dir, "<tmp>") if temp_dir else value
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<redacted>")
    return text


def test_openssl_signature_flow_passes_with_real_checks() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        signature=("ML-DSA-65",),
        supported=(ValidationTestType.SIGNATURE,),
    )
    outcome = OpenSSLAdapter(capability, runner=ScriptedRunner()).run(
        _request(family="ml-dsa", parameter_set="ML-DSA-65")
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 5
    assert all(check.passed for check in outcome.checks)
    assert len(outcome.commands) == 6
    assert outcome.log_digest is not None
    assert outcome.covered_cases is not None
    assert len(outcome.covered_cases) == 5


def test_openssl_signature_keys_failure_is_reported() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        signature=("ML-DSA-65",),
        supported=(ValidationTestType.SIGNATURE,),
    )
    outcome = OpenSSLAdapter(capability, runner=ScriptedRunner(fail_purpose="生成签名密钥")).run(
        _request(family="ml-dsa", parameter_set="ML-DSA-65")
    )

    assert outcome.status is ValidationStatus.FAILED
    assert outcome.error == "密钥生成命令失败（exit=1）"
    assert any(not check.passed for check in outcome.checks)


def test_openssl_encryption_flow_passes_and_detects_tampering() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        signature=("RSA",),
        supported=(ValidationTestType.ENCRYPTION,),
    )
    outcome = OpenSSLAdapter(capability, runner=ScriptedRunner()).run(
        _request(
            family="rsa",
            parameter_set="RSA-2048",
            template=ENCRYPTION_TEMPLATE,
        )
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 4
    assert all(check.passed for check in outcome.checks)


def test_openssl_kem_flow_passes_and_rejects_tampered_ciphertext() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        kem=("ML-KEM-768",),
        supported=(ValidationTestType.KEM,),
    )
    outcome = OpenSSLAdapter(capability, runner=ScriptedRunner()).run(
        _request(family="ml-kem", parameter_set="ML-KEM-768", template=KEM_TEMPLATE)
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 4
    assert all(check.passed for check in outcome.checks)


def test_openssl_handshake_records_protocol_and_cipher() -> None:
    capability = _capability(
        ValidationAdapterId.OPENSSL,
        supported=(ValidationTestType.PROTOCOL_HANDSHAKE,),
    )
    target = NetworkTarget(host="example.invalid", port=443, server_name="sni.invalid")
    output = "Protocol version: TLSv1.3\nCiphersuite: TLS_AES_256_GCM_SHA384\n"
    outcome = OpenSSLAdapter(capability, runner=ScriptedRunner(handshake_output=output)).run(
        _request(
            family="ml-kem",
            parameter_set="ML-KEM-768",
            template=HANDSHAKE_TEMPLATE,
            network_target=target,
        )
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 3
    assert outcome.commands[0].argv[-1] == "-no_ign_eof"
    assert outcome.covered_cases is not None
    assert len(outcome.covered_cases) == 3


def test_gmssl_signature_flow_passes_and_redacts_password() -> None:
    capability = _capability(
        ValidationAdapterId.GMSSL,
        signature=("SM2",),
        supported=(ValidationTestType.SIGNATURE,),
    )
    runner = ScriptedRunner()
    outcome = GmSSLAdapter(capability, runner=runner).run(
        _request(family="sm2", parameter_set="SM2")
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 5
    assert len(outcome.commands) == 5
    assert all(
        "<redacted>" in command.argv for command in outcome.commands if "-pass" in command.argv
    )


def test_gmssl_encryption_flow_passes() -> None:
    capability = _capability(
        ValidationAdapterId.GMSSL,
        signature=("SM2",),
        supported=(ValidationTestType.ENCRYPTION,),
    )
    outcome = GmSSLAdapter(capability, runner=ScriptedRunner()).run(
        _request(
            family="sm2",
            parameter_set="SM2",
            template=ENCRYPTION_TEMPLATE,
        )
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 4


def test_gmssl_failure_is_not_hidden() -> None:
    capability = _capability(
        ValidationAdapterId.GMSSL,
        signature=("SM2",),
        supported=(ValidationTestType.SIGNATURE,),
    )
    outcome = GmSSLAdapter(capability, runner=ScriptedRunner(fail_purpose="GmSSL SM2 签名")).run(
        _request(family="sm2", parameter_set="SM2")
    )

    assert outcome.status is ValidationStatus.FAILED
    assert outcome.error == "GmSSL SM2 签名失败"


class FakeOQSModule:
    def __init__(self, *, tamper_exception: bool = False) -> None:
        self.tamper_exception = tamper_exception
        self.freed = 0

    def KeyEncapsulation(self, algorithm: str):  # noqa: N802 - mirrors liboqs API
        module = self

        class _KEM:
            def generate_keypair(self):
                return b"public-key"

            def encap_secret(self, public_key):
                return b"ciphertext", b"shared-secret"

            def decap_secret(self, ciphertext):
                if ciphertext == b"ciphertext":
                    return b"shared-secret"
                if module.tamper_exception:
                    raise ValueError("invalid ciphertext")
                return b"other-secret"

            def free(self):
                module.freed += 1

        assert algorithm == "ML-KEM-768"
        return _KEM()


def test_liboqs_kem_flow_passes_and_frees_context() -> None:
    capability = _capability(
        ValidationAdapterId.LIBOQS,
        kem=("ML-KEM-768",),
        supported=(ValidationTestType.KEM,),
    )
    module = FakeOQSModule()
    outcome = LiboqsAdapter(capability, oqs_module=module).run(
        _request(family="ml-kem", parameter_set="ML-KEM-768", template=KEM_TEMPLATE)
    )

    assert outcome.status is ValidationStatus.PASSED
    assert len(outcome.checks) == 4
    assert module.freed == 1


def test_liboqs_tamper_exception_still_counts_as_rejection() -> None:
    capability = _capability(
        ValidationAdapterId.LIBOQS,
        kem=("ML-KEM-768",),
        supported=(ValidationTestType.KEM,),
    )
    outcome = LiboqsAdapter(capability, oqs_module=FakeOQSModule(tamper_exception=True)).run(
        _request(family="ml-kem", parameter_set="ML-KEM-768", template=KEM_TEMPLATE)
    )

    assert outcome.status is ValidationStatus.PASSED
    observed = next(
        check.observed
        for check in outcome.checks
        if check.check_id == "tampered_ciphertext_rejected"
    )
    assert "被库拒绝" in observed


def test_liboqs_empty_public_key_is_failed_and_freed() -> None:
    class EmptyModule:
        def __init__(self) -> None:
            self.freed = 0

        def KeyEncapsulation(self, algorithm: str):  # noqa: N802 - mirrors liboqs API
            module = self

            class _KEM:
                def generate_keypair(self):
                    return b""

                def free(self):
                    module.freed += 1

            return _KEM()

    capability = _capability(
        ValidationAdapterId.LIBOQS,
        kem=("ML-KEM-768",),
        supported=(ValidationTestType.KEM,),
    )
    module = EmptyModule()
    outcome = LiboqsAdapter(capability, oqs_module=module).run(
        _request(family="ml-kem", parameter_set="ML-KEM-768", template=KEM_TEMPLATE)
    )

    assert outcome.status is ValidationStatus.FAILED
    assert outcome.error == "liboqs 未返回公钥"
    assert module.freed == 1
