#!/usr/bin/env python3
"""Build the self-contained CryptaLoom desktop installer.

The desktop app is no longer a shell that expects a separately installed
``cryptaloom`` command. This script builds the Web UI, freezes the CLI and API
into ``build/desktop-backend`` with PyInstaller, and lets electron-builder copy
that directory to ``resources/backend`` inside the installer.

Only the current platform can be built: PyInstaller does not cross-compile.
Run it from the repository virtual environment with the ``desktop-build``
extra installed (``pip install -e ".[desktop-build]"``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from platform import machine

ROOT = Path(__file__).resolve().parents[1]
WEB_DIST = ROOT / "apps" / "web" / "dist"
DESKTOP_DIR = ROOT / "apps" / "desktop"
BUILD_DIR = ROOT / "build"
BACKEND_DIST = BUILD_DIR / "desktop-backend-dist"
BACKEND_WORK = BUILD_DIR / "desktop-backend-work"
BACKEND_SPEC = BUILD_DIR / "desktop-backend-spec"
BACKEND_STAGING = BUILD_DIR / "desktop-backend"
RELEASE_DIR = ROOT / "release-desktop"
EXPECTED_ASAR_FILES = {
    "assets/icon.ico",
    "assets/icon.png",
    "help.html",
    "main.js",
    "package.json",
    "preload.js",
}


def run(command: list[str], cwd: Path = ROOT) -> None:
    """Run a build command in the foreground."""
    print(f"$ {shlex.join(str(part) for part in command)}", flush=True)
    subprocess.run(command, cwd=cwd, check=True)  # noqa: S603


def read_version() -> str:
    """Return one version shared by Python, root, Web and desktop manifests."""
    text = (ROOT / "src" / "cryptaloom" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if match is None:
        raise SystemExit("cannot read __version__ from src/cryptaloom/__init__.py")
    version = match.group(1)
    manifests = (
        ROOT / "package.json",
        ROOT / "apps" / "web" / "package.json",
        DESKTOP_DIR / "package.json",
    )
    for manifest in manifests:
        declared = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        if declared != version:
            raise SystemExit(
                f"{manifest.relative_to(ROOT)} declares {declared}, expected {version}"
            )
    return version


def current_target() -> str:
    if sys.platform == "win32":
        return "win"
    if sys.platform.startswith("linux"):
        return "linux"
    raise SystemExit("desktop installers are only configured for Windows and Linux")


def find_tool(*names: str) -> str:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    raise SystemExit(f"missing build tool: {' or '.join(names)}")


def ensure_web() -> None:
    if not (WEB_DIST / "index.html").is_file():
        raise SystemExit("apps/web/dist/index.html is missing; drop --skip-web or build the Web UI")


def build_web() -> None:
    npm = find_tool("npm.cmd" if os.name == "nt" else "npm", "npm")
    run([npm, "run", "build"], cwd=ROOT)
    if not (WEB_DIST / "index.html").is_file():
        raise SystemExit("the Web build did not produce apps/web/dist/index.html")


def write_windows_version_file(path: Path, version: str) -> None:
    parts = [int(part) for part in version.split(".")]
    parts = ([*parts, 0, 0, 0, 0])[:4]
    file_version = ", ".join(str(part) for part in parts)
    path.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({file_version}),
    prodvers=({file_version}),
    mask=0x3f,
    flags=0x0,
    OS=0x4,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'The CryptaLoom Authors'),
        StringStruct('FileDescription', 'CryptaLoom cryptographic discovery CLI'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', 'cryptaloom'),
        StringStruct('LegalCopyright', 'Copyright (c) 2026 The CryptaLoom Authors'),
        StringStruct('OriginalFilename', 'cryptaloom.exe'),
        StringStruct('ProductName', 'CryptaLoom'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""",
        encoding="utf-8",
    )


def source_revision() -> tuple[str, bool]:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain"],  # noqa: S607
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
        return commit, dirty
    except OSError, subprocess.CalledProcessError:
        return "unknown", False


def build_backend(version: str, target: str) -> Path:
    try:
        import PyInstaller  # noqa: F401
    except ModuleNotFoundError:
        raise SystemExit(
            "PyInstaller is not installed. Run "
            "'.venv/Scripts/python -m pip install -e \".[desktop-build]\"' first."
        ) from None

    for directory in (BACKEND_DIST, BACKEND_WORK, BACKEND_SPEC, BACKEND_STAGING):
        shutil.rmtree(directory, ignore_errors=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--console",
        "--name",
        "cryptaloom",
        "--log-level",
        "WARN",
        "--paths",
        str(ROOT / "src"),
        "--collect-all",
        "cryptaloom",
        "--add-data",
        f"{WEB_DIST}{os.pathsep}cryptaloom/web",
        "--distpath",
        str(BACKEND_DIST),
        "--workpath",
        str(BACKEND_WORK),
        "--specpath",
        str(BACKEND_SPEC),
    ]
    if target == "win":
        version_file = BACKEND_WORK / "version_info.txt"
        version_file.parent.mkdir(parents=True, exist_ok=True)
        write_windows_version_file(version_file, version)
        command.extend(
            [
                "--icon",
                str(DESKTOP_DIR / "assets" / "icon.ico"),
                "--version-file",
                str(version_file),
            ]
        )
    else:
        command.extend(["--icon", str(DESKTOP_DIR / "assets" / "icon.png")])
    command.append(str(ROOT / "src" / "cryptaloom" / "__main__.py"))
    run(command)

    produced = BACKEND_DIST / "cryptaloom"
    executable = produced / ("cryptaloom.exe" if target == "win" else "cryptaloom")
    if not executable.is_file():
        raise SystemExit(f"PyInstaller did not produce {executable}")
    shutil.copytree(produced, BACKEND_STAGING)
    shutil.copy2(ROOT / "LICENSE", BACKEND_STAGING / "LICENSE")

    frozen_executable = BACKEND_STAGING / executable.name
    revision, dirty = source_revision()
    files = [path for path in BACKEND_STAGING.rglob("*") if path.is_file()]
    manifest = {
        "schema": "cryptaloom.desktop-backend/v1",
        "version": version,
        "python": sys.version.split()[0],
        "platform": f"{sys.platform}-{machine()}",
        "built_at": datetime.now(UTC).isoformat(),
        "source_commit": revision,
        "source_dirty": dirty,
        "executable": frozen_executable.name,
        "executable_sha256": hashlib.sha256(frozen_executable.read_bytes()).hexdigest(),
        "file_count": len(files),
        "total_bytes": sum(path.stat().st_size for path in files),
    }
    (BACKEND_STAGING / "backend-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(
        "backend: "
        f"{manifest['file_count']} files, {manifest['total_bytes'] / (1024 * 1024):.1f} MiB, "
        f"sha256 {manifest['executable_sha256'][:12]}",
        flush=True,
    )
    return frozen_executable


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def smoke_backend(executable: Path, version: str) -> None:
    data_dir = Path(tempfile.mkdtemp(prefix="cryptaloom-desktop-smoke-"))
    port = free_port()
    environment = os.environ.copy()
    environment["CRYPTALOOM_DATA_DIR"] = str(data_dir)
    process = subprocess.Popen(  # noqa: S603
        [
            str(executable),
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + 30
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                stderr = process.stderr.read() if process.stderr else ""
                raise SystemExit(f"frozen backend exited during smoke test:\n{stderr}")
            try:
                with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=1) as response:
                    health = json.load(response)
                with opener.open(f"http://127.0.0.1:{port}/", timeout=1) as response:
                    index = response.read().decode("utf-8")
            except urllib.error.URLError, TimeoutError:
                time.sleep(0.25)
                continue
            if health.get("status") != "ok" or health.get("version") != version:
                raise SystemExit(f"unexpected health response: {health}")
            if version not in index:
                raise SystemExit(
                    "frozen backend served a Web UI without the expected version marker"
                )
            print(f"smoke: /api/health ok, Web UI served on 127.0.0.1:{port}", flush=True)
            return
        raise SystemExit("frozen backend did not become healthy within 30 seconds")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        shutil.rmtree(data_dir, ignore_errors=True)


def asar_entries(asar: Path) -> set[str]:
    node = find_tool("node")
    script = (
        "const asar=require('@electron/asar');"
        "process.stdout.write(JSON.stringify(asar.listPackage(process.argv[1])))"
    )
    result = subprocess.run(  # noqa: S603
        [node, "-e", script, str(asar)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return {entry.replace("\\", "/").lstrip("/") for entry in json.loads(result.stdout)}


def verify_package(target: str) -> Path:
    unpacked = RELEASE_DIR / ("win-unpacked" if target == "win" else "linux-unpacked")
    backend = unpacked / "resources" / "backend"
    executable = backend / ("cryptaloom.exe" if target == "win" else "cryptaloom")
    manifest = backend / "backend-manifest.json"
    asar = unpacked / "resources" / "app.asar"
    for path in (executable, manifest, asar):
        if not path.is_file():
            raise SystemExit(f"packaged layout is incomplete: {path} is missing")
    entries = asar_entries(asar)
    missing = EXPECTED_ASAR_FILES - entries
    if missing:
        raise SystemExit(f"app.asar is missing expected shell files: {sorted(missing)}")
    if "backend/cryptaloom.exe" in entries:
        raise SystemExit("the frozen backend must stay outside app.asar")
    print(
        f"layout: {unpacked.name} has app.asar and resources/backend "
        f"({executable.stat().st_size / (1024 * 1024):.1f} MiB executable)",
        flush=True,
    )
    return unpacked


def build_installer(target: str, pack_only: bool, unsigned_note: bool) -> None:
    if not (BACKEND_STAGING / "backend-manifest.json").is_file():
        raise SystemExit("build/desktop-backend is missing; run --backend-only first")
    node = find_tool("node")
    cli = ROOT / "node_modules" / "electron-builder" / "cli.js"
    if not cli.is_file():
        raise SystemExit(
            "electron-builder is not installed; run npm install at the repository root"
        )
    command = [node, str(cli)]
    if pack_only:
        command.append("--dir")
    elif target == "win":
        command.extend(["--win", "nsis"])
    else:
        command.extend(["--linux", "AppImage", "deb"])
    command.extend(["--publish", "never"])
    run(command, cwd=DESKTOP_DIR)
    verify_package(target)
    if (
        unsigned_note
        and target == "win"
        and not (os.environ.get("CSC_LINK") or os.environ.get("WIN_CSC_LINK"))
    ):
        print("signing: CSC_LINK is not set; this installer will be unsigned", flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksums(version: str, target: str) -> None:
    prefix = f"CryptaLoom-{version}-{target}-x64"
    artifacts = sorted(
        path
        for path in RELEASE_DIR.glob(f"{prefix}.*")
        if path.is_file() and path.suffix in {".exe", ".AppImage", ".deb", ".blockmap", ".yml"}
    )
    if not artifacts:
        raise SystemExit(f"no packaged artifacts matching {prefix}.*")
    lines = [f"{sha256(path)}  {path.name}" for path in artifacts]
    (RELEASE_DIR / "SHA256SUMS-desktop.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"checksums: {RELEASE_DIR / 'SHA256SUMS-desktop.txt'}", flush=True)


def write_build_report(version: str, target: str) -> None:
    manifest_path = BACKEND_STAGING / "backend-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifacts = []
    for path in sorted(RELEASE_DIR.glob(f"CryptaLoom-{version}-{target}-x64.*")):
        if path.is_file():
            artifacts.append(
                {"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
            )
    report = {
        "version": version,
        "target": target,
        "backend": manifest,
        "artifacts": artifacts,
        "built_at": datetime.now(UTC).isoformat(),
        "code_signing": "configured"
        if (os.environ.get("CSC_LINK") or os.environ.get("WIN_CSC_LINK"))
        else "not configured",
    }
    (RELEASE_DIR / "desktop-build.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("win", "linux"),
        default=current_target(),
        help="installer platform (must match the host because PyInstaller cannot cross-compile)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--backend-only", action="store_true", help="build the frozen backend only")
    mode.add_argument(
        "--pack-only", action="store_true", help="build the unpacked app, no installer"
    )
    mode.add_argument("--installer-only", action="store_true", help="reuse build/desktop-backend")
    parser.add_argument("--skip-web", action="store_true", help="reuse apps/web/dist")
    parser.add_argument(
        "--no-smoke", action="store_true", help="skip the frozen-backend HTTP smoke test"
    )
    args = parser.parse_args()

    target = args.target
    if target != current_target():
        raise SystemExit(
            f"cannot build a {target} installer on this host; "
            "PyInstaller freezes only the platform it runs on"
        )
    version = read_version()
    print(f"CryptaLoom desktop {version} ({target})", flush=True)

    if not args.installer_only:
        if args.skip_web:
            ensure_web()
        else:
            build_web()
    if not args.installer_only:
        executable = build_backend(version, target)
        if not args.no_smoke:
            smoke_backend(executable, version)
    if args.backend_only:
        return 0

    build_installer(target, args.pack_only, unsigned_note=not args.pack_only)
    if not args.pack_only:
        write_checksums(version, target)
        write_build_report(version, target)
        print(f"artifacts: {RELEASE_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
