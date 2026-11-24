"""Boundary fixture: module alias resolves to argon2.PasswordHasher."""
from argon2 import PasswordHasher as Hasher

hasher = Hasher()
