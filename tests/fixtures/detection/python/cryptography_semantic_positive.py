"""v0.3 positive fixtures for parsed key-object operations.

The receiver is proven by a local factory assignment, so these are not bare
``sign``/``encrypt`` matches: the detector maps them to precise pseudo-symbols.
Padding and digest arguments are written inline so their provenance is visible
at the call site. Distinct variable names keep the limited binding tracker
unambiguous. Nothing is executed.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa


def rsa_operations(data: bytes, signature: bytes) -> tuple[bytes, bool, bytes]:
    rsa_private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    rsa_public = rsa_private.public_key()
    made = rsa_private.sign(
        data,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
        hashes.SHA256(),
    )
    verified = rsa_public.verify(
        signature,
        data,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
        hashes.SHA256(),
    )
    ciphertext = rsa_public.encrypt(
        data,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    plaintext = rsa_private.decrypt(
        ciphertext,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    return made, verified, plaintext


def ec_operations(data: bytes, signature: bytes, peer) -> tuple[bytes, bool, bytes, bytes]:
    ec_private = ec.generate_private_key(ec.SECP256R1())
    ec_public = ec_private.public_key()
    made = ec_private.sign(data, ec.ECDSA(hashes.SHA256()))
    verified = ec_public.verify(signature, data, ec.ECDSA(hashes.SHA256()))
    exchange_scheme = ec.ECDH()
    initiator_secret = ec_private.exchange(exchange_scheme, peer)
    responder_secret = ec_public.exchange(exchange_scheme, peer)
    return made, verified, initiator_secret, responder_secret
