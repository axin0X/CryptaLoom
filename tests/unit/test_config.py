"""Data directory resolution and writability checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptaloom.core.config import (
    DATA_DIR_ENV,
    AppPaths,
    default_data_dir,
)
from cryptaloom.core.errors import ConfigurationError


class TestDefaultDataDir:
    def test_env_override_wins(self, tmp_path: Path) -> None:
        target = tmp_path / "custom"
        assert default_data_dir({DATA_DIR_ENV: str(target)}) == target

    def test_env_override_is_expanded(self) -> None:
        resolved = default_data_dir({DATA_DIR_ENV: "~/cc-test"})
        assert "~" not in str(resolved)

    def test_windows_uses_local_appdata(self, tmp_path: Path) -> None:
        base = tmp_path / "AppData"
        result = default_data_dir_for("win32", {"LOCALAPPDATA": str(base)})
        assert result == base / "CryptaLoom"

    def test_windows_falls_back_to_home(self) -> None:
        result = default_data_dir_for("win32", {})
        assert result.name == "CryptaLoom"
        assert "AppData" in result.parts

    def test_macos_uses_application_support(self) -> None:
        result = default_data_dir_for("darwin", {})
        assert result.parts[-3:] == ("Library", "Application Support", "CryptaLoom")

    def test_linux_uses_xdg_data_home(self, tmp_path: Path) -> None:
        result = default_data_dir_for("linux", {"XDG_DATA_HOME": str(tmp_path)})
        assert result == tmp_path / "cryptaloom"

    def test_linux_defaults_to_local_share(self) -> None:
        result = default_data_dir_for("linux", {})
        assert result.parts[-3:] == (".local", "share", "cryptaloom")


class TestAppPaths:
    def test_db_path_sits_inside_data_dir(self, tmp_path: Path) -> None:
        paths = AppPaths.resolve(tmp_path)
        assert paths.db_path.parent == tmp_path

    def test_ensure_creates_directory(self, tmp_path: Path) -> None:
        target = tmp_path / "nested" / "data"
        AppPaths.resolve(target).ensure()
        assert target.is_dir()

    def test_ensure_is_idempotent(self, tmp_path: Path) -> None:
        paths = AppPaths.resolve(tmp_path)
        paths.ensure()
        paths.ensure()
        assert tmp_path.is_dir()

    def test_ensure_reports_unwritable_parent(self, tmp_path: Path) -> None:
        blocker = tmp_path / "file"
        blocker.write_text("not a directory", encoding="utf-8")
        with pytest.raises(ConfigurationError):
            AppPaths.resolve(blocker / "data").ensure()


def default_data_dir_for(platform_name: str, env: dict[str, str]) -> Path:
    """Call the platform branch directly so windows/linux semantics stay testable."""
    from cryptaloom.core.config import _platform_default

    return _platform_default(platform_name, env)
