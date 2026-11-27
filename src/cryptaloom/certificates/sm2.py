"""Minimal, evidence-only SM2/X.509 parser used by the Guomi certificate checks.

The parser reads DER structure and known extensions. It does not verify SM2
signatures, revocation or hostnames; those are explicitly outside its scope.
It accepts PEM bundles and a single DER certificate.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import ValidationError

from cryptaloom.certificates.models import CertificateChain, CertificateLink, CertificateRecord
from cryptaloom.core.ids import stable_id

_PEM_RE = re.compile(
    r"-----BEGIN (?:TRUSTED )?CERTIFICATE-----\s+([A-Za-z0-9+/=_\-\s]+?)"
    r"-----END (?:TRUSTED )?CERTIFICATE-----",
    re.DOTALL,
)

_OID_NAMES = {
    "1.2.840.10045.2.1": "id-ecPublicKey",
    "1.2.156.10197.1.301": "sm2p256v1",
    "1.2.840.113549.1.1.1": "rsaEncryption",
    "1.2.840.113549.1.1.10": "RSASSA-PSS",
    "1.2.840.113549.1.1.11": "sha256WithRSAEncryption",
    "1.2.840.113549.1.1.5": "sha1WithRSAEncryption",
    "1.2.840.10045.4.3.2": "ecdsa-with-SHA256",
    "1.2.840.10045.4.3.3": "ecdsa-with-SHA384",
    "1.2.840.10045.4.3.4": "ecdsa-with-SHA512",
    "1.2.840.10045.4.1": "ecdsa-with-SHA1",
    "1.2.156.10197.1.501": "SM3withSM2",
    "1.2.156.10197.1.401": "SM3",
    "1.3.101.112": "Ed25519",
    "1.3.101.110": "X25519",
    "2.5.29.19": "basicConstraints",
    "2.5.29.15": "keyUsage",
    "2.5.29.17": "subjectAltName",
}

_NAME_OIDS = {
    "2.5.4.3": "CN",
    "2.5.4.6": "C",
    "2.5.4.7": "L",
    "2.5.4.8": "ST",
    "2.5.4.10": "O",
    "2.5.4.11": "OU",
    "2.5.4.5": "serialNumber",
    "2.5.4.9": "street",
    "2.5.4.17": "postalCode",
    "1.2.840.113549.1.9.1": "emailAddress",
    "0.9.2342.19200300.100.1.25": "DC",
}


class CertificateParseError(ValueError):
    """The input is not a parseable X.509 certificate."""


@dataclass(frozen=True, slots=True)
class _Tlv:
    tag: int
    value: bytes
    start: int
    end: int
    raw: bytes


class _Reader:
    __slots__ = ("data", "pos")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def peek_tag(self) -> int | None:
        return self.data[self.pos] if self.pos < len(self.data) else None

    def read(self, expected: int | None = None) -> _Tlv:
        if self.pos >= len(self.data):
            raise CertificateParseError("unexpected end of DER data")
        start = self.pos
        tag = self.data[self.pos]
        self.pos += 1
        if tag & 0x1F == 0x1F:
            raise CertificateParseError("high-tag-number DER form is not supported")
        if self.pos >= len(self.data):
            raise CertificateParseError("missing DER length")
        first = self.data[self.pos]
        self.pos += 1
        if first == 0x80:
            raise CertificateParseError("indefinite DER length is not supported")
        if first & 0x80:
            count = first & 0x7F
            if count == 0 or count > 4 or self.pos + count > len(self.data):
                raise CertificateParseError("invalid DER length")
            length = 0
            for _ in range(count):
                length = (length << 8) | self.data[self.pos]
                self.pos += 1
        else:
            length = first
        if self.pos + length > len(self.data):
            raise CertificateParseError("DER value exceeds its container")
        value_start = self.pos
        self.pos += length
        if expected is not None and tag != expected:
            raise CertificateParseError(f"expected DER tag 0x{expected:02x}, got 0x{tag:02x}")
        return _Tlv(
            tag,
            self.data[value_start : value_start + length],
            start,
            self.pos,
            self.data[start : self.pos],
        )

    def children(self, expected: int | None = None) -> list[_Tlv]:
        parent = self.read(expected)
        return _Reader(parent.value).read_all()

    def read_all(self, expected: int | None = None) -> list[_Tlv]:
        items: list[_Tlv] = []
        while self.remaining():
            items.append(self.read(expected))
        return items


def _oid_to_str(value: bytes) -> str:
    if not value:
        raise CertificateParseError("empty object identifier")
    # The first subidentifier is a normal base-128 integer and may span
    # multiple bytes when the second arc is large (for example 2.999). Decode
    # all subidentifiers first, then split the first one into the two arcs.
    subidentifiers: list[int] = []
    current = 0
    pending = False
    for byte in value:
        current = (current << 7) | (byte & 0x7F)
        pending = True
        if not byte & 0x80:
            subidentifiers.append(current)
            current = 0
            pending = False
    if pending:
        raise CertificateParseError("truncated object identifier")
    first = subidentifiers[0]
    if first < 40:
        arcs = [0, first]
    elif first < 80:
        arcs = [1, first - 40]
    else:
        arcs = [2, first - 80]
    arcs.extend(subidentifiers[1:])
    return ".".join(str(arc) for arc in arcs)


def _decode_string(tag: int, value: bytes) -> str:
    try:
        if tag == 0x0C:
            return value.decode("utf-8")
        if tag in {0x13, 0x16}:
            return value.decode("ascii")
        if tag == 0x14:
            return value.decode("latin-1")
        if tag == 0x1E:
            return value.decode("utf-16-be")
        if tag == 0x1C:
            return value.decode("utf-32-be")
    except UnicodeDecodeError as exc:
        raise CertificateParseError(f"invalid directory string: {exc}") from exc
    return f"hex:{value.hex()}"


def _name(tlv: _Tlv) -> tuple[str, str]:
    if tlv.tag != 0x30:
        raise CertificateParseError("Name must be a SEQUENCE")
    display: list[str] = []
    keys: list[str] = []
    for rdn in _Reader(tlv.value).read_all():
        if rdn.tag != 0x31:
            raise CertificateParseError("RelativeDistinguishedName must be a SET")
        for atv in _Reader(rdn.value).read_all():
            if atv.tag != 0x30:
                raise CertificateParseError("AttributeTypeAndValue must be a SEQUENCE")
            parts = _Reader(atv.value).read_all()
            if len(parts) < 2 or parts[0].tag != 0x06:
                raise CertificateParseError("invalid AttributeTypeAndValue")
            oid = _oid_to_str(parts[0].value)
            label = _NAME_OIDS.get(oid, oid)
            text = _decode_string(parts[1].tag, parts[1].value)
            display.append(f"{label}={text}")
            keys.append(f"{oid}={text.casefold().strip()}")
    # RDN order is preserved for display, but canonical chain matching sorts
    # the attribute/value tokens to avoid false negatives from harmless order.
    return ", ".join(display), "\x1f".join(sorted(keys))


def _parse_time(tlv: _Tlv) -> datetime:
    try:
        text = tlv.value.decode("ascii")
    except UnicodeDecodeError as exc:
        raise CertificateParseError("certificate time is not ASCII") from exc
    if tlv.tag == 0x17:  # UTCTime, YYMMDDHHMMSSZ
        if len(text) != 13 or not text.endswith("Z"):
            raise CertificateParseError(f"unsupported UTCTime {text!r}")
        try:
            year = int(text[:2])
        except ValueError as exc:
            raise CertificateParseError(f"invalid certificate time {text!r}") from exc
        year += 2000 if year < 50 else 1900
        rest = text[2:]
    elif tlv.tag == 0x18:  # GeneralizedTime, YYYYMMDDHHMMSSZ
        if len(text) < 15 or not text.endswith("Z"):
            raise CertificateParseError(f"unsupported GeneralizedTime {text!r}")
        try:
            year = int(text[:4])
        except ValueError as exc:
            raise CertificateParseError(f"invalid certificate time {text!r}") from exc
        rest = text[4:]
        if len(rest) != 11:
            raise CertificateParseError(f"unsupported GeneralizedTime {text!r}")
    else:
        raise CertificateParseError("validity entry is not UTCTime/GeneralizedTime")
    try:
        month, day, hour, minute, second = (int(rest[i : i + 2]) for i in range(0, 10, 2))
        return datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError as exc:
        raise CertificateParseError(f"invalid certificate time {text!r}: {exc}") from exc


def _int_value(tlv: _Tlv) -> int:
    if tlv.tag != 0x02 or not tlv.value:
        raise CertificateParseError("INTEGER expected")
    return int.from_bytes(tlv.value, "big", signed=False)


def _algorithm(tlv: _Tlv) -> tuple[str, str]:
    if tlv.tag != 0x30:
        raise CertificateParseError("AlgorithmIdentifier must be a SEQUENCE")
    parts = _Reader(tlv.value).read_all()
    if not parts or parts[0].tag != 0x06:
        raise CertificateParseError("AlgorithmIdentifier has no algorithm OID")
    oid = _oid_to_str(parts[0].value)
    return oid, _OID_NAMES.get(oid, oid)


def _extension_value(ext: _Tlv) -> tuple[str, bool, bytes]:
    parts = _Reader(ext.value).read_all()
    if not parts or parts[0].tag != 0x06:
        raise CertificateParseError("extension has no OID")
    oid = _oid_to_str(parts[0].value)
    critical = False
    index = 1
    if index < len(parts) and parts[index].tag == 0x01:
        critical = parts[index].value != b"\x00"
        index += 1
    if index >= len(parts) or parts[index].tag != 0x04:
        raise CertificateParseError("extension has no OCTET STRING value")
    return oid, critical, parts[index].value


def _parse_basic_constraints(value: bytes) -> tuple[bool, int | None]:
    parts = _Reader(value).children(0x30)
    ca = False
    path_len: int | None = None
    if parts and parts[0].tag == 0x01:
        ca = parts[0].value != b"\x00"
        parts = parts[1:]
    if parts:
        if parts[0].tag != 0x02:
            raise CertificateParseError("basicConstraints pathLen is not INTEGER")
        path_len = _int_value(parts[0])
    return ca, path_len


def _parse_key_usage(value: bytes) -> tuple[str, ...]:
    tlv = _Reader(value).read(0x03)
    if not tlv.value or tlv.value[0] & 0x80:
        raise CertificateParseError("invalid keyUsage BIT STRING")
    bits = tlv.value[1:]
    names = (
        "digitalSignature",
        "nonRepudiation",
        "keyEncipherment",
        "dataEncipherment",
        "keyAgreement",
        "keyCertSign",
        "cRLSign",
        "encipherOnly",
        "decipherOnly",
    )
    result: list[str] = []
    for index, name in enumerate(names):
        if index // 8 < len(bits) and bits[index // 8] & (0x80 >> (index % 8)):
            result.append(name)
    return tuple(result)


def _parse_san(value: bytes) -> tuple[str, ...]:
    items = _Reader(value).children(0x30)
    result: list[str] = []
    for item in items:
        if item.tag in {0x82, 0x81, 0x86}:
            result.append(item.value.decode("ascii", errors="replace"))
        elif item.tag == 0x87:
            if len(item.value) == 4:
                result.append(".".join(str(part) for part in item.value))
            elif len(item.value) == 16:
                result.append(":".join(item.value[i : i + 2].hex() for i in range(0, 16, 2)))
            else:
                result.append(f"ip:{item.value.hex()}")
        else:
            result.append(f"general-name-tag:{item.tag}")
    return tuple(result)


def _decode_der(data: bytes, source: str) -> CertificateRecord:
    data_reader = _Reader(data)
    root = data_reader.read(0x30)
    if data_reader.remaining():
        raise CertificateParseError("trailing bytes after certificate")
    cert_parts = _Reader(root.value).read_all()
    if len(cert_parts) != 3 or cert_parts[1].tag != 0x30 or cert_parts[2].tag != 0x03:
        raise CertificateParseError("Certificate must contain tbs, algorithm and signature")
    tbs = cert_parts[0]
    if tbs.tag != 0x30:
        raise CertificateParseError("TBSCertificate must be a SEQUENCE")
    items = _Reader(tbs.value).read_all()
    index = 0
    version = 1
    if items and items[0].tag == 0xA0:
        version_reader = _Reader(items[0].value)
        ver = version_reader.read(0x02)
        if version_reader.remaining():
            raise CertificateParseError("version explicit value has trailing data")
        version = _int_value(ver) + 1
        if version not in {1, 2, 3}:
            raise CertificateParseError(f"unsupported certificate version {version}")
        index = 1
    required = index + 6
    if len(items) < required:
        raise CertificateParseError("TBSCertificate is missing required fields")
    serial = items[index]
    if serial.tag != 0x02:
        raise CertificateParseError("serialNumber must be INTEGER")
    serial_hex = serial.value.hex().upper() or "00"
    index += 1
    inner_sig_oid, _inner_sig_name = _algorithm(items[index])
    index += 1
    issuer = items[index]
    issuer_display, issuer_key = _name(issuer)
    index += 1
    validity = items[index]
    validity_parts = _Reader(validity.value).read_all()
    if validity.tag != 0x30 or len(validity_parts) != 2:
        raise CertificateParseError("validity must contain two times")
    not_before = _parse_time(validity_parts[0])
    not_after = _parse_time(validity_parts[1])
    if not_after < not_before:
        raise CertificateParseError("certificate notAfter is earlier than notBefore")
    index += 1
    subject = items[index]
    subject_display, subject_key = _name(subject)
    index += 1
    spki = items[index]
    if spki.tag != 0x30:
        raise CertificateParseError("SubjectPublicKeyInfo must be a SEQUENCE")
    spki_parts = _Reader(spki.value).read_all()
    if len(spki_parts) != 2 or spki_parts[0].tag != 0x30 or spki_parts[1].tag != 0x03:
        raise CertificateParseError("invalid SubjectPublicKeyInfo")
    public_oid, public_name = _algorithm(spki_parts[0])
    alg_parts = _Reader(spki_parts[0].value).read_all()
    curve_oid = None
    curve_name = None
    if len(alg_parts) > 1 and alg_parts[1].tag == 0x06:
        curve_oid = _oid_to_str(alg_parts[1].value)
        curve_name = _OID_NAMES.get(curve_oid, curve_oid)
    if public_oid == "1.2.156.10197.1.301":
        curve_oid = curve_oid or public_oid
        curve_name = "sm2p256v1"
    is_sm2 = public_oid == "1.2.156.10197.1.301" or curve_oid == "1.2.156.10197.1.301"
    index += 1
    extensions: list[_Tlv] = []
    for extra in items[index:]:
        if extra.tag == 0xA3:
            extensions = _Reader(extra.value).children(0x30)
    is_ca: bool | None = None
    key_usage: tuple[str, ...] = ()
    sans: tuple[str, ...] = ()
    warnings: list[str] = []
    for ext in extensions:
        oid, critical, value = _extension_value(ext)
        try:
            if oid == "2.5.29.19":
                is_ca, _ = _parse_basic_constraints(value)
            elif oid == "2.5.29.15":
                key_usage = _parse_key_usage(value)
            elif oid == "2.5.29.17":
                sans = _parse_san(value)
            elif critical:
                warnings.append(f"未解释关键扩展 {oid}")
        except CertificateParseError as exc:
            warnings.append(f"扩展 {oid} 解析失败: {exc}")
    outer_sig_oid, outer_sig_name = _algorithm(cert_parts[1])
    if outer_sig_oid != inner_sig_oid:
        warnings.append(f"内外签名算法不一致: outer={outer_sig_oid}, inner={inner_sig_oid}")
    der_sha = "sha256:" + hashlib.sha256(data).hexdigest()
    return CertificateRecord(
        certificate_id=der_sha,
        source=source,
        der_sha256=der_sha,
        der_length=len(data),
        version=version,
        serial_number=serial_hex,
        signature_algorithm_oid=outer_sig_oid,
        signature_algorithm_name=outer_sig_name,
        issuer=issuer_display,
        issuer_key=issuer_key,
        subject=subject_display,
        subject_key=subject_key,
        not_before=not_before,
        not_after=not_after,
        public_key_algorithm_oid=public_oid,
        public_key_algorithm_name=public_name,
        curve_oid=curve_oid,
        curve_name=curve_name,
        is_sm2=is_sm2,
        is_ca=is_ca,
        key_usage=key_usage,
        subject_alt_names=sans,
        self_issued=subject_key == issuer_key,
        parse_warnings=tuple(warnings),
    )


def parse_certificates(
    data: bytes, *, source: str
) -> tuple[tuple[CertificateRecord, ...], tuple[str, ...]]:
    """Parse PEM blocks or one DER certificate.

    Returns records plus non-fatal/fatal input errors. A malformed block does not
    hide the blocks that did parse, which is important for a chain bundle.
    """
    stripped = data.strip()
    pem_blocks = _PEM_RE.findall(data.decode("ascii", errors="ignore"))
    payloads: list[tuple[str, bytes]] = []
    errors: list[str] = []
    if pem_blocks:
        for index, block in enumerate(pem_blocks, start=1):
            try:
                payloads.append(
                    (
                        f"{source}#pem-{index}",
                        base64.b64decode("".join(block.split()), validate=True),
                    )
                )
            except (ValueError, binascii.Error) as exc:
                errors.append(f"{source} PEM block {index}: {exc}")
    elif stripped:
        payloads.append((source, stripped))
    records: list[CertificateRecord] = []
    seen: set[str] = set()
    for label, payload in payloads:
        try:
            record = _decode_der(payload, label)
        except CertificateParseError as exc:
            errors.append(f"{label}: {exc}")
            continue
        except ValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            detail = f"{location}: {first['msg']}" if location else str(first["msg"])
            errors.append(f"{label}: invalid certificate fields ({detail})")
            continue
        if record.der_sha256 not in seen:
            records.append(record)
            seen.add(record.der_sha256)
    if not records and not errors:
        errors.append(f"{source}: 未找到 PEM 或 DER 证书")
    return tuple(records), tuple(errors)


def build_chain(records: tuple[CertificateRecord, ...]) -> CertificateChain:
    if not records:
        raise ValueError("cannot build a chain from zero certificates")
    by_subject: dict[str, list[CertificateRecord]] = {}
    for record in records:
        by_subject.setdefault(record.subject_key, []).append(record)
    links: list[CertificateLink] = []
    errors: list[str] = []
    for child in records:
        if child.self_issued:
            links.append(
                CertificateLink(
                    child_certificate_id=child.certificate_id,
                    issuer=child.issuer,
                    subject=child.subject,
                    linkage="self_issued",
                )
            )
            continue
        parents = by_subject.get(child.issuer_key, [])
        if len(parents) == 1:
            links.append(
                CertificateLink(
                    child_certificate_id=child.certificate_id,
                    parent_certificate_id=parents[0].certificate_id,
                    issuer=child.issuer,
                    subject=child.subject,
                    linkage="matched_by_name",
                )
            )
        elif len(parents) > 1:
            links.append(
                CertificateLink(
                    child_certificate_id=child.certificate_id,
                    issuer=child.issuer,
                    subject=child.subject,
                    linkage="duplicate_subject",
                )
            )
            errors.append(f"{child.certificate_id}: issuer 名称在链中不唯一")
        else:
            links.append(
                CertificateLink(
                    child_certificate_id=child.certificate_id,
                    issuer=child.issuer,
                    subject=child.subject,
                    linkage="issuer_not_in_chain",
                )
            )
            errors.append(f"{child.certificate_id}: issuer 不在提供的证书集合中")
    complete = not errors
    root_self_issued = any(record.self_issued for record in records) if complete else None
    return CertificateChain(
        chain_id=stable_id("gmcert", *sorted(record.certificate_id for record in records)),
        certificate_ids=tuple(record.certificate_id for record in records),
        links=tuple(links),
        linkage_complete=complete,
        root_self_issued=root_self_issued,
        errors=tuple(errors),
    )
