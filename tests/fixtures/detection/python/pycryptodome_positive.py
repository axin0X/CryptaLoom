"""Positive fixtures for the PyCryptodome pack."""

from __future__ import annotations

from Crypto.Cipher import AES
from Crypto.Hash import MD5, SHA256
from Crypto.Protocol.KDF import PBKDF2
from Crypto.PublicKey import RSA


def block_cipher(key: bytes, nonce: bytes) -> object:
    return AES.new(key, AES.MODE_GCM, nonce=nonce)


def digests(data: bytes) -> tuple[object, object]:
    return MD5.new(data), SHA256.new(data)


def keypair() -> object:
    return RSA.generate(3072)


def derive(password: bytes, salt: bytes) -> bytes:
    return PBKDF2(password, salt, dkLen=32, count=600_000)
