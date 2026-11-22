"""Tests for the evidence-only SM2/X.509 parser and chain linkage."""

from __future__ import annotations

import base64
import random
from datetime import UTC, datetime

import pytest

from cryptaloom.certificates import (
    CertificateParseError,
    CertificateRecord,
    build_chain,
    parse_certificates,
)
from cryptaloom.certificates.sm2 import _oid_to_str


def _der_len(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(value)) + value


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _set(*items: bytes) -> bytes:
    return _tlv(0x31, b"".join(items))


def _int(number: int) -> bytes:
    raw = number.to_bytes(max(1, (number.bit_length() + 7) // 8), "big")
    return _tlv(0x02, raw)


def _oid(dotted: str) -> bytes:
    arcs = [int(part) for part in dotted.split(".")]
    first = 40 * arcs[0] + arcs[1] if arcs[0] < 2 else 80 + arcs[1]
    end = [first]
    for arc in arcs[2:]:
        chunks = [arc & 0x7F]
        arc >>= 7
        while arc:
            chunks.append(0x80 | (arc & 0x7F))
            arc >>= 7
        end.extend(reversed(chunks))
    return _tlv(0x06, bytes(end))


def _utf8(text: str) -> bytes:
    return _tlv(0x0C, text.encode("utf-8"))


def _ia5(text: str) -> bytes:
    return _tlv(0x16, text.encode("ascii"))


def _time(moment: datetime, tag: int = 0x18) -> bytes:
    if tag == 0x17:
        return _tlv(tag, moment.strftime("%y%m%d%H%M%SZ").encode("ascii"))
    return _tlv(tag, moment.strftime("%Y%m%d%H%M%SZ").encode("ascii"))


def _dn(common_name: str) -> bytes:
    return _seq(_set(_seq(_oid("2.5.4.3"), _utf8(common_name))))


def _bit_string(value: bytes, unused: int = 0) -> bytes:
    return _tlv(0x03, bytes([unused]) + value)


def _octets(value: bytes) -> bytes:
    return _tlv(0x04, value)


def _bool(value: bool) -> bytes:
    return _tlv(0x01, b"\xff" if value else b"\x00")


def _extension(oid: str, value: bytes, *, critical: bool = False) -> bytes:
    return _seq(_oid(oid), *((_bool(True),) if critical else ()), _octets(value))


def _spki(key_marker: bytes = b"\x01\x02") -> bytes:
    return _seq(
        _seq(_oid("1.2.156.10197.1.301"), _oid("1.2.156.10197.1.301")),
        _bit_string(key_marker),
    )


def _cert(
    *,
    subject: str,
    issuer: str,
    serial: int = 7,
    ca: bool | None = None,
    san: tuple[str, ...] = (),
    key_usage: bytes | None = None,
    sig_oid: str = "1.2.156.10197.1.501",
    version: int = 2,
    utc_time: bool = False,
) -> bytes:
    extensions: list[bytes] = []
    if ca is not None:
        extensions.append(_extension("2.5.29.19", _seq(_bool(ca)), critical=True))
    if key_usage is not None:
        extensions.append(_extension("2.5.29.15", _bit_string(key_usage, 2), critical=True))
    if san:
        extensions.append(
            _extension("2.5.29.17", _seq(*[_tlv(0x82, name.encode("ascii")) for name in san]))
        )
    tbs_items = [
        _tlv(0xA0, _int(version)),
        _int(serial),
        _seq(_oid(sig_oid), _oid("1.2.156.10197.1.401")),
        _dn(issuer),
        _seq(
            _time(datetime(2026, 1, 1, tzinfo=UTC), 0x17 if utc_time else 0x18),
            _time(datetime(2031, 1, 1, tzinfo=UTC), 0x17 if utc_time else 0x18),
        ),
        _dn(subject),
        _spki(),
    ]
    if extensions:
        tbs_items.append(_tlv(0xA3, _seq(*extensions)))
    return _seq(
        _seq(*tbs_items), _seq(_oid(sig_oid), _oid("1.2.156.10197.1.401")), _bit_string(b"\x00\x01")
    )


def _pem(der: bytes) -> str:
    payload = base64.b64encode(der).decode("ascii")
    return f"-----BEGIN CERTIFICATE-----\n{payload}\n-----END CERTIFICATE-----\n"


@pytest.mark.parametrize(
    ("encoded", "expected"),
    [
        (b"\x2a", "1.2"),
        (b"\x55", "2.5"),
        (b"\x88\x37", "2.999"),
        (b"\x88\x37\x03", "2.999.3"),
        (b"\x2a\x86\x48\x86\xf7\x0d", "1.2.840.113549"),
    ],
)
def test_oid_decoder_handles_multibyte_first_subidentifier(encoded: bytes, expected: str) -> None:
    assert _oid_to_str(encoded) == expected


def test_oid_decoder_rejects_truncated_subidentifier() -> None:
    with pytest.raises(CertificateParseError, match="truncated object identifier"):
        _oid_to_str(b"\x88")


def test_parse_sm2_certificate_extracts_structure() -> None:
    der = _cert(
        subject="leaf.example",
        issuer="root.example",
        ca=False,
        san=("leaf.example", "leaf@example.com"),
    )
    records, errors = parse_certificates(der, source="leaf.der")
    assert not errors
    assert len(records) == 1
    record = records[0]
    assert record.subject == "CN=leaf.example"
    assert record.issuer == "CN=root.example"
    assert record.is_sm2 is True
    assert record.curve_name == "sm2p256v1"
    assert record.signature_algorithm_name == "SM3withSM2"
    assert record.is_ca is False
    assert record.subject_alt_names == ("leaf.example", "leaf@example.com")
    assert record.version == 3
    assert record.self_issued is False


def test_parse_key_usage_and_self_issued_root() -> None:
    der = _cert(subject="root", issuer="root", ca=True, key_usage=bytes([0x84]))
    record = parse_certificates(der, source="root.der")[0][0]
    assert record.is_ca is True
    assert record.self_issued is True
    assert record.key_usage == ("digitalSignature", "keyCertSign")


def test_pem_bundle_builds_complete_name_linked_chain() -> None:
    root = _cert(subject="root", issuer="root", ca=True)
    leaf = _cert(subject="leaf", issuer="root", ca=False)
    payload = _pem(root) + _pem(leaf)
    records, errors = parse_certificates(payload.encode("ascii"), source="bundle.pem")
    assert not errors
    assert len(records) == 2
    chain = build_chain(records)
    assert chain.linkage_complete is True
    assert chain.root_self_issued is True
    assert {link.linkage for link in chain.links} == {"self_issued", "matched_by_name"}
    assert "仅依据 DER 结构" in chain.evidence_scope


def test_leaf_only_chain_is_incomplete_and_unknown() -> None:
    leaf = _cert(subject="leaf", issuer="root", ca=False)
    record = parse_certificates(leaf, source="leaf.der")[0][0]
    chain = build_chain((record,))
    assert chain.linkage_complete is False
    assert chain.root_self_issued is None
    assert chain.links[0].linkage == "issuer_not_in_chain"
    assert "issuer" in chain.errors[0]


def test_duplicate_subject_linkage_is_ambiguous() -> None:
    root_a = _cert(subject="root", issuer="root", serial=1, ca=True)
    root_b = _cert(subject="root", issuer="root", serial=2, ca=True)
    leaf = _cert(subject="leaf", issuer="root", serial=3, ca=False)
    records, _ = parse_certificates((root_a + root_b + leaf), source="bundle.der")
    # A concatenated DER bundle is intentionally not supported as one file.
    assert records == ()
    records, errors = parse_certificates(
        (_pem(root_a) + _pem(root_b) + _pem(leaf)).encode("ascii"), source="bundle.pem"
    )
    assert not errors
    chain = build_chain(records)
    assert chain.linkage_complete is False
    duplicate = next(
        link for link in chain.links if link.child_certificate_id == records[2].certificate_id
    )
    assert duplicate.linkage == "duplicate_subject"
    assert duplicate.parent_certificate_id is None


def test_malformed_pem_block_does_not_hide_valid_block() -> None:
    good = _pem(_cert(subject="leaf", issuer="root"))
    broken = "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----\n"
    records, errors = parse_certificates((broken + good).encode("ascii"), source="mixed.pem")
    assert len(records) == 1
    assert any("PEM block" in error for error in errors)


def test_trailing_der_bytes_are_reported_not_silently_ignored() -> None:
    records, errors = parse_certificates(
        _cert(subject="leaf", issuer="root") + b"\x00", source="bad.der"
    )
    assert records == ()
    assert any("trailing bytes" in error for error in errors)


def test_certificate_id_must_match_der_digest() -> None:
    record = parse_certificates(_cert(subject="leaf", issuer="root"), source="leaf.der")[0][0]
    with pytest.raises(ValueError, match="certificate id"):
        CertificateRecord(
            **{
                **record.model_dump(),
                "certificate_id": "sha256:00",
            }
        )


def test_generalized_time_dates_are_aware() -> None:
    record = parse_certificates(_cert(subject="leaf", issuer="root"), source="leaf.der")[0][0]
    assert record.not_before.tzinfo is not None
    assert record.not_after > record.not_before


def test_non_ascii_certificate_time_is_reported_not_raised() -> None:
    der = bytearray(_cert(subject="leaf", issuer="root"))
    offset = bytes(der).index(b"20260101000000Z")
    der[offset + 9] = 0xFF
    records, errors = parse_certificates(bytes(der), source="bad-time.der")
    assert records == ()
    assert any("not ASCII" in error for error in errors)


def test_non_numeric_certificate_year_is_reported_not_raised() -> None:
    der = bytearray(_cert(subject="leaf", issuer="root"))
    offset = bytes(der).index(b"20260101000000Z")
    der[offset] = ord("X")
    records, errors = parse_certificates(bytes(der), source="bad-year.der")
    assert records == ()
    assert any("invalid certificate time" in error for error in errors)


def test_reversed_validity_is_a_parse_error_not_a_pydantic_leak() -> None:
    der = _cert(subject="leaf", issuer="root")
    der = der.replace(b"20310101000000Z", b"20200101000000Z", 1)
    records, errors = parse_certificates(der, source="reversed.der")
    assert records == ()
    assert any("notAfter" in error for error in errors)


def test_overlong_certificate_field_is_reported_not_raised() -> None:
    der = _cert(subject="x" * 501, issuer="root")
    records, errors = parse_certificates(der, source="long-name.der")
    assert records == ()
    assert any("invalid certificate fields" in error for error in errors)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"\x30",
        b"\x30\x80",
        b"\x30\x85\x00\x00\x00\x00\x01",
        b"\x30\x82\x01",
        b"\x30\x03\x02\x01",
        b"\x1f\x00",
        b"\x31\x00",
    ],
)
def test_malformed_der_container_headers_are_reported(payload: bytes) -> None:
    records, errors = parse_certificates(payload, source="bad-header.der")
    assert records == ()
    assert errors


def test_trusted_pem_marker_and_utc_time_are_supported() -> None:
    pem = _pem(_cert(subject="leaf", issuer="root", utc_time=True))
    trusted = pem.replace("BEGIN CERTIFICATE", "BEGIN TRUSTED CERTIFICATE").replace(
        "END CERTIFICATE", "END TRUSTED CERTIFICATE"
    )
    records, errors = parse_certificates(trusted.encode("ascii"), source="trusted.pem")
    assert not errors
    assert len(records) == 1
    assert records[0].not_before.year == 2026
    assert records[0].not_after.year == 2031


def test_pem_text_without_a_block_is_reported() -> None:
    records, errors = parse_certificates(b"not a certificate", source="plain.txt")
    assert records == ()
    assert errors
    empty_records, empty_errors = parse_certificates(b"", source="empty.txt")
    assert empty_records == ()
    assert any("未找到" in error for error in empty_errors)


def test_unsupported_certificate_version_is_reported() -> None:
    records, errors = parse_certificates(
        _cert(subject="leaf", issuer="root", version=3), source="v4.der"
    )
    assert records == ()
    assert any("unsupported certificate version" in error for error in errors)


def test_impossible_calendar_date_is_reported() -> None:
    der = bytearray(_cert(subject="leaf", issuer="root"))
    offset = bytes(der).index(b"20260101000000Z")
    der[offset + 4 : offset + 6] = b"02"
    der[offset + 6 : offset + 8] = b"30"
    records, errors = parse_certificates(bytes(der), source="impossible-date.der")
    assert records == ()
    assert any("invalid certificate time" in error for error in errors)


def test_deterministic_der_mutations_do_not_escape_the_public_error_contract() -> None:
    base = _cert(subject="leaf", issuer="root", ca=False, san=("leaf.example",))
    rng = random.Random(20261121)  # noqa: S311 - deterministic mutation test, not crypto
    for index in range(2_000):
        data = bytearray(base)
        mode = rng.randrange(4)
        if mode == 0:
            for _ in range(rng.randint(1, 3)):
                data[rng.randrange(len(data))] = rng.randrange(256)
        elif mode == 1:
            position = rng.randrange(len(data))
            del data[position : position + rng.randint(1, 6)]
        elif mode == 2:
            position = rng.randrange(len(data))
            data[position:position] = bytes([rng.randrange(256)]) * rng.randint(1, 4)
        else:
            del data[rng.randrange(len(data) + 1) :]
        try:
            records, errors = parse_certificates(bytes(data), source=f"fuzz-{index}.der")
        except Exception as exc:  # pragma: no cover - failure path is the assertion
            raise AssertionError(f"uncaught {type(exc).__name__}: {exc}") from exc
        assert isinstance(records, tuple)
        assert isinstance(errors, tuple)
