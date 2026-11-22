"""Cross-platform path contract tests (PROJECT_PLAN §10.2, §10.4).

These tests run in the Windows and Linux CI matrix. The same assertions must
hold on both platforms: one separator style in reports, no escape from the
project root, and no dependence on the current working directory.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from cryptaloom.core.errors import ConfigurationError, PathEscapeError
from cryptaloom.core.paths import (
    ensure_within_root,
    is_within_root,
    normalize_path,
    relative_display_path,
    resolve_real_path,
    to_posix,
)

WINDOWS = sys.platform == "win32"

# WinError 1314 = ERROR_PRIVILEGE_NOT_HELD: the host cannot express a symlink,
# so the guard cannot be exercised at all. Any *other* OSError is a real setup
# bug (missing parent, full disk, ...) and must fail the test, not be masked.
_ERROR_PRIVILEGE_NOT_HELD = 1314

_SYMLINK_SKIP_HINT = (
    "host cannot create symlinks (Windows: WinError 1314, missing SeCreateSymbolicLinkPrivilege). "
    "Enable Developer Mode in an elevated shell: "
    'reg add "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AppModelUnlock" '
    "/t REG_DWORD /f /v AllowDevelopmentWithoutDevLicense /d 1 "
    "then reopen the shell; or run this suite on Linux."
)


def _make_symlink(link: Path, target: Path) -> None:
    """Create a symlink, or skip only when the host lacks the privilege to do so."""
    try:
        link.symlink_to(target)
    except NotImplementedError as exc:  # pragma: no cover - platform dependent
        pytest.skip(f"{_SYMLINK_SKIP_HINT} [observed: {exc.__class__.__name__}: {exc}]")
    except OSError as exc:  # pragma: no cover - host dependent
        if not _is_privilege_error(exc):
            raise
        pytest.skip(f"{_SYMLINK_SKIP_HINT} [observed: {exc.__class__.__name__}: {exc}]")


def _is_privilege_error(exc: OSError) -> bool:
    """True only for 'this account may not create symlinks', not for real faults."""
    if getattr(exc, "winerror", None) == _ERROR_PRIVILEGE_NOT_HELD:
        return True
    # POSIX reports the same situation as EACCES/EPERM.
    return isinstance(exc, PermissionError) and not WINDOWS


def _make_tree(root: Path) -> Path:
    """Create a small project tree with a space and non-ASCII characters."""
    project = root / "示例 项目"
    (project / "src" / "app").mkdir(parents=True)
    (project / "src" / "app" / "sign.py").write_text("sign(key)\n", encoding="utf-8")
    return project


class TestNormalizeAndResolve:
    def test_relative_input_is_anchored_at_cwd(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        assert normalize_path("sub/dir") == tmp_path / "sub" / "dir"

    def test_empty_path_is_rejected(self) -> None:
        with pytest.raises(ConfigurationError):
            normalize_path("   ")

    def test_home_is_expanded(self) -> None:
        expanded = normalize_path("~")
        assert expanded.is_absolute()
        assert "~" not in str(expanded)

    def test_resolution_is_idempotent(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        once = resolve_real_path(project)
        assert resolve_real_path(once) == once

    def test_to_posix_never_returns_backslashes(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        assert "\\" not in to_posix(project / "src" / "app" / "sign.py")


class TestContainment:
    def test_file_inside_root_is_accepted(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        target = project / "src" / "app" / "sign.py"
        assert is_within_root(target, project)
        assert ensure_within_root(target, project) == resolve_real_path(target)

    def test_root_contains_itself(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        assert is_within_root(project, project)
        assert relative_display_path(project, project) == "."

    def test_parent_traversal_escapes(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        escape = project / ".." / ".." / "etc" / "passwd"
        assert not is_within_root(escape, project)
        with pytest.raises(PathEscapeError):
            ensure_within_root(escape, project)
        with pytest.raises(PathEscapeError):
            relative_display_path(escape, project)

    def test_sibling_prefix_is_not_inside(self, tmp_path: Path) -> None:
        """``/work/app-evil`` must not be treated as inside ``/work/app``."""
        project = _make_tree(tmp_path)
        sibling = tmp_path / "示例 项目-evil"
        sibling.mkdir()
        assert not is_within_root(sibling, project)

    def test_symlink_escape_is_rejected(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        secret = outside / "secret.txt"
        secret.write_text("secret\n", encoding="utf-8")
        link = project / "linked-secret.txt"
        _make_symlink(link, secret)

        assert not is_within_root(link, project)
        with pytest.raises(PathEscapeError):
            ensure_within_root(link, project)

    def test_symlink_inside_root_is_allowed(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        target = project / "src" / "app" / "sign.py"
        link = project / "link-to-sign.py"
        _make_symlink(link, target)

        assert is_within_root(link, project)
        assert relative_display_path(link, project) == "src/app/sign.py"


class TestSymlinkHelperContract:
    def test_setup_failure_is_not_masked_as_skip(self, tmp_path: Path) -> None:
        """Only privilege errors may skip; a real setup bug must fail loudly."""
        with pytest.raises(FileNotFoundError):
            _make_symlink(tmp_path / "absent-dir" / "link", tmp_path / "target")

    def test_symlink_is_actually_created(self, tmp_path: Path) -> None:
        target = tmp_path / "target.txt"
        target.write_text("payload\n", encoding="utf-8")
        link = tmp_path / "link.txt"
        _make_symlink(link, target)
        assert link.is_symlink()
        assert link.read_text(encoding="utf-8") == "payload\n"


class TestDisplayPaths:
    def test_relative_path_uses_forward_slashes(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        display = relative_display_path(project / "src" / "app" / "sign.py", project)
        assert display == "src/app/sign.py"
        assert os.sep not in display or os.sep == "/"

    def test_non_ascii_and_space_paths_are_preserved(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        assert relative_display_path(project / "src" / "app", project) == "src/app"


@pytest.mark.skipif(not WINDOWS, reason="Windows drive/backslash semantics")
class TestWindowsSemantics:
    def test_drive_letter_case_does_not_affect_containment(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        drive = project.drive
        lower = drive.lower() + str(project)[len(drive) :]
        assert is_within_root(lower, str(project).upper())

    def test_backslashes_are_normalised_in_display(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        target = str(project) + "\\src\\app\\sign.py"
        assert relative_display_path(target, project) == "src/app/sign.py"

    def test_mixed_separators_resolve_to_same_path(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        mixed = str(project).replace("\\", "/") + "/src\\app/sign.py"
        assert normalize_path(mixed) == normalize_path(project / "src" / "app" / "sign.py")


@pytest.mark.skipif(WINDOWS, reason="POSIX separator semantics")
class TestPosixSemantics:
    def test_posix_paths_are_case_sensitive(self, tmp_path: Path) -> None:
        project = _make_tree(tmp_path)
        upper = Path(str(project).upper())
        assert not is_within_root(upper, project)
