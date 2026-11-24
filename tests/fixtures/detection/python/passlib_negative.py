"""Negative fixture: local hash helpers, no passlib import."""
class LocalHasher:
    def hash(self, password):
        return password

    def verify(self, password, digest):
        return True


hasher = LocalHasher()
hasher.hash("password")
hasher.verify("password", "digest")
