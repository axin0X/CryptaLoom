"""Negative fixtures for the PyCryptodome pack.

The docstring below contains an import statement. It is a string, not an
import, so ``AES.new`` later in this file must not resolve to the Crypto
package even though the text appears on an earlier line.
"""

from __future__ import annotations

GUIDE = "from Crypto.Cipher import AES, then AES.new(key, AES.MODE_GCM)"
NAMES = ["Crypto.Hash.MD5.new", "Crypto.Protocol.KDF.PBKDF2", "RSA.generate"]

AES = "not the module"


def new(key: bytes) -> bytes:
    """A local ``new`` helper: the bare name is not a Crypto call."""
    return key


def generate(size: int) -> int:
    return size


def not_crypto() -> tuple[object, ...]:
    return AES, new(b"key"), generate(3072), GUIDE, NAMES
