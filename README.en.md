# CryptaLoom

> **Project identity:** the repository, Python package and import namespace `cryptaloom`, CLI command, database file `cryptaloom.sqlite3`, data directories, and `CRYPTALOOM_*` environment variables all use the **CryptaLoom** name.

**Cryptographic Discovery, Assessment & Migration Platform**

[![CI](https://github.com/axin0X/CryptaLoom/actions/workflows/ci.yml/badge.svg)](https://github.com/axin0X/CryptaLoom/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-v1.2.0%20dev-orange.svg)](CHANGELOG.md)

**Language:** [中文](README.md) ｜ English

> Discover cryptographic APIs and dependencies locally, build an evidence-backed asset graph, run independent PQC/Guomi assessments and migration plans, and validate migration evidence under controlled conditions. Source code is never uploaded; scanning never executes the scanned project's code.

---

## Status: v1.2.0 development line (runtime baseline upgrade; v1.1.0 is the latest release)

v1.0 completed packaging, the Electron desktop shell, GitHub Action, SARIF, rule-pack plugins, database backup/restore, compatibility checks, performance baseline, a real OSS pilot, and the release process. v1.1.1–v1.1.7 keep data and contracts compatible while adding a reproducible human-annotated benchmark, C/C++ rule-gap fixes, semantic/library-attribution corrections, automatic-parallelism performance work, and unified coverage statistics across JSON/HTML/SARIF/Web UI (see the [v1.1 summary](docs/reports/v1.1-summary.md)). v1.2.0 raises the runtime baseline to **Python 3.14, Node.js 26 LTS, and Electron 45.4.1**, dropping Python 3.11–3.13, Node 22, and Windows 7/8/8.1. It remains a **static analysis + controlled validation** tool — not a risk, compliance, or whole-system security certification product.

**Release version note:** `__version__ = "1.2.0"` is the current main development version; the latest published release is still `v1.1.0`, shipping the `cryptaloom-1.1.0` wheel, sdist, install-scripts bundle, and `SHA256SUMS`. The Electron dependency is upgraded to supported 45.4.1, but desktop packaging and publishing remain paused, so the release contains no desktop installers. **v1.2.0 is not released; creating a tag/release requires an explicit user instruction, and the existing v1.1.0 release stays unchanged.**

### Runtime baseline (v1.2.0)

| Component | Baseline | Notes |
|---|---|---|
| Python | **3.14** (CI covers 3.14) | `requires-python = ">=3.14"`; 3.11–3.13 are no longer supported; 3.15 is outside the supported matrix because `tree-sitter` has no cp315 wheel yet |
| Node.js | **26 LTS** (26.13.1, `.nvmrc` = 26) | Needed only to build from source/Web; wheel users do not need Node |
| Electron | **45.4.1** (Chromium 156 / Node 24) | Optional desktop shell; upstream support through 2027-04-27; packaging remains paused |
| Operating systems | Windows 10/11 x64; Linux x86-64 (Ubuntu 22.04+ / Debian 12+) | Windows 7/8/8.1 and old-glibc distributions are no longer supported |

### Delivered

- **CLI**: `doctor`, `project`, `scan`, `assess pqc|guomi`, `plan`, `validation`, `report`, `graph`, `serve`, `data backup|restore|clear`; exit codes 0–6
- **Local API + 10-page Web UI**: overview, assets, PQC, Guomi, migration plan, validation, graph, projects, scans, settings; loopback-only by default
- **Detection & graph**: 10 built-in packs / 143 rules (107 semantic detection, 262 symbols + 24 algorithm entries + 12 library entries); cross-scan deduplicated assets; evidence/confidence/status axes; JSON/HTML/SARIF; coverage statistics share one source across all four outputs (eligible/scanned/parsed/failed/unsupported/unknown kept separate)
- **PQC & Guomi**: separate rule packs and engines; seven-dimension comparison, task DAG, immutable plans, human decisions
- **Validation**: four functional templates, OpenSSL/GmSSL/Tongsuo/liboqs probing, six-state execution/evidence separation, before/after scan diff, argv/log redaction
- **Distribution**: wheel with embedded Web assets, per-user Windows/Linux installers, Electron 45.4.1 shell (packaging paused), composite Action, SARIF 2.1.0, release workflow (first run for v1.1.0), SHA256 manifests
- **Stability**: SQLite schema v8 forward migration, `data backup/restore` with integrity and schema checks, runtime external rule packs, v7→v8/API compatibility tests
- **Evidence**: 600-file performance baseline, `latchset/jwcrypto 1.6.1` OSS pilot, Windows CLI install verification; the Electron 45 shell has only syntax and `electron --version` checks (packaging remains paused)

### Explicitly out of scope

- ❌ Automatic code rewriting, certificate rotation, or auto-enabling hybrid schemes
- ❌ Unauthorized network scanning, full data-flow analysis, C4 runtime evidence
- ❌ Calling static hits vulnerabilities, single tests whole-system security, or Guomi candidates compliance certification
- ❌ Providing a runtime for Windows 7/8/8.1 (Python 3.14 and Electron 45 both require Windows 10/11; see [compatibility](docs/compatibility.md))

---

## Install

See [Install, upgrade & uninstall](docs/user-guide/install.md). Building from source requires **Python 3.14** and **Node.js 26 LTS**.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\install.ps1 `
  -Wheel .\cryptaloom-1.1.0-py3-none-any.whl
cryptaloom doctor
```

```bash
bash install/linux/install.sh cryptaloom-1.1.0-py3-none-any.whl
export PATH="$HOME/.local/bin:$PATH"
cryptaloom doctor
```

Electron shell (optional, **release paused**): if you retained the 1.0.0 packages (built locally or kept from earlier builds), Windows `CryptaLoom-1.0.0-win-x64.exe`, Linux AppImage/deb; the v1.1.0 release contains no desktop installers. It requires the CLI first and connects only to `127.0.0.1:8765`. Installs are unsigned — see [security boundaries](docs/security-boundaries.md).

> **Desktop packages remain paused ([ADR-0015](docs/adr/0015-electron-runtime-eol-disposition.md)).** The runtime has been upgraded from EOL Electron 22.3.27 to supported **Electron 45.4.1** (Chromium 156 / Node 24, upstream support through 2027-04-27), so the EOL-runtime problem is gone; the Windows installer is still unsigned, and v1.2.0 does not re-enable desktop publishing. The 1.0.0 installers above are historical artifacts (not shipped with the v1.1.0 release and not in version control): if retained locally they remain installable, but are no longer updated. Prefer the CLI and `cryptaloom serve`; to use the desktop shell, build an Electron 45 package from source as described in [CONTRIBUTING](CONTRIBUTING.md).

---

## Two-minute tour

```powershell
cryptaloom project add .\your-repo --name my-service
cryptaloom scan prj_xxxxxxxxxxxxxxxxxxxxxxxx
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format sarif --output report.sarif
cryptaloom assess pqc   prj_xxxxxxxxxxxxxxxxxxxxxxxx --data-years 10 --migration-years 3 --protocol "TLS 1.3"
cryptaloom assess guomi prj_xxxxxxxxxxxxxxxxxxxxxxxx --protocol "TLCP 1.1" --target-runtime gmssl
cryptaloom plan create prj_xxxxxxxxxxxxxxxxxxxxxxxx --plan-version 1 --pqc-protocol "TLS 1.3" --guomi-protocol "TLCP 1.1"
cryptaloom graph show prj_xxxxxxxxxxxxxxxxxxxxxxxx
cryptaloom serve   # http://127.0.0.1:8765/
```

The overview separates **raw rule hits** from **cross-scan deduplicated assets**. `completed`/`partial` reports are finding snapshots as of that scan; `failed`/`cancelled` show the project's current baseline rather than fabricating a snapshot.

---

## GitHub Action

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
  - uses: axin0X/CryptaLoom@v1.1.0
    with:
      output-dir: cryptaloom-artifacts
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: cryptaloom-artifacts/cryptaloom.sarif
```

The Action uploads reports, not source code. SARIF results are `note` level and state their static-analysis boundary. The repository now ships `v1.1.0`; pin production workflows to `@v1.1.0` or a commit SHA, and use `@main` only for development. See [the Action guide](docs/user-guide/github-action.md).

---

## Development

Python 3.14, Node.js 26 LTS, npm 11.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
npm ci
.\scripts\check.ps1
```

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install -e . --no-deps
npm ci
bash scripts/check.sh
```

Electron:

```powershell
$env:CRYPTALOOM_BIN = (Resolve-Path '.venv\Scripts\cryptaloom.exe').Path
npm run start --workspace cryptaloom-desktop
```

Build: `python scripts/package.py` for wheel/installers/checksums; `npm run dist:win|dist:linux --workspace cryptaloom-desktop` for local Electron self-testing (desktop packages do not enter the release flow).

---

## Documentation

| Document | Purpose |
|---|---|
| [PROJECT_PLAN_V1.md](docs/PROJECT_PLAN_V1.md) | Authoritative scope, architecture, acceptance, roadmap |
| [Installation](docs/user-guide/install.md) | Windows/Linux CLI and Electron install, upgrade, removal |
| [Compatibility](docs/compatibility.md) | Python/OS/Electron/rule/database support boundaries |
| [GitHub Action](docs/user-guide/github-action.md) | Scan, SARIF, artifacts, privacy defaults |
| [CLI guide](docs/user-guide/cli.md) | Commands, exit codes, examples |
| [Web UI guide](docs/user-guide/web-ui.md) | Ten pages, number semantics, privacy |
| [Plugin development](docs/plugin-development.md) | External rule packs and failure semantics |
| [Rule update process](docs/rules-update-process.md) | Versioning, quality gates, rollback |
| [Security boundaries](docs/security-boundaries.md) | Capability limits, log redaction, Electron defaults |
| [Release process](docs/release-process.md) | Tags, CI, artifacts, verification, rollback |
| [Detection boundaries](docs/detection-boundaries.md) | C0–C4, false positives/negatives, conclusion scope |
| [PQC](docs/pqc-assessment.md) / [Guomi](docs/guomi-assessment.md) / [Planning](docs/migration-planning.md) / [Validation](docs/validation.md) | Engine contracts and limitations |
| [v1.1 summary](docs/reports/v1.1-summary.md) / [v1.1.7 coverage](docs/reports/v1.1.7-coverage-report.md) | Current milestone: metrics, performance delta, coverage semantics |
| [Performance v1.0 baseline](docs/reports/performance-baseline-v1.0.md) / [v1.1.6 performance](docs/reports/v1.1.6-scan-performance.md) | 600-file baseline and auto-worker before/after |
| [jwcrypto pilot](docs/reports/jwcrypto-pilot.md) | Real OSS scan and PQC/Guomi findings |
| [P0/P1 remediation v7](docs/reports/crypto-oss-remediation-2026-11-22.md) / [one-page summary](docs/reports/crypto-oss-summary-2026-11-22.md) | Current matrix data, provenance gate, remaining boundaries |
| [v1.0 acceptance](docs/reports/v1.0-acceptance-report.md) | Item-by-item evidence and gaps (v7 supplement at the end) |
| [CHANGELOG](CHANGELOG.md) | Version history |

---

## Honesty constraints

CryptaLoom will not:

- claim a system is exploitable merely because an algorithm is present;
- claim Guomi compliance because SM2/SM3/SM4 appear;
- equate "no findings" with "no cryptography";
- use demo data, hardcoded numbers, or fixtures as real results;
- describe static identification, a single validation run, or plan acceptance as risk, compliance, or completed migration.

See [security boundaries](docs/security-boundaries.md) and [detection boundaries](docs/detection-boundaries.md).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), [environment](docs/development/environment.md), and the [rule update process](docs/rules-update-process.md). Report vulnerabilities privately per [SECURITY.md](SECURITY.md).

## License

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
