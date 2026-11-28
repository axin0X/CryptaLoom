# CryptaLoom UI smoke corpus

`examples/ui-smoke-project` is a small, static, four-language corpus used by
`tests/e2e/ui-smoke.spec.ts` to exercise every CryptaLoom Web page, including the
paths that must be **blocked** (validation errors, conflicts, protected records).

Nothing here is executed and no value is a real key, credential or certificate.
The corpus is copied into a throwaway data directory by
`tests/e2e/serve_ui_smoke.py`, so scanning never touches user data.

## What each file is for

| File | Purpose |
| --- | --- |
| `src/python/app_crypto.py` | Conventional usage: RSA-OAEP, RSA PKCS#1 v1.5, ECDH, ECDSA, AES-GCM, ChaCha20-Poly1305, SHA-256. Drives confirmed assets and PQC "migration recommended" rows. |
| `src/python/legacy_weak.py` | Deliberately weak primitives: MD5, SHA-1, AES-CBC, single DES in ECB. Drives `needs_review`, "weak algorithm" verdicts and migration tasks. |
| `src/python/negative.py` | Must produce **no** findings: crypto-looking names only in comments, strings and user-defined functions. |
| `src/java/demo/GmCrypto.java` | Chinese commercial cryptography via Bouncy Castle: SM2 sign/verify, SM3, SM4. Drives the Guomi `already_guomi` group. |
| `src/java/demo/JcaCrypto.java` | JCA/JCE usage, including AES/CBC, MD5, SHA1withRSA and DESede. Second library family for filters. |
| `src/java/demo/DynamicAlgorithm.java` | `Cipher.getInstance(variable)` — algorithm stays `unknown`; never guessed. |
| `src/c/evp_crypto.c` | OpenSSL EVP: AES-256-CBC, MD5, SHA-256 signing. C language coverage and `unknown` algorithm for the EVP signature path. |
| `src/cpp/candidate.cpp` | `Botan::SHA_256` type reference never executed — exactly one C1 **candidate** asset. |

## Expected baseline (asserted by `serve_ui_smoke.py`)

| Metric | Value |
| --- | --- |
| Source files | 8 (Python 3, Java 3, C 1, C++ 1) |
| Assets | 69 — 68 `confirmed_static`, 1 `candidate` |
| `needs_review` assets | 20 |
| Findings with unknown fields | 17 |
| Libraries | 6: cryptography, hashlib, java.jca, java.bouncycastle, openssl, botan |
| Algorithms | 14: aes, chacha20, des, 3des, rsa, ec, md5, sha1, sha256, sm2, sm3, sm4, unknown, not_applicable |
| Graph | ~151 nodes / ~332 edges (2 层邻域展开可用) |
| PQC verdicts (retention 10y, window 3y, TLS 1.3) | migration_recommended 7 · needs_review 46 · no_unconditional_replacement 16 |
| Guomi verdicts (TLCP 1.1, runtime gmssl) | already_guomi 7 · guomi_candidate 35 · needs_review 27 |
| Migration plan (`pqc+guomi`, version 1) | 474 tasks (50 per page, 10 pages); 465 of them have a validation template |
| 22 条国密标准目录 | 由 `GET /api/standards/guomi` 提供，不依赖语料 |

## Reproduce

```powershell
$env:PYTHONPATH='src'
$env:CRYPTALOOM_E2E_PORT='8899'
.\.venv\Scripts\python.exe tests\e2e\serve_ui_smoke.py
```

Or run the full smoke spec (starts the isolated backend and Vite automatically):

```powershell
$env:CRYPTALOOM_E2E_FIXTURE='tests/e2e/serve_ui_smoke.py'
$env:CRYPTALOOM_E2E_PROJECT='[SMOKE] ui-smoke'
node tests/e2e/run_playwright.mjs tests/e2e/ui-smoke.spec.ts
```
