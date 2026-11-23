"""Negative fixtures for the v1.2 PyCryptodome additions. Zero findings.

No Crypto import exists; local names and strings cannot resolve to rules.
Synthetic, Apache-2.0.
"""

GUIDE = "AES.new(key, AES.MODE_CBC, iv).encrypt(data)"
NAMES = ["SHA512", "DES3", "ChaCha20_Poly1305", "BLAKE2b"]


def SHA512():  # local shadow
    return None


def not_crypto(data, key):
    digest = SHA512()
    digest.new(data)
    cipher = object()
    cipher.encrypt(data)
    cipher.decrypt(data)
    cipher.update(data)
    cipher.finalize()
    return digest, cipher, GUIDE, NAMES