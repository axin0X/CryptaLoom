"""File discovery.

This module answers one question honestly: *which files did the tool actually
look at?* It performs no cryptography analysis - that lives in
``cryptaloom.detection`` - but the scope it records is what every finding is
qualified against, so the numbers here must come from a real traversal and
nothing else (PROJECT_PLAN §12 v0.1 acceptance: "扫描范围和文件数量来自实际文件遍历").

Safety properties (PROJECT_PLAN §10.2, §11.2):

* traversal never leaves the authorised root: symlinks are skipped by default,
  and when the user opts in each target is checked with
  :func:`~cryptaloom.core.paths.ensure_within_root`;
* depth, file size and entry counts are bounded so a hostile tree cannot make
  the scanner run forever or fill the disk with records;
* a permission error on one file is recorded and traversal continues;
* a cancelled scan raises :class:`ScanCancelledError` instead of pretending it
  finished.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from cryptaloom.core.enums import SourceLanguage
from cryptaloom.core.errors import PathEscapeError, ScanCancelledError
from cryptaloom.core.models import ScanConfig
from cryptaloom.core.paths import ensure_within_root, is_within_root
from cryptaloom.discovery import gitignore

#: Directory names that are never worth scanning. Compared case-insensitively
#: on every platform so Windows and Linux produce the same scope (PROJECT_PLAN
#: §10.4). Users can extend - never shorten - this list.
DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        "dist",
        "build",
        "target",
        ".idea",
        ".vscode",
    }
)

SOURCE_EXTENSIONS: dict[str, SourceLanguage] = {
    ".py": SourceLanguage.PYTHON,
    ".pyi": SourceLanguage.PYTHON,
    ".c": SourceLanguage.C,
    ".h": SourceLanguage.C,
    ".cc": SourceLanguage.CPP,
    ".cpp": SourceLanguage.CPP,
    ".cxx": SourceLanguage.CPP,
    ".hpp": SourceLanguage.CPP,
    ".hh": SourceLanguage.CPP,
    ".hxx": SourceLanguage.CPP,
    ".js": SourceLanguage.JAVASCRIPT,
    ".jsx": SourceLanguage.JAVASCRIPT,
    ".mjs": SourceLanguage.JAVASCRIPT,
    ".cjs": SourceLanguage.JAVASCRIPT,
    ".ts": SourceLanguage.TYPESCRIPT,
    ".tsx": SourceLanguage.TYPESCRIPT,
    ".mts": SourceLanguage.TYPESCRIPT,
    ".cts": SourceLanguage.TYPESCRIPT,
    ".java": SourceLanguage.JAVA,
    ".go": SourceLanguage.GO,
    ".rs": SourceLanguage.RUST,
}

#: Dependency manifests. They carry no language of their own but they are the
#: evidence base for v0.4 dependency analysis, so v0.1 records their presence.
MANIFEST_NAMES: frozenset[str] = frozenset(
    {
        "requirements.txt",
        "requirements-dev.txt",
        "pyproject.toml",
        "poetry.lock",
        "pipfile",
        "pipfile.lock",
        "setup.py",
        "setup.cfg",
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "go.mod",
        "go.sum",
        "cargo.toml",
        "cargo.lock",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "cmakelists.txt",
        "makefile",
        "conanfile.txt",
        "conanfile.py",
        "vcpkg.json",
    }
)

#: Hard ceiling on stored entries per scan. A 500k-file monorepo must not turn
#: one scan into a multi-hundred-megabyte table.
MAX_ENTRIES_PER_SCAN = 20_000

#: Hard ceiling on recorded errors; further errors are counted but not stored.
MAX_RECORDED_ERRORS = 200

ENTRY_SOURCE = "source"
ENTRY_MANIFEST = "manifest"
ENTRY_EXCLUDED_DIR = "excluded_dir"
ENTRY_SKIPPED = "skipped"
ENTRY_ERROR = "error"

_KIND_IGNORE = "ignore"


@dataclass(frozen=True, slots=True)
class ScanEntry:
    """One recorded observation about the traversal."""

    path: str
    entry_type: str
    language: str | None = None
    size_bytes: int | None = None
    reason: str | None = None


@dataclass(slots=True)
class DiscoveryResult:
    """What a traversal actually covered."""

    entries: list[ScanEntry] = field(default_factory=list)
    languages: set[SourceLanguage] = field(default_factory=set)
    files_scanned: int = 0
    bytes_scanned: int = 0
    files_skipped: int = 0
    dirs_excluded: int = 0
    files_ignored: int = 0
    #: Files pruned because a ``.gitignore`` in the project said so. Kept apart
    #: from ``files_ignored`` (manifests, binaries, language filter) so a report
    #: can say *why* the scope shrank.
    files_gitignored: int = 0
    dirs_gitignored: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    truncated: bool = False
    #: Manifest files counted in ``files_scanned``. Kept apart from source
    #: files so a coverage report can explain the eligible/scanned gap.
    manifests_scanned: int = 0
    #: File entries counted but not stored because the entry cap was hit.
    entries_dropped_files: int = 0
    #: Directory entries counted but not stored because the entry cap was hit.
    entries_dropped_dirs: int = 0
    #: Subset of ``entries_dropped_files`` that were eligible source files:
    #: counted in ``files_scanned`` but never stored, hence never analysed.
    #: This is the honest "truncated file count" for the entry limit.
    source_files_dropped: int = 0
    #: Directories pruned by ``max_depth``. Their contents were never
    #: enumerated, so the number of files inside them is unknown.
    depth_limited_dirs: int = 0

    def language_names(self) -> tuple[str, ...]:
        return tuple(sorted(language.value for language in self.languages))


ProgressCallback = Callable[[int], None]


def classify_file(name: str) -> tuple[str, SourceLanguage | None]:
    """Return ``(entry_kind, language)`` for a file name.

    ``entry_kind`` is ``source``, ``manifest`` or ``ignore``.
    """
    lower = name.lower()
    if lower in MANIFEST_NAMES or lower.endswith(".lockfile"):
        return ENTRY_MANIFEST, None
    language = SOURCE_EXTENSIONS.get(Path(lower).suffix)
    if language is not None:
        return ENTRY_SOURCE, language
    return _KIND_IGNORE, None


def effective_exclusions(config: ScanConfig) -> frozenset[str]:
    """Merge the built-in exclusion list with the project's extras."""
    extras = {item.strip().lower() for item in config.excluded_dirs if item.strip()}
    return DEFAULT_EXCLUDED_DIRS | extras


class _IgnoreIndex:
    """Lazy, cached root-to-leaf ``.gitignore`` chains for one traversal."""

    __slots__ = ("_cache", "_enabled", "_root")

    def __init__(self, root: Path, *, enabled: bool) -> None:
        self._root = root
        self._enabled = enabled
        self._cache: dict[Path, list[gitignore.GitIgnore]] = {}

    def chain(self, directory: Path) -> list[gitignore.GitIgnore]:
        if not self._enabled:
            return []
        cached = self._cache.get(directory)
        if cached is not None:
            return cached
        if directory == self._root:
            chain: list[gitignore.GitIgnore] = []
            base = ""
        else:
            chain = list(self.chain(directory.parent))
            base = _display(directory, self._root)
        found = gitignore.load(directory, base=base)
        if found is not None:
            chain.append(found)
        self._cache[directory] = chain
        return chain


def discover(
    root: Path,
    config: ScanConfig | None = None,
    *,
    cancel_event: threading.Event | None = None,
    progress: ProgressCallback | None = None,
    max_entries: int = MAX_ENTRIES_PER_SCAN,
    result: DiscoveryResult | None = None,
) -> DiscoveryResult:
    """Walk ``root`` and record what was scanned, skipped and excluded.

    Args:
        root: authorised project root.
        config: scan scope and limits.
        cancel_event: checked between entries; when set, traversal stops with
            :class:`ScanCancelledError`.
        progress: called with the running file count after each directory.
        max_entries: cap on stored entries.
        result: optional accumulator. Pass one when partial scope must survive
            a cancellation, because the raised exception carries no data.

    Raises:
        ScanCancelledError: when ``cancel_event`` is set during traversal.
        FileNotFoundError: when ``root`` does not exist.
        NotADirectoryError: when ``root`` is not a directory.
    """
    settings = config or ScanConfig()
    excluded = effective_exclusions(settings)
    result = DiscoveryResult() if result is None else result

    if not root.exists():
        raise FileNotFoundError(f"project root does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"project root is not a directory: {root}")

    seen_dirs: set[str] = set()
    stack: list[tuple[Path, int]] = [(root, 0)]
    ignore_index = _IgnoreIndex(root, enabled=settings.respect_gitignore)

    while stack:
        current, depth = stack.pop()
        if _is_cancelled(cancel_event):
            raise ScanCancelledError("scan cancelled by user")

        try:
            real_current = os.path.realpath(current)
        except OSError as exc:  # pragma: no cover - host specific
            result.errors.append(f"{_display(current, root)}: cannot resolve directory: {exc}")
            continue
        if real_current in seen_dirs:
            # A symlink loop or a directory reachable twice: visit it once.
            continue
        seen_dirs.add(real_current)

        listed = _list_directory(current, root, result)
        if listed is None:
            continue

        subdirs: list[tuple[Path, int]] = []
        ignore_chain = ignore_index.chain(current)
        for item in listed:
            if _is_cancelled(cancel_event):
                raise ScanCancelledError("scan cancelled by user")

            decision = _classify_entry(item, settings, root, result)
            if decision is None:
                continue
            kind, target = decision
            relative = _display(target, root)

            if kind == "directory":
                name_lower = item.name.lower()
                if name_lower in excluded:
                    result.dirs_excluded += 1
                    _add_entry(
                        result,
                        target,
                        root,
                        ENTRY_EXCLUDED_DIR,
                        reason="excluded_directory",
                        max_entries=max_entries,
                    )
                    continue
                if ignore_chain and gitignore.is_ignored(ignore_chain, relative, is_dir=True):
                    result.dirs_gitignored += 1
                    _add_entry(
                        result,
                        target,
                        root,
                        ENTRY_EXCLUDED_DIR,
                        reason="gitignore",
                        max_entries=max_entries,
                    )
                    continue
                if depth + 1 > settings.max_depth:
                    result.truncated = True
                    result.depth_limited_dirs += 1
                    result.warnings.append(
                        f"maximum depth {settings.max_depth} reached at {_display(target, root)}"
                    )
                    _add_entry(
                        result,
                        target,
                        root,
                        ENTRY_EXCLUDED_DIR,
                        reason="max_depth_reached",
                        max_entries=max_entries,
                    )
                    continue
                subdirs.append((target, depth + 1))
                continue

            _handle_file(
                item,
                target,
                root,
                settings,
                result,
                max_entries=max_entries,
                is_symlink=kind == "symlink",
                ignore_chain=ignore_chain,
                relative=relative,
            )

        for subdir in reversed(subdirs):
            stack.append(subdir)

        if progress is not None:
            progress(result.files_scanned)

    return result


def _list_directory(
    path: Path, root: Path, result: DiscoveryResult
) -> list[os.DirEntry[str]] | None:
    try:
        return sorted(os.scandir(path), key=lambda item: item.name.lower())
    except PermissionError as exc:
        _record_error(result, path, root, f"permission denied: {exc.strerror or 'denied'}")
        return None
    except OSError as exc:
        _record_error(result, path, root, f"cannot list directory: {exc.strerror or exc}")
        return None


def _classify_entry(
    item: os.DirEntry[str],
    settings: ScanConfig,
    root: Path,
    result: DiscoveryResult,
) -> tuple[str, Path] | None:
    """Return ``(kind, path)`` for a directory entry, or ``None`` to skip it.

    ``kind`` is ``directory``, ``file`` or ``symlink`` (a followed link that
    points at a regular file).
    """
    path = Path(item.path)
    try:
        is_symlink = item.is_symlink()
    except OSError as exc:
        _record_error(result, path, root, f"cannot stat: {exc.strerror or exc}")
        return None

    if is_symlink:
        if not settings.follow_symlinks:
            if classify_file(item.name)[0] != _KIND_IGNORE:
                result.files_skipped += 1
                _add_entry(
                    result,
                    path,
                    root,
                    ENTRY_SKIPPED,
                    reason="symlink_not_followed",
                )
            return None
        if not _link_stays_inside(path, root, result):
            return None
        try:
            if path.is_dir():
                return "directory", path
            if path.is_file():
                return "symlink", path
        except OSError as exc:
            _record_error(result, path, root, f"cannot stat symlink target: {exc.strerror or exc}")
        return None

    try:
        if item.is_dir(follow_symlinks=False):
            return "directory", path
        if item.is_file(follow_symlinks=False):
            return "file", path
    except OSError as exc:
        _record_error(result, path, root, f"cannot stat: {exc.strerror or exc}")
    return None


def _handle_file(
    item: os.DirEntry[str],
    path: Path,
    root: Path,
    settings: ScanConfig,
    result: DiscoveryResult,
    *,
    max_entries: int,
    is_symlink: bool,
    ignore_chain: list[gitignore.GitIgnore],
    relative: str,
) -> None:
    if ignore_chain and gitignore.is_ignored(ignore_chain, relative, is_dir=False):
        result.files_gitignored += 1
        return

    kind, language = classify_file(item.name)
    try:
        size = path.stat().st_size if is_symlink else item.stat(follow_symlinks=False).st_size
    except OSError as exc:
        _record_error(result, path, root, f"cannot stat file: {exc.strerror or exc}")
        return

    if size > settings.max_file_size_bytes:
        result.files_skipped += 1
        _add_entry(
            result,
            path,
            root,
            ENTRY_SKIPPED,
            size_bytes=size,
            reason="file_too_large",
            max_entries=max_entries,
        )
        return

    if kind == _KIND_IGNORE:
        result.files_ignored += 1
        return

    if (
        settings.enabled_languages
        and language is not None
        and language not in settings.enabled_languages
    ):
        result.files_ignored += 1
        return

    result.files_scanned += 1
    result.bytes_scanned += size
    if kind == ENTRY_MANIFEST:
        result.manifests_scanned += 1
    if language is not None:
        result.languages.add(language)
    _add_entry(
        result,
        path,
        root,
        kind,
        language=language.value if language is not None else None,
        size_bytes=size,
        max_entries=max_entries,
    )


def _link_stays_inside(path: Path, root: Path, result: DiscoveryResult) -> bool:
    """Reject a symlink whose target escapes the authorised root."""
    try:
        ensure_within_root(path, root)
    except PathEscapeError:
        result.files_skipped += 1
        _add_entry(result, path, root, ENTRY_SKIPPED, reason="symlink_outside_root")
        warning = f"symlink outside project root not followed: {_display(path, root)}"
        if warning not in result.warnings:
            result.warnings.append(warning)
        return False
    return True


def _record_error(result: DiscoveryResult, path: Path, root: Path, message: str) -> None:
    if len(result.errors) < MAX_RECORDED_ERRORS:
        result.errors.append(f"{_display(path, root)}: {message}")
    _add_entry(result, path, root, ENTRY_ERROR, reason=message)


def _add_entry(
    result: DiscoveryResult,
    path: Path,
    root: Path,
    entry_type: str,
    *,
    language: str | None = None,
    size_bytes: int | None = None,
    reason: str | None = None,
    max_entries: int = MAX_ENTRIES_PER_SCAN,
) -> None:
    if len(result.entries) >= max_entries:
        if not result.truncated:
            result.warnings.append(
                f"entry limit reached ({max_entries}); further entries are counted but not stored"
            )
        result.truncated = True
        if entry_type == ENTRY_EXCLUDED_DIR:
            result.entries_dropped_dirs += 1
        else:
            result.entries_dropped_files += 1
            if entry_type == ENTRY_SOURCE:
                result.source_files_dropped += 1
        return
    shown = _display(path, root)
    result.entries.append(
        ScanEntry(
            path=shown,
            entry_type=entry_type,
            language=language,
            size_bytes=size_bytes,
            reason=reason,
        )
    )


def _display(path: Path, root: Path) -> str:
    """Return the path *as traversed*, relative to the root.

    Deliberately does not resolve symlinks: an alias is a distinct location in
    the project, and collapsing it onto its target would make two entries share
    one path (and later, one primary key). Containment is enforced separately by
    :func:`_link_stays_inside` before a link is followed at all.
    """
    try:
        relative = path.relative_to(root)
    except ValueError:  # pragma: no cover - defensive, entries come from scandir
        return path.name
    posix = relative.as_posix()
    return posix if posix else "."


def _is_cancelled(event: threading.Event | None) -> bool:
    return event is not None and event.is_set()


def iter_entries_by_type(entries: Iterable[ScanEntry], entry_type: str) -> Iterable[ScanEntry]:
    """Filter stored entries by type (small helper for callers and tests)."""
    return (entry for entry in entries if entry.entry_type == entry_type)


def is_within_scanned_root(path: Path, root: Path) -> bool:
    """Expose the root-containment check for tests and adapters."""
    return is_within_root(path, root)
