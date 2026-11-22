"""Fixed functional-test templates for v0.9.

Templates own the input revision, expected checks and disclosure text. Adapters
own algorithm-specific commands. Keeping them separate makes "which cases did
this pass cover?" answerable without reading adapter code.
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptaloom.core.enums import UsageType
from cryptaloom.validation.models import ValidationScope, ValidationTestType

SIGNATURE_TEMPLATE_ID = "signature-roundtrip-v1"
ENCRYPTION_TEMPLATE_ID = "public-key-encryption-roundtrip-v1"
KEM_TEMPLATE_ID = "kem-roundtrip-v1"
HANDSHAKE_TEMPLATE_ID = "tls-handshake-v1"

SIGNATURE_MESSAGE = b"CryptaLoom validation signature input v1\n"
ENCRYPTION_MESSAGE = b"CryptaLoom validation encryption input v1\n"
KEM_MESSAGE = b"CryptaLoom validation kem context v1\n"

SIGNATURE_USAGES = frozenset(
    {
        UsageType.DIGITAL_SIGNATURE,
        UsageType.SIGNATURE_VERIFICATION,
        UsageType.CERTIFICATE,
    }
)
ENCRYPTION_USAGES = frozenset({UsageType.PUBLIC_KEY_ENCRYPTION, UsageType.PUBLIC_KEY_DECRYPTION})
KEM_USAGES = frozenset({UsageType.KEY_ENCAPSULATION, UsageType.KEY_EXCHANGE})

FAMILY_PARAMETER_SETS: dict[str, str] = {
    "ml-dsa": "ML-DSA-65",
    "ml-kem": "ML-KEM-768",
    "slh-dsa": "SLH-DSA-SHAKE-128s",
    "sm2": "SM2",
    "rsa": "RSA-2048",
    "ecdsa": "P-256",
    "ed25519": "ED25519",
}

SIGNATURE_FAMILIES = ("ml-dsa", "slh-dsa", "sm2", "ecdsa", "ed25519", "rsa")
ENCRYPTION_FAMILIES = ("sm2", "rsa")
KEM_FAMILIES = ("ml-kem",)


@dataclass(frozen=True, slots=True)
class FunctionalTestTemplate:
    template_id: str
    test_type: ValidationTestType
    input_revision: str
    message: bytes
    covered_cases: tuple[str, ...]
    not_covered: tuple[str, ...]
    candidate_families: tuple[str, ...]
    usages: frozenset[UsageType]

    def supports(self, family: str) -> bool:
        return family.casefold() in self.candidate_families

    def supports_usage(self, usage: UsageType) -> bool:
        return usage in self.usages

    def scope(self, family: str, parameter_set: str) -> ValidationScope:
        cases = tuple(
            case.format(family=family, parameter_set=parameter_set) for case in self.covered_cases
        )
        return ValidationScope(
            covered_cases=cases,
            not_covered=tuple(self.not_covered),
        )


SIGNATURE_TEMPLATE = FunctionalTestTemplate(
    template_id=SIGNATURE_TEMPLATE_ID,
    test_type=ValidationTestType.SIGNATURE,
    input_revision="signature-message-v1",
    message=SIGNATURE_MESSAGE,
    covered_cases=(
        "{family}/{parameter_set} 密钥生成",
        "{family}/{parameter_set} 签名生成",
        "{family}/{parameter_set} 原始消息验签成功",
        "{family}/{parameter_set} 被篡改签名被拒绝",
        "{family}/{parameter_set} 被篡改消息被拒绝",
    ),
    not_covered=(
        "证书链、应用协议中的密钥生命周期和信任锚未验证。",
        "侧信道、性能、随机源质量和大规模并发未验证。",
        "固定测试消息不代表所有编码、长度或填充模式。",
    ),
    candidate_families=SIGNATURE_FAMILIES,
    usages=SIGNATURE_USAGES,
)

ENCRYPTION_TEMPLATE = FunctionalTestTemplate(
    template_id=ENCRYPTION_TEMPLATE_ID,
    test_type=ValidationTestType.ENCRYPTION,
    input_revision="encryption-message-v1",
    message=ENCRYPTION_MESSAGE,
    covered_cases=(
        "{family}/{parameter_set} 密钥生成",
        "{family}/{parameter_set} 公钥加密",
        "{family}/{parameter_set} 私钥解密并恢复原文",
        "{family}/{parameter_set} 被篡改密文被拒绝",
    ),
    not_covered=(
        "填充预言、跨实现互操作和真实会话密钥流程未验证。",
        "消息长度、编码、压缩和业务层错误处理未覆盖。",
        "侧信道、性能和密钥轮换未验证。",
    ),
    candidate_families=ENCRYPTION_FAMILIES,
    usages=ENCRYPTION_USAGES,
)

KEM_TEMPLATE = FunctionalTestTemplate(
    template_id=KEM_TEMPLATE_ID,
    test_type=ValidationTestType.KEM,
    input_revision="kem-context-v1",
    message=KEM_MESSAGE,
    covered_cases=(
        "{family}/{parameter_set} 密钥生成",
        "{family}/{parameter_set} 封装产生共享秘密",
        "{family}/{parameter_set} 解封装恢复相同共享秘密",
        "{family}/{parameter_set} 被篡改密文不产生相同共享秘密",
    ),
    not_covered=(
        "混合密钥建立、KDF 接入和协议握手未验证。",
        "密钥生命周期、身份绑定、证书和互操作方支持未验证。",
        "侧信道、性能和随机源质量未验证。",
    ),
    candidate_families=KEM_FAMILIES,
    usages=KEM_USAGES,
)

HANDSHAKE_TEMPLATE = FunctionalTestTemplate(
    template_id=HANDSHAKE_TEMPLATE_ID,
    test_type=ValidationTestType.PROTOCOL_HANDSHAKE,
    input_revision="tls-handshake-v1",
    message=b"CryptaLoom validation handshake v1\n",
    covered_cases=(
        "用户授权目标的 TCP 连接与 TLS 握手",
        "记录协商协议版本",
        "记录协商密码套件",
    ),
    not_covered=(
        "证书信任链、主机名验证策略和应用数据未验证。",
        "只证明一次握手，不证明全量客户端/服务端互操作。",
        "不证明目标部署了 PQC 或国密 hybrid profile，除非输出明确显示。",
    ),
    candidate_families=(),
    usages=frozenset({UsageType.PROTOCOL}),
)


def template_for(
    *,
    task_kind: str,
    usage: UsageType,
    candidate_families: tuple[str, ...],
) -> FunctionalTestTemplate | None:
    """Select a template for a plan task, or ``None`` when none applies."""

    if task_kind == "protocol_proof":
        return HANDSHAKE_TEMPLATE
    if task_kind != "candidate_review":
        return None
    families = tuple(family.casefold() for family in candidate_families)
    if usage in SIGNATURE_USAGES:
        if "ml-dsa" in families:
            return SIGNATURE_TEMPLATE
        if "slh-dsa" in families:
            return SIGNATURE_TEMPLATE
        for family in ("sm2", "ecdsa", "ed25519", "rsa"):
            if family in families:
                return SIGNATURE_TEMPLATE
        return None
    if usage in ENCRYPTION_USAGES:
        if "ml-kem" in families:
            return KEM_TEMPLATE
        for family in ("sm2", "rsa"):
            if family in families:
                return ENCRYPTION_TEMPLATE
        return None
    if usage in KEM_USAGES:
        return KEM_TEMPLATE if "ml-kem" in families else None
    return None


def target_family(
    *,
    template: FunctionalTestTemplate,
    candidate_families: tuple[str, ...],
) -> str | None:
    for family in template.candidate_families:
        if family in {item.casefold() for item in candidate_families}:
            return family
    return None
