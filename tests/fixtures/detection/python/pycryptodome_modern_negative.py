"""Negative fixtures for the modern PyCryptodome rules.

Nothing here may produce a finding: a name in a comment, a string, a local
attribute or a local function is not a qualified library call.
"""

from __future__ import annotations

from Crypto.Cipher import ChaCha20_Poly1305

NAMES = ["ChaCha20_Poly1305", "AES", "new"]
GUIDE = "ChaCha20_Poly1305.new(key=..., nonce=...)"
# ChaCha20_Poly1305.new(key=..., nonce=...) is a comment.


class LocalCipher:
    ChaCha20_Poly1305 = None

    def new(self, **kwargs: object) -> str:
        return GUIDE


def new(**kwargs: object) -> str:
    return GUIDE


def not_crypto() -> tuple[object, ...]:
    local = LocalCipher()
    return local.new(), local.ChaCha20_Poly1305, new(), NAMES
