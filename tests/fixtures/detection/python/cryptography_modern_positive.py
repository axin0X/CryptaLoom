"""Positive fixtures for the modern pyca/cryptography APIs.

Every symbol added by the v0.3 hardening rules appears here as a real call:
AEAD ciphers, Ed25519/X25519 key construction and SHA-384. Skeleton code only;
no key material is real.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305


def aead_ciphers() -> tuple[object, object]:
    return AESGCM(b"0" * 32), ChaCha20Poly1305(b"0" * 32)


def modern_signature_keys() -> tuple[object, object]:
    private = ed25519.Ed25519PrivateKey.generate()
    public = ed25519.Ed25519PublicKey.from_public_bytes(b"0" * 32)
    return private, public


def modern_exchange_keys() -> tuple[object, object]:
    private = x25519.X25519PrivateKey.generate()
    public = x25519.X25519PublicKey.from_public_bytes(b"0" * 32)
    return private, public


def modern_digest() -> hashes.SHA384:
    return hashes.SHA384()
