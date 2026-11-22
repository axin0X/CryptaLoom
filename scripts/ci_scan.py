#!/usr/bin/env python3
"""Create scan artifacts for the composite GitHub Action.

This intentionally drives the installed CLI instead of importing private
service classes: the action contract then matches the documented command-line
workflow, and a packaging regression fails the action rather than being hidden
by an in-process shortcut.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed local CLI invocation with array args
        args,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _cli(data_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(
        [
            sys.executable,
            "-m",
            "cryptaloom",
            "--data-dir",
            str(data_dir),
            *args,
        ]
    )


def _parse_json(completed: subprocess.CompletedProcess[str], label: str) -> dict[str, Any]:
    try:
        value = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        detail = (completed.stderr or completed.stdout).strip()
        raise SystemExit(f"{label}: command did not produce JSON: {exc}; {detail}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"{label}: expected a JSON object")
    return value


def _write_github_output(values: dict[str, str]) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with Path(target).open("a", encoding="utf-8") as stream:
        for key, value in values.items():
            if "\n" in value or "\r" in value:
                raise SystemExit(f"GITHUB_OUTPUT value for {key!r} contains a newline")
            stream.write(f"{key}={value}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="project root to scan")
    parser.add_argument("--output-dir", required=True, help="artifact directory")
    parser.add_argument("--data-dir", required=True, help="temporary CryptaLoom data directory")
    parser.add_argument("--name", default=None, help="project display name")
    parser.add_argument(
        "--fail-on-scan-failure",
        action="store_true",
        help="return non-zero when the scan status is failed",
    )
    args = parser.parse_args()

    project_root = Path(args.path).expanduser().resolve()
    if not project_root.is_dir():
        raise SystemExit(f"project path is not a directory: {project_root}")
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = Path(args.data_dir).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    add_args = ["project", "add", str(project_root), "--json"]
    if args.name:
        add_args.extend(["--name", args.name])
    add = _cli(data_dir, *add_args)
    if add.returncode != 0:
        raise SystemExit(f"project add failed ({add.returncode}): {add.stderr.strip()}")
    project = _parse_json(add, "project add")
    project_id = str(project["project_id"])

    scan = _cli(data_dir, "scan", project_id, "--json", "--quiet")
    if scan.returncode not in {0, 3}:
        raise SystemExit(f"scan command failed ({scan.returncode}): {scan.stderr.strip()}")
    scan_result = _parse_json(scan, "scan")
    scan_id = str(scan_result["scan_id"])
    scan_status = str(scan_result["status"])

    artifact_paths = {
        "sarif": output_dir / "cryptaloom.sarif",
        "json": output_dir / "cryptaloom-report.json",
        "html": output_dir / "cryptaloom-report.html",
    }
    for report_format, path in artifact_paths.items():
        report = _cli(
            data_dir,
            "report",
            scan_id,
            "--format",
            report_format,
            "--output",
            str(path),
        )
        if report.returncode != 0:
            raise SystemExit(
                f"report {report_format} failed ({report.returncode}): {report.stderr.strip()}"
            )
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"report {report_format} was not written: {path}")

    summary = scan_result.get("summary", {})
    outputs = {
        "project-id": project_id,
        "scan-id": scan_id,
        "scan-status": scan_status,
        "sarif-path": str(artifact_paths["sarif"]),
        "json-path": str(artifact_paths["json"]),
        "html-path": str(artifact_paths["html"]),
    }
    _write_github_output(outputs)
    print(json.dumps(outputs, ensure_ascii=False, indent=2))

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with Path(step_summary).open("a", encoding="utf-8") as stream:
            stream.write("## CryptaLoom scan\n\n")
            stream.write(f"- Project: `{project_id}`\n")
            stream.write(f"- Scan: `{scan_id}` (`{scan_status}`)\n")
            stream.write(f"- Files scanned: `{summary.get('files_scanned', 0)}`\n")
            stream.write(f"- Findings: `{summary.get('findings_total', 0)}`\n")
            stream.write("- A static finding is not a vulnerability claim.\n\n")
            stream.write(f"Artifacts: `{output_dir}`\n")

    failed = scan_status in {"failed", "cancelled"}
    if failed and args.fail_on_scan_failure:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
