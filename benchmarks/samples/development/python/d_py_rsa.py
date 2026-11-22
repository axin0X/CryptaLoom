"""Benchmark sample: cryptography RSA sign vs encrypt (synthetic, Apache-2.0).

Positive sites bind the key locally so the receiver type is statically
provable; ``sign_with_foreign_key`` is a boundary case where the key arrives
as a parameter and the receiver type cannot be proven.
"""

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

PSS_PADDING = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
OAEP_PADDING = padding.OAEP(
    mgf=padding.MGF1(algorithm=hashes.SHA256()),
    algorithm=hashes.SHA256(),
    label=None,
)


def make_signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=3072)


def sign_document(document: bytes) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    return private_key.sign(document, PSS_PADDING, hashes.SHA256())


def check_document(document: bytes, signature: bytes) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    public_key = private_key.public_key()
    public_key.verify(signature, document, PSS_PADDING, hashes.SHA256())


def wrap_session_key(session_key: bytes) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    public_key = private_key.public_key()
    return public_key.encrypt(session_key, OAEP_PADDING)


def unwrap_session_key(wrapped: bytes) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    return private_key.decrypt(wrapped, OAEP_PADDING)


def legacy_sign(digest: bytes) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key.sign(digest, padding.PKCS1v15(), hashes.SHA256())


def sign_with_foreign_key(private_key, document: bytes) -> bytes:
    # boundary: the key is a parameter; its type is not statically provable
    return private_key.sign(document, padding.PKCS1v15(), hashes.SHA256())
