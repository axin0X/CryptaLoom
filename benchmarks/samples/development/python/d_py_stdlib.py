"""Benchmark sample: Python standard-library crypto calls (synthetic).

Origin: written for the CryptaLoom detection benchmark, Apache-2.0.
Not derived from any real project; not executed by the benchmark.
"""

import hashlib
import hmac
import os
import secrets
import ssl


def digest_payload(payload: bytes) -> bytes:
    return hashlib.sha256(payload).digest()


def legacy_checksum(blob: bytes) -> str:
    return hashlib.md5(blob).hexdigest()


def old_fingerprint(blob: bytes) -> str:
    return hashlib.sha1(blob).hexdigest()


def mac_message(key: bytes, message: bytes) -> bytes:
    return hmac.new(key, message, hashlib.sha256).digest()


def derive_login_key(password: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password, salt, 200000)


def fresh_nonce() -> bytes:
    return os.urandom(16)


def fresh_token() -> bytes:
    return secrets.token_bytes(32)


def client_context() -> ssl.SSLContext:
    return ssl.create_default_context()


# --- negatives: the following must NOT be reported as crypto calls ---------

# hashlib.md5 is mentioned in this comment only.
LABEL = "hashlib.sha256(payload) appears inside a string literal"


def sha256(value):  # local function shadowing the hashlib name
    return value


def not_crypto(value):
    return sha256(value)
