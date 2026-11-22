"""CryptaLoom - cryptographic discovery, assessment and migration platform.

v1.0 is the stable local release boundary: v0.9's evidence-scoped migration
validation remains the last feature layer, with packaging, an optional Electron
desktop shell, SARIF/GitHub Action export and backup/restore hardening. It
still does not edit code or configuration automatically and never claims
whole-system security or compliance from a scan.

The Python distribution, import namespace (``cryptaloom``), database file
name, data directories and the ``CRYPTALOOM_*`` environment variables all use
the same CryptaLoom name so that installs, upgrades and reports stay
consistent.
"""

from __future__ import annotations

__all__ = ["__version__"]

# Single source of truth for the distribution version (read by hatchling).
__version__ = "1.2.0"
