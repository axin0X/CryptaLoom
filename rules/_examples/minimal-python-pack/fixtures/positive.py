"""Positive fixture: one real sha256 constructor call."""

import hashlib


def digest_demo(payload: bytes) -> bytes:
    return hashlib.sha256(payload).digest()
