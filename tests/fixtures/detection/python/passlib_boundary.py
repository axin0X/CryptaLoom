"""Boundary fixture: module alias form resolves to passlib.hash.* calls."""
import passlib.hash as ph

digest = ph.bcrypt.hash("password")
ph.bcrypt.verify("password", digest)
