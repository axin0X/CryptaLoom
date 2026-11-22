"""Benchmark sample: Python boundary cases (synthetic, Apache-2.0).

Covers alias imports, dynamic dispatch, name shadowing and text mentions.
"""

import hashlib
from hashlib import sha256 as digest_fn


def aliased_digest(payload: bytes) -> bytes:
    return digest_fn(payload).digest()


def dynamic_digest(name: str, payload: bytes) -> bytes:
    # boundary: the algorithm is chosen at runtime; a static tool may only
    # report hashlib.new-style dispatch if it can see the constructor.
    factory = getattr(hashlib, name)
    return factory(payload).digest()


def named_digest(payload: bytes) -> bytes:
    return hashlib.new("sha256", payload).digest()


def md5(value):  # local shadow: NOT hashlib.md5
    return value


def shadow_call(value):
    return md5(value)


def config_example() -> dict:
    # negative: algorithm names as configuration strings, no crypto call
    return {"digest": "sha256", "cipher": "AES-256-GCM"}
