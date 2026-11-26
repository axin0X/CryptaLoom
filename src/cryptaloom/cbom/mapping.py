"""Pure mapping tables from the CryptaLoom vocabulary to CycloneDX 1.7 CBOM.

Every table here is a *loss-aware* translation: a value is only emitted when it
has a faithful standard counterpart. Anything the standard cannot express is
left to ``properties`` by the adapter (see ``docs/architecture/cbom-mapping.md``
and ADR-0018); nothing is guessed.
"""

from __future__ import annotations

from typing import Literal

#: CycloneDX spec version this adapter targets (ADR-0018).
SPEC_VERSION = "1.7"

#: Internal ids that name a *generic* key family, not a standard scheme. When
#: usage and parameters do not disambiguate ECDSA/ECDH or RSAES/RSASSA, the
#: family is intentionally omitted and reported as an ambiguity, not as an
#: unknown mapping gap.
_AMBIGUOUS_FAMILY_IDS = frozenset({"ec", "rsa"})

FamilyStatus = Literal["mapped", "ambiguous", "unmapped", "not_applicable"]

#: Official algorithm families (cryptography-defs.schema.json, tag 1.7.2) that
#: internal algorithm ids map to. Ids absent from this table are *not* emitted
#: as ``algorithmFamily``; the internal id stays in ``cryptaloom:algorithm_id``.
_ALGORITHM_FAMILY: dict[str, str] = {
    "aes": "AES",
    "ecdh": "ECDH",
    "x25519": "ECDH",
    "hkdf": "HKDF",
    "md5": "MD5",
    "pbkdf2": "PBKDF2",
    "sha1": "SHA-1",
    "sha256": "SHA-2",
    "sha384": "SHA-2",
    "sha512": "SHA-2",
    "sm2": "SM2",
    "sm3": "SM3",
    "sm3-hmac": "HMAC",
    "sm4": "SM4",
    "sm9": "SM9",
    "zuc": "ZUC",
    "zuc256": "ZUC",
    "blake2b": "BLAKE2",
    "blake2s": "BLAKE2",
    "chacha20": "ChaCha20",
    "ed25519": "EdDSA",
    # v1.2 quality hardening: ids the evaluator already produced or that real
    # projects use frequently. Families verified against cryptography-defs
    # (tag 1.7.2). fernet/concatkdf have no faithful single family -> omitted.
    "sha224": "SHA-2",
    "shake128": "SHA-3",
    "shake256": "SHA-3",
    "scrypt": "scrypt",
    "3des": "3DES",
    "camellia": "CAMELLIA",
    "aria": "ARIA",
    "des": "DES",
    "poly1305": "Poly1305",
    "ed448": "EdDSA",
    "x448": "ECDH",
    "dsa": "DSA",
    "dh": "FFDH",
    "kbkdf": "SP800-108",
    "hmac-sha1": "HMAC",
    "hmac-sha256": "HMAC",
    "hmac-sha384": "HMAC",
    "hmac-sha512": "HMAC",
    "hmac-md5": "HMAC",
}

#: Families that need the usage axis to disambiguate (ec / rsa).
_ECDSA_USAGES = frozenset({"digital_signature", "signature_verification"})
_RSA_SIGNATURE_USAGES = _ECDSA_USAGES
_RSA_ENCRYPTION_USAGES = frozenset({"public_key_encryption", "public_key_decryption"})

#: Internal curve names -> official ellipticCurve identifiers (246-entry enum).
_CURVE: dict[str, str] = {
    "p-256": "nist/P-256",
    "secp256r1": "nist/P-256",
    "prime256v1": "nist/P-256",
    "p-384": "nist/P-384",
    "secp384r1": "nist/P-384",
    "p-521": "nist/P-521",
    "secp521r1": "nist/P-521",
    "secp256k1": "secg/secp256k1",
    "sm2": "oscaa/SM2",
    "sm2p256v1": "oscaa/SM2",
    "curve25519": "other/Curve25519",
    "x25519": "other/Curve25519",
    "ed25519": "other/Ed25519",
    "curve448": "other/Curve448",
    "x448": "other/Curve448",
    "ed448": "other/Ed448",
}

#: Internal registry family for the symmetric primitive refinement. Mirrors
#: ``crypto.algorithms.yaml``; a unit test guards the two against drift.
_INTERNAL_FAMILY: dict[str, str] = {
    "aes": "block_cipher",
    "sm4": "block_cipher",
    "3des": "block_cipher",
    "camellia": "block_cipher",
    "aria": "block_cipher",
    "des": "block_cipher",
    "chacha20": "stream_cipher",
    "zuc": "stream_cipher",
    "zuc256": "stream_cipher",
}


def internal_family(algorithm_id: str) -> str | None:
    return _INTERNAL_FAMILY.get(algorithm_id)


#: Standard mode enum (lowercase).
_MODES = frozenset({"cbc", "ecb", "ccm", "gcm", "cfb", "ofb", "ctr"})

#: Standard padding enum.
_PADDINGS = frozenset({"pkcs5", "pkcs7", "pkcs1v15", "oaep", "raw"})

#: usage_type -> primitive. Symmetric usages are refined by the internal family.
_USAGE_PRIMITIVE: dict[str, str] = {
    "digital_signature": "signature",
    "signature_verification": "signature",
    "public_key_encryption": "pke",
    "public_key_decryption": "pke",
    "key_exchange": "key-agree",
    "key_encapsulation": "kem",
    "key_generation": "other",
    "aead": "ae",
    "message_digest": "hash",
    "mac": "mac",
    "kdf": "kdf",
    "random": "drbg",
    "certificate": "unknown",
    "protocol": "unknown",
    "unknown": "unknown",
}

#: operation -> cryptoFunctions (standard enum). Operations with no faithful
#: function counterpart map to ``other``; unresolved ones to ``unknown``.
_OPERATION_FUNCTIONS: dict[str, tuple[str, ...]] = {
    "sign": ("sign",),
    "verify": ("verify",),
    "encrypt": ("encrypt",),
    "decrypt": ("decrypt",),
    "hash": ("digest",),
    "mac": ("tag",),
    "kdf": ("keyderive",),
    "random": ("generate",),
    "key_exchange": ("other",),
    "key_encapsulation": ("other",),
    "key_generation": ("keygen",),
    "configuration": ("other",),
    "certificate": ("unknown",),
    "protocol": ("unknown",),
    "unknown": ("unknown",),
}

#: Manifest ecosystem -> purl type. Unknown ecosystems omit the purl.
_PURL_TYPE: dict[str, str] = {"pypi": "pypi", "npm": "npm", "conan": "conan"}


def algorithm_family(algorithm_id: str, usage: str, parameters: dict[str, object]) -> str | None:
    """Official ``algorithmFamily`` or ``None`` when no faithful match exists."""
    if algorithm_id == "ec":
        if usage in _ECDSA_USAGES:
            return "ECDSA"
        if usage == "key_exchange":
            return "ECDH"
        # JCA Signature.getInstance("SHA256withECDSA") yields an ``ec`` asset
        # with a digest but no sign/verify call yet. ECDH never carries a
        # digest, so this context is unambiguously ECDSA.
        if parameters.get("digest"):
            return "ECDSA"
        return None
    if algorithm_id == "rsa":
        padding = str(parameters.get("padding", "")).lower()
        if usage in _RSA_SIGNATURE_USAGES:
            return "RSASSA-PSS" if padding == "pss" else "RSASSA-PKCS1"
        if usage in _RSA_ENCRYPTION_USAGES:
            if padding == "oaep":
                return "RSAES-OAEP"
            if padding == "pkcs1v15":
                return "RSAES-PKCS1"
            # Usage alone proves public-key encryption/decryption, not whether
            # OAEP or PKCS#1 v1.5 was selected. Legacy rows may have lost the
            # padding parameter; do not default them to PKCS#1.
            return None
        # Scheme-bearing parameters can disambiguate a configuration asset
        # before init/sign/decrypt evidence exists. ``mode`` is a Cipher
        # context (RSAES); ``digest`` without mode is a Signature context
        # (RSASSA). A bare RSA/EC key stays None instead of being guessed.
        if padding == "oaep":
            return "RSAES-OAEP"
        if padding == "pss":
            return "RSASSA-PSS"
        if parameters.get("mode") and padding == "pkcs1v15":
            return "RSAES-PKCS1"
        if parameters.get("digest"):
            return "RSASSA-PKCS1"
        return None
    if algorithm_id.startswith("sha3-"):
        return "SHA-3"
    if algorithm_id.startswith("hmac-"):
        # HMAC construction with any underlying digest; the digest itself stays
        # in cryptaloom:algorithm_id and the parameters.
        return "HMAC"
    return _ALGORITHM_FAMILY.get(algorithm_id)


def algorithm_family_status(
    algorithm_id: str, usage: str, parameters: dict[str, object]
) -> FamilyStatus:
    """Classify why ``algorithmFamily`` is present or omitted.

    ``ambiguous`` is a deliberate omission: ``ec``/``rsa`` name a key family,
    not a standard signature/encryption scheme, and the evidence does not
    identify one. It must not be reported as an unknown mapping gap.
    """
    if algorithm_family(algorithm_id, usage, parameters) is not None:
        return "mapped"
    if algorithm_id in {"unknown", "not_applicable"}:
        return "not_applicable"
    if algorithm_id in _AMBIGUOUS_FAMILY_IDS:
        return "ambiguous"
    return "unmapped"


def primitive(usage: str, internal_family: str | None) -> str:
    """Standard ``primitive``; symmetric usages refine by internal family."""
    if usage in {"symmetric_encryption", "symmetric_decryption"}:
        if internal_family == "block_cipher":
            return "block-cipher"
        if internal_family == "stream_cipher":
            return "stream-cipher"
        return "other"
    return _USAGE_PRIMITIVE.get(usage, "unknown")


def crypto_functions(operation: str) -> list[str]:
    return list(_OPERATION_FUNCTIONS.get(operation, ("unknown",)))


def normalise_mode(value: object) -> tuple[str | None, str | None]:
    """Return ``(standard_mode, raw_value)``.

    ``standard_mode`` is ``None`` when absent, a known enum member, or ``other``
    for a recognised-but-nonstandard mode (raw value kept for properties).
    """
    if value is None or value == "":
        return None, None
    text = str(value).lower()
    if text in _MODES:
        return text, None
    return "other", str(value)


def normalise_padding(value: object) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).lower()
    if text in _PADDINGS:
        return text
    return "other"


def elliptic_curve(value: object) -> tuple[str | None, str | None]:
    """Return ``(official_curve, raw_value)``; raw kept when unmapped."""
    if value is None or value == "":
        return None, None
    text = str(value)
    official = _CURVE.get(text.lower())
    if official is not None:
        return official, None
    return None, text


def parameter_set_identifier(algorithm_id: str, parameters: dict[str, object]) -> str | None:
    """Only unambiguous instantiations (AES-128-GCM); never a guess."""
    if algorithm_id != "aes":
        return None
    key_size = parameters.get("key_size")
    mode = parameters.get("mode")
    if isinstance(key_size, int) and key_size in {128, 192, 256} and mode:
        mode_text = str(mode).upper()
        if mode_text.lower() in _MODES:
            return f"AES-{key_size}-{mode_text}"
    return None


def purl(ecosystem: str | None, name: str, version: str | None) -> str | None:
    if not ecosystem or ecosystem not in _PURL_TYPE:
        return None
    if not version or version in {"unknown", "unspecified"}:
        return None
    from urllib.parse import quote

    return f"pkg:{_PURL_TYPE[ecosystem]}/{quote(name, safe='@/')}@{quote(version, safe='')}"
