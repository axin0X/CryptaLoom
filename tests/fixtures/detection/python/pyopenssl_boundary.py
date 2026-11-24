"""Boundary fixture: module alias forms resolve to the qualified rule symbol."""
import OpenSSL.crypto as c

key = c.PKey()
c.sign(key, b"payload", "sha256")
