"""Boundary fixtures for the v1.2 stdlib additions. Synthetic, Apache-2.0."""

import hashlib


def literal_dispatch(payload: bytes) -> bytes:
    factory = getattr(hashlib, "sha224")
    return factory(payload)


def dynamic_dispatch(name: str, payload: bytes) -> bytes:
    factory = getattr(hashlib, name)
    return factory(payload)


def reassigned_factory(name: str, payload: bytes) -> bytes:
    factory = getattr(hashlib, name)
    factory = None
    return factory(payload)


def other_module_dynamic(name: str, payload: bytes):
    import hmac

    factory = getattr(hmac, name)
    return factory(payload)