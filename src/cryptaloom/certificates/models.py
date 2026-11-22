"""Evidence-only models for certificate structure and chain linkage.

These models deliberately do not carry a trust or compliance verdict. They
describe exactly what a DER/PEM parser could observe; signature verification,
revocation and hostname matching are separate capabilities.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from cryptaloom.core.models import AwareDatetime, DomainModel, ShortText

#: Paths and diagnostic errors are not ordinary display strings. A Windows or
#: workspace path can legitimately exceed the 200-character ``ShortText``
#: budget, and a retained error must never itself make the evidence summary
#: fail validation.
CertificateText = Annotated[str, Field(min_length=1)]


class CertificateRecord(DomainModel):
    certificate_id: ShortText
    source: CertificateText
    der_sha256: ShortText
    der_length: int = Field(gt=0)
    version: int = Field(ge=1, le=3)
    serial_number: ShortText
    signature_algorithm_oid: ShortText
    signature_algorithm_name: ShortText
    issuer: ShortText
    issuer_key: ShortText
    subject: ShortText
    subject_key: ShortText
    not_before: AwareDatetime
    not_after: AwareDatetime
    public_key_algorithm_oid: ShortText
    public_key_algorithm_name: ShortText
    curve_oid: ShortText | None = None
    curve_name: ShortText | None = None
    is_sm2: bool = False
    is_ca: bool | None = None
    key_usage: tuple[ShortText, ...] = ()
    subject_alt_names: tuple[ShortText, ...] = ()
    self_issued: bool = False
    parse_warnings: tuple[ShortText, ...] = ()

    @model_validator(mode="after")
    def _check_validity_and_identity(self) -> Self:
        if self.not_after < self.not_before:
            raise ValueError("certificate notAfter must not be earlier than notBefore")
        expected = f"sha256:{self.der_sha256.removeprefix('sha256:')}"
        if not self.der_sha256.startswith("sha256:"):
            raise ValueError("certificate der_sha256 must use the sha256: prefix")
        if self.certificate_id != expected:
            raise ValueError("certificate id does not match its DER digest")
        if self.is_sm2 and self.curve_name != "sm2p256v1":
            raise ValueError("an SM2 certificate must carry curve sm2p256v1")
        return self


class CertificateLink(DomainModel):
    child_certificate_id: ShortText
    parent_certificate_id: ShortText | None = None
    issuer: ShortText
    subject: ShortText
    linkage: Literal[
        "matched_by_name",
        "self_issued",
        "issuer_not_in_chain",
        "duplicate_subject",
        "unknown",
    ]


class CertificateChain(DomainModel):
    chain_id: ShortText
    certificate_ids: tuple[ShortText, ...]
    links: tuple[CertificateLink, ...]
    linkage_complete: bool
    root_self_issued: bool | None = None
    errors: tuple[ShortText, ...] = ()
    evidence_scope: ShortText = (
        "仅依据 DER 结构与 issuer/subject 名称比较；未验证 SM2 签名、信任锚、吊销状态、"
        "主机名或证书策略，不能作为合规或信任结论。"
    )

    @model_validator(mode="after")
    def _check_ids(self) -> Self:
        if len(set(self.certificate_ids)) != len(self.certificate_ids):
            raise ValueError("certificate chain must not repeat a certificate")
        return self


class CertificateFileReport(DomainModel):
    path: CertificateText
    certificate_ids: tuple[ShortText, ...] = ()
    errors: tuple[CertificateText, ...] = ()


class CertificateSummary(DomainModel):
    status: Literal["not_requested", "completed", "partial"]
    requested_paths: tuple[CertificateText, ...] = ()
    files: tuple[CertificateFileReport, ...] = ()
    certificates: tuple[CertificateRecord, ...] = ()
    chains: tuple[CertificateChain, ...] = ()
    errors: tuple[CertificateText, ...] = ()
    limitation: ShortText

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        parsed = [item for item in self.files if item.certificate_ids]
        if self.status == "not_requested":
            if self.requested_paths or self.files or self.certificates or self.chains:
                raise ValueError("not_requested certificate summary must stay empty")
        elif self.status == "completed" and (self.errors or not parsed):
            raise ValueError("completed certificate summary requires parsed files and no errors")
        elif self.status == "partial" and not (self.errors or self.chains):
            raise ValueError(
                "partial certificate summary must retain errors or an incomplete chain"
            )
        return self
