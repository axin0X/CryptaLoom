"""Negative semantic fixture: names and unknown receivers are not evidence."""

from __future__ import annotations

from typing import Any


def sign(data: bytes) -> bytes:  # noqa: ARG001
    """A local function named sign is not a cryptographic API."""
    return b"local"


def unknown_receiver(private_key: Any, data: bytes, signature: bytes) -> None:
    # The parameter type is unknown; a bare method name must never be matched.
    private_key.sign(data)
    private_key.decrypt(data)
    private_key.exchange(data)

    note = "private_key.sign(data, padding.PSS(), hashes.SHA256())"
    _ = note


RSA_SIGN_COMMENT = "rsa.generate_private_key(...).sign(...)"
