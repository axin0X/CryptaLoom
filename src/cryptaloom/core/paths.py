"""Cross-platform path handling used by every CryptaLoom layer.

The platform contract from ``docs/PROJECT_PLAN_V1.md`` §10.2:

* never hardcode ``/`` or drive letters;
* never assume the current working directory;
* refuse to leave the user-authorised project root, including via symlinks;
* present paths identically in reports on Windows and Linux (POSIX form).

All helpers accept ``str`` or ``os.PathLike`` and never touch the shell.
"""

from __future__ import annotations

import os
from pathlib import Path

from cryptaloom.core.errors import ConfigurationError, PathEscapeError


def normalize_path(value: str | os.PathLike[str]) -> Path:
    """Return an absolute path with ``~`` expanded.

    Relative input is anchored at the current working directory. Symbolic
    links and ``..`` segments are deliberately *not* collapsed here; callers
    that enforce a boundary use :func:`resolve_real_path` (directly or through
    :func:`ensure_within_root`).

    Raises:
        ConfigurationError: if ``value`` is empty or whitespace only.
    """
    raw = os.fspath(value)
    if not raw.strip():
        raise ConfigurationError("path must not be empty")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def resolve_real_path(value: str | os.PathLike[str]) -> Path:
    """Return a normalised path with symlinks fully resolved.

    Loops and unresolvable links are reported as :class:`PathEscapeError`
    instead of propagating ``OSError``/``RuntimeError`` to callers.
    """
    try:
        return normalize_path(value).resolve(strict=False)
    except (OSError, RuntimeError) as exc:  # pragma: no cover - OS specific
        raise PathEscapeError(f"cannot resolve path {value!r}: {exc}") from exc


def is_within_root(path: str | os.PathLike[str], root: str | os.PathLike[str]) -> bool:
    """Return whether ``path`` resolves inside ``root``.

    Comparison uses resolved paths, so a symlink pointing outside the root is
    reported as outside. On Windows the comparison is case-insensitive, which
    matches filesystem behaviour.
    """
    real_root = resolve_real_path(root)
    real_path = resolve_real_path(path)
    return real_path == real_root or real_path.is_relative_to(real_root)


def ensure_within_root(path: str | os.PathLike[str], root: str | os.PathLike[str]) -> Path:
    """Return the resolved ``path`` if it is inside ``root``.

    Raises:
        PathEscapeError: if the path (or the target of a symlink) is outside.
    """
    real_root = resolve_real_path(root)
    real_path = resolve_real_path(path)
    if not (real_path == real_root or real_path.is_relative_to(real_root)):
        raise PathEscapeError(f"path {real_path} is outside project root {real_root}")
    return real_path


def relative_display_path(path: str | os.PathLike[str], root: str | os.PathLike[str]) -> str:
    """Return a root-relative POSIX-style path for reports and UI.

    Windows scans therefore report ``src/app/main.py`` rather than
    ``src\\app\\main.py``, keeping Windows/Linux output comparable
    (PROJECT_PLAN §10.4). The root itself is reported as ``"."``.

    Raises:
        PathEscapeError: if ``path`` is outside ``root``.
    """
    real_path = ensure_within_root(path, root)
    relative = real_path.relative_to(resolve_real_path(root))
    posix = relative.as_posix()
    return posix if posix else "."


def to_posix(path: str | os.PathLike[str]) -> str:
    """Convert a path to forward slashes without resolving it."""
    return normalize_path(path).as_posix()
