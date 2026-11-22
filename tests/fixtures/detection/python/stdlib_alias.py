"""Boundary fixtures: import aliases must resolve to the same qualified name.

Expected findings are asserted exactly by the suite:

* ``hashlib.md5``  - via ``import hashlib as h``
* ``hashlib.sha256`` - via ``from hashlib import sha256 as ...``
* ``hmac.new``     - via ``from hmac import new as ...``
* ``os.urandom``   - via ``import os as ...``
* ``hashlib.new``  - via a function-local import

``os.urandom`` appears twice (module-level alias and a local lookup) and both
call sites must be reported, which is why the assertion counts sites and not
distinct rules.
"""

from __future__ import annotations

import hashlib as h
import os as operating_system
from hashlib import sha256 as sha_two_fifty_six
from hmac import new as mac_new


def aliased_calls() -> None:
    h.md5(b"data")
    sha_two_fifty_six(b"data")
    mac_new(b"key", b"message", "sha256")
    operating_system.urandom(16)


def local_import() -> None:
    import hashlib

    hashlib.new("sha3_256")


def unresolved_indirection() -> object:
    """A name that was never imported keeps its local identity."""
    return md5(b"data")
