# 示例项目

> **合并说明（2026-11-27）：** 官方 Demo 与 CBOM demo 的说明合并到本文件；示例源码、脚本与 JSON 产物仍在 `demo-project/` 与 `cbom-demo/`。Demo 基线是 5 files / 27 findings / 27 assets；CBOM demo 由真实扫描导出，不是手写样例。

<a id="example-demo"></a>

## 官方 Demo（静态分析基线）

`demo-project/` is a deliberately small, mixed-language fixture for the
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

- `demo-project/src/cpp/candidate.cpp` declares `Botan::SHA_256` but never executes a hash;
  it is a **C1 candidate**, not a runtime finding.
- `demo-project/src/java/demo/DynamicAlgorithm.java` passes a runtime `String` to
  `Cipher.getInstance`; the algorithm remains **unknown** and is not guessed.
- `demo-project/src/python/negative.py` contains comments, strings, same-name user functions
  and an unused import; those are **not** API findings.

### One command

From the repository root.

Windows PowerShell (`pwsh` 7+, or Windows PowerShell 5.1):

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

Linux/macOS:

```bash
# After installing CryptaLoom into .venv, as in docs/user-guide/install.md#first-five
CRYPTALOOM_BIN=.venv/bin/cryptaloom ./examples/demo-project/scan.sh
```

Both scripts use `build/demo-data` by default, so they do not overwrite your
normal CryptaLoom data directory. They print the project/scan IDs and write
JSON, HTML, SARIF and CBOM reports to `build/demo-report/`. If `cryptaloom` is
already on `PATH`, drop the `CRYPTALOOM_BIN=` prefix.

### Manual Linux equivalent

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

### Reproducible baseline

A fresh scan of `demo-project/` is expected to produce:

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

### PQC note (honest boundary)

The current built-in **call-detection** rules do not register ML-KEM or ML-DSA
APIs. The demo therefore does not invent a fake `MLKEM` call. It demonstrates
the separate PQC assessment path from the RSA/ECDH assets:

```powershell
cryptaloom assess pqc prj_... --data-years 10 --migration-years 3 --protocol "TLS 1.3"
```

Assessment candidates are migration considerations, not proof that a
replacement API is already present.

---

<a id="example-cbom"></a>

## CBOM 公开 demo

最小、自包含、可公开分发的 CBOM 示例（Apache-2.0，与仓库同许可）。

- `cbom-demo/src/`：三个自编写的小 Python 文件——SHA-256 摘要、AES-GCM 加密（内联
  `AESGCM(key).encrypt(...)` 链：v1.2 质量加固后构造与加密方向分别命中）、EC 密钥生成
  （后者用途按设计为 `unknown`，演示未知用途资产如何保留标识导出）。
- `cbom-demo/demo.cbom.json`：由 `scripts/export_cbom_demo.py` 对 `cbom-demo/src/` 做**真实扫描**后导出的
  CycloneDX 1.7 CBOM，已通过随包官方 Schema（tag 1.7.2）本地校验。不是手写示例，
  不含硬编码统计。

### 重新生成

```powershell
python scripts/export_cbom_demo.py
```

脚本使用一次性临时数据目录，不触碰用户真实数据。修改 demo 源码或适配器后应重跑并提交新文件。

### 验证

```powershell
python -c "import json; from cryptaloom.cbom import validate_cbom; validate_cbom(json.load(open('examples/cbom-demo/demo.cbom.json', encoding='utf-8'))); print('OK')"
```

互操作回归见 `tests/integration/test_cbom_interop.py`：真实扫描导出通过官方 Schema、
证据扩展（`cryptaloom:` properties）逐项保留、且产物是含 `cryptoProperties` 的 CBOM
而非普通 SBOM。字段契约见 `docs/user-guide/cbom.md#cbom-mapping`。
