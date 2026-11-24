"""argon2-cffi public API surface."""
import argon2

hasher = argon2.PasswordHasher()
hashed = argon2.low_level.hash_secret(b"password", b"salt" * 4, time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, type=argon2.Type.ID)
argon2.low_level.verify_secret(hashed, b"password", type=argon2.Type.ID)
