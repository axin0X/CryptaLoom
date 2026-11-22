"""Benchmark held-out sample: stdlib digests / KDF / RNG (synthetic, Apache-2.0)."""

import hashlib
import hmac
import os
import secrets
import ssl


def wide_digest(payload: bytes) -> bytes:
    return hashlib.sha512(payload).digest()


def modern_digest(payload: bytes) -> bytes:
    return hashlib.sha3_256(payload).digest()


def keyed_blake(payload: bytes, key: bytes) -> bytes:
    return hashlib.blake2b(payload, key=key).digest()


def fast_mac(key: bytes, message: bytes) -> bytes:
    return hmac.digest(key, message, "sha256")


def memory_hard_key(password: bytes, salt: bytes) -> bytes:
    return hashlib.scrypt(password, salt=salt, n=2**14, r=8, p=1)


def hex_token() -> str:
    return secrets.token_hex(16)


def raw_entropy() -> bytes:
    return os.urandom(24)


def server_context() -> ssl.SSLContext:
    return ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)


# negative: configuration text, not a call
POLICY = {"hash": "sha512", "kdf": "scrypt"}


def blake2b(value):  # local shadow, not hashlib.blake2b
    return value


def shadowed(value):
    return blake2b(value)
