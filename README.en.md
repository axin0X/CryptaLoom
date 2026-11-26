# CryptaLoom

> **Project identity:** the repository, Python package and import namespace `cryptaloom`, CLI command, database file `cryptaloom.sqlite3`, data directories, and `CRYPTALOOM_*` environment variables all use the **CryptaLoom** name.

**Cryptographic Discovery, Assessment & Migration Platform**

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-v1.5%20done%20%2F%201.2.0%20dev-orange.svg)](CHANGELOG.md)

**Language:** [中文](README.md) ｜ English

CryptaLoom scans source code locally for cryptographic APIs and dependencies, builds an evidence-backed asset graph, runs **independent** PQC and Guomi assessments, produces dual-target migration plans, and records validation evidence under controlled conditions. Source never leaves the machine, scanning never executes the scanned project's code, and conclusions always separate "static hit" from "runtime proof".

> **Current stage (2026-11-26):** the latest Release is still `v1.1.0`; `main` is the `v1.2.0` development line plus detection calibration, local API/workbench hardening, **v1.4 Java support** and **v1.5 developer experience**, unpublished. `v1.3.1–v1.3.4` are **temporarily skipped** because the hosted GitHub Actions quota is exhausted. v1.4.1–v1.4.8 and v1.5.1–v1.5.5 are complete. v1.5 does not change `__version__` or the packaging version (still `1.2.0`); it advances the development line to v1.5. See the [v1.5 summary](docs/reports/history.md#report-v1.5-summary) and the [development guide](docs/development/README.md).

---

## What it does

- **Discover crypto assets**: cryptographic APIs, algorithms, libraries and usages in C/C++, Python and Java; built-in rules cover JCA/JCE (Signature, Cipher, MessageDigest, Mac, KeyAgreement, KeyPairGenerator, KeyFactory, SecretKeyFactory, SecureRandom) and Provider/Bouncy Castle; `getInstance` is configuration only, while `sign`/`verify`/`doFinal` record execution, and dynamic algorithms stay unknown. C++ type declarations (such as `Botan::AutoSeeded_RNG` or `CryptoPP::SHA256`) are recorded as C1 configuration clues, never as executed calls; `auto` initializer types from `new` / `std::make_shared` / `std::make_unique` / direct construction / brace initialization participate in type-reference matching. Method calls whose receiver type is proven within the same lexical scope are recorded as C2/`AST_CALL`; unknown receivers are not guessed. **Method pseudo-symbols are currently registered only for three Botan rules (`sign_message` / `verify_message` / `randomize`); direct `auto` construction adds C1 type clues only. This is not a claim of general C++ method coverage.** Current pack/rule/symbol counts and per-rule status: [rule coverage](docs/rules-coverage.md).
- **Assess two migration tracks**: PQC and Guomi use separate rule packs and policy engines and never share a verdict; output candidates, gaps and prerequisites, not rewrite instructions.
- **Plan and validate migration**: seven-dimension dual-target comparison, task DAG, immutable plans and human decisions; four functional templates run under controlled conditions with redacted argv, input versions and before/after scan diffs.
- **Four report formats + standard CBOM**: JSON, HTML, SARIF 2.1.0 and **CycloneDX 1.7 CBOM** (bundled official schema, offline validation), with evidence and limitations kept in `cryptaloom:` properties.
- **Three ways to use it**: CLI, a 10-page Web UI on `127.0.0.1` (global project context, first-paint theme, per-project scan configuration and SQLite backup), and an optional Electron 45.5.0 desktop shell that starts the local service, offers a native directory picker, and cleans up on close.
- **Loopback protections**: in addition to the loopback default, a Host/Origin request guard rejects non-loopback Hosts, cross-site mutations and DNS rebinding; health checks carry a `service=cryptaloom` marker, and backup/active-project deletion have explicit data-lifecycle constraints.
- **Distribute and integrate**: wheel with embedded Web assets, per-user Windows/Linux installers, a GitHub composite Action and `SHA256SUMS`.
- **Java dependencies and bytecode**: static Maven `pom.xml`, Gradle declarations and lockfiles (no build execution, no dependency download); `cryptaloom jar inspect` reads Manifest/`pom.properties`/class bytecode only, without loading, executing or extracting the JAR. Bytecode hits use a separate `BYTECODE_CALL` evidence type and stay C1 candidates.

> CryptaLoom is a **static analysis + controlled validation** tool — not a risk score, compliance certification, or whole-system security certification product.

---

## Quick start

### Install

Full steps: [First five minutes](docs/user-guide/install.md#first-five) for the current source checkout, or [Install, upgrade & uninstall](docs/user-guide/install.md) for the published release. Building from source requires Python 3.14 (Node.js 26 LTS for Web/desktop builds). The [v1.1.0 release](https://github.com/axin0X/CryptaLoom/releases/tag/v1.1.0) ships the wheel, sdist, install-scripts bundle and `SHA256SUMS`, but **does not include the Java/CBOM/v1.5 improvements**; use the source checkout for current features.

```powershell
# Windows
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\install.ps1 `
  -Wheel .\cryptaloom-1.1.0-py3-none-any.whl
cryptaloom doctor
```

```bash
# Linux
bash install/linux/install.sh cryptaloom-1.1.0-py3-none-any.whl
export PATH="$HOME/.local/bin:$PATH"
cryptaloom doctor
```

### Core commands

```powershell
cryptaloom project add .\your-repo --name my-service
# copy the printed prj_... ID
cryptaloom scan prj_xxxxxxxxxxxxxxxxxxxxxxxx
# copy the printed scn_... ID
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
cryptaloom serve   # http://127.0.0.1:8765/
```

Linux uses `~/.local/bin/cryptaloom` after the release install, or `.venv/bin/cryptaloom` after a source install. Four report formats (`json` / `html` / `sarif` / `cbom`), PQC/Guomi assessment, dual-target plans, graph output, JAR inspection and full exit codes: [CLI guide](docs/user-guide/cli.md); page semantics: [Web UI guide](docs/user-guide/web-ui.md).

### Desktop shell (optional)

A thin shell: it requires the CLI, starts `cryptaloom serve`, waits for the health check and loads the loopback Web UI; closing the window stops only the backend it started.

```powershell
npm ci
npm run start --workspace cryptaloom-desktop
```

Build an installer locally with `npm run dist:win|dist:linux --workspace cryptaloom-desktop`. Desktop installers are not published with releases; they are for local use/demo only and are **unsigned**, so SmartScreen may warn about an unknown publisher — see [security boundaries](docs/security-boundaries.md).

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

The Action uploads reports, not source code. SARIF results are `note` level and state their static-analysis boundary. The repository is private, so `uses: axin0X/CryptaLoom@…` works only in the same repository (`uses: ./`) or authorized same-account/enterprise repositories. The v1.3 SARIF auto-upload, PR baseline comparison and asset diff are **not implemented**; only the existing composite Action is available. See [the Action guide](docs/user-guide/github-action.md).

---

## Explicitly out of scope

- ❌ Automatic code rewriting, certificate rotation, or auto-enabling hybrid schemes
- ❌ Unauthorized network scanning, full data-flow analysis, C4 runtime evidence
- ❌ Calling static hits vulnerabilities, single tests whole-system security, or Guomi candidates compliance certification
- ❌ Providing a runtime for Windows 7/8/8.1 (Python 3.14 and Electron 45 both require Windows 10/11; see [compatibility](docs/compatibility.md))

CryptaLoom will also not claim a system is exploitable merely because an algorithm is present; claim Guomi compliance because SM2/SM3/SM4 appear; equate "no findings" with "no cryptography"; or use demo data or fixtures as real results. See [security boundaries](docs/security-boundaries.md) and [detection boundaries](docs/detection-boundaries.md).

---

## Documentation

| Document | Purpose |
|---|---|
| **[Documentation index](docs/README.md)** | **All docs by role: usage / boundaries / implementation / rules / assessment / development / history** |
| [First five minutes](docs/user-guide/install.md#first-five) | Clean install, `doctor`, official demo, scanning your project, common errors |
| [Official demo](examples/README.md#example-demo) | Reproducible 5-file / 27-finding baseline and negative cases |
| [Installation](docs/user-guide/install.md) | Windows/Linux CLI and desktop install, upgrade, removal |
| [CLI guide](docs/user-guide/cli.md) | Commands, exit codes, examples |
| [Web UI guide](docs/user-guide/web-ui.md) | Ten pages, number semantics, privacy |
| [CBOM export](docs/user-guide/cbom.md) | CycloneDX 1.7 export, offline validation, boundaries |
| [GitHub Action](docs/user-guide/github-action.md) | Scan, SARIF, artifacts, privacy defaults |
| [Compatibility](docs/compatibility.md) | Python/OS/Electron/rule/database support boundaries |
| [Security boundaries](docs/security-boundaries.md) | Capability limits, log redaction, Electron defaults |
| [CHANGELOG](CHANGELOG.md) | Version history |
| [v1.5 summary](docs/reports/history.md#report-v1.5-summary) | First-use path, official demo, `rules validate`, Electron 45.5.0 review and trial template |
| [v1.4 Java summary](docs/reports/history.md#report-v1.4-summary) | Java AST/JCA/BC, Maven/Gradle, JAR and benchmark boundaries |
| **[Development guide](docs/development/README.md)** | **Progress, runtime baseline, test gates, quality evidence, release flow** |
| [Architecture overview](docs/architecture/overview.md) / [Decision log](docs/decisions.md) | Layering, data model and durable technical decisions |

---

## Contributing and license

Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [development guide](docs/development/README.md); rule changes follow the [rule development guide](docs/rules-authoring.md). Report vulnerabilities privately per [SECURITY.md](SECURITY.md).

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
