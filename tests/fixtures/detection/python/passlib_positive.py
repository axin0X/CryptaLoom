"""passlib public API surface: hash and verify for four password hashers."""
from passlib.hash import bcrypt as bcrypt_hash
from passlib.hash import argon2 as argon2_hash
from passlib.hash import pbkdf2_sha256 as pbkdf2_hash
from passlib.hash import scrypt as scrypt_hash

digest = bcrypt_hash.hash("password")
bcrypt_hash.verify("password", digest)
digest = argon2_hash.hash("password")
argon2_hash.verify("password", digest)
digest = pbkdf2_hash.hash("password")
pbkdf2_hash.verify("password", digest)
digest = scrypt_hash.hash("password")
scrypt_hash.verify("password", digest)
