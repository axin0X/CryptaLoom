"""Negative fixture: local key helpers, no ecdsa import."""
class LocalKey:
    @classmethod
    def generate(cls):
        return cls()

    @classmethod
    def from_pem(cls, path):
        return cls()


LocalKey.generate()
LocalKey.from_pem("private.pem")
