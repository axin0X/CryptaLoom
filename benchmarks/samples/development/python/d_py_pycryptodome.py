"""Benchmark sample: PyCryptodome calls (synthetic, Apache-2.0)."""

from Crypto.Cipher import AES, ChaCha20_Poly1305
from Crypto.Hash import MD5, SHA256
from Crypto.Protocol.KDF import PBKDF2
from Crypto.PublicKey import RSA


def block_encrypt(key: bytes, iv: bytes, block: bytes) -> bytes:
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return cipher.encrypt(block)


def legacy_digest(blob: bytes) -> str:
    return MD5.new(blob).hexdigest()


def strong_digest(blob: bytes) -> str:
    return SHA256.new(blob).hexdigest()


def make_rsa_key():
    return RSA.generate(2048)


def stretch_password(password: bytes, salt: bytes) -> bytes:
    return PBKDF2(password, salt, dkLen=32, count=310000)


def seal_packet(key: bytes, nonce: bytes, plaintext: bytes) -> bytes:
    packet = ChaCha20_Poly1305.new(key=key, nonce=nonce)
    return packet.encrypt(plaintext)
