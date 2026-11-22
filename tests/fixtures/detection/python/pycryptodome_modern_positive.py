"""Positive fixtures for modern PyCryptodome APIs.

ChaCha20-Poly1305 is the modern AEAD construction the v0.3 hardening adds.
Skeleton code only; no key material is real.
"""

from __future__ import annotations

from Crypto.Cipher import ChaCha20_Poly1305


def aead_cipher() -> object:
    return ChaCha20_Poly1305.new(key=b"0" * 32, nonce=b"0" * 12)
