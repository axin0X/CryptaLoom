"""Negative fixture: local RSA-like helpers, no rsa import."""
def newkeys(bits):
    return bits


def sign(payload, key, hash_name):
    return payload


def verify(payload, signature, key):
    return True


newkeys(2048)
sign(b"payload", b"key", "SHA-256")
verify(b"payload", b"signature", b"key")
