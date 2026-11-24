"""Positive fixtures for the v1.2 quality-hardening cryptography rules.

Every new symbol is exercised here: hash/KDF/MAC constructors, AEAD variants,
Ed448/X448/DSA/DH, X.509 and key serialization, Fernet, algorithm/mode
descriptors, and direction-carrying methods reached through proven local
bindings or inline factory calls. Synthetic, Apache-2.0; never executed.
"""

from cryptography.fernet import Fernet
from cryptography import x509
from cryptography.hazmat.primitives import cmac, hashes, hmac, poly1305, serialization
from cryptography.hazmat.primitives.asymmetric import dh, dsa, ed448, ed25519, x448, x25519
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import (
    AESCCM,
    AESGCMSIV,
    AESGCM,
    AESOCB3,
    AESSIV,
    ChaCha20Poly1305,
)
from cryptography.hazmat.primitives.kdf.concatkdf import ConcatKDFHash
from cryptography.hazmat.primitives.kdf.hkdf import HKDF, HKDFExpand
from cryptography.hazmat.primitives.kdf.kbkdf import KBKDFHMAC
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.x509 import load_der_x509_certificate, load_pem_x509_certificate


def hash_instances() -> None:
    hashes.SHA1()
    hashes.SHA224()
    hashes.SHA512()
    hashes.MD5()
    hashes.SHA3_256()
    hashes.SHA3_384()
    hashes.SHA3_512()
    hashes.BLAKE2b(64)
    hashes.BLAKE2s(32)
    hashes.SM3()
    hashes.SHAKE128(32)
    hashes.SHAKE256(64)


def kdf_instances(password: bytes, salt: bytes, info: bytes) -> None:
    PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=600000)
    HKDFExpand(algorithm=hashes.SHA256(), length=32, info=info)
    ConcatKDFHash(algorithm=hashes.SHA256(), length=32, otherinfo=info)
    KBKDFHMAC(algorithm=hashes.SHA256(), length=32)
    HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=info).derive(password)
    expander = HKDFExpand(algorithm=hashes.SHA256(), length=32, info=info)
    expander.derive(password)
    stretch = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=600000)
    stretch.derive(password)
    concat = ConcatKDFHash(algorithm=hashes.SHA256(), length=32, otherinfo=info)
    concat.derive(password)
    kb = KBKDFHMAC(algorithm=hashes.SHA256(), length=32)
    kb.derive(password)


def mac_instances(key: bytes) -> None:
    hmac.HMAC(key, hashes.SHA256())
    cmac.CMAC(algorithms.AES(key))
    poly1305.Poly1305(key)


def aead_variants(key: bytes, nonce: bytes, data: bytes) -> None:
    siv = AESSIV(key)
    siv.encrypt(data, None)
    siv.decrypt(data, None)
    ccm = AESCCM(key, tag_length=16)
    ccm.encrypt(nonce, data, None)
    ccm.decrypt(nonce, data, None)
    ocb = AESOCB3(key)
    ocb.encrypt(nonce, data, None)
    ocb.decrypt(nonce, data, None)
    gcmsiv = AESGCMSIV(key)
    gcmsiv.encrypt(nonce, data, None)
    gcmsiv.decrypt(nonce, data, None)
    gcm = AESGCM(key)
    gcm.encrypt(nonce, data, None)
    gcm.decrypt(nonce, data, None)
    stream = ChaCha20Poly1305(key)
    stream.encrypt(nonce, data, None)
    stream.decrypt(nonce, data, None)
    AESGCM(key).encrypt(nonce, data, None)


def edwards_and_montgomery(data: bytes, signature: bytes, peer) -> None:
    signer = ed25519.Ed25519PrivateKey.generate()
    signer.sign(data)
    verifier = ed25519.Ed25519PublicKey.from_public_bytes(data)
    verifier.verify(signature, data)
    loaded = ed25519.Ed25519PrivateKey.from_private_bytes(data)
    loaded.sign(data)
    exchanger = x25519.X25519PrivateKey.generate()
    exchanger.exchange(peer)
    x25519.X25519PrivateKey.from_private_bytes(data)
    x25519.X25519PublicKey.from_public_bytes(data)
    big_signer = ed448.Ed448PrivateKey.generate()
    big_signer.sign(data)
    big_verifier = ed448.Ed448PublicKey.from_public_bytes(data)
    big_verifier.verify(signature, data)
    ed448.Ed448PrivateKey.from_private_bytes(data)
    big_exchange = x448.X448PrivateKey.generate()
    big_exchange.exchange(peer)
    x448.X448PrivateKey.from_private_bytes(data)
    x448.X448PublicKey.from_public_bytes(data)


def legacy_asymmetric() -> None:
    dsa.generate_private_key(key_size=2048)
    dh.generate_parameters(generator=2, key_size=2048)


def certificates_and_keys(data: bytes) -> None:
    load_pem_x509_certificate(data)
    load_der_x509_certificate(data)
    serialization.load_pem_private_key(data, password=None)
    serialization.load_der_private_key(data, password=None)


def fernet_roundtrip(data: bytes) -> None:
    Fernet.generate_key()
    token = Fernet(data)
    token.encrypt(data)
    token.decrypt(data)


def descriptors(key: bytes, iv: bytes) -> None:
    algorithms.AES(key)
    algorithms.Camellia(key)
    algorithms.ARIA(key)
    algorithms.ChaCha20(key, iv)
    algorithms.TripleDES(key)
    algorithms.SM4(key)
    modes.CBC(iv)
    modes.CTR(iv)
    modes.ECB()
    modes.OFB(iv)
    modes.CFB(iv)
    modes.GCM(iv)


def streaming_cipher(key: bytes, iv: bytes, data: bytes) -> None:
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    encryptor.update(data)
    encryptor.finalize()
    decryptor = cipher.decryptor()
    decryptor.update(data)
    decryptor.finalize()
    inline = Cipher(algorithms.AES(key), modes.GCM(iv)).encryptor()
    inline.update(data)


def certificate_builder_sign(key, when) -> None:
    builder = (
        x509.CertificateBuilder()
        .public_key(key.public_key())
        .subject_name(x509.Name([]))
        .issuer_name(x509.Name([]))
        .serial_number(1)
        .not_valid_before(when)
        .not_valid_after(when)
    )
    builder = builder.add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    builder.sign(key, hashes.SHA256())


def multiline_decryptor_cipher(key: bytes, iv: bytes, data: bytes) -> None:
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    decryptor.update(data)
    decryptor.finalize()
