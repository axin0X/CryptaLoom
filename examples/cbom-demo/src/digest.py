"""Minimal public CBOM demo: a message digest call (Apache-2.0, self-authored)."""

import hashlib


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
