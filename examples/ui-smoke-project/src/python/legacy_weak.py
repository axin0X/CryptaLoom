"""UI smoke fixture: intentionally weak or legacy primitives.

These must be flagged for review rather than silently accepted. The module is a
static fixture and is never executed.
"""

import hashlib

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def legacy_md5_digest(data):
    """Weak digest: hashlib MD5."""
    return hashlib.md5(data).hexdigest()


def legacy_sha1_digest(data):
    """Weak digest: hashlib SHA-1."""
    return hashlib.sha1(data).hexdigest()


def cryptography_md5_descriptor():
    """Weak digest descriptor object from the cryptography package."""
    return hashes.MD5()


def aes_cbc_encrypt(key, iv, data):
    """Legacy mode: AES-CBC without authentication."""
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    return encryptor.update(data) + encryptor.finalize()


def des_ebc_encrypt(key, data):
    """Legacy algorithm: single DES in ECB mode."""
    cipher = Cipher(algorithms.TripleDES(key), modes.ECB())
    encryptor = cipher.encryptor()
    return encryptor.update(data) + encryptor.finalize()
