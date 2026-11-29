# CryptaLoom

**Cryptographic Discovery, Assessment & Migration Platform**

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-1.3.2-blue.svg)](CHANGELOG.md)

**Language:** [中文](README.md) ｜ English

CryptaLoom scans source code locally for cryptographic APIs and dependencies, builds an evidence-backed asset graph, runs separate PQC and Guomi (Chinese national cryptography) migration assessments, produces migration plans, and records validation evidence under controlled conditions. Source never leaves the machine, scanning never executes the scanned project's code, and conclusions always separate "static hit" from "runtime proof".

>CryptaLoom is a static-analysis tool with controlled validation. It does not produce risk scores or compliance verdicts.

Three terms have fixed meanings and are not interchangeable: **Guomi** (spelled `guomi` in code and CLI), **finding** (one rule match), and **asset** (a de-duplicated cryptographic asset across scans).

![Web UI overview: projects, assets and review queue, all read from the local SQLite database](docs/assets/dashboard.png)

## What it does

- **Discover crypto assets**: cryptographic APIs, algorithms, libraries and usages in C/C++, Python and Java. Calls such as `getInstance` count as configuration; `sign` / `verify` / `doFinal` count as execution; dynamic algorithms that cannot be resolved stay unknown.
- **Project-local call graph and impact analysis**: function symbols for all four languages, conservative direct-call resolution only when the target is uniquely provable, and up to three layers of crypto-configuration propagation in Python. The Web graph page exposes callers, callees and linked assets; unresolved/ambiguous call sites are counted, never turned into edges. C/C++ cross-translation-unit calls are linked only when the project provides `compile_commands.json` and the optional libclang extra (`cryptaloom[clang]`) is installed; otherwise they stay unlinked.
- **Assess two migration tracks**: PQC and Guomi each use their own rule packs and policy engines and output candidates, gaps and prerequisites, never rewrite instructions.
- **Guomi standard catalog and evidence mapping**: 22 traceable standards and 12 technical controls from GB/T 39786-2021 (level 3/4 subset). Every piece of evidence is marked as direct or supporting, and rejected false positives are excluded.
- **Plan and validate migration**: seven-dimension dual-target comparison, a task DAG, immutable plans, before/after scan diffs and redacted validation commands.
- **Export**: JSON, HTML, SARIF 2.1.0 and CycloneDX 1.7 CBOM (bundled official schema, offline validation).
- **Three ways in**: the CLI, a local Web UI (`127.0.0.1:8765`, 11 pages), and a self-contained Electron desktop installer with a bundled CLI, API and Web UI.
- **Integrate**: wheel, per-user Windows/Linux install scripts, a GitHub composite Action and `SHA256SUMS`.

Rule pack counts and per-rule status: [rule coverage](docs/rules-coverage.md).

## Quick start

Requires Windows 10/11 x64 or Ubuntu 22.04+ / Debian 12+ and Python 3.14. Node.js 26 is only needed to build the Web UI; the CLI alone needs neither Node nor a JDK.

### Install

```powershell
git clone https://github.com/axin0X/CryptaLoom.git
cd CryptaLoom
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\cryptaloom.exe doctor
```

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install .
.venv/bin/cryptaloom doctor
```

If the install warns that Web assets are missing, run `npm ci && npm run build` and install again. Full steps, upgrades and removal: [installation guide](docs/user-guide/install.md).

### Scan a project

```powershell
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name my-service
.\.venv\Scripts\cryptaloom.exe scan prj_xxxxxxxxxxxxxxxxxxxxxxxx
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
.\.venv\Scripts\cryptaloom.exe serve    # Web UI: http://127.0.0.1:8765/
```

On Linux, replace `.\.venv\Scripts\cryptaloom.exe` with `.venv/bin/cryptaloom`. `project add` only records the path; it does not read or upload source. Other report formats: `json` / `sarif` / `cbom`.

To see results first, run the official demo (AES-GCM, RSA-OAEP, ECDSA, ECDH, SM2/SM3/SM4, one Botan type reference, plus negatives such as comments, strings and same-named functions):

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

The demo uses its own data directory; its baseline is 5 files and 27 findings. See [examples/README.md](examples/README.md#example-demo).

All commands: [CLI guide](docs/user-guide/cli.md). Pages: [Web UI guide](docs/user-guide/web-ui.md).

### Desktop installer (optional, self-contained)

A self-contained Electron installer. `resources/backend` carries a frozen CLI, API, Web UI and rule packs, so no separate Python or CLI install is required. It starts `cryptaloom serve`, verifies that the service version matches the shell, waits for the health check, and loads the loopback Web UI; `CRYPTALOOM_BIN` can still point at an external CLI. Closing the window hides it to the tray; quitting from the tray or Settings stops only the backend the shell started. Window bounds are remembered, help/about/update checks live in the shell, and update checks only open the GitHub release page — they never install silently.

```powershell
npm ci
npm run start --workspace cryptaloom-desktop
```

Installers can be built locally (`npm run dist:win --workspace cryptaloom-desktop` / `npm run dist:linux --workspace cryptaloom-desktop`; install `.[desktop-build]` first), land in `release-desktop/`, are not published with releases and are unsigned. See the [release process](docs/release-process.md#4-桌面安装包).

## GitHub Action

```yaml
permissions:
  contents: read
  security-events: write

steps:
  - uses: actions/checkout@v4
  - uses: axin0X/CryptaLoom@v1.3.2
    id: cryptaloom
    with:
      output-dir: cryptaloom-artifacts
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: cryptaloom-artifacts/cryptaloom.sarif
```

The Action uploads reports, not source code. SARIF results are `note` level and state their static-analysis boundary. For a self-scan use `uses: ./`; the line above works from any repository once this repository is public. See [the Action guide](docs/user-guide/github-action.md).

## Version

The current version is 1.3.2, released as [v1.3.2](https://github.com/axin0X/CryptaLoom/releases/tag/v1.3.2) on 2026-11-29; the previous release is [v1.2.1](https://github.com/axin0X/CryptaLoom/releases/tag/v1.2.1). 1.3.0 adds four-language function symbol indexing, a conservative direct call graph, bounded Python cross-function crypto-context propagation, function-level asset links and directed impact queries. 1.3.1 advances bounded Java propagation to depth 3 and adds JCA transformation splitting, type-aware overload narrowing, project-owned factory receiver context and constructor-parameter-to-final-field bridging. 1.3.2 adds a C/C++ cross-translation-unit call graph: calls are linked by clang USR only when the project provides `compile_commands.json` and the optional libclang extra is installed; otherwise they stay unresolved. A real-corpus gate on mbedtls 3.6.8, using the compilation database generated by its own CMake project, adds 2,655 call edges with no finding or asset-coverage regression; a second real-corpus gate on 174 Crypto++ 8.9 library translation units adds 177 call edges with no finding or asset-coverage regression, so C++ is no longer covered by fixtures only. Dynamic dispatch and whole-program analysis remain unsupported. See [CHANGELOG](CHANGELOG.md) for changes.

## Boundaries

CryptaLoom does not:

- rewrite code, rotate certificates or auto-enable hybrid schemes;
- perform unauthorized network scanning, full data-flow analysis or runtime evidence collection;
- call static hits vulnerabilities or risks, or Guomi candidates compliance certification;
- support Windows 7/8/8.1, Python ≤ 3.13 or Node ≤ 22 (see [compatibility](docs/compatibility.md)).

"No findings" does not mean "no cryptography". These constraints are enforced in the data model, report wording and tests; see [security boundaries](docs/security-boundaries.md) and [detection boundaries](docs/detection-boundaries.md).

## Documentation

Most documentation is written in Chinese.

| Document | Contents |
|---|---|
| [Install, upgrade & uninstall](docs/user-guide/install.md) | Windows/Linux setup, `doctor`, common errors |
| [CLI guide](docs/user-guide/cli.md) | Commands, exit codes, examples |
| [Web UI guide](docs/user-guide/web-ui.md) | Pages, number semantics, privacy |
| [CBOM export](docs/user-guide/cbom.md) | CycloneDX 1.7 export, field mapping, validation |
| [Compatibility](docs/compatibility.md) | Python / OS / Electron / database version boundaries |
| [Architecture overview](docs/architecture/overview.md) | Layering, data model, directory layout |
| [Detection boundaries](docs/detection-boundaries.md) | Evidence levels, allowed claims, known gaps |
| [Assessment & migration](docs/assessments.md) | PQC, Guomi, dual-target plans, validation |
| [Rule authoring](docs/rules-authoring.md) | Rule structure, fixtures, external packs |
| [Decision log](docs/decisions.md) | Choices that constrain later changes |
| [Development](docs/development/README.md) | Environment, local gates, cross-platform rules |
| [Release](docs/release-process.md) | Artifacts, pre-release checks, rollback |

## Contributing and license

Read the [development guide](docs/development/README.md) before changing code; rule changes follow the [rule development guide](docs/rules-authoring.md). Keep the local gates green and update CHANGELOG.md in the same change. Security issues: use the private channel described in [SECURITY.md](SECURITY.md).

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
