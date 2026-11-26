"""Boundary fixture: dynamic lookup is not resolved into a constructor call."""

import hashlib


def dynamic_constructor():
    # Intentionally dynamic: the rule must not resolve this into a direct call.
    constructor = getattr(hashlib, "sha256")  # noqa: B009
    return constructor
