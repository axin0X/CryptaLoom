"""Negative fixtures for the v1.2 stdlib additions. Zero findings required.

Mentions without calls, local shadows and a getattr whose result is never
called are all inert. Synthetic, Apache-2.0.
"""

import hashlib

GUIDE = "hashlib.sha224(payload) and hashlib.sha3_512(payload)"
NAMES = ["sha224", "sha3_384", "sha3_512"]


def sha224(data):  # local shadow, not hashlib.sha224
    return data


def not_crypto(payload):
    local = sha224(payload)
    return local, GUIDE, NAMES


def lookup_without_call() -> object:
    # The constructor is fetched but never called: not a crypto call site.
    return getattr(hashlib, "sha3_512")


def shadowed_module() -> object:
    hashlib = object()
    return hashlib