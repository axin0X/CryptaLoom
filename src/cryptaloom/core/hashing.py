"""Hashing helpers for evidence fingerprints.

Reports and databases must never contain raw source snippets by default
(PROJECT_PLAN §7.4, §11.1). Evidence therefore stores a salted-free SHA-256
digest of the normalised excerpt, which is enough to detect that the same code
region was observed again.

Line endings are normalised before hashing: the same file checked out with
``CRLF`` on Windows and ``LF`` on Linux must produce the same digest, otherwise
before/after scan comparison would be platform dependent.
"""

from __future__ import annotations

import hashlib

DIGEST_PREFIX = "sha256:"
_HEX_DIGEST_LENGTH = 64


def normalize_newlines(text: str) -> str:
    """Convert ``CRLF`` and lone ``CR`` to ``LF`` without touching other bytes."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def excerpt_digest(text: str) -> str:
    """Return ``sha256:<hex>`` for the normalised excerpt ``text``."""
    normalized = normalize_newlines(text)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{DIGEST_PREFIX}{digest}"


def is_digest(value: str) -> bool:
    """Return whether ``value`` is a well-formed evidence digest."""
    if not value.startswith(DIGEST_PREFIX):
        return False
    body = value[len(DIGEST_PREFIX) :]
    return len(body) == _HEX_DIGEST_LENGTH and all(c in "0123456789abcdef" for c in body)
