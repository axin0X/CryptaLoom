"""Demo negatives: these must not become cryptographic API findings.

The names below appear only in comments, strings, or a user-defined function.
They are not backed by a detected cryptography library.
"""

from cryptography.hazmat.primitives.asymmetric import rsa as unused_rsa  # noqa: F401

# Negative: AESGCM(key).encrypt(...) in a comment is not a call.
# Negative: Cipher.getInstance("AES/GCM/NoPadding") in a comment is not a call.

DEMO_NOTE = 'Cipher.getInstance("AES/GCM/NoPadding") is only a string here'


def aes_gcm_encrypt(key, nonce, data):  # noqa: ARG001 - intentional negative fixture
    """Negative: a user-defined function with a crypto-looking name."""
    return b"not-cryptography"


def rsa_encrypt(public_key, data):  # noqa: ARG001 - intentional negative fixture
    """Negative: another same-name function; no cryptography library involved."""
    return data
