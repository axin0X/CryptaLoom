"""Minimal public CBOM demo: AES-GCM authenticated encryption (Apache-2.0)."""

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def seal(key: bytes, nonce: bytes, plaintext: bytes) -> bytes:
    return AESGCM(key).encrypt(nonce, plaintext, None)
