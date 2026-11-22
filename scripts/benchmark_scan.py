"""Reproducible scan benchmark for CryptaLoom.

The script creates a synthetic project with real Python crypto calls, runs the
installed CLI in a temporary data directory, and records wall time, peak RSS,
scan coverage, graph size and report-generation time. It never executes the
generated project.

Example:
    .\\.venv\\Scripts\\python.exe scripts/benchmark_scan.py --files 600 --output benchmark.json
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
FILLER = "\n".join(f"VALUE_{index} = {index}" for index in range(12))


def _windows_snapshot() -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    """Return (parent_by_pid, peak_by_pid, working_set_by_pid) for the host."""
    from ctypes import wintypes

    class ProcessEntry32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    parent_by_pid: dict[int, int] = {}
    peak_by_pid: dict[int, int] = {}
    working_by_pid: dict[int, int] = {}
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    if not snapshot:
        return parent_by_pid, peak_by_pid, working_by_pid
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            pid = int(entry.th32ProcessID)
            parent_by_pid[pid] = int(entry.th32ParentProcessID)
            handle = kernel32.OpenProcess(0x0400 | 0x0010, False, pid)
            if handle:
                try:
                    counters = ProcessMemoryCounters()
                    counters.cb = ctypes.sizeof(counters)
                    if psapi.GetProcessMemoryInfo(
                        handle, ctypes.byref(counters), ctypes.sizeof(counters)
                    ):
                        peak_by_pid[pid] = int(counters.PeakWorkingSetSize)
                        working_by_pid[pid] = int(counters.WorkingSetSize)
                finally:
                    kernel32.CloseHandle(handle)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return parent_by_pid, peak_by_pid, working_by_pid


def _posix_snapshot() -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    parent_by_pid: dict[int, int] = {}
    peak_by_pid: dict[int, int] = {}
    working_by_pid: dict[int, int] = {}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        pid = int(proc.name)
        try:
            for line in (proc / "status").read_text(encoding="utf-8").splitlines():
                key, _, value = line.partition(":")
                if key == "PPid":
                    parent_by_pid[pid] = int(value.strip())
                elif key == "VmHWM":
                    peak_by_pid[pid] = int(value.split()[0]) * 1024
                elif key == "VmRSS":
                    working_by_pid[pid] = int(value.split()[0]) * 1024
        except (OSError, ValueError):
            continue
    return parent_by_pid, peak_by_pid, working_by_pid


class PeakMemorySampler:
    """Track aggregate working-set high-water marks for a process tree."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.known = {pid}
        self.peak_by_pid: dict[int, int] = {}
        self.peak: int | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._snapshot = _windows_snapshot if os.name == "nt" else _posix_snapshot

    def _run(self) -> None:
        while not self._stop.wait(0.02):
            parents, peaks, _working = self._snapshot()
            for pid, parent in parents.items():
                if parent in self.known:
                    self.known.add(pid)
            for pid in self.known & peaks.keys():
                current = peaks[pid]
                if current > self.peak_by_pid.get(pid, 0):
                    self.peak_by_pid[pid] = current
            total = sum(self.peak_by_pid.values())
            if total and (self.peak is None or total > self.peak):
                self.peak = total

    def __enter__(self) -> PeakMemorySampler:
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=1)


def run_command(args: list[str], *, sample_peak: bool = False) -> dict[str, Any]:
    started = time.perf_counter()
    process = subprocess.Popen(  # noqa: S603 - fixed local command, no shell
        args,
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    context = PeakMemorySampler(process.pid) if sample_peak else _NullContext()
    with context as sampler:
        stdout, stderr = process.communicate()
    elapsed = round(time.perf_counter() - started, 3)
    result = {
        "exit_code": process.returncode,
        "elapsed_s": elapsed,
        "stdout": stdout,
        "stderr": stderr,
        "peak_rss_bytes": sampler.peak if sample_peak else None,
    }
    if process.returncode not in (0, 3):
        raise RuntimeError(f"command failed ({process.returncode}): {args}\n{stderr}")
    return result


class _NullContext:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_exc: object) -> None:
        return None


def make_project(root: Path, files: int) -> None:
    root.mkdir(parents=True)
    for index in range(files):
        body = (
            "from hashlib import sha256\n"
            "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
            f"\n{FILLER}\n"
            f"def digest_{index}(payload: bytes) -> bytes:\n"
            "    return sha256(payload).digest()\n"
            f"\n{FILLER}\n"
            f"def encrypt_{index}(key: bytes, nonce: bytes, payload: bytes) -> bytes:\n"
            "    return AESGCM(key).encrypt(nonce, payload, None)\n"
        )
        (root / f"module_{index:04d}.py").write_text(body, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=600)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--keep", action="store_true", help="keep generated project and data")
    args = parser.parse_args()

    temp_root = Path(tempfile.mkdtemp(prefix="cryptaloom-benchmark-"))
    project = temp_root / "project"
    data_dir = temp_root / "data"
    report_json = temp_root / "report.json"
    python = sys.executable
    base = [python, "-m", "cryptaloom", "--data-dir", str(data_dir)]

    try:
        make_project(project, args.files)
        add = run_command([*base, "project", "add", str(project), "--name", "benchmark", "--json"])
        project_id = json.loads(add["stdout"])["project_id"]
        scan = run_command(
            [*base, "scan", project_id, "--json", "--quiet", "--workers", str(args.workers)],
            sample_peak=True,
        )
        scan_payload = json.loads(scan["stdout"])
        report = run_command(
            [
                *base,
                "report",
                scan_payload["scan_id"],
                "--format",
                "json",
                "--output",
                str(report_json),
            ],
            sample_peak=True,
        )
        database_files = sorted(data_dir.glob("*.sqlite3")) + sorted(data_dir.glob("*.db"))
        database = database_files[0] if database_files else None
        result = {
            "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "version": subprocess.check_output(  # noqa: S603 - fixed local command
                [python, "-m", "cryptaloom", "--version"], text=True, encoding="utf-8"
            ).strip(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpus": os.cpu_count(),
            "workers": args.workers,
            "files_generated": args.files,
            "project_add_s": add["elapsed_s"],
            "scan_s": scan["elapsed_s"],
            "scan_peak_rss_bytes": scan["peak_rss_bytes"],
            "scan_exit_code": scan["exit_code"],
            "status": scan_payload["status"],
            "summary": scan_payload["summary"],
            "database_bytes": database.stat().st_size if database is not None else None,
            "report_s": report["elapsed_s"],
            "report_peak_rss_bytes": report["peak_rss_bytes"],
            "report_bytes": report_json.stat().st_size,
        }
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
        print(rendered)
        if args.output:
            args.output.write_text(rendered + "\n", encoding="utf-8")
        return 0
    finally:
        if args.keep:
            print(f"kept benchmark workspace: {temp_root}", file=sys.stderr)
        else:
            shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
