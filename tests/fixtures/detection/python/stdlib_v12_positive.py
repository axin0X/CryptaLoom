"""Positive fixtures for the v1.2 stdlib additions (SHA-224/SHA-3 variants,
dynamic hashlib dispatch). Synthetic, Apache-2.0; never executed.
"""

import hashlib


def digests(payload: bytes) -> None:
    hashlib.sha224(payload)
    hashlib.sha3_384(payload)
    hashlib.sha3_512(payload)


def dynamic(name: str, payload: bytes) -> bytes:
    factory = getattr(hashlib, name)
    return factory(payload)