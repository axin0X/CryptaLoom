"""Benchmark held-out sample: import forms and dispatch (synthetic, Apache-2.0)."""

import hashlib
import hashlib as hl
from hmac import new as mac_new


def module_alias_digest(payload: bytes) -> bytes:
    return hl.sha384(payload).digest()


def imported_mac(key: bytes, message: bytes) -> bytes:
    return mac_new(key, message, "sha256").digest()


def late_import_digest(payload: bytes) -> bytes:
    import hashlib

    return hashlib.sha256(payload).digest()


def dispatch(algorithm: str, payload: bytes) -> bytes:
    # boundary: algorithm name arrives from configuration at runtime
    return hashlib.new(algorithm, payload).digest()


def helper(value):
    return value


def looks_like_crypto(value):
    # negative: local helper, no crypto library involved
    return helper(value)
