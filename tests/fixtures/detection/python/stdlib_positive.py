"""Positive fixtures for the Python standard library pack.

Every symbol declared by crypto.api.python.stdlib appears here as a real call.
The rules test asserts that each rule finds at least one confirmed hit in this
file, so a symbol typo in a rule fails the suite instead of silently never
matching.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import ssl


def message_digests() -> None:
    hashlib.md5(b"data")
    hashlib.sha1(b"data")
    hashlib.sha256(b"data")
    hashlib.sha384(b"data")
    hashlib.sha512(b"data")
    hashlib.sha3_256(b"data")
    hashlib.blake2b(b"data")
    hashlib.blake2s(b"data")
    hashlib.new("blake2b")


def key_derivation() -> None:
    hashlib.pbkdf2_hmac("sha256", b"password", b"salt", 600_000)
    hashlib.scrypt(b"password", salt=b"salt", n=2**14, r=8, p=1)


def message_authentication() -> None:
    hmac.new(b"key", b"message", "sha256")
    hmac.digest(b"key", b"message", "sha256")


def entropy() -> None:
    os.urandom(32)
    secrets.token_bytes(32)
    secrets.token_hex(16)
    secrets.token_urlsafe(24)


def transport_security() -> None:
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ssl.create_default_context()
