#!/usr/bin/env python3
"""Build the v1.1 Python distribution artifacts.

Outputs a wheel that contains the compiled Web UI, an sdist that carries the
same ``apps/web/dist`` (so a wheel rebuilt from the sdist keeps the UI), the
Windows/Linux install scripts, and a SHA-256 manifest. The optional Electron
shell is built on its target operating system with ``npm run dist:win|dist:linux
--workspace cryptaloom-desktop``; see ``docs/architecture/distribution.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NPM = shutil.which("npm") or "npm"


def _run(command: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print(f"+ {' '.join(command)}")
    subprocess.run(command, cwd=cwd, env=env, check=True)  # noqa: S603 - fixed build commands


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(ROOT / "release"))
    parser.add_argument("--skip-web", action="store_true", help="reuse an existing apps/web/dist")
    args = parser.parse_args()

    output = Path(args.output_dir).expanduser().resolve()
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    if not args.skip_web:
        if not (ROOT / "node_modules").is_dir():
            _run([NPM, "ci"])
        _run([NPM, "run", "build"])

    static = ROOT / "apps" / "web" / "dist" / "index.html"
    if not static.is_file():
        raise SystemExit("apps/web/dist/index.html is missing; build the Web UI first")

    environment = os.environ.copy()
    environment["CRYPTALOOM_REQUIRE_WEB"] = "1"
    _run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            ".",
            "--no-deps",
            "--wheel-dir",
            str(output),
        ],
        env=environment,
    )
    # The sdist must carry apps/web/dist as well; REQUIRE_WEB makes a missing
    # Web build fail here instead of shipping an API-only source distribution.
    _run(
        [sys.executable, "-m", "build", "--sdist", "--outdir", str(output)],
        env=environment,
    )

    for name in ("windows", "linux"):
        shutil.copytree(ROOT / "packaging" / name, output / "install" / name)

    checksums: list[tuple[str, str]] = []
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS":
            checksums.append((_sha256(path), str(path.relative_to(output)).replace("\\", "/")))
    (output / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for digest, name in checksums),
        encoding="utf-8",
    )

    print(f"\nrelease directory: {output}")
    for digest, name in checksums:
        print(f"  {digest[:16]}…  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
