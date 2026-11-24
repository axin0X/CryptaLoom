# 规则包

规则包的实际源文件在 `src/cryptaloom/rules/packs/`：当前 **11 个 YAML 包、264 条规则**（201 检测 + 50 算法 + 13 库）、**380 个检测符号**，由加载器、Schema 校验和检测器消费（2026-11-24 新增 PyNaCl 包与 libsodium 口令哈希拆分）。本目录只保留规则 JSON Schema 与写作示例，不是规则源文件。

| 文件（位于 `src/cryptaloom/rules/packs/`） | 内容 |
|---|---|
| `crypto.algorithms.yaml` | 算法注册表（`algorithm` 节点；v0.7 增补 SM9/ZUC；2026-11-24 增补 Argon2id/Argon2i/XSalsa20） |
| `crypto.libraries.yaml` | 库注册表（`library` / `package` 节点；v0.7 增加版本适用范围） |
| `crypto.api.python.stdlib.yaml` | Python `hashlib` / `hmac` / `ssl` / `secrets` |
| `crypto.api.python.cryptography.yaml` | Python `cryptography` |
| `crypto.api.python.pycryptodome.yaml` | Python `Crypto` / `Cryptodome` |
| `crypto.api.python.pynacl.yaml` | Python PyNaCl（SecretBox、Ed25519、X25519、SealedBox） |
| `crypto.api.c.openssl.yaml` | C/C++ OpenSSL |
| `crypto.api.c.gmssl.yaml` | C/C++ GmSSL 3.x（SM2/SM3/SM4/SM9/ZUC/X.509；规则存在 ≠ 国密合规结论） |
| `crypto.api.c.mbedtls.yaml` | C/C++ Mbed TLS 3.x/4.x（摘要、AEAD、ECDSA、TLS、CTR-DRBG） |
| `crypto.api.c.libsodium.yaml` | C/C++ libsodium 1.0.x（ChaCha20-Poly1305、Ed25519、Argon2i/Argon2id） |
| `crypto.api.c.wolfssl.yaml` | C/C++ wolfSSL/wolfCrypt（TLS、SHA-256、AES-GCM、Ed25519） |

`_schema/` 提供 JSON Schema 与词表；`_examples/` 是规则写作示例。规则语义、置信度与边界见 `docs/rules-authoring.md`、`docs/rules-coverage.md`、`docs/detection-boundaries.md`。
