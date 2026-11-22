"""Negative fixtures for the modern pyca/cryptography rules.

Nothing here may produce a finding. Each mention is a comment, a string, a
local function or a same-named attribute - never a qualified cryptography call.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519

NAMES = ["AESGCM", "ChaCha20Poly1305", "Ed25519PrivateKey", "X25519PrivateKey", "SHA384"]
GUIDE = "AESGCM(key).encrypt(nonce, data, None)"
# ed25519.Ed25519PrivateKey.generate() is a comment.
# x25519.X25519PrivateKey.generate() is a comment.


class LocalCrypto:
    """Attributes with library names are still not library calls."""

    AESGCM = None
    ChaCha20Poly1305 = None

    def generate(self) -> str:
        return GUIDE


def SHA384(data: bytes) -> bytes:
    return data


def not_crypto() -> tuple[object, ...]:
    local = LocalCrypto()
    return local.generate(), local.AESGCM, local.ChaCha20Poly1305, SHA384(b"data"), NAMES
