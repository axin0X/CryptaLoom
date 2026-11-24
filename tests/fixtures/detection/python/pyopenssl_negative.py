"""Negative fixture: local helpers, no pyOpenSSL import."""
class LocalKey:
    pass


def sign(payload, key):
    return payload


def verify(payload, signature, key):
    return True


def encrypt(payload, key):
    return payload


def main():
    local = LocalKey()
    sign(b"payload", local)
    verify(b"payload", b"signature", local)
    encrypt(b"payload", local)


main()
