# CryptaLoom official demo (static analysis only)

This directory is a deliberately small, mixed-language fixture for the
CryptaLoom first-run experience. It contains **no real keys, certificates or
secrets**. Every value is a placeholder and the code is not intended to run.

The demo exercises APIs that the **current built-in rules** actually recognise:

| Area | Demo API | Expected asset |
|---|---|---|
| AES | Python `AESGCM(...).encrypt(...)` | `aes`, `aead`, `encrypt` |
| RSA encryption | Python `padding.OAEP` + `public_key.encrypt` | `rsa`, `public_key_encryption` |
| RSA signature | Python `padding.PKCS1v15` + local RSA key `sign` | `rsa`, `digital_signature`, `sign` |
| ECDH | Python `private_key.exchange(ec.ECDH(), ...)` | `ec`, `key_exchange` |
| ECDSA | Python `ec.ECDSA` + local EC key `sign` | `ec`, `digital_signature`, `sign` |
| SM2 | Bouncy Castle `SM2Signer.generateSignature` / `verifySignature` | `sm2`, `sign` / `verify` |
| SM3 | Bouncy Castle `SM3Digest.doFinal` | `sm3`, `hash` |
| SM4 | Bouncy Castle `SM4Engine` configuration | `sm4`, `symmetric_encryption` |

The demo also keeps evidence states separate:

- `src/cpp/candidate.cpp` declares `Botan::SHA_256` but never executes a hash;
  it is a **C1 candidate**, not a runtime finding.
- `src/java/demo/DynamicAlgorithm.java` passes a runtime `String` to
  `Cipher.getInstance`; the algorithm remains **unknown** and is not guessed.
- `src/python/negative.py` contains comments, strings, same-name user functions
  and an unused import; those are **not** API findings.

## One command

From the repository root.

Windows PowerShell (`pwsh` 7+, or Windows PowerShell 5.1):

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

Linux/macOS:

```bash
# After installing CryptaLoom into .venv, as in docs/user-guide/first-five-minutes.md
CRYPTALOOM_BIN=.venv/bin/cryptaloom ./examples/demo-project/scan.sh
```

Both scripts use `build/demo-data` by default, so they do not overwrite your
normal CryptaLoom data directory. They print the project/scan IDs and write
JSON, HTML, SARIF and CBOM reports to `build/demo-report/`. If `cryptaloom` is
already on `PATH`, drop the `CRYPTALOOM_BIN=` prefix.

## Manual Linux equivalent

```bash
export PATH="$PWD/.venv/bin:$PATH"
export CRYPTALOOM_DATA_DIR="$PWD/build/demo-data"
cryptaloom doctor
cryptaloom project add ./examples/demo-project --name cryptaloom-demo
# copy the printed prj_... ID
cryptaloom scan prj_...
cryptaloom report scn_... --format html --output build/demo-report/demo.html
```

The report semantics are identical across platforms: the same finding status,
algorithm, usage and operation are emitted; only paths and IDs differ.

## Reproducible baseline

A fresh scan of this directory is expected to produce:

```text
5 files scanned / 5 parsed
27 findings: 26 confirmed, 1 candidate, 8 unknown
27 assets
```

The exact asset count is derived from the current built-in rules; changing the
fixture without updating this baseline can make the demo misleading. The
`scan.ps1` output includes the same summary so drift is visible, and
`tests/integration/test_cli.py::TestDemoProject` pins the baseline in the test
suite (hosted CI is currently paused).

## PQC note (honest boundary)

The current built-in **call-detection** rules do not register ML-KEM or ML-DSA
APIs. The demo therefore does not invent a fake `MLKEM` call. It demonstrates
the separate PQC assessment path from the RSA/ECDH assets:

```powershell
cryptaloom assess pqc prj_... --data-years 10 --migration-years 3 --protocol "TLS 1.3"
```

Assessment candidates are migration considerations, not proof that a
replacement API is already present.
