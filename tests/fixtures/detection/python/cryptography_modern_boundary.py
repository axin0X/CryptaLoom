"""Boundary fixtures for the modern pyca/cryptography rules.

What is proved and what is not:

* an import alias still resolves to the qualified constructor;
* a same-named local parameter shadows the import, so it is a miss;
* ``getattr`` lookup is not a static call;
* ``hashes.SHA384`` as a nested argument is a real call site, not a top-level hit.
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM as AEAD
from cryptography.hazmat.primitives.asymmetric import ed25519


def alias_still_resolves() -> object:
    return AEAD(b"0" * 32)


def parameter_shadows_the_import(AESGCM: object) -> object:
    return AESGCM(b"0" * 32)


def dynamic_lookup() -> object:
    return getattr(ed25519.Ed25519PrivateKey, "generate")


def nested_digest_argument() -> object:
    return hashes.SHA384()
