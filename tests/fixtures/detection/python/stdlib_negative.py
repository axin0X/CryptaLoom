"""Negative fixtures for the Python standard library pack.

Nothing in this file may produce a finding. Each block is a different way to
mention a crypto API without calling it, and the suite asserts the file yields
zero findings - not merely that the specific rule stays quiet.
"""

from __future__ import annotations

import hashlib

# A comment that looks exactly like a call: hashlib.md5(b"data")
# hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 1000)
BANNER = "hashlib.sha256 is used by the other module"
GUIDE = 'hmac.new(b"key", b"msg", "sha256")'
NAMES = ["md5", "sha1", "os.urandom", "secrets.token_hex"]

# A module-level name that shadows a library function name.
md5 = "not the hashlib function"
sha256 = hashlib


def sha1(data: bytes) -> bytes:
    """A local function whose name collides with a library short name."""
    return data


def not_a_crypto_call() -> tuple[object, ...]:
    local_digest = sha1(b"data")
    text = md5.upper()
    return local_digest, text, BANNER, GUIDE, NAMES


def dynamic_lookup() -> object:
    """getattr is not a static call and must not be reported."""
    return getattr(hashlib, "md5")


def shadowed_module() -> object:
    """A local variable named after a module is not that module."""
    hashlib = object()
    return hashlib
