"""``.gitignore`` support for the file walker (PROJECT_PLAN §12 v0.2 item 6).

Why this exists: generated code, vendored SDKs and build output are the largest
source of noise in a static crypto scan. Every one of them produces findings
that look identical to hand-written calls, so "ignore what the project already
ignores" is a correctness feature, not a convenience.

Scope and honesty:

* only ``.gitignore`` files inside the project root are read - the user's global
  git config and ``.git/info/exclude`` are deliberately not consulted, because a
  scan must depend only on what was authorised;
* the supported syntax is the commonly used subset: comments, blank lines,
  ``!`` negation, ``/`` anchoring, trailing ``/`` for directories, ``*``, ``**``,
  ``?`` and ``[...]`` character classes;
* patterns are matched against POSIX-style paths relative to the ``.gitignore``
  that declared them, and the last matching pattern wins - same as git.

What it does not do: escaped leading ``#``/``!`` (``\\#``), backslash escapes
inside patterns, and ``**`` in positions other than a whole path segment. Those
are recorded in ``docs/detection-boundaries.md`` §10 rather than silently
approximated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

GITIGNORE_NAME = ".gitignore"


@dataclass(frozen=True, slots=True)
class _Pattern:
    regex: re.Pattern[str]
    negated: bool
    directory_only: bool


class GitIgnore:
    """The compiled rules of one ``.gitignore`` file."""

    __slots__ = ("_patterns", "base")

    def __init__(self, base: str, patterns: list[_Pattern]) -> None:
        #: POSIX path of the directory that owns this file ("" for the root).
        self.base = base
        self._patterns = tuple(patterns)

    def __len__(self) -> int:
        return len(self._patterns)

    @classmethod
    def parse(cls, text: str, *, base: str) -> GitIgnore:
        patterns = [p for line in text.splitlines() if (p := _parse_line(line)) is not None]
        return cls(base, patterns)

    def decision(self, relative_path: str, *, is_dir: bool) -> bool | None:
        """Return ``True``/``False`` for the last matching rule, ``None`` if none matched."""
        result: bool | None = None
        for pattern in self._patterns:
            if pattern.directory_only and not is_dir:
                continue
            if pattern.regex.match(relative_path):
                result = not pattern.negated
        return result


def load(directory: Path, *, base: str) -> GitIgnore | None:
    """Read ``directory/.gitignore`` if present; ``None`` when there is none."""
    path = directory / GITIGNORE_NAME
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None
    except OSError:
        # An unreadable ignore file must not abort the scan; it means we scan
        # more than the project intended, which is the safe direction.
        return None
    return GitIgnore.parse(text, base=base)


def _parse_line(raw: str) -> _Pattern | None:
    line = raw.rstrip("\r\n")
    if not line.strip():
        return None
    if line.startswith("#"):
        return None
    # Trailing spaces are insignificant unless escaped; we do not support the
    # escape form, so trimming is the documented behaviour.
    line = line.rstrip()
    negated = line.startswith("!")
    if negated:
        line = line[1:]
    if not line:
        return None
    directory_only = line.endswith("/")
    if directory_only:
        line = line[:-1]
    if not line:
        return None
    anchored = "/" in line
    if line.startswith("/"):
        line = line[1:]
    body = _translate(line)
    prefix = "^" if anchored else "^(?:.*/)?"
    return _Pattern(re.compile(prefix + body + "$"), negated, directory_only)


def _translate(pattern: str) -> str:
    """Convert one gitignore glob into a regular expression body."""
    out: list[str] = []
    index = 0
    length = len(pattern)
    while index < length:
        char = pattern[index]
        if char == "*":
            if pattern.startswith("**", index):
                end = index + 2
                if end < length and pattern[end] == "/":
                    # ``a/**/b`` also matches ``a/b``: zero directories.
                    out.append("(?:.*/)?")
                    index = end + 1
                else:
                    out.append(".*")
                    index = end
            else:
                out.append("[^/]*")
                index += 1
        elif char == "?":
            out.append("[^/]")
            index += 1
        elif char == "[":
            index = _translate_class(pattern, index, out)
        else:
            out.append(re.escape(char))
            index += 1
    return "".join(out)


def _translate_class(pattern: str, start: int, out: list[str]) -> int:
    """Translate a ``[...]`` class; an unterminated class is a literal ``[``."""
    index = start + 1
    length = len(pattern)
    if index < length and pattern[index] in "!^":
        index += 1
    if index < length and pattern[index] == "]":
        index += 1
    while index < length and pattern[index] != "]":
        index += 1
    if index >= length:
        out.append(re.escape("["))
        return start + 1
    body = pattern[start + 1 : index]
    if body.startswith("!"):
        body = "^" + body[1:]
    out.append(f"[{body}]")
    return index + 1


def is_ignored(chain: list[GitIgnore], relative_path: str, *, is_dir: bool) -> bool:
    """Evaluate a path against a root-to-leaf chain of ignore files.

    Deeper files override shallower ones, which is why the chain is evaluated in
    order instead of returning on the first hit.
    """
    ignored = False
    for source in chain:
        if source.base:
            prefix = source.base + "/"
            if not relative_path.startswith(prefix):
                continue
            scoped = relative_path[len(prefix) :]
        else:
            scoped = relative_path
        decision = source.decision(scoped, is_dir=is_dir)
        if decision is not None:
            ignored = decision
    return ignored
