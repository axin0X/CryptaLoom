"""Boundary fixture: imported class alias resolves to ecdsa.SigningKey.generate."""
from ecdsa import SigningKey as Key

Key.generate()
