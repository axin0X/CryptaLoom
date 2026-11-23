"""Negative fixtures for the v1.2 quality-hardening cryptography rules.

Nothing here may produce a finding: no crypto import exists, so qualified
resolution can never reach a rule symbol. Local definitions, strings and
comments that look like the new APIs are all inert. Synthetic, Apache-2.0.
"""

GUIDE = "AESGCM(key).encrypt(nonce, data, None)"
NAMES = ["SHA512", "PBKDF2HMAC", "Fernet", "Ed448PrivateKey", "HKDFExpand"]
POLICY = {"hash": "SHA3-512", "kdf": "scrypt", "aead": "AESGCMSIV"}


def SHA512(data):  # local shadow, not cryptography.hazmat.primitives.hashes.SHA512
    return data


def Fernet(key):  # local shadow, not cryptography.fernet.Fernet
    return key


def not_crypto(data, key, nonce):
    digest = SHA512(data)
    token = Fernet(key)
    # A bare method name on an unknown receiver is never a match.
    token.encrypt(data)
    token.decrypt(data)
    token.sign(data)
    token.verify(data)
    token.exchange(data)
    token.derive(data)
    token.update(data)
    token.finalize()
    return digest, token, GUIDE, NAMES, POLICY


def descriptor_lookalikes(algorithms, modes):
    # Parameters named after modules are not the imported modules.
    algorithms.AES(b"k")
    modes.CBC(b"iv")
    return algorithms, modes


def inline_lookalike(factory, data):
    # factory is a parameter, not a proven constructor.
    factory(data).encrypt(data)
    return factory