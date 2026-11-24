"""pyOpenSSL public API surface: every symbol declared by the pack is called."""

from OpenSSL import crypto

key = crypto.PKey()
crypto.sign(key, b"payload", "sha256")
crypto.verify(cert, b"signature", b"payload", "sha256")
crypto.encrypt(b"payload", cipher, b"key")
crypto.decrypt(b"ciphertext", cipher, b"key")


def sign_certificate(key):
    cert = crypto.X509()
    cert.sign(key, "sha256")
