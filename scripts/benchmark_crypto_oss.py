"""Run CryptaLoom against a matrix of real cryptography repositories.

The script shallow-clones pinned-by-recording repositories, scans each one in an
isolated data directory, then parses every C/C++ file through the production
normalisation path to separate scan-level failures from grammar-level failures.

Example:
    python scripts/benchmark_crypto_oss.py --output build/crypto-oss-matrix.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from cryptaloom.core.enums import SourceLanguage  # noqa: E402
from cryptaloom.detection.c_detector import (  # noqa: E402
    _normalise_export_markers,
    _parse_c_tree_relaxed,
)

GIT = Path(r"C:\Program Files\Git\cmd\git.exe")
CORPUS_ROOT = REPO_ROOT / "release-test" / "crypto-oss"
DATA_ROOT = REPO_ROOT / "release-test" / "crypto-oss-data"
BUILD_ROOT = REPO_ROOT / "build" / "crypto-oss"
EXTENSIONS = {".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx"}
LANGUAGE_BY_SUFFIX = {
    ".c": SourceLanguage.C,
    ".h": SourceLanguage.C,
    ".cc": SourceLanguage.CPP,
    ".cpp": SourceLanguage.CPP,
    ".cxx": SourceLanguage.CPP,
    ".hpp": SourceLanguage.CPP,
    ".hh": SourceLanguage.CPP,
    ".hxx": SourceLanguage.CPP,
}

REPOSITORIES: list[dict[str, str]] = [
    {
        "key": "openssl",
        "name": "OpenSSL",
        "url": "https://github.com/openssl/openssl.git",
        "kind": "TLS / crypto library (OpenSSL API)",
    },
    {
        "key": "tongsuo",
        "name": "Tongsuo",
        "url": "https://github.com/Tongsuo-Project/Tongsuo.git",
        "kind": "OpenSSL-compatible TLS library with Chinese algorithms",
    },
    {
        "key": "gmssl",
        "name": "GmSSL",
        "url": "https://github.com/guanzhi/GmSSL.git",
        "kind": "Chinese national cryptography library",
    },
    {
        "key": "mbedtls",
        "name": "Mbed TLS",
        "url": "https://github.com/Mbed-TLS/mbedtls.git",
        "kind": "TLS / crypto library (independent API)",
    },
    {
        "key": "wolfssl",
        "name": "wolfSSL",
        "url": "https://github.com/wolfSSL/wolfssl.git",
        "kind": "TLS / crypto library (independent API)",
    },
    {
        "key": "botan",
        "name": "Botan",
        "url": "https://github.com/randombit/botan.git",
        "kind": "C++ crypto library (independent API)",
    },
    {
        "key": "cryptopp",
        "name": "Crypto++",
        "url": "https://github.com/weidai11/cryptopp.git",
        "kind": "C++ crypto library (independent API)",
    },
    {
        "key": "libsodium",
        "name": "libsodium",
        "url": "https://github.com/jedisct1/libsodium.git",
        "kind": "C crypto library (independent API)",
    },
    {
        "key": "nettle",
        "name": "Nettle",
        "url": "https://github.com/gnutls/nettle.git",
        "kind": "C crypto library (independent API)",
    },
    {
        "key": "libgcrypt",
        "name": "libgcrypt",
        "url": "https://github.com/gpg/libgcrypt.git",
        "kind": "C crypto library (independent API)",
    },
    {
        "key": "openssh",
        "name": "OpenSSH portable",
        "url": "https://github.com/openssh/openssh-portable.git",
        "kind": "C crypto consumer (OpenSSL-backed)",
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


def _json_list_from_stdout(stdout: str, context: str) -> list[dict[str, Any]]:
    start = stdout.find("[")
    if start < 0:
        raise RuntimeError(f"{context}: no JSON array in stdout:\n{stdout[-2000:]}")
    try:
        payload = json.loads(stdout[start:])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{context}: invalid JSON: {exc}\n{stdout[-2000:]}") from exc
    if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
        raise RuntimeError(f"{context}: JSON root is not a list of objects")
    return payload


def _json_from_stdout(stdout: str, context: str) -> dict[str, Any]:
    start = stdout.find("{")
    if start < 0:
        raise RuntimeError(f"{context}: no JSON in stdout:\n{stdout[-2000:]}")
    try:
        payload = json.loads(stdout[start:])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{context}: invalid JSON: {exc}\n{stdout[-2000:]}") from exc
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
    files = 0
    total_bytes = 0
    by_suffix: Counter[str] = Counter()
    for path in repo.rglob("*"):
        if ".git" in path.parts or not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        files += 1
        total_bytes += path.stat().st_size
        by_suffix[path.suffix.lower()] += 1
    return {
        **item,
        "path": str(repo),
        "commit": commit,
        "commit_date": commit_date,
        "source_files": files,
        "source_bytes": total_bytes,
        "source_files_by_suffix": dict(sorted(by_suffix.items())),
    }


def first_error(root: Any) -> Any | None:
    stack = [root]
    selected = None
    while stack:
        node = stack.pop()
        if (node.type == "ERROR" or node.is_missing) and (
            selected is None or node.start_byte < selected.start_byte
        ):
            selected = node
        stack.extend(node.children)
    return selected


def category(line: str) -> str:
    stripped = line.strip()
    if not stripped:
        return "blank"
    if stripped.startswith("#"):
        return "preprocessor"
    if ".operator" in stripped:
        return "explicit_operator_call"
    if "operator " in stripped:
        return "operator_declaration"
    if re.match(r"^[A-Z][A-Z0-9_]{2,}\s*\(", stripped):
        return "leading_macro_call"
    return "other"


def parse_probe(repo: dict[str, Any]) -> dict[str, Any]:
    root = Path(repo["path"])
    totals: Counter[str] = Counter()
    failures_by_suffix: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    tokens: Counter[str] = Counter()
    fallback = 0
    relaxed_files = 0
    parse_languages: Counter[str] = Counter()
    examples: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_files = 0
    total_bytes = 0
    started = time.perf_counter()

    for path in root.rglob("*"):
        if ".git" in path.parts or not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        suffix = path.suffix.lower()
        totals[suffix] += 1
        total_files += 1
        total_bytes += path.stat().st_size
        if total_files % 1000 == 0:
            print(f"  probe {repo['name']}: {total_files} files", file=sys.stderr)
        text = path.read_text(encoding="utf-8", errors="replace")
        language = LANGUAGE_BY_SUFFIX[suffix]
        parse_root, errors, parsed_language, relaxed = _parse_c_tree_relaxed(
            text, language, header=suffix == ".h"
        )
        if relaxed:
            relaxed_files += 1
        parse_languages[parsed_language.value] += 1
        if (
            suffix == ".h"
            and language is SourceLanguage.C
            and parsed_language is SourceLanguage.CPP
        ):
            fallback += 1
        if errors == 0:
            continue
        failures_by_suffix[suffix] += 1
        normalised = _normalise_export_markers(text, cpp_syntax=suffix not in {".c"})
        lines = normalised.splitlines()
        first = first_error(parse_root)
        row = first.start_point.row if first is not None else 0
        line = lines[row] if 0 <= row < len(lines) else ""
        cat = category(line)
        categories[cat] += 1
        stripped = line.strip()
        tokens[stripped.split()[0][:48] if stripped else "<blank>"] += 1
        if len(examples[cat]) < 8:
            examples[cat].append(
                {
                    "path": str(path.relative_to(root)),
                    "suffix": suffix,
                    "line": row + 1,
                    "language": parsed_language.value,
                    "errors": errors,
                    "context": stripped[:180],
                }
            )

    return {
        "files": total_files,
        "bytes": total_bytes,
        "failures": sum(failures_by_suffix.values()),
        "parse_rate": round(1 - sum(failures_by_suffix.values()) / total_files, 4)
        if total_files
        else None,
        "by_suffix": dict(sorted(totals.items())),
        "fail_by_suffix": dict(sorted(failures_by_suffix.items())),
        "header_cpp_fallbacks": fallback,
        "conditional_relaxed_files": relaxed_files,
        "parse_languages": dict(parse_languages),
        "categories": dict(categories),
        "first_tokens": tokens.most_common(30),
        "examples": dict(examples),
        "elapsed_s": round(time.perf_counter() - started, 3),
    }


def scan_project(repo: dict[str, Any], *, reuse_data: bool) -> dict[str, Any]:
    key = repo["key"]
    data_dir = DATA_ROOT / key
    if data_dir.exists() and not reuse_data:
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    base = [sys.executable, "-m", "cryptaloom", "--data-dir", str(data_dir)]

    project_id: str | None = None
    if reuse_data:
        listing = _run([*base, "project", "list", "--json"], timeout=120)
        if listing.returncode == 0:
            wanted = str(Path(repo["path"]).resolve())
            for item in _json_list_from_stdout(listing.stdout, f"project list {key}"):
                if str(Path(item["root_path"]).resolve()) == wanted:
                    project_id = item["project_id"]
                    break
    if project_id is None:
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

    database = data_dir / "cryptaloom.sqlite3"
    import sqlite3

    conn = sqlite3.connect(database)
    try:
        by_rule = conn.execute(
            "select rule_id,count(1) from findings where scan_id=? "
            "group by rule_id order by count(1) desc",
            (payload["scan_id"],),
        ).fetchall()
        by_library = conn.execute(
            "select library,count(1) from findings where scan_id=? "
            "group by library order by count(1) desc",
            (payload["scan_id"],),
        ).fetchall()
        by_status = conn.execute(
            "select finding_status,count(1) from findings where scan_id=? group by finding_status",
            (payload["scan_id"],),
        ).fetchall()
        samples = conn.execute(
            "select path,line_start,symbol,rule_id,finding_status,confidence_level "
            "from findings where scan_id=? order by path,line_start limit 12",
            (payload["scan_id"],),
        ).fetchall()
    finally:
        conn.close()

    return {
        "project_id": project_id,
        "scan_id": payload["scan_id"],
        "status": payload["status"],
        "wall_s": elapsed,
        "exit_code": scan.returncode,
        "summary": payload["summary"],
        "findings_by_rule": dict(by_rule),
        "findings_by_library": dict(by_library),
        "findings_by_status": dict(by_status),
        "sample_findings": [
            {
                "path": path,
                "line": line_start,
                "symbol": symbol,
                "rule_id": rule_id,
                "status": status,
                "confidence": confidence,
            }
            for path, line_start, symbol, rule_id, status, confidence in samples
        ],
    }


def aggregate(projects: list[dict[str, Any]]) -> dict[str, Any]:
    total_files = sum(p["parse_probe"]["files"] for p in projects)
    total_failures = sum(p["parse_probe"]["failures"] for p in projects)
    scan_analyzed = sum(p["scan"]["summary"]["files_analyzed"] for p in projects)
    scan_parsed = sum(p["scan"]["summary"]["files_parsed"] for p in projects)
    scan_failed = sum(p["scan"]["summary"]["files_parse_failed"] for p in projects)
    return {
        "projects": len(projects),
        "source_files": total_files,
        "source_bytes": sum(p["repository"]["source_bytes"] for p in projects),
        "scan_files_analyzed": scan_analyzed,
        "scan_files_parsed": scan_parsed,
        "scan_files_parse_failed": scan_failed,
        "scan_parse_rate": round(scan_parsed / scan_analyzed, 4) if scan_analyzed else None,
        "probe_files": total_files,
        "probe_failures": total_failures,
        "probe_parse_rate": round(1 - total_failures / total_files, 4) if total_files else None,
        "findings_total": sum(p["scan"]["summary"]["findings_total"] for p in projects),
        "findings_confirmed": sum(p["scan"]["summary"]["findings_confirmed"] for p in projects),
        "findings_candidate": sum(p["scan"]["summary"]["findings_candidate"] for p in projects),
        "findings_by_library": dict(
            sum(
                (Counter(p["scan"]["findings_by_library"]) for p in projects),
                Counter(),
            )
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BUILD_ROOT / "matrix.json")
    parser.add_argument("--only", nargs="*", help="repository keys to run")
    parser.add_argument("--reuse-data", action="store_true")
    parser.add_argument("--skip-clone", action="store_true")
    args = parser.parse_args()

    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    selected = [r for r in REPOSITORIES if not args.only or r["key"] in args.only]

    repositories: list[dict[str, Any]] = []
    if not args.skip_clone:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            futures = {executor.submit(ensure_clone, item): item for item in selected}
            for future in concurrent.futures.as_completed(futures):
                repo = future.result()
                repositories.append(repo)
                print(f"clone/check {repo['key']}: {repo['commit'][:8]}", file=sys.stderr)
    else:
        for item in selected:
            repo = ensure_clone(item)
            repositories.append(repo)

    projects: list[dict[str, Any]] = []
    for repo in sorted(repositories, key=lambda item: item["key"]):
        print(f"scan {repo['name']} ...", file=sys.stderr)
        probe = parse_probe(repo)
        scan = scan_project(repo, reuse_data=args.reuse_data)
        project = {"repository": repo, "scan": scan, "parse_probe": probe}
        projects.append(project)
        summary = scan["summary"]
        probe_text = f"{probe['failures']}/{probe['files']}"
        print(
            f"  {repo['name']}: parsed {summary['files_parsed']}/{summary['files_analyzed']}, "
            f"findings {summary['findings_total']}, probe {probe_text} failed",
            file=sys.stderr,
        )

    result = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "version": _run(
            [sys.executable, "-m", "cryptaloom", "--version"], timeout=60
        ).stdout.strip(),
        "python": sys.version.split()[0],
        "aggregate": aggregate(projects),
        "projects": projects,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result["aggregate"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
