"""Negative fixture: mentions and lookalikes, but no hashlib.sha256 call."""


def sha256(value: str) -> str:
    """A same-name user function, not the hashlib constructor."""
    return value[::-1]


DOCUMENTATION = "hashlib.sha256() would normally be called here."
MESSAGE = sha256("not a digest")
