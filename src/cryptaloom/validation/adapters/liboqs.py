"""Optional liboqs (``liboqs-python``) KEM adapter.

The adapter runs in process. Raw keys and shared secrets are never persisted;
only pass/fail observations and digests leave the adapter.
"""

from __future__ import annotations

from typing import Any

from cryptaloom.core.enums import ValidationStatus
from cryptaloom.validation.adapters.base import (
    AdapterOutcome,
    AdapterRequest,
    ValidationAdapter,
)
from cryptaloom.validation.adapters.runner import digest_bytes, digest_text
from cryptaloom.validation.models import (
    ToolCapability,
    ValidationAdapterId,
    ValidationCheck,
    ValidationTestType,
)
from cryptaloom.validation.templates import KEM_TEMPLATE, FunctionalTestTemplate


class LiboqsAdapter(ValidationAdapter):
    adapter_id = ValidationAdapterId.LIBOQS

    def __init__(
        self,
        capability: ToolCapability,
        *,
        oqs_module: Any | None = None,
    ) -> None:
        if capability.adapter_id is not self.adapter_id:
            raise ValueError("capability adapter does not match adapter class")
        self.capability = capability
        self._oqs = oqs_module

    def run(self, request: AdapterRequest) -> AdapterOutcome:
        if self.capability.status.value != "available":
            return self.unsupported(f"liboqs 不可用：{self.capability.status.value}")
        if request.template.test_type is not ValidationTestType.KEM:
            return self.unsupported("liboqs 适配器只覆盖 KEM 用例")
        if request.target.target_family.casefold() != "ml-kem":
            return self.unsupported("liboqs 适配器只覆盖 ML-KEM 候选")
        if not self._contains(request.target.parameter_set):
            return self.unsupported(f"liboqs 未提供 KEM 机制 {request.target.parameter_set}")
        oqs = self._oqs
        if oqs is None:
            try:
                import oqs as imported_oqs  # type: ignore[import-not-found]
            except Exception as exc:  # pragma: no cover - environment dependent
                return self.unsupported(f"无法导入 liboqs-python：{exc}")
            oqs = imported_oqs
        try:
            return self._run_kem(oqs, request)
        except Exception as exc:
            return self._failure(request, f"liboqs 执行异常：{exc}")

    def _run_kem(self, oqs: Any, request: AdapterRequest) -> AdapterOutcome:
        template = KEM_TEMPLATE
        checks: list[ValidationCheck] = []
        covered: list[str] = []
        algorithm = request.target.parameter_set

        covered.append(self._case(template, 0, request))
        kem = oqs.KeyEncapsulation(algorithm)
        public_key = kem.generate_keypair()
        checks.append(
            self._check(
                "key_generated",
                "生成 ML-KEM 密钥",
                bool(public_key),
                "公钥已生成",
            )
        )
        if not public_key:
            kem.free()
            return self._finish(
                request,
                checks=checks,
                covered_cases=covered,
                error="liboqs 未返回公钥",
            )

        covered.append(self._case(template, 1, request))
        ciphertext, secret = kem.encap_secret(public_key)
        checks.append(
            self._check(
                "encapsulated",
                "封装生成共享秘密",
                bool(ciphertext) and bool(secret),
                "密文与共享秘密已生成",
            )
        )
        covered.append(self._case(template, 2, request))
        secret2 = kem.decap_secret(ciphertext)
        matched = secret == secret2
        checks.append(
            self._check(
                "shared_secret_matches",
                "解封装恢复相同共享秘密",
                matched,
                f"共享秘密摘要 {digest_bytes(secret)} 一致" if matched else "共享秘密摘要不一致",
            )
        )

        covered.append(self._case(template, 3, request))
        tampered = bytearray(ciphertext)
        tampered[0] ^= 0x01
        tamper_matched = False
        tamper_detail = "篡改密文未恢复相同共享秘密"
        try:
            tampered_secret = kem.decap_secret(bytes(tampered))
            tamper_matched = tampered_secret == secret
            if tamper_matched:
                tamper_detail = "篡改密文仍恢复相同共享秘密"
        except Exception as exc:
            tamper_detail = f"篡改密文被库拒绝：{exc}"
        checks.append(
            self._check(
                "tampered_ciphertext_rejected",
                "被篡改密文未恢复相同共享秘密",
                not tamper_matched,
                tamper_detail,
            )
        )
        payload = "\n".join(
            (
                f"public_key={digest_bytes(public_key)}",
                f"ciphertext={digest_bytes(ciphertext)}",
                f"shared_secret={digest_bytes(secret)}",
            )
        )
        kem.free()
        return self._finish(
            request,
            checks=checks,
            covered_cases=covered,
            log_payload=payload,
        )

    def _contains(self, algorithm: str) -> bool:
        folded = algorithm.casefold()
        return any(item.casefold() == folded for item in self.capability.kem_algorithms)

    def _finish(
        self,
        request: AdapterRequest,
        *,
        checks: list[ValidationCheck],
        covered_cases: list[str],
        error: str | None = None,
        log_payload: str = "",
    ) -> AdapterOutcome:
        passed = bool(checks) and all(check.passed for check in checks) and error is None
        status = ValidationStatus.PASSED if passed else ValidationStatus.FAILED
        summary = (
            f"{request.template.template_id} 在 liboqs {self.capability.version} 上通过 "
            f"{sum(check.passed for check in checks)}/{len(checks)} 项检查；"
            f"输入版本 {request.input.input_revision}。"
        )
        if error:
            summary = f"{request.template.template_id} 在 liboqs 上失败：{error}"
        return AdapterOutcome(
            adapter_id=self.adapter_id,
            status=status,
            capability=self.capability,
            checks=tuple(checks),
            result_summary=summary[:1000],
            error=None if error is None else error[:1000],
            limitations=KEM_TEMPLATE.not_covered,
            log_digest=digest_text(log_payload or summary),
            covered_cases=tuple(covered_cases),
        )

    def _failure(self, request: AdapterRequest, message: str) -> AdapterOutcome:
        return self._finish(
            request,
            checks=[
                self._check("adapter_execution", "liboqs 执行", False, message),
            ],
            covered_cases=[],
            error=message,
        )

    @staticmethod
    def _check(check_id: str, description: str, passed: bool, observed: str) -> ValidationCheck:
        return ValidationCheck(
            check_id=check_id,
            description=description[:200],
            passed=passed,
            observed=(observed.strip() or ("通过" if passed else "未通过"))[:1000],
        )

    def _case(self, template: FunctionalTestTemplate, index: int, request: AdapterRequest) -> str:
        return template.covered_cases[index].format(
            family=request.target.target_family,
            parameter_set=request.target.parameter_set,
        )
