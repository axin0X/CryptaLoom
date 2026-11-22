"""Boundary fixtures for the pyca/cryptography pack.

Four behaviours the suite asserts explicitly:

1. a *receiver* method (``private_key.sign``) is not matched - the receiver type
   is unknown, and a bare ``sign`` rule would match every object in a project;
2. ``padding`` is not imported here, so ``padding.PSS`` resolves to itself and
   matches nothing: an unimported name is never assumed to be a library module;
3. a deep import alias still resolves to the fully qualified name;
4. referencing a class without calling it is not a finding.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding


def receiver_is_not_inferred(private_key: object, data: bytes) -> object:
    """``sign`` belongs to an unknown receiver, so only the inner calls count."""
    return private_key.sign(  # type: ignore[attr-defined]
        data, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
    )


def deep_alias() -> asym_padding.OAEP:
    return asym_padding.OAEP(
        mgf=asym_padding.MGF1(hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=b"context",
    )


def class_reference_without_call() -> object:
    """Assigning the class is not constructing it."""
    factory = padding.PSS
    return factory
