"""CryptaLoom demo: traditional cryptography examples.

This file is a static-analysis fixture only. All values are fake placeholders;
do not run it with real keys or real data.
"""

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Demo placeholders, not real key material.
DEMO_AES_KEY = bytes(range(32))
DEMO_NONCE = bytes(range(12))
DEMO_DATA = b"CryptaLoom demo payload"


def make_rsa_keypair():
    """Key generation: RSA."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def rsa_encrypt(public_key, data):
    """Public-key encryption: RSAES-OAEP."""
    return public_key.encrypt(
        data,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )


def rsa_sign(data):
    """Digital signature: RSA PKCS#1 v1.5."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.sign(data, padding.PKCS1v15(), hashes.SHA256())


def make_ec_keypair():
    """Key generation: EC P-256."""
    return ec.generate_private_key(ec.SECP256R1())


def ecdh_shared_secret(private_key, peer_public_key):
    """Key exchange: ECDH."""
    return private_key.exchange(ec.ECDH(), peer_public_key)


def ecdsa_sign(data):
    """Digital signature: ECDSA."""
    key = ec.generate_private_key(ec.SECP256R1())
    return key.sign(data, ec.ECDSA(hashes.SHA256()))


def aes_gcm_encrypt(key, nonce, data):
    """Authenticated encryption: AES-GCM."""
    return AESGCM(key).encrypt(nonce, data, None)
