"""Run CryptaLoom against real Python cryptography consumer libraries.

Companion to ``benchmark_crypto_oss.py`` (C/C++ matrix): shallow-clones a small
set of real Python projects that consume ``cryptography`` / ``hashlib``, scans
each one in an isolated data directory through the production CLI, and records
the finding distribution. Read-only static analysis — no project code, tests
or build scripts are executed.

Example:
    python scripts/benchmark_python_oss.py --output build/python-oss/matrix.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

GIT = Path(r"C:\Program Files\Git\cmd\git.exe")
CORPUS_ROOT = REPO_ROOT / "release-test" / "python-oss"
DATA_ROOT = REPO_ROOT / "release-test" / "python-oss-data"
BUILD_ROOT = REPO_ROOT / "build" / "python-oss"

REPOSITORIES: list[dict[str, str]] = [
    {
        "key": "jwcrypto",
        "name": "jwcrypto",
        "url": "https://github.com/latchset/jwcrypto.git",
        "kind": "JOSE library on cryptography (v1.0 pilot baseline exists)",
    },
    {
        "key": "pyjwt",
        "name": "PyJWT",
        "url": "https://github.com/jpadilla/pyjwt.git",
        "kind": "JWT library on cryptography (RSA/EC/EdDSA/HMAC algorithms)",
    },
    {
        "key": "python-ecdsa",
        "name": "python-ecdsa",
        "url": "https://github.com/tlsfuzzer/python-ecdsa.git",
        "kind": "pure-Python ECDSA implementation (hashlib consumer)",
    },
]


def _run(args: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed local commands, no shell
        args,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _json_from_stdout(stdout: str, context: str) -> dict[str, Any]:
    start = stdout.find("{")
    if start < 0:
        raise RuntimeError(f"{context}: no JSON in stdout:\n{stdout[-2000:]}")
    payload = json.loads(stdout[start:])
    if not isinstance(payload, dict):
        raise RuntimeError(f"{context}: JSON root is not an object")
    return payload


def ensure_clone(item: dict[str, str]) -> dict[str, Any]:
    repo = CORPUS_ROOT / item["key"]
    if not (repo / ".git").exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        result = _run(
            [
                str(GIT),
                "-c",
                "core.longpaths=true",
                "clone",
                "--depth",
                "1",
                "--single-branch",
                item["url"],
                str(repo),
            ],
            timeout=900,
        )
        if result.returncode != 0:
            raise RuntimeError(f"clone failed for {item['key']}:\n{result.stderr[-2000:]}")
    commit = _run([str(GIT), "-C", str(repo), "rev-parse", "HEAD"], timeout=60).stdout.strip()
    commit_date = _run(
        [str(GIT), "-C", str(repo), "show", "-s", "--format=%cI", "HEAD"], timeout=60
    ).stdout.strip()
    files = sum(1 for path in repo.rglob("*.py") if ".git" not in path.parts and path.is_file())
    return {
        **item,
        "path": str(repo),
        "commit": commit,
        "commit_date": commit_date,
        "python_files": files,
    }


def scan_project(repo: dict[str, Any]) -> dict[str, Any]:
    key = repo["key"]
    data_dir = DATA_ROOT / key
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    base = [sys.executable, "-m", "cryptaloom", "--data-dir", str(data_dir)]
    add = _run(
        [
            *base,
            "project",
            "add",
            repo["path"],
            "--name",
            f"{repo['name']} {repo['commit'][:8]}",
            "--json",
        ],
        timeout=120,
    )
    if add.returncode != 0:
        raise RuntimeError(f"project add failed for {key}:\n{add.stderr[-2000:]}")
    project_id = _json_from_stdout(add.stdout, f"project add {key}")["project_id"]

    started = time.perf_counter()
    scan = _run([*base, "scan", project_id, "--json", "--quiet", "--workers", "0"], timeout=900)
    elapsed = round(time.perf_counter() - started, 3)
    if scan.returncode not in (0, 3):
        raise RuntimeError(f"scan failed for {key}:\n{scan.stderr[-3000:]}")
    payload = _json_from_stdout(scan.stdout, f"scan {key}")
    (BUILD_ROOT / f"{key}-scan.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    import sqlite3

    conn = sqlite3.connect(data_dir / "cryptaloom.sqlite3")
    try:

        def grouped(column: str) -> dict[str, int]:
            rows = conn.execute(
                f"select {column},count(1) from findings where scan_id=? "  # noqa: S608
                f"group by {column} order by count(1) desc",
                (payload["scan_id"],),
            ).fetchall()
            return {str(name): count for name, count in rows}

        samples = conn.execute(
            "select path,line_start,symbol,rule_id,usage,algorithm,finding_status "
            "from findings where scan_id=? order by path,line_start limit 15",
            (payload["scan_id"],),
        ).fetchall()
        by_rule = grouped("rule_id")
        by_usage = grouped("usage")
        by_algorithm = grouped("algorithm")
        by_status = grouped("finding_status")
        by_library = grouped("library")
    finally:
        conn.close()

    return {
        "project_id": project_id,
        "scan_id": payload["scan_id"],
        "status": payload["status"],
        "wall_s": elapsed,
        "summary": payload["summary"],
        "findings_by_rule": by_rule,
        "findings_by_usage": by_usage,
        "findings_by_algorithm": by_algorithm,
        "findings_by_status": by_status,
        "findings_by_library": by_library,
        "sample_findings": [
            {
                "path": p,
                "line": ln,
                "symbol": sym,
                "rule_id": rule,
                "usage": usage,
                "algorithm": algo,
                "status": status,
            }
            for p, ln, sym, rule, usage, algo, status in samples
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BUILD_ROOT / "matrix.json")
    parser.add_argument("--only", nargs="*", help="repository keys to run")
    args = parser.parse_args()

    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    selected = [r for r in REPOSITORIES if not args.only or r["key"] in args.only]

    repositories: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(ensure_clone, item): item for item in selected}
        for future in concurrent.futures.as_completed(futures):
            repo = future.result()
            repositories.append(repo)
            print(f"clone/check {repo['key']}: {repo['commit'][:8]}", file=sys.stderr)

    projects: list[dict[str, Any]] = []
    for repo in sorted(repositories, key=lambda item: item["key"]):
        print(f"scan {repo['name']} ...", file=sys.stderr)
        scan = scan_project(repo)
        projects.append({"repository": repo, "scan": scan})
        summary = scan["summary"]
        print(
            f"  {repo['name']}: findings {summary['findings_total']} "
            f"(confirmed {summary['findings_confirmed']})",
            file=sys.stderr,
        )

    result = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "version": _run(
            [sys.executable, "-m", "cryptaloom", "--version"], timeout=60
        ).stdout.strip(),
        "python": sys.version.split()[0],
        "aggregate": {
            "projects": len(projects),
            "findings_total": sum(p["scan"]["summary"]["findings_total"] for p in projects),
            "findings_confirmed": sum(p["scan"]["summary"]["findings_confirmed"] for p in projects),
            "findings_by_library": dict(
                sum((Counter(p["scan"]["findings_by_library"]) for p in projects), Counter())
            ),
            "findings_by_usage": dict(
                sum((Counter(p["scan"]["findings_by_usage"]) for p in projects), Counter())
            ),
        },
        "projects": projects,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(result["aggregate"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
