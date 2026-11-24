"""Boundary fixtures for the v1.2 quality-hardening cryptography rules.

Cases the detector must handle honestly: cross-function parameters stay
unknown, reassignment invalidates a binding, a dynamic getattr dispatch is a
candidate clue, and a digest descriptor reference is configuration, not a call.
Synthetic, Apache-2.0.
"""

import hashlib

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def cross_function_key(data: bytes) -> bytes:
    # The key is a parameter: no factory binding exists in this scope.
    return sign_with_parameter(data)


def sign_with_parameter(private_key, data: bytes) -> bytes:
    private_key.sign(data)
    return data


def reassigned(key: bytes, data: bytes) -> None:
    cipher = AESGCM(key)
    cipher.encrypt(b"n", data, None)
    cipher = object()  # invalidates the binding
    cipher.encrypt(b"n", data, None)


def dynamic_digest(name: str, payload: bytes) -> bytes:
    factory = getattr(hashlib, name)
    return factory(payload)


def literal_digest(payload: bytes) -> bytes:
    factory = getattr(hashlib, "sha256")
    return factory(payload)


def descriptor_reference(key: bytes, message: bytes) -> bytes:
    import hmac

    return hmac.new(key, message, hashlib.sha256)


def builder_from_parameter(builder, key, when) -> None:
    # A builder passed across a function boundary is not a proven receiver.
    builder.sign(key, hashes.SHA256())


def ed25519_across_scopes(data: bytes) -> None:
    signer = ed25519.Ed25519PrivateKey.generate()
    signer.sign(data)
    hashes.SHA512()
