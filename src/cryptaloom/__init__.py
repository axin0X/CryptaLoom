"""CryptaLoom - cryptographic discovery, assessment and migration platform.

It scans source code for cryptographic API usage, derives usage, parameters
and evidence strength, and keeps static hits separate from runtime proof. It
does not edit code or configuration, and it does not claim whole-system
security or compliance from a scan.

The Python distribution, import namespace (``cryptaloom``), database file
name, data directories and the ``CRYPTALOOM_*`` environment variables all use
the same CryptaLoom name so that installs, upgrades and reports stay
consistent.
"""

from __future__ import annotations

__all__ = ["__version__"]

# Single source of truth for the distribution version (read by hatchling).
__version__ = "1.3.0"
