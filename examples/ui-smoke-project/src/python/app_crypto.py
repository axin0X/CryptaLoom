"""UI smoke fixture: conventional public-key and AEAD usage.

Static fixture only. Every literal here is a placeholder; the module is never
executed. It exists so the Web pages have confirmed assets to list, filter,
assess and migrate.
"""

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

PLACEHOLDER_KEY = bytes(range(32))
PLACEHOLDER_NONCE = bytes(range(12))


def make_rsa_keypair():
    """Key generation: RSA-2048."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def rsa_encrypt(public_key, data):
    """Public-key encryption: RSAES-OAEP with SHA-256."""
    return public_key.encrypt(
        data,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )


def rsa_sign(data):
    """Digital signature: RSA PKCS#1 v1.5 with SHA-256."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.sign(data, padding.PKCS1v15(), hashes.SHA256())


def ecdh_shared_secret(private_key, peer_public_key):
    """Key exchange: ECDH on P-256."""
    return private_key.exchange(ec.ECDH(), peer_public_key)


def ecdsa_sign(data):
    """Digital signature: ECDSA with SHA-256."""
    key = ec.generate_private_key(ec.SECP256R1())
    return key.sign(data, ec.ECDSA(hashes.SHA256()))


def aes_gcm_encrypt(key, nonce, data):
    """Authenticated encryption: AES-GCM."""
    return AESGCM(key).encrypt(nonce, data, None)


def chacha_encrypt(key, nonce, data):
    """Authenticated encryption: ChaCha20-Poly1305."""
    return ChaCha20Poly1305(key).encrypt(nonce, data, None)


def digest_sha256(data):
    """Message digest: SHA-256."""
    digest = hashes.Hash(hashes.SHA256())
    digest.update(data)
    return digest.finalize()
