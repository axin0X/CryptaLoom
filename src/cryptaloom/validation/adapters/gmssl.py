"""GmSSL command adapter.

GmSSL is optional. Capability advertisement requires its help output to list the
SM2 commands used here; a binary that merely exists is not assumed to support
SM2 signing or encryption.
"""

from __future__ import annotations

import secrets
import tempfile
from pathlib import Path

from cryptaloom.core.enums import ValidationStatus
from cryptaloom.validation.adapters.base import (
    AdapterOutcome,
    AdapterRequest,
    ValidationAdapter,
)
from cryptaloom.validation.adapters.runner import (
    CommandRunner,
    ExecutedCommand,
    digest_text,
    flip_first_byte,
    write_message,
)
from cryptaloom.validation.models import (
    ToolCapability,
    ValidationAdapterId,
    ValidationCheck,
    ValidationTestType,
)
from cryptaloom.validation.templates import (
    ENCRYPTION_TEMPLATE,
    SIGNATURE_TEMPLATE,
    FunctionalTestTemplate,
)


class GmSSLAdapter(ValidationAdapter):
    adapter_id = ValidationAdapterId.GMSSL

    def __init__(self, capability: ToolCapability, *, runner: CommandRunner | None = None) -> None:
        if capability.adapter_id is not self.adapter_id:
            raise ValueError("capability adapter does not match adapter class")
        self.capability = capability
        self._runner = runner or CommandRunner()

    def run(self, request: AdapterRequest) -> AdapterOutcome:
        if self.capability.status.value != "available":
            return self.unsupported(f"GmSSL 不可用：{self.capability.status.value}")
        if request.template.test_type not in self.capability.supported_tests:
            return self.unsupported("GmSSL 未检测到请求的测试能力")
        if request.target.target_family.casefold() != "sm2":
            return self.unsupported("GmSSL 适配器只覆盖 SM2 用例")
        if request.template.test_type is ValidationTestType.SIGNATURE:
            return self._signature(request)
        if request.template.test_type is ValidationTestType.ENCRYPTION:
            return self._encryption(request)
        return self.unsupported("GmSSL 不覆盖该验证类型")

    def _finish(
        self,
        request: AdapterRequest,
        *,
        checks: list[ValidationCheck],
        commands: list[ExecutedCommand],
        covered_cases: list[str],
        error: str | None = None,
        limitations: tuple[str, ...] = (),
    ) -> AdapterOutcome:
        passed = bool(checks) and all(check.passed for check in checks) and error is None
        status = ValidationStatus.PASSED if passed else ValidationStatus.FAILED
        summary = (
            f"{request.template.template_id} 在 GmSSL {self.capability.version} 上通过 "
            f"{sum(check.passed for check in checks)}/{len(checks)} 项检查；"
            f"输入版本 {request.input.input_revision}。"
        )
        if error:
            summary = f"{request.template.template_id} 在 GmSSL 上失败：{error}"
        payload = "\n".join(
            f"{item.record.purpose}\n{item.stdout}\n{item.stderr}" for item in commands
        )
        return AdapterOutcome(
            adapter_id=self.adapter_id,
            status=status,
            capability=self.capability,
            checks=tuple(checks),
            commands=tuple(item.record for item in commands),
            result_summary=summary[:1000],
            error=None if error is None else error[:1000],
            limitations=limitations,
            log_digest=digest_text(payload),
            covered_cases=tuple(covered_cases),
        )

    @staticmethod
    def _check(check_id: str, description: str, passed: bool, observed: str) -> ValidationCheck:
        return ValidationCheck(
            check_id=check_id,
            description=description[:200],
            passed=passed,
            observed=(observed.strip() or ("通过" if passed else "未通过"))[:1000],
        )

    def _exe(self) -> str:
        if self.capability.executable is None:
            raise ValueError("available capability lacks an executable")
        return self.capability.executable

    def _case(self, template: FunctionalTestTemplate, index: int, request: AdapterRequest) -> str:
        return template.covered_cases[index].format(
            family=request.target.target_family,
            parameter_set=request.target.parameter_set,
        )

    def _run(
        self,
        command: list[str],
        *,
        purpose: str,
        commands: list[ExecutedCommand],
        temp_dir: str,
        expect_failure: bool = False,
        redact: tuple[str, ...] = (),
    ) -> ExecutedCommand:
        executed = self._runner.run(
            command,
            purpose=purpose,
            expect_failure=expect_failure,
            temp_dir=temp_dir,
            redact_values=redact,
        )
        commands.append(executed)
        return executed

    def _signature(self, request: AdapterRequest) -> AdapterOutcome:
        template = SIGNATURE_TEMPLATE
        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        password = secrets.token_hex(16)
        with tempfile.TemporaryDirectory(prefix="cc-gmssl-") as tmp:
            root = Path(tmp)
            message = write_message(root, "message.bin", template.message)
            key = root / "sm2-private.pem"
            public = root / "sm2-public.pem"
            signature = root / "signature.bin"
            tampered = root / "signature-tampered.bin"

            covered.append(self._case(template, 0, request))
            gen = self._run(
                [
                    self._exe(),
                    "sm2keygen",
                    "-pass",
                    password,
                    "-out",
                    str(key),
                    "-pubout",
                    str(public),
                ],
                purpose="GmSSL 生成 SM2 密钥",
                commands=commands,
                temp_dir=tmp,
                redact=(password,),
            )
            checks.append(
                self._check(
                    "key_generated",
                    "生成 SM2 密钥",
                    gen.succeeded and key.exists() and public.exists(),
                    gen.record.stderr_summary or "密钥已生成",
                )
            )
            if not gen.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="GmSSL SM2 密钥生成失败",
                )
            covered.append(self._case(template, 1, request))
            sign = self._run(
                [
                    self._exe(),
                    "sm2sign",
                    "-key",
                    str(key),
                    "-pass",
                    password,
                    "-in",
                    str(message),
                    "-out",
                    str(signature),
                ],
                purpose="GmSSL SM2 签名",
                commands=commands,
                temp_dir=tmp,
                redact=(password,),
            )
            checks.append(
                self._check(
                    "signature_generated",
                    "生成 SM2 签名",
                    sign.succeeded and signature.exists(),
                    sign.record.stderr_summary or "签名已生成",
                )
            )
            if not sign.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="GmSSL SM2 签名失败",
                )
            covered.append(self._case(template, 2, request))
            verify = self._run(
                [
                    self._exe(),
                    "sm2verify",
                    "-pubkey",
                    str(public),
                    "-in",
                    str(message),
                    "-sig",
                    str(signature),
                ],
                purpose="GmSSL SM2 验签",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "verify_raw",
                    "原始消息验签成功",
                    self._verify_succeeded(verify),
                    verify.combined_output or f"exit={verify.returncode}",
                )
            )
            flip_first_byte(signature, tampered)
            covered.append(self._case(template, 3, request))
            tamper_sig = self._run(
                [
                    self._exe(),
                    "sm2verify",
                    "-pubkey",
                    str(public),
                    "-in",
                    str(message),
                    "-sig",
                    str(tampered),
                ],
                purpose="GmSSL 验证被篡改签名",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
            )
            checks.append(
                self._check(
                    "tampered_signature_rejected",
                    "被篡改签名被拒绝",
                    not self._verify_succeeded(tamper_sig),
                    tamper_sig.combined_output or f"exit={tamper_sig.returncode}",
                )
            )
            msg2 = bytearray(template.message)
            msg2[0] ^= 0x01
            tampered_message = write_message(root, "message-tampered.bin", bytes(msg2))
            covered.append(self._case(template, 4, request))
            tamper_msg = self._run(
                [
                    self._exe(),
                    "sm2verify",
                    "-pubkey",
                    str(public),
                    "-in",
                    str(tampered_message),
                    "-sig",
                    str(signature),
                ],
                purpose="GmSSL 验证被篡改消息",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
            )
            checks.append(
                self._check(
                    "tampered_message_rejected",
                    "被篡改消息被拒绝",
                    not self._verify_succeeded(tamper_msg),
                    tamper_msg.combined_output or f"exit={tamper_msg.returncode}",
                )
            )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=(
                *template.not_covered,
                "GmSSL 命令序列来自其 SM2 CLI；构建差异可能导致失败并如实记录。",
            ),
        )

    @staticmethod
    def _verify_succeeded(command: ExecutedCommand) -> bool:
        text = command.combined_output.casefold()
        return command.succeeded and "fail" not in text and "error" not in text

    def _encryption(self, request: AdapterRequest) -> AdapterOutcome:
        template = ENCRYPTION_TEMPLATE
        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        password = secrets.token_hex(16)
        with tempfile.TemporaryDirectory(prefix="cc-gmssl-") as tmp:
            root = Path(tmp)
            message = write_message(root, "message.bin", template.message)
            key = root / "sm2-private.pem"
            public = root / "sm2-public.pem"
            ciphertext = root / "ciphertext.bin"
            tampered = root / "ciphertext-tampered.bin"
            decrypted = root / "decrypted.bin"

            covered.append(self._case(template, 0, request))
            gen = self._run(
                [
                    self._exe(),
                    "sm2keygen",
                    "-pass",
                    password,
                    "-out",
                    str(key),
                    "-pubout",
                    str(public),
                ],
                purpose="GmSSL 生成 SM2 密钥",
                commands=commands,
                temp_dir=tmp,
                redact=(password,),
            )
            checks.append(
                self._check(
                    "key_generated",
                    "生成 SM2 密钥",
                    gen.succeeded and key.exists() and public.exists(),
                    gen.record.stderr_summary or "密钥已生成",
                )
            )
            if not gen.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="GmSSL SM2 密钥生成失败",
                )
            covered.append(self._case(template, 1, request))
            encrypt = self._run(
                [
                    self._exe(),
                    "sm2encrypt",
                    "-pubkey",
                    str(public),
                    "-in",
                    str(message),
                    "-out",
                    str(ciphertext),
                ],
                purpose="GmSSL SM2 公钥加密",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "encrypted",
                    "公钥加密生成密文",
                    encrypt.succeeded and ciphertext.exists(),
                    encrypt.record.stderr_summary or "密文已生成",
                )
            )
            if not encrypt.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="GmSSL SM2 加密失败",
                )
            covered.append(self._case(template, 2, request))
            decrypt = self._run(
                [
                    self._exe(),
                    "sm2decrypt",
                    "-key",
                    str(key),
                    "-pass",
                    password,
                    "-in",
                    str(ciphertext),
                    "-out",
                    str(decrypted),
                ],
                purpose="GmSSL SM2 解密",
                commands=commands,
                temp_dir=tmp,
                redact=(password,),
            )
            recovered = (
                decrypt.succeeded
                and decrypted.exists()
                and decrypted.read_bytes() == template.message
            )
            checks.append(
                self._check(
                    "decrypted_original",
                    "私钥解密并恢复原文",
                    recovered,
                    "解密结果与固定输入一致" if recovered else "解密结果与固定输入不一致",
                )
            )
            flip_first_byte(ciphertext, tampered)
            covered.append(self._case(template, 3, request))
            tamper = self._run(
                [
                    self._exe(),
                    "sm2decrypt",
                    "-key",
                    str(key),
                    "-pass",
                    password,
                    "-in",
                    str(tampered),
                    "-out",
                    str(root / "tampered-plain.bin"),
                ],
                purpose="GmSSL 验证被篡改密文",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
                redact=(password,),
            )
            output = root / "tampered-plain.bin"
            rejected = (
                not tamper.succeeded
                or not output.exists()
                or output.read_bytes() != template.message
            )
            checks.append(
                self._check(
                    "tampered_ciphertext_rejected",
                    "被篡改密文未恢复原文",
                    rejected,
                    tamper.record.stderr_summary or f"exit={tamper.returncode}",
                )
            )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=(
                *template.not_covered,
                "GmSSL 命令序列来自其 SM2 CLI；构建差异可能导致失败并如实记录。",
            ),
        )
