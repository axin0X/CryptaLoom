"""OpenSSL-compatible command adapter (OpenSSL and Tongsuo).

The adapter is capability-gated: it never assumes that a binary supports an
algorithm merely because it is OpenSSL. Each algorithm is checked against the
names discovered by the detector before a command is built.
"""

from __future__ import annotations

import re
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
    CommandOutcome,
    ToolCapability,
    ValidationAdapterId,
    ValidationCheck,
    ValidationTestType,
)
from cryptaloom.validation.templates import (
    ENCRYPTION_TEMPLATE,
    HANDSHAKE_TEMPLATE,
    KEM_TEMPLATE,
    SIGNATURE_TEMPLATE,
    FunctionalTestTemplate,
)


class OpenSSLAdapter(ValidationAdapter):
    def __init__(
        self,
        capability: ToolCapability,
        *,
        adapter_id: ValidationAdapterId = ValidationAdapterId.OPENSSL,
        runner: CommandRunner | None = None,
    ) -> None:
        if capability.adapter_id is not adapter_id:
            raise ValueError("capability adapter does not match adapter class")
        self.adapter_id = adapter_id
        self.capability = capability
        self._runner = runner or CommandRunner()

    def run(self, request: AdapterRequest) -> AdapterOutcome:
        template = request.template
        if self.capability.status.value != "available":
            return self.unsupported(
                f"{self.capability.display_name} 不可用：{self.capability.status.value}"
            )
        supported, reason = self._preflight(request)
        if not supported:
            return self.unsupported(reason)
        handlers = {
            ValidationTestType.SIGNATURE: self._signature,
            ValidationTestType.ENCRYPTION: self._encryption,
            ValidationTestType.KEM: self._kem,
            ValidationTestType.PROTOCOL_HANDSHAKE: self._handshake,
        }
        handler = handlers.get(template.test_type)
        if handler is None:
            return self.unsupported(f"不支持的验证类型：{template.test_type.value}")
        return handler(request)

    # -- preflight --------------------------------------------------------
    def _preflight(self, request: AdapterRequest) -> tuple[bool, str]:
        template = request.template
        target = request.target
        if template.test_type not in self.capability.supported_tests:
            return False, f"{self.capability.display_name} 未检测到 {template.test_type.value} 能力"
        if template.test_type is ValidationTestType.SIGNATURE:
            if not self._signature_algorithm(target.target_family, target.parameter_set):
                return False, f"未检测到签名算法 {target.parameter_set}"
        elif template.test_type is ValidationTestType.ENCRYPTION:
            if not self._has_algorithm(target.target_family):
                return False, f"未检测到加密算法 {target.parameter_set}"
        elif template.test_type is ValidationTestType.KEM:
            if not self._has_kem(target.parameter_set):
                return False, f"未检测到 KEM 算法 {target.parameter_set}"
        elif (
            template.test_type is ValidationTestType.PROTOCOL_HANDSHAKE
            and request.network_target is None
        ):
            return False, "协议握手未提供用户授权目标，未执行任何网络操作"
        return True, ""

    def _has_algorithm(self, family: str) -> bool:
        token = {
            "sm2": "SM2",
            "rsa": "RSA",
            "ecdsa": "ECDSA",
            "ed25519": "ED25519",
        }.get(family.casefold(), family)
        return self._contains(self.capability.signature_algorithms, token)

    def _signature_algorithm(self, family: str, parameter_set: str) -> str | None:
        if family.casefold() == "ml-dsa":
            return (
                parameter_set
                if self._contains(self.capability.signature_algorithms, parameter_set)
                else None
            )
        if family.casefold() == "slh-dsa":
            return (
                parameter_set
                if self._contains(self.capability.signature_algorithms, parameter_set)
                else None
            )
        mapping = {
            "sm2": "SM2",
            "rsa": "RSA",
            "ecdsa": "ECDSA",
            "ed25519": "ED25519",
        }
        token = mapping.get(family.casefold())
        return (
            token if token and self._contains(self.capability.signature_algorithms, token) else None
        )

    def _has_kem(self, parameter_set: str) -> bool:
        return self._contains(self.capability.kem_algorithms, parameter_set)

    @staticmethod
    def _contains(values: tuple[str, ...], token: str) -> bool:
        folded = token.casefold()
        return any(value.casefold() == folded for value in values)

    # -- result helpers ---------------------------------------------------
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
            f"{request.template.template_id} 在 {self.capability.display_name} "
            f"{self.capability.version} 上通过 {sum(check.passed for check in checks)}"
            f"/{len(checks)} 项检查；输入版本 {request.input.input_revision}。"
        )
        if error:
            summary = (
                f"{request.template.template_id} 在 {self.capability.display_name} "
                f"{self.capability.version} 上失败：{error}"
            )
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
    def _check(
        check_id: str,
        description: str,
        passed: bool,
        observed: str,
    ) -> ValidationCheck:
        text = observed.strip() or ("通过" if passed else "未通过")
        return ValidationCheck(
            check_id=check_id,
            description=description[:200],
            passed=passed,
            observed=text[:1000],
        )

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
    ) -> ExecutedCommand:
        executed = self._runner.run(
            command,
            purpose=purpose,
            expect_failure=expect_failure,
            temp_dir=temp_dir,
        )
        commands.append(executed)
        return executed

    def _exe(self) -> str:
        if self.capability.executable is None:
            raise ValueError("available capability lacks an executable")
        return self.capability.executable

    # -- signature --------------------------------------------------------
    def _signature(self, request: AdapterRequest) -> AdapterOutcome:
        template = SIGNATURE_TEMPLATE
        family = request.target.target_family.casefold()
        parameter_set = request.target.parameter_set
        algorithm = self._signature_algorithm(family, parameter_set)
        if algorithm is None:  # guarded by preflight
            return self.unsupported(f"未检测到签名算法 {parameter_set}")

        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        with tempfile.TemporaryDirectory(prefix="cc-validation-") as tmp:
            root = Path(tmp)
            message = write_message(root, "message.bin", template.message)
            key = root / "private.pem"
            public = root / "public.pem"
            signature = root / "signature.bin"
            tampered_signature = root / "signature-tampered.bin"
            tampered_message = root / "message-tampered.bin"

            covered.append(self._case(template, 0, request))
            gen = self._run(
                self._keygen_argv(algorithm, family, key),
                purpose="生成签名密钥",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "key_generated",
                    "生成签名私钥和公钥",
                    gen.succeeded and key.exists() and key.stat().st_size > 0,
                    gen.record.stderr_summary or "私钥已生成",
                )
            )
            if not gen.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error=f"密钥生成命令失败（exit={gen.returncode}）",
                )
            pub = self._run(
                [self._exe(), "pkey", "-in", str(key), "-pubout", "-out", str(public)],
                purpose="导出签名公钥",
                commands=commands,
                temp_dir=tmp,
            )
            if not pub.succeeded or not public.exists():
                checks.append(
                    self._check(
                        "public_key_exported",
                        "导出公钥",
                        False,
                        pub.record.stderr_summary or "公钥未生成",
                    )
                )
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="公钥导出失败",
                )

            covered.append(self._case(template, 1, request))
            sign = self._run(
                self._sign_argv(family, key, message, signature),
                purpose="生成签名",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "signature_generated",
                    "生成签名",
                    sign.succeeded and signature.exists() and signature.stat().st_size > 0,
                    sign.record.stderr_summary or "签名文件已生成",
                )
            )
            if not sign.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error=f"签名命令失败（exit={sign.returncode}）",
                )

            covered.append(self._case(template, 2, request))
            verify = self._run(
                self._verify_argv(family, public, message, signature),
                purpose="验证原始消息与签名",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "verify_raw",
                    "原始消息验签成功",
                    verify.succeeded,
                    verify.combined_output or "verify exit=0",
                )
            )

            flip_first_byte(signature, tampered_signature)
            covered.append(self._case(template, 3, request))
            verify_tampered_sig = self._run(
                self._verify_argv(family, public, message, tampered_signature),
                purpose="验证被篡改签名应被拒绝",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
            )
            checks.append(
                self._check(
                    "tampered_signature_rejected",
                    "被篡改签名被拒绝",
                    verify_tampered_sig.record.outcome is CommandOutcome.EXPECTED_FAILURE,
                    verify_tampered_sig.combined_output or f"exit={verify_tampered_sig.returncode}",
                )
            )

            msg2 = bytearray(template.message)
            msg2[0] ^= 0x01
            tampered_message.write_bytes(bytes(msg2))
            covered.append(self._case(template, 4, request))
            verify_tampered_msg = self._run(
                self._verify_argv(family, public, tampered_message, signature),
                purpose="验证被篡改消息应被拒绝",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
            )
            checks.append(
                self._check(
                    "tampered_message_rejected",
                    "被篡改消息被拒绝",
                    verify_tampered_msg.record.outcome is CommandOutcome.EXPECTED_FAILURE,
                    verify_tampered_msg.combined_output or f"exit={verify_tampered_msg.returncode}",
                )
            )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=template.not_covered,
        )

    def _keygen_argv(self, algorithm: str, family: str, key: Path) -> list[str]:
        # ``genpkey`` names the key family, not the signature scheme; ECDSA
        # lives under EC with an explicit curve.
        key_algorithm = "EC" if family == "ecdsa" else algorithm
        argv = [self._exe(), "genpkey", "-algorithm", key_algorithm, "-out", str(key)]
        if family == "rsa":
            argv += ["-pkeyopt", "rsa_keygen_bits:2048"]
        elif family == "ecdsa":
            argv += ["-pkeyopt", "ec_paramgen_curve:P-256"]
        return argv

    def _sign_argv(
        self,
        family: str,
        key: Path,
        message: Path,
        signature: Path,
    ) -> list[str]:
        exe = self._exe()
        if family in {"ml-dsa", "slh-dsa", "ed25519"}:
            return [
                exe,
                "pkeyutl",
                "-sign",
                "-inkey",
                str(key),
                "-in",
                str(message),
                "-out",
                str(signature),
                "-rawin",
            ]
        if family == "sm2":
            return [
                exe,
                "pkeyutl",
                "-sign",
                "-inkey",
                str(key),
                "-in",
                str(message),
                "-out",
                str(signature),
                "-rawin",
                "-digest",
                "sm3",
            ]
        return [exe, "dgst", "-sha256", "-sign", str(key), "-out", str(signature), str(message)]

    def _verify_argv(
        self,
        family: str,
        public: Path,
        message: Path,
        signature: Path,
    ) -> list[str]:
        exe = self._exe()
        if family in {"ml-dsa", "slh-dsa", "ed25519"}:
            return [
                exe,
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(public),
                "-in",
                str(message),
                "-sigfile",
                str(signature),
                "-rawin",
            ]
        if family == "sm2":
            return [
                exe,
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(public),
                "-in",
                str(message),
                "-sigfile",
                str(signature),
                "-rawin",
                "-digest",
                "sm3",
            ]
        return [
            exe,
            "dgst",
            "-sha256",
            "-verify",
            str(public),
            "-signature",
            str(signature),
            str(message),
        ]

    # -- public-key encryption -------------------------------------------
    def _encryption(self, request: AdapterRequest) -> AdapterOutcome:
        template = ENCRYPTION_TEMPLATE
        family = request.target.target_family.casefold()
        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        with tempfile.TemporaryDirectory(prefix="cc-validation-") as tmp:
            root = Path(tmp)
            message = write_message(root, "message.bin", template.message)
            key = root / "private.pem"
            public = root / "public.pem"
            ciphertext = root / "ciphertext.bin"
            tampered = root / "ciphertext-tampered.bin"
            decrypted = root / "decrypted.bin"

            covered.append(self._case(template, 0, request))
            algorithm = "SM2" if family == "sm2" else "RSA"
            gen = self._run(
                self._keygen_argv(algorithm, family, key),
                purpose="生成加密密钥",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "key_generated",
                    "生成加密密钥",
                    gen.succeeded and key.exists(),
                    gen.record.stderr_summary or "私钥已生成",
                )
            )
            if not gen.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="加密密钥生成失败",
                )
            pub = self._run(
                [self._exe(), "pkey", "-in", str(key), "-pubout", "-out", str(public)],
                purpose="导出加密公钥",
                commands=commands,
                temp_dir=tmp,
            )
            if not pub.succeeded or not public.exists():
                checks.append(self._check("public_key_exported", "导出公钥", False, "公钥未生成"))
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="公钥导出失败",
                )

            covered.append(self._case(template, 1, request))
            encrypt = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-encrypt",
                    "-pubin",
                    "-inkey",
                    str(public),
                    "-in",
                    str(message),
                    "-out",
                    str(ciphertext),
                ],
                purpose="公钥加密",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "encrypted",
                    "公钥加密生成密文",
                    encrypt.succeeded and ciphertext.exists() and ciphertext.stat().st_size > 0,
                    encrypt.record.stderr_summary or "密文已生成",
                )
            )
            if not encrypt.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error=f"加密命令失败（exit={encrypt.returncode}）",
                )

            covered.append(self._case(template, 2, request))
            decrypt = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-decrypt",
                    "-inkey",
                    str(key),
                    "-in",
                    str(ciphertext),
                    "-out",
                    str(decrypted),
                ],
                purpose="私钥解密",
                commands=commands,
                temp_dir=tmp,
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
                    decrypt.record.stderr_summary or "解密结果与固定输入一致"
                    if recovered
                    else "解密结果与固定输入不一致",
                )
            )

            flip_first_byte(ciphertext, tampered)
            covered.append(self._case(template, 3, request))
            tamper_decrypt = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-decrypt",
                    "-inkey",
                    str(key),
                    "-in",
                    str(tampered),
                    "-out",
                    str(root / "tampered-plain.bin"),
                ],
                purpose="验证被篡改密文不应恢复原文",
                commands=commands,
                temp_dir=tmp,
                expect_failure=True,
            )
            tampered_output = root / "tampered-plain.bin"
            tamper_rejected = (
                tamper_decrypt.record.outcome is CommandOutcome.EXPECTED_FAILURE
                or not tampered_output.exists()
                or tampered_output.read_bytes() != template.message
            )
            checks.append(
                self._check(
                    "tampered_ciphertext_rejected",
                    "被篡改密文未恢复原文",
                    tamper_rejected,
                    tamper_decrypt.record.stderr_summary or f"exit={tamper_decrypt.returncode}",
                )
            )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=template.not_covered,
        )

    # -- KEM --------------------------------------------------------------
    def _kem(self, request: AdapterRequest) -> AdapterOutcome:
        template = KEM_TEMPLATE
        parameter_set = request.target.parameter_set
        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        with tempfile.TemporaryDirectory(prefix="cc-validation-") as tmp:
            root = Path(tmp)
            key = root / "private.pem"
            public = root / "public.pem"
            ciphertext = root / "ciphertext.bin"
            secret = root / "secret-a.bin"
            secret2 = root / "secret-b.bin"
            tampered = root / "ciphertext-tampered.bin"
            tampered_secret = root / "secret-tampered.bin"
            write_message(root, "context.bin", template.message)

            covered.append(self._case(template, 0, request))
            gen = self._run(
                [self._exe(), "genpkey", "-algorithm", parameter_set, "-out", str(key)],
                purpose="生成 KEM 密钥",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "key_generated",
                    "生成 KEM 密钥",
                    gen.succeeded and key.exists(),
                    gen.record.stderr_summary or "私钥已生成",
                )
            )
            if not gen.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="KEM 密钥生成失败",
                )
            pub = self._run(
                [self._exe(), "pkey", "-in", str(key), "-pubout", "-out", str(public)],
                purpose="导出 KEM 公钥",
                commands=commands,
                temp_dir=tmp,
            )
            if not pub.succeeded or not public.exists():
                checks.append(
                    self._check("public_key_exported", "导出 KEM 公钥", False, "公钥未生成")
                )
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="KEM 公钥导出失败",
                )

            covered.append(self._case(template, 1, request))
            encap = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-encap",
                    "-pubin",
                    "-inkey",
                    str(public),
                    "-out",
                    str(ciphertext),
                    "-secret",
                    str(secret),
                ],
                purpose="KEM 封装",
                commands=commands,
                temp_dir=tmp,
            )
            checks.append(
                self._check(
                    "encapsulated",
                    "封装生成共享秘密",
                    encap.succeeded and ciphertext.exists() and secret.exists(),
                    encap.record.stderr_summary or "密文与共享秘密已生成",
                )
            )
            if not encap.succeeded:
                return self._finish(
                    request,
                    checks=checks,
                    commands=commands,
                    covered_cases=covered,
                    error="KEM 封装失败",
                )

            covered.append(self._case(template, 2, request))
            decap = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-decap",
                    "-inkey",
                    str(key),
                    "-in",
                    str(ciphertext),
                    "-secret",
                    str(secret2),
                ],
                purpose="KEM 解封装",
                commands=commands,
                temp_dir=tmp,
            )
            matched = (
                decap.succeeded
                and secret.exists()
                and secret2.exists()
                and secret.read_bytes() == secret2.read_bytes()
            )
            checks.append(
                self._check(
                    "shared_secret_matches",
                    "解封装恢复相同共享秘密",
                    matched,
                    decap.record.stderr_summary or "共享秘密摘要一致"
                    if matched
                    else "共享秘密不一致",
                )
            )

            flip_first_byte(ciphertext, tampered)
            covered.append(self._case(template, 3, request))
            tamper_decap = self._run(
                [
                    self._exe(),
                    "pkeyutl",
                    "-decap",
                    "-inkey",
                    str(key),
                    "-in",
                    str(tampered),
                    "-secret",
                    str(tampered_secret),
                ],
                purpose="验证被篡改 KEM 密文",
                commands=commands,
                temp_dir=tmp,
            )
            tamper_rejected = not tamper_decap.succeeded or (
                not tampered_secret.exists() or secret.read_bytes() != tampered_secret.read_bytes()
            )
            checks.append(
                self._check(
                    "tampered_ciphertext_rejected",
                    "被篡改密文未恢复相同共享秘密",
                    tamper_rejected,
                    tamper_decap.record.stderr_summary or f"exit={tamper_decap.returncode}",
                )
            )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=template.not_covered,
        )

    # -- protocol handshake ----------------------------------------------
    def _handshake(self, request: AdapterRequest) -> AdapterOutcome:
        target = request.network_target
        if target is None:
            return self.unsupported("协议握手未提供用户授权目标")
        template = HANDSHAKE_TEMPLATE
        checks: list[ValidationCheck] = []
        commands: list[ExecutedCommand] = []
        covered: list[str] = []
        argv = [
            self._exe(),
            "s_client",
            "-connect",
            f"{target.host}:{target.port}",
            "-servername",
            target.server_name or target.host,
            "-brief",
            "-showcerts",
            "-no_ign_eof",
        ]
        covered.append(self._case(template, 0, request))
        handshake = self._runner.run(
            argv,
            purpose="用户授权目标的 TLS 握手",
            temp_dir=None,
            stdin_bytes=b"Q\n",
        )
        commands.append(handshake)
        output = handshake.combined_output
        protocol = re.search(r"(?:Protocol version|New,)\s*[: ]\s*(TLSv?[0-9.]+)", output)
        cipher = re.search(r"(?:Ciphersuite|Cipher is)\s*[:=]\s*([A-Za-z0-9_.-]+)", output)
        checks.append(
            self._check(
                "handshake_succeeded",
                "TCP 连接与 TLS 握手完成",
                handshake.succeeded,
                handshake.record.stderr_summary or f"exit={handshake.returncode}",
            )
        )
        if protocol:
            covered.append(self._case(template, 1, request))
        checks.append(
            self._check(
                "protocol_recorded",
                "记录协商协议版本",
                bool(protocol),
                f"Protocol version: {protocol.group(1)}" if protocol else "未发现协议版本",
            )
        )
        if cipher:
            covered.append(self._case(template, 2, request))
        checks.append(
            self._check(
                "cipher_recorded",
                "记录协商密码套件",
                bool(cipher),
                f"Ciphersuite: {cipher.group(1)}" if cipher else "未发现密码套件",
            )
        )
        limitations = (
            *template.not_covered,
            f"网络目标 {target.host}:{target.port} 由调用方明确授权；未扫描或发现其他目标。",
            "只记录本次握手，不证明目标强制 PQC、国密或混合 profile。",
        )
        return self._finish(
            request,
            checks=checks,
            commands=commands,
            covered_cases=covered,
            limitations=limitations,
        )
