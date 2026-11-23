"""Positive fixtures for the v1.2 PyCryptodome additions.

New hash modules, DES3/ChaCha20 constructors and direction-carrying cipher
methods reached through proven local bindings. Synthetic, Apache-2.0.
"""

from Crypto.Cipher import AES, ChaCha20, ChaCha20_Poly1305, DES3
from Crypto.Hash import (
    BLAKE2b,
    BLAKE2s,
    SHA1,
    SHA224,
    SHA384,
    SHA512,
    SHA3_256,
    SHA3_384,
    SHA3_512,
)


def hashes(data: bytes) -> None:
    SHA1.new(data)
    SHA224.new(data)
    SHA384.new(data)
    SHA512.new(data)
    SHA3_256.new(data)
    SHA3_384.new(data)
    SHA3_512.new(data)
    BLAKE2b.new(data)
    BLAKE2s.new(data)


def legacy_ciphers(key: bytes, nonce: bytes, data: bytes) -> None:
    DES3.new(key, DES3.MODE_CBC, nonce)
    ChaCha20.new(key=key, nonce=nonce)


def aes_direction(key: bytes, iv: bytes, data: bytes) -> None:
    cipher = AES.new(key, AES.MODE_CBC, iv)
    cipher.encrypt(data)
    cipher.decrypt(data)
    cipher.update(data)
    cipher.finalize()


def aead_direction(key: bytes, nonce: bytes, data: bytes) -> None:
    packet = ChaCha20_Poly1305.new(key=key, nonce=nonce)
    packet.encrypt(data)
    packet.decrypt(data)
    packet.update(data)
    packet.finalize()