"""Negative fixtures for the pyca/cryptography pack.

The suite asserts this file yields zero findings. Note the docstring: it names
``padding.PSS`` and ``HKDF`` without an import, and a docstring is a string
literal, not code.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes

GUIDE = "padding.OAEP(mgf=...) is configured by the caller"
NAMES = ["PSS", "OAEP", "PKCS1v15", "HKDF", "Cipher"]
# padding.PSS(mgf=..., salt_length=32) in a comment is still a comment.

PSS = "not a padding object"


class LocalPadding:
    """Attributes and methods that reuse library names are not library calls."""

    PSS = None

    def OAEP(self) -> str:
        return GUIDE


def sha256(data: bytes) -> bytes:
    """A local helper that happens to share a digest name."""
    return data


def not_crypto() -> tuple[object, ...]:
    return PSS, LocalPadding().OAEP(), LocalPadding().PSS, sha256(b"data"), NAMES
