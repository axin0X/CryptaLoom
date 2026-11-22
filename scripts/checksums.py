"""Write a deterministic SHA-256 manifest for a release directory."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    output = (args.output or root / "SHA256SUMS").resolve()
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path != output and path.name != "SHA256SUMS":
            rows.append((sha256(path), path.relative_to(root).as_posix()))
    output.write_text("".join(f"{digest}  {name}\n" for digest, name in rows), encoding="utf-8")
    print(f"wrote {len(rows)} checksums to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
