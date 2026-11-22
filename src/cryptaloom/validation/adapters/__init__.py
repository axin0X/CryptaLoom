"""External tool adapters for validation (v0.9).

Adapters detect capability; they never assume a tool exists because it exists on
a developer machine. Missing tools yield ``not_applicable`` with an explicit
reason, not a synthetic pass.
"""

from __future__ import annotations

from cryptaloom.validation.adapters.base import (
    AdapterOutcome,
    AdapterRequest,
    ValidationAdapter,
)
from cryptaloom.validation.adapters.gmssl import GmSSLAdapter
from cryptaloom.validation.adapters.liboqs import LiboqsAdapter
from cryptaloom.validation.adapters.openssl import OpenSSLAdapter
from cryptaloom.validation.adapters.runner import CommandRunner

__all__ = [
    "AdapterOutcome",
    "AdapterRequest",
    "CommandRunner",
    "GmSSLAdapter",
    "LiboqsAdapter",
    "OpenSSLAdapter",
    "ValidationAdapter",
]
