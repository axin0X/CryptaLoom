"""Negative fixture: local password helper, no argon2 import."""
class LocalHasher:
    def hash(self, password):
        return password

    def verify(self, password, digest):
        return True


hasher = LocalHasher()
hasher.hash("password")
hasher.verify("password", "digest")
