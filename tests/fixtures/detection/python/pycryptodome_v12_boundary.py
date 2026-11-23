"""Boundary fixtures for the v1.2 PyCryptodome additions. Synthetic, Apache-2.0."""

from Crypto.Cipher import AES


def parameter_cipher(cipher, data: bytes) -> None:
    # A parameter receiver is never a proven binding.
    cipher.encrypt(data)
    cipher.decrypt(data)


def reassigned(key: bytes, iv: bytes, data: bytes) -> None:
    cipher = AES.new(key, AES.MODE_CBC, iv)
    cipher.encrypt(data)
    cipher = None
    cipher.encrypt(data)


def inline_chain(key: bytes, iv: bytes, data: bytes) -> None:
    AES.new(key, AES.MODE_CBC, iv).encrypt(data)