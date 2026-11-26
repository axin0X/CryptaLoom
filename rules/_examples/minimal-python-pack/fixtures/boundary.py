"""Boundary fixture: dynamic lookup is not resolved into a constructor call."""

import hashlib


def dynamic_constructor():
    constructor = getattr(hashlib, "sha256")
    return constructor
