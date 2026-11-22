"""Discovery layer.

The discovery layer records which files a scan actually covered, so every
later finding can be qualified against a real scope. Source parsing and API
detection were wired in v0.2/v0.3. Manifest discovery is used by the
``inventory`` graph builder (v0.4), and de-duplicated assets/reports arrived in
v0.5; configuration-content analysis remains outside the current scope.
"""

from __future__ import annotations

from cryptaloom.discovery.walker import (
    DEFAULT_EXCLUDED_DIRS,
    ENTRY_ERROR,
    ENTRY_EXCLUDED_DIR,
    ENTRY_MANIFEST,
    ENTRY_SKIPPED,
    ENTRY_SOURCE,
    MANIFEST_NAMES,
    SOURCE_EXTENSIONS,
    DiscoveryResult,
    ScanEntry,
    classify_file,
    discover,
    effective_exclusions,
)

__all__ = [
    "DEFAULT_EXCLUDED_DIRS",
    "ENTRY_ERROR",
    "ENTRY_EXCLUDED_DIR",
    "ENTRY_MANIFEST",
    "ENTRY_SKIPPED",
    "ENTRY_SOURCE",
    "MANIFEST_NAMES",
    "SOURCE_EXTENSIONS",
    "DiscoveryResult",
    "ScanEntry",
    "classify_file",
    "discover",
    "effective_exclusions",
]
