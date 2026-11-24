"""bcrypt public API surface."""
import bcrypt

salt = bcrypt.gensalt()
digest = bcrypt.hashpw(b"password", salt)
bcrypt.checkpw(b"password", digest)
