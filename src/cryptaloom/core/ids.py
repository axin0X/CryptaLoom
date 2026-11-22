"""Stable and unique identifier helpers.

Asset and evidence identifiers must survive re-scans: the same finding in the
same place should map to the same ``asset_id`` so that before/after scan
comparison (PROJECT_PLAN §4.4) does not depend on database row order.

Two schemes are provided:

``new_id``
    Random, prefixed UUID4-derived identifier for entities that are created
    rather than derived (projects, scan runs, validation runs).

``stable_id``
    Deterministic SHA-256-derived identifier for entities derived from data
    (assets, evidence). Same inputs always produce the same identifier.
"""

from __future__ import annotations

import hashlib
import re
import uuid

from cryptaloom.core.errors import InvalidIdentifierError

_PREFIX_PATTERN = re.compile(r"^[a-z][a-z0-9]{1,11}$")
_HEX_LENGTH = 24


def _validate_prefix(prefix: str) -> None:
    if not _PREFIX_PATTERN.fullmatch(prefix):
        raise InvalidIdentifierError(
            f"identifier prefix must match {_PREFIX_PATTERN.pattern!r}, got {prefix!r}"
        )


def new_id(prefix: str) -> str:
    """Return a random identifier such as ``prj_9f1c...``."""
    _validate_prefix(prefix)
    return f"{prefix}_{uuid.uuid4().hex[:_HEX_LENGTH]}"


def stable_id(prefix: str, *parts: str) -> str:
    """Return a deterministic identifier derived from ``parts``.

    Parts are joined with a unit separator that cannot appear in file paths or
    JSON strings, so ``("a", "b")`` and ``("a\\x1fb",)`` cannot collide.

    Raises:
        InvalidIdentifierError: if ``prefix`` is not a lowercase slug, or if no
            parts are supplied (an id derived from nothing is not stable).
    """
    _validate_prefix(prefix)
    if not parts:
        raise InvalidIdentifierError("stable_id requires at least one part")
    if any(not isinstance(part, str) for part in parts):
        raise InvalidIdentifierError("stable_id parts must all be strings")
    payload = "\x1f".join(parts).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(payload).hexdigest()[:_HEX_LENGTH]}"


def is_valid_id(value: str, prefix: str) -> bool:
    """Return whether ``value`` looks like an identifier for ``prefix``."""
    if not _PREFIX_PATTERN.fullmatch(prefix):
        raise InvalidIdentifierError(f"invalid prefix {prefix!r}")
    return bool(re.fullmatch(rf"{prefix}_[0-9a-f]{{{_HEX_LENGTH}}}", value))
