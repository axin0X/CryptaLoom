"""Application paths and defaults.

PROJECT_PLAN §10.1 requires SQLite files, logs and caches to live in a
user-writable directory, and §11.1 requires local-only storage by default.
Nothing here ever writes inside the scanned project: a repository under audit
is untrusted input, so the tool must not add files to it.

Resolution order for the data directory:

1. ``CRYPTALOOM_DATA_DIR`` environment variable (explicit user choice);
2. ``%LOCALAPPDATA%\\CryptaLoom`` on Windows;
3. ``$XDG_DATA_HOME/cryptaloom`` or ``~/.local/share/cryptaloom`` on POSIX;
4. ``~/Library/Application Support/CryptaLoom`` on macOS (``~/.local/share``
   is not where macOS users expect application data).

The directory is created lazily so that read-only commands such as
``cryptaloom doctor`` can report a problem instead of failing on import.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from cryptaloom.core.errors import ConfigurationError

DATA_DIR_ENV = "CRYPTALOOM_DATA_DIR"
DB_FILENAME = "cryptaloom.sqlite3"


def env_value(environment: Mapping[str, str], name: str) -> str:
    """Return the stripped value of ``name``, or an empty string if unset."""
    return environment.get(name, "").strip()


def default_data_dir(env: Mapping[str, str] | None = None) -> Path:
    """Return the platform-appropriate application data directory.

    The result is absolute but not created and not resolved, so a symlinked
    data directory keeps working.
    """
    environment = os.environ if env is None else env
    override = env_value(environment, DATA_DIR_ENV)
    if override:
        return Path(override).expanduser()
    return _platform_default(sys.platform, environment)


def _platform_default(platform_name: str, environment: Mapping[str, str]) -> Path:
    """Pick the conventional data directory for ``platform_name``.

    Takes the platform as a parameter rather than reading ``sys.platform``
    inside, so the Windows/Linux/macOS branches stay testable and type-checkable
    on any host.
    """
    if platform_name == "win32":
        local_appdata = environment.get("LOCALAPPDATA", "").strip()
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "CryptaLoom"

    if platform_name == "darwin":
        return Path.home() / "Library" / "Application Support" / "CryptaLoom"

    xdg = environment.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "cryptaloom"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Filesystem layout owned by CryptaLoom."""

    data_dir: Path

    @classmethod
    def resolve(cls, data_dir: str | os.PathLike[str] | None = None) -> AppPaths:
        """Build the layout from an explicit directory or the platform default."""
        chosen = Path(data_dir).expanduser() if data_dir is not None else default_data_dir()
        return cls(data_dir=chosen)

    @property
    def db_path(self) -> Path:
        return self.data_dir / DB_FILENAME

    def ensure(self) -> AppPaths:
        """Create the data directory, raising a clear error on failure.

        Raises:
            ConfigurationError: if the directory cannot be created or written.
        """
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ConfigurationError(
                f"cannot create data directory {self.data_dir}: {exc.strerror or exc}"
            ) from exc
        if not os.access(self.data_dir, os.W_OK):
            raise ConfigurationError(f"data directory {self.data_dir} is not writable")
        return self
