"""Boundary fixtures for the modern PyCryptodome rules.

An import alias resolves to the qualified name; a dynamic attribute lookup and
a same-named local parameter do not.
"""

from __future__ import annotations

from Crypto.Cipher import ChaCha20_Poly1305 as Poly1305


def alias_still_resolves() -> object:
    return Poly1305.new(key=b"0" * 32, nonce=b"0" * 12)


def parameter_shadows_the_module(Poly1305: object) -> object:
    return Poly1305.new()


def dynamic_lookup() -> object:
    return getattr(Poly1305, "new")
