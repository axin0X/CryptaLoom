#!/usr/bin/env python3
"""Extract one CHANGELOG release section for GitHub Releases."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="version such as 1.1.0")
    parser.add_argument("--output", default="release-notes.md")
    args = parser.parse_args()

    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^## \[?{re.escape(args.version)}\]?(?: - [^\n]*)?\n(.*?)(?=^## |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        raise SystemExit(f"CHANGELOG has no section for {args.version}")
    body = match.group(1).strip()
    if not body:
        raise SystemExit(f"CHANGELOG section for {args.version} is empty")
    Path(args.output).write_text(body + "\n", encoding="utf-8")
    print(f"wrote {args.output} ({len(body)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
