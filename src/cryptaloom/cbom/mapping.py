"""Pure mapping tables from the CryptaLoom vocabulary to CycloneDX 1.7 CBOM.

Every table here is a *loss-aware* translation: a value is only emitted when it
has a faithful standard counterpart. Anything the standard cannot express is
left to ``properties`` by the adapter (see ``docs/architecture/cbom-mapping.md``
and ADR-0018); nothing is guessed.
"""

from __future__ import annotations

#: CycloneDX spec version this adapter targets (ADR-0018).
SPEC_VERSION = "1.7"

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
}

#: Internal registry family for the symmetric primitive refinement. Mirrors
#: ``crypto.algorithms.yaml``; a unit test guards the two against drift.
_INTERNAL_FAMILY: dict[str, str] = {
    "aes": "block_cipher",
    "sm4": "block_cipher",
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
        return None
    if algorithm_id == "rsa":
        padding = str(parameters.get("padding", "")).lower()
        if usage in _RSA_SIGNATURE_USAGES:
            return "RSASSA-PSS" if padding == "pss" else "RSASSA-PKCS1"
        if usage in _RSA_ENCRYPTION_USAGES:
            return "RSAES-OAEP" if padding == "oaep" else "RSAES-PKCS1"
        return None
    if algorithm_id.startswith("sha3-"):
        return "SHA-3"
    return _ALGORITHM_FAMILY.get(algorithm_id)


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
