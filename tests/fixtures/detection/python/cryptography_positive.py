"""Positive fixtures for the pyca/cryptography pack.

Only qualified constructions are exercised: these are the calls whose target
module can be proven from the import statement. ``private_key.sign(...)`` is
deliberately absent - see the boundary file.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def pss_padding() -> padding.PSS:
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)


def oaep_padding() -> padding.OAEP:
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


def legacy_padding() -> padding.PKCS1v15:
    return padding.PKCS1v15()


def rsa_keypair() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=3072)


def ec_keypair() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def key_exchange() -> ec.ECDH:
    return ec.ECDH()


def digital_signature() -> ec.ECDSA:
    return ec.ECDSA(hashes.SHA256())


def derive_key() -> HKDF:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"context")


def symmetric_cipher() -> Cipher:
    return Cipher(algorithms.AES(b"0" * 32), modes.GCM(b"0" * 12))
