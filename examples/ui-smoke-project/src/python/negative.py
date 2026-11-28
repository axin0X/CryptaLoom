"""UI smoke fixture: negatives that must not become findings.

Crypto-looking names below appear only in comments, strings, or user-defined
functions that no detected cryptography library backs.
"""

from cryptography.hazmat.primitives.asymmetric import rsa as unused_rsa  # noqa: F401

# Negative: AESGCM(key).encrypt(...) inside a comment is not a call.
# Negative: Cipher.getInstance("AES/GCM/NoPadding") inside a comment is not a call.

NOTE = 'Cipher.getInstance("AES/GCM/NoPadding") is only a string here'


def aes_gcm_encrypt(key, nonce, data):  # noqa: ARG001 - intentional negative fixture
    """Negative: user-defined function with a crypto-looking name."""
    return b"not-cryptography"


def rsa_encrypt(public_key, data):  # noqa: ARG001 - intentional negative fixture
    """Negative: another same-name function without a library call."""
    return data
