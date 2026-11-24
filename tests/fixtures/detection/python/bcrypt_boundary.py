"""Boundary fixture: imported function aliases resolve to bcrypt.* symbols."""
from bcrypt import hashpw as make_digest
from bcrypt import checkpw as check_digest

digest = make_digest(b"password", b"salt")
check_digest(b"password", digest)
