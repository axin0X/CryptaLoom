r"""Reproducible scan/report benchmark.

The benchmark generates a synthetic Python project (no user code is executed),
runs one real CLI scan with ``--workers 1`` against a fresh SQLite data directory,
samples the scanner's peak working set, then times JSON report generation.

It deliberately measures the single-process path so peak RSS is attributable to
one process; parallel workers are out of scope for this baseline.

Usage (from the repository root):

    .\.venv\Scripts\python.exe scripts\benchmark_scan_report.py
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
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
FILLER = "# " + "x" * 3000


class ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class ProcessEntry32(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_char * 260),
    ]


def _windows_process_table() -> dict[int, int]:
    snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    if snapshot == -1:
        return {}
    entry = ProcessEntry32()
    entry.dwSize = ctypes.sizeof(entry)
    parents: dict[int, int] = {}
    try:
        present = ctypes.windll.kernel32.Process32First(snapshot, ctypes.byref(entry))
        while present:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            present = ctypes.windll.kernel32.Process32Next(snapshot, ctypes.byref(entry))
    finally:
        ctypes.windll.kernel32.CloseHandle(snapshot)
    return parents


def _windows_memory(pid: int) -> tuple[int, int]:
    handle = ctypes.windll.kernel32.OpenProcess(0x0410, False, pid)
    if not handle:
        return 0, 0
    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    try:
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(counters), ctypes.sizeof(counters)
        )
        if not ok:
            return 0, 0
        return int(counters.WorkingSetSize), int(counters.PeakWorkingSetSize)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def _descendants(root_pid: int) -> set[int]:
    table = _windows_process_table()
    found: set[int] = set()
    frontier = {root_pid}
    while frontier:
        current = frontier.pop()
        for pid, parent in table.items():
            if parent == current and pid not in found:
                found.add(pid)
                frontier.add(pid)
    return found


def _posix_peak(pid: int) -> int:
    try:
        status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
    except OSError:
        return 0
    for line in status.splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1]) * 1024
    return 0


def peak_rss(pid: int) -> int:
    """Current process-tree working set on Windows; child peak on POSIX."""
    if os.name != "nt":
        return _posix_peak(pid)
    current, _ = _windows_memory(pid)
    for child in _descendants(pid):
        child_current, _ = _windows_memory(child)
        current += child_current
    return current


def generate_project(root: Path, files: int, calls: int) -> None:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    functions = []
    for index in range(calls):
        functions.append(
            f"def digest_{index}(data: bytes) -> bytes:\n    return hashlib.sha256(data).digest()\n"
        )
    body = "import hashlib\n\n" + FILLER + "\n\n" + "\n".join(functions)
    for index in range(files):
        (root / f"module_{index:04d}.py").write_text(body, encoding="utf-8")


def cli_base(python: Path, data_dir: Path) -> list[str]:
    return [str(python), "-m", "cryptaloom", "--data-dir", str(data_dir)]


def run_json(command: list[str], *, measure: bool = False) -> tuple[dict[str, Any], float, int]:
    # Redirect to files rather than PIPE: scan --json can exceed the OS pipe
    # buffer on a large project, and a parent that polls without draining would
    # deadlock the child.
    stdout_path = ROOT / "build" / "benchmark-stdout.json"
    stderr_path = ROOT / "build" / "benchmark-stderr.txt"
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with (
        stdout_path.open("w", encoding="utf-8") as out,
        stderr_path.open("w", encoding="utf-8") as err,
    ):
        # The command is built from fixed CLI arguments and the venv interpreter,
        # never from user input.
        process = subprocess.Popen(  # noqa: S603
            command, cwd=ROOT, stdout=out, stderr=err, text=True
        )
        peak = 0
        if measure:
            while process.poll() is None:
                peak = max(peak, peak_rss(process.pid))
                time.sleep(0.05)
            peak = max(peak, peak_rss(process.pid))
        process.wait()
    elapsed = time.perf_counter() - started
    stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
    if process.returncode not in (0, 3):
        raise RuntimeError(
            f"command failed ({process.returncode}): {' '.join(command)}\n{stdout}\n{stderr}"
        )
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"expected JSON from {' '.join(command)}:\n{stdout}\n{stderr}") from exc
    return payload, elapsed, peak


def run_report(command: list[str], output: Path) -> float:
    started = time.perf_counter()
    completed = subprocess.run(  # noqa: S603 - fixed CLI command, no user input
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    elapsed = time.perf_counter() - started
    if completed.returncode != 0:
        raise RuntimeError(
            f"report failed ({completed.returncode}):\n{completed.stdout}\n{completed.stderr}"
        )
    if not output.exists():
        raise RuntimeError(f"report not written: {output}")
    return elapsed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=Path, default=DEFAULT_PYTHON)
    parser.add_argument("--files", type=int, default=600)
    parser.add_argument("--calls", type=int, default=2)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "benchmark-v05.json")
    args = parser.parse_args()

    root = ROOT / "build" / "benchmark-project"
    data = ROOT / "build" / "benchmark-data"
    if data.exists():
        shutil.rmtree(data)
    generate_project(root, args.files, args.calls)

    project, _, _ = run_json(
        [
            *cli_base(args.python, data),
            "project",
            "add",
            str(root),
            "--name",
            "benchmark-v05",
            "--json",
        ]
    )
    project_id = str(project["project_id"])
    scan, scan_seconds, scan_peak = run_json(
        [
            *cli_base(args.python, data),
            "scan",
            project_id,
            "--workers",
            str(args.workers),
            "--json",
        ],
        measure=True,
    )
    report_path = ROOT / "build" / "benchmark-v05-report.json"
    report_seconds = run_report(
        [
            *cli_base(args.python, data),
            "report",
            str(scan["scan_id"]),
            "--format",
            "json",
            "--output",
            str(report_path),
        ],
        report_path,
    )
    html_path = ROOT / "build" / "benchmark-v05-report.html"
    html_seconds = run_report(
        [
            *cli_base(args.python, data),
            "report",
            str(scan["scan_id"]),
            "--format",
            "html",
            "--output",
            str(html_path),
        ],
        html_path,
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))

    source_files = list(root.glob("*.py"))
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {
            "os": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python": sys.version.split()[0],
            "workers": args.workers,
        },
        "project": {
            "files": len(source_files),
            "bytes": sum(path.stat().st_size for path in source_files),
            "calls_per_file": args.calls,
        },
        "scan": {
            "status": scan["status"],
            "seconds": round(scan_seconds, 3),
            "peak_rss_bytes": scan_peak,
            "peak_rss_note": (
                "process tree working set, sampled every 50 ms; "
                "includes CLI supervisor and scan child"
            ),
            "files_scanned": scan["summary"]["files_scanned"],
            "files_analyzed": scan["summary"]["files_analyzed"],
            "findings_total": scan["summary"]["findings_total"],
            "assets_total": scan["summary"]["assets_total"],
            "graph_nodes": scan["summary"]["graph_nodes"],
            "graph_edges": scan["summary"]["graph_edges"],
            "graph_truncated": scan["summary"]["graph_truncated"],
        },
        "report": {
            "seconds": round(report_seconds, 3),
            "bytes": report_path.stat().st_size,
            "html_seconds": round(html_seconds, 3),
            "html_bytes": html_path.stat().st_size,
            "findings_total": report["coverage"]["findings_total"],
            "asset_total": report["asset_inventory"]["total"],
            "graph_nodes": report["graph"]["counts"]["nodes"],
            "graph_edges": report["graph"]["counts"]["edges"],
            "graph_truncated": report["graph"]["truncated"],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
