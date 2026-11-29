#!/usr/bin/env python3
"""Check relative Markdown links (and anchors where cheap) across the repo.

Usage: python scripts/check_docs_links.py [--anchors]
Exit code 1 when a relative file link cannot be resolved.
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "build",
    "release",
    "release-test",
    ".pytest_cache",
    "__pycache__",
}
#: Third-party sources cached for benchmark gates. Their own docs contain many
#: relative links that only resolve inside the upstream repository, so scanning
#: them reports failures this project cannot fix.
SKIP_PREFIXES = (("benchmarks", "corpus-cache"),)
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$", re.M)
HTML_ID_RE = re.compile(r'<a\s+id="([^"]+)"')


def iter_docs(root: Path):
    for path in root.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        relative = path.relative_to(root)
        if any(relative.parts[: len(prefix)] == prefix for prefix in SKIP_PREFIXES):
            continue
        yield path


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"`", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff\- ]", "", text)
    return re.sub(r"\s+", "-", text)


def headings(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    found = {slugify(h) for h in HEADING_RE.findall(text)}
    found.update(HTML_ID_RE.findall(text))
    return found


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    check_anchors = "--anchors" in sys.argv
    broken, anchor_warn, checked = [], [], 0
    heading_cache: dict[Path, set[str]] = {}

    for doc in iter_docs(root):
        text = doc.read_text(encoding="utf-8", errors="ignore")
        for raw in LINK_RE.findall(text):
            if raw.startswith(("http://", "https://", "mailto:", "#", "<")):
                continue
            checked += 1
            link, _, anchor = raw.partition("#")
            link = urllib.parse.unquote(link)
            target = (doc.parent / link).resolve()
            if not target.exists():
                broken.append(f"{doc.relative_to(root)} -> {raw}")
                continue
            if check_anchors and anchor and target.suffix == ".md":
                if target not in heading_cache:
                    heading_cache[target] = headings(target)
                if anchor.lower() not in heading_cache[target]:
                    anchor_warn.append(f"{doc.relative_to(root)} -> {raw}")

    doc_count = sum(1 for _ in iter_docs(root))
    print(
        f"docs={doc_count} relative_links={checked} "
        f"broken={len(broken)} anchor_warnings={len(anchor_warn)}"
    )
    for item in broken:
        print("BROKEN", item)
    for item in anchor_warn:
        print("ANCHOR?", item)
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
