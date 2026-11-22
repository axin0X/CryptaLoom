"""Exception hierarchy for CryptaLoom.

Errors are grouped by the layer that raises them so callers (CLI, API, UI)
can decide whether a failure is recoverable without inspecting message text.
"""

from __future__ import annotations


class CryptaLoomError(Exception):
    """Base class for every project-specific exception."""


class ConfigurationError(CryptaLoomError):
    """Invalid or contradictory user configuration."""


class PathEscapeError(CryptaLoomError):
    """A path resolved outside the project root authorised by the user.

    Raised instead of silently following ``..`` segments or symlinks that
    point outside the scanned tree (PROJECT_PLAN §10.2, §11.2).
    """


class InvalidIdentifierError(CryptaLoomError, ValueError):
    """An identifier does not follow the documented naming scheme."""


class NotFoundError(CryptaLoomError):
    """A requested entity does not exist (project, scan, setting)."""


class ConflictError(CryptaLoomError):
    """The request conflicts with existing state (duplicate path, terminal scan)."""


class ScanCancelledError(CryptaLoomError):
    """A scan stopped because the user cancelled it.

    Carrying a dedicated type keeps "user asked to stop" distinguishable from
    "the traversal failed", which matters because the two produce different
    terminal statuses (``cancelled`` vs ``failed``).
    """
