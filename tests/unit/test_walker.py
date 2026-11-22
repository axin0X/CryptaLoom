"""File discovery: what gets scanned, what gets skipped, and why."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.core.errors import ScanCancelledError
from cryptaloom.core.models import ScanConfig
from cryptaloom.discovery import gitignore
from cryptaloom.discovery.walker import (
    ENTRY_ERROR,
    ENTRY_EXCLUDED_DIR,
    ENTRY_MANIFEST,
    ENTRY_SOURCE,
    DiscoveryResult,
    classify_file,
    discover,
    effective_exclusions,
)


class TestClassification:
    @pytest.mark.parametrize(
        ("name", "kind", "language"),
        [
            ("main.py", ENTRY_SOURCE, SourceLanguage.PYTHON),
            ("api.C", ENTRY_SOURCE, SourceLanguage.C),
            ("lib.cpp", ENTRY_SOURCE, SourceLanguage.CPP),
            ("app.tsx", ENTRY_SOURCE, SourceLanguage.TYPESCRIPT),
            ("pom.xml", ENTRY_MANIFEST, None),
            ("PACKAGE.JSON", ENTRY_MANIFEST, None),
            ("image.png", "ignore", None),
            ("Makefile", ENTRY_MANIFEST, None),
        ],
    )
    def test_extension_mapping(self, name: str, kind: str, language: SourceLanguage | None) -> None:
        assert classify_file(name) == (kind, language)

    def test_user_exclusions_extend_defaults(self) -> None:
        merged = effective_exclusions(ScanConfig(excluded_dirs=("Vendor", "  ")))
        assert "vendor" in merged
        assert ".git" in merged

    def test_defaults_cannot_be_removed(self) -> None:
        merged = effective_exclusions(ScanConfig(excluded_dirs=()))
        assert ".git" in merged
        assert "node_modules" in merged


class TestDiscover:
    def test_counts_only_source_and_manifest(self, sample_tree: Path) -> None:
        result = discover(sample_tree)
        assert result.files_scanned == 3  # main.py, sign.c, requirements.txt
        assert result.files_ignored == 1  # notes.txt
        assert result.dirs_excluded == 2  # .git, node_modules
        assert result.languages == {SourceLanguage.PYTHON, SourceLanguage.C}
        assert result.bytes_scanned > 0

    def test_records_relative_posix_paths(self, sample_tree: Path) -> None:
        result = discover(sample_tree)
        paths = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert paths == {"src/app/main.py", "src/app/sign.c"}
        assert all("\\" not in path and not path.startswith("/") for path in paths)

    def test_records_excluded_directories_with_reason(self, sample_tree: Path) -> None:
        result = discover(sample_tree)
        excluded = {e.path: e.reason for e in result.entries if e.entry_type == ENTRY_EXCLUDED_DIR}
        assert excluded == {".git": "excluded_directory", "node_modules": "excluded_directory"}

    def test_manifest_is_recorded_without_language(self, sample_tree: Path) -> None:
        result = discover(sample_tree)
        manifests = [e for e in result.entries if e.entry_type == ENTRY_MANIFEST]
        assert [(m.path, m.language) for m in manifests] == [("requirements.txt", None)]

    def test_large_file_is_skipped_with_reason(self, tmp_path: Path) -> None:
        root = tmp_path / "big"
        root.mkdir()
        (root / "huge.py").write_text("x" * 2048, encoding="utf-8")
        result = discover(root, ScanConfig(max_file_size_bytes=1024))
        assert result.files_scanned == 0
        assert result.files_skipped == 1
        assert result.entries[0].reason == "file_too_large"

    def test_depth_limit_truncates_and_warns(self, tmp_path: Path) -> None:
        root = tmp_path / "deep"
        deep = root / "a" / "b" / "c"
        deep.mkdir(parents=True)
        (deep / "deep.py").write_text("x", encoding="utf-8")
        result = discover(root, ScanConfig(max_depth=1))
        assert result.files_scanned == 0
        assert result.truncated is True
        assert any("maximum depth" in warning for warning in result.warnings)

    def test_enabled_languages_filter(self, sample_tree: Path) -> None:
        result = discover(sample_tree, ScanConfig(enabled_languages=(SourceLanguage.PYTHON,)))
        paths = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert paths == {"src/app/main.py"}
        # The manifest is language-neutral and still recorded.
        assert any(entry.entry_type == ENTRY_MANIFEST for entry in result.entries)

    def test_entry_cap_marks_truncated(self, tmp_path: Path) -> None:
        root = tmp_path / "many"
        root.mkdir()
        for index in range(10):
            (root / f"f{index}.py").write_text("x", encoding="utf-8")
        result = discover(root, max_entries=3)
        assert len(result.entries) == 3
        assert result.truncated is True
        assert result.files_scanned == 10  # counted, even when not stored

    def test_cancel_event_stops_traversal(self, tmp_path: Path) -> None:
        root = tmp_path / "cancel"
        root.mkdir()
        (root / "a.py").write_text("x", encoding="utf-8")
        event = threading.Event()
        event.set()
        with pytest.raises(ScanCancelledError):
            discover(root, cancel_event=event)

    def test_cancelled_traversal_keeps_partial_result(self, tmp_path: Path) -> None:
        root = tmp_path / "partial"
        root.mkdir()
        (root / "a.py").write_text("x", encoding="utf-8")
        event = threading.Event()
        event.set()
        accumulator = DiscoveryResult()
        with pytest.raises(ScanCancelledError):
            discover(root, cancel_event=event, result=accumulator)
        assert accumulator.files_scanned == 0

    def test_missing_root_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            discover(tmp_path / "absent")

    def test_file_as_root_raises(self, tmp_path: Path) -> None:
        target = tmp_path / "file.py"
        target.write_text("x", encoding="utf-8")
        with pytest.raises(NotADirectoryError):
            discover(target)

    def test_progress_callback_receives_counts(self, sample_tree: Path) -> None:
        seen: list[int] = []
        discover(sample_tree, progress=seen.append)
        assert seen  # at least one directory visited
        assert max(seen) == 3


class TestGitIgnoreParsing:
    def test_common_patterns_and_last_match_wins(self) -> None:
        rules = gitignore.GitIgnore.parse(
            "\n".join(
                [
                    "# generated by hand",
                    "",
                    "*.pyc",
                    "!important.pyc",
                    "/build/",
                    "docs/**/generated/",
                    "src/[ab].c",
                ]
            ),
            base="",
        )
        assert rules.decision("cache/a.pyc", is_dir=False) is True
        assert rules.decision("important.pyc", is_dir=False) is False
        assert rules.decision("build", is_dir=True) is True
        assert rules.decision("src/nested/build", is_dir=True) is None
        assert rules.decision("docs/generated", is_dir=True) is True
        assert rules.decision("docs/api/generated", is_dir=True) is True
        assert rules.decision("src/a.c", is_dir=False) is True
        assert rules.decision("src/c.c", is_dir=False) is None
        # A directory-only rule must not silently drop a same-named file.
        assert rules.decision("build", is_dir=False) is None

    def test_nearer_gitignore_overrides_the_root_one(self) -> None:
        root = gitignore.GitIgnore.parse("*.py\n!keep.py\n", base="")
        nested = gitignore.GitIgnore.parse("!secret.py\n", base="pkg")

        chain = [root, nested]
        assert gitignore.is_ignored(chain, "pkg/a.py", is_dir=False) is True
        assert gitignore.is_ignored(chain, "pkg/keep.py", is_dir=False) is False
        assert gitignore.is_ignored(chain, "pkg/secret.py", is_dir=False) is False
        # The nested file is scoped to its own directory.
        assert gitignore.is_ignored(chain, "secret.py", is_dir=False) is True


class TestGitIgnoreScope:
    @staticmethod
    def _tree(root: Path) -> None:
        (root / "generated").mkdir()
        (root / "src").mkdir()
        (root / ".gitignore").write_text("ignored.py\ngenerated/\n", encoding="utf-8")
        (root / "ignored.py").write_text("x", encoding="utf-8")
        (root / "kept.py").write_text("x", encoding="utf-8")
        (root / "generated" / "gen.py").write_text("x", encoding="utf-8")
        (root / "src" / "use.py").write_text("x", encoding="utf-8")

    def test_ignored_files_and_directories_are_excluded_by_default(self, tmp_path: Path) -> None:
        root = tmp_path / "ignored"
        root.mkdir()
        self._tree(root)

        result = discover(root)

        scanned = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert scanned == {"kept.py", "src/use.py"}
        assert result.files_gitignored == 1
        assert result.dirs_gitignored == 1
        assert any(
            entry.path == "generated" and entry.reason == "gitignore"
            for entry in result.entries
            if entry.entry_type == ENTRY_EXCLUDED_DIR
        )

    def test_gitignore_can_be_disabled_deliberately(self, tmp_path: Path) -> None:
        root = tmp_path / "not_ignored"
        root.mkdir()
        self._tree(root)

        result = discover(root, ScanConfig(respect_gitignore=False))

        scanned = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert scanned == {"ignored.py", "kept.py", "generated/gen.py", "src/use.py"}
        assert result.files_gitignored == 0
        assert result.dirs_gitignored == 0

    def test_nested_rules_can_re_include_a_file(self, tmp_path: Path) -> None:
        root = tmp_path / "nested"
        (root / "pkg").mkdir(parents=True)
        (root / ".gitignore").write_text("*.py\n", encoding="utf-8")
        (root / "pkg" / ".gitignore").write_text("!secret.py\n", encoding="utf-8")
        (root / "pkg" / "secret.py").write_text("x", encoding="utf-8")
        (root / "pkg" / "other.py").write_text("x", encoding="utf-8")
        (root / "top.py").write_text("x", encoding="utf-8")

        result = discover(root)

        scanned = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert scanned == {"pkg/secret.py"}
        assert result.files_gitignored == 2


class TestSymlinks:
    """Symlink behaviour is host dependent; skip only when the host cannot
    express the case, and never mask an unrelated error."""

    @staticmethod
    def _link(link: Path, target: Path) -> None:
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError) as exc:  # pragma: no cover - host dependent
            if getattr(exc, "winerror", None) == 1314 or isinstance(exc, PermissionError):
                pytest.skip(f"host cannot create symlinks: {exc}")
            raise

    def test_symlink_skipped_by_default(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        target = tmp_path / "target.py"
        target.write_text("x", encoding="utf-8")
        self._link(root / "link.py", target)

        result = discover(root)
        assert result.files_scanned == 0
        assert any(entry.reason == "symlink_not_followed" for entry in result.entries)

    def test_escape_is_rejected_when_following(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "secret.py").write_text("secret", encoding="utf-8")
        self._link(root / "jump", outside)

        result = discover(root, ScanConfig(follow_symlinks=True))
        assert result.files_scanned == 0
        assert any(entry.reason == "symlink_outside_root" for entry in result.entries)
        assert any("outside project root" in warning for warning in result.warnings)

    def test_link_inside_root_is_followed(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        (root / "real.py").write_text("x", encoding="utf-8")
        self._link(root / "alias.py", root / "real.py")

        result = discover(root, ScanConfig(follow_symlinks=True))
        scanned = {entry.path for entry in result.entries if entry.entry_type == ENTRY_SOURCE}
        assert scanned == {"real.py", "alias.py"}


class TestErrorHandling:
    def test_unreadable_directory_is_recorded(self, tmp_path: Path, monkeypatch) -> None:
        root = tmp_path / "root"
        (root / "locked").mkdir(parents=True)
        (root / "locked" / "a.py").write_text("x", encoding="utf-8")
        (root / "ok.py").write_text("y", encoding="utf-8")

        real_scandir = __import__("os").scandir

        def guarded(path):  # type: ignore[no-untyped-def]
            if Path(path).name == "locked":
                raise PermissionError(13, "Permission denied")
            return real_scandir(path)

        monkeypatch.setattr("cryptaloom.discovery.walker.os.scandir", guarded)
        result = discover(root)

        assert result.files_scanned == 1
        assert result.errors
        assert any(entry.entry_type == ENTRY_ERROR for entry in result.entries)
