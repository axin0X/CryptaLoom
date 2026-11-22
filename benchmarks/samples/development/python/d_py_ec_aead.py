"""Benchmark sample: cryptography ECDSA / ECDH / AEAD (synthetic, Apache-2.0)."""

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305


def sign_record(record: bytes) -> bytes:
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key.sign(record, ec.ECDSA(hashes.SHA256()))


def check_record(record: bytes, signature: bytes) -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    public_key.verify(signature, record, ec.ECDSA(hashes.SHA256()))


def agree_secret(peer_public_key) -> bytes:
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key.exchange(ec.ECDH(), peer_public_key)


def seal_box(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes) -> bytes:
    cipher = AESGCM(key)
    return cipher.encrypt(nonce, plaintext, aad)


def open_box(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    cipher = AESGCM(key)
    return cipher.decrypt(nonce, ciphertext, aad)


def seal_stream(key: bytes, nonce: bytes, plaintext: bytes) -> bytes:
    stream = ChaCha20Poly1305(key)
    return stream.encrypt(nonce, plaintext, None)
