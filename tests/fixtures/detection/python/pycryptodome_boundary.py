"""Boundary fixtures for the PyCryptodome pack.

Both import styles must resolve: ``import Crypto.Cipher.AES as m`` and
``from Crypto.Hash import SHA256 as m``. A never-called attribute chain is not a
finding.
"""

from __future__ import annotations

import Crypto.Cipher.AES as AESModule
from Crypto.Hash import SHA256 as _sha256


def aliased_module(key: bytes) -> object:
    return AESModule.new(key, AESModule.MODE_ECB)


def aliased_class(data: bytes) -> object:
    return _sha256.new(data)


def attribute_chain_only(holder: object) -> object:
    """Accessing the attribute chain without calling it is not a finding."""
    return holder.Crypto.Cipher.AES.new  # type: ignore[attr-defined]
