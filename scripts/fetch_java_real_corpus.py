"""Fetch the pinned real-Java corpus into an ignored local cache.

The manifest contains only URLs, versions, licenses and SHA-256 digests.  The
source jars themselves stay in ``benchmarks/corpus-cache/java`` and are never
committed.  Extraction rejects absolute paths, ``..`` and symlink entries.

Usage:
    python scripts/fetch_java_real_corpus.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / "benchmarks" / "corpus" / "real-java.json"
CACHE = REPO_ROOT / "benchmarks" / "corpus-cache" / "java"
SCHEMA = "cryptaloom.java-real-corpus/v1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_members(archive: zipfile.ZipFile, target: Path) -> list[zipfile.ZipInfo]:
    members: list[zipfile.ZipInfo] = []
    root = target.resolve()
    for info in archive.infolist():
        name = info.filename
        if "\x00" in name:
            raise ValueError(f"archive entry contains NUL: {name!r}")
        posix = PurePosixPath(name)
        if posix.is_absolute() or ".." in posix.parts:
            raise ValueError(f"archive entry escapes target: {name!r}")
        destination = (target / Path(*posix.parts)).resolve()
        if root not in destination.parents and destination != root:
            raise ValueError(f"archive entry escapes target: {name!r}")
        if info.is_dir():
            continue
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise ValueError(f"archive entry is a symlink: {name!r}")
        if info.file_size > 32 * 1024 * 1024:
            raise ValueError(f"archive entry is too large: {name!r}")
        members.append(info)
    return members


def fetch(project: dict[str, object], destination: Path) -> None:
    url = str(project["url"])
    expected = str(project["sha256"])
    jar = destination / "sources.jar"
    destination.mkdir(parents=True, exist_ok=True)
    if not jar.is_file() or _sha256(jar) != expected:
        print(f"download {project['id']} {project['version']}")
        with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310
            data = response.read()
        jar.write_bytes(data)
    actual = _sha256(jar)
    if actual != expected:
        raise ValueError(f"{jar}: sha256 {actual} != expected {expected}")

    src = destination / "src"
    if src.is_dir() and any(src.rglob("*.java")):
        return
    if src.exists():
        raise ValueError(f"{src}: exists without Java sources; remove it manually")
    src.mkdir(parents=True)
    with zipfile.ZipFile(jar) as archive:
        members = _safe_members(archive, src)
        archive.extractall(src, members=members)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA:
        raise ValueError(f"{MANIFEST}: unsupported schema {manifest.get('schema')!r}")
    for project in manifest["projects"]:
        destination = args.cache / f"{project['id']}-{project['version']}"
        fetch(project, destination)
        count = sum(1 for _ in (destination / "src").rglob("*.java"))
        print(f"{project['id']} {project['version']}: {count} Java files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
