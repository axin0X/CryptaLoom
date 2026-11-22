# 规则包

本目录是 CryptaLoom 的**规则源文件**。当前 10 个 YAML 包、143 条规则（107 检测 + 24 算法 + 12 库）、262 个检测符号已实现并由加载器、Schema 校验和检测器消费（v1.1.4 补 wolfSSL RNG 与 libsodium sealed box，v1.1.5 补 `random.secrets`、EC keygen 与 secrets 库登记）：

| 文件 | 内容 |
|---|---|
| `crypto.algorithms.yaml` | 算法注册表（`algorithm` 节点；v0.7 增补 SM9/ZUC） |
| `crypto.libraries.yaml` | 库注册表（`library` / `package` 节点；v0.7 增加版本适用范围） |
| `crypto.api.python.stdlib.yaml` | Python `hashlib` / `hmac` / `ssl` / `secrets` |
| `crypto.api.python.cryptography.yaml` | Python `cryptography` |
| `crypto.api.python.pycryptodome.yaml` | Python `Crypto` / `Cryptodome` |
| `crypto.api.c.openssl.yaml` | C/C++ OpenSSL |
| `crypto.api.c.gmssl.yaml` | C/C++ GmSSL 3.x（SM2/SM3/SM4/SM9/ZUC/X.509；规则存在 ≠ 国密合规结论） |
| `crypto.api.c.mbedtls.yaml` | C/C++ Mbed TLS 3.x/4.x（摘要、AEAD、ECDSA、TLS、CTR-DRBG） |
| `crypto.api.c.libsodium.yaml` | C/C++ libsodium 1.0.x（ChaCha20-Poly1305、Ed25519、Argon2id） |
| `crypto.api.c.wolfssl.yaml` | C/C++ wolfSSL/wolfCrypt（TLS、SHA-256、AES-GCM、Ed25519） |

`_schema/` 提供 JSON Schema 与词表；`_examples/` 是规则写作示例。运行时从 `src/cryptaloom/rules/packs/` 读取安装包副本，测试同时校验 `rules/` 与包内副本一致。规则语义、置信度与边界见 `docs/rules-authoring.md`、`docs/rules-coverage.md`、`docs/detection-boundaries.md`；v0.7 新增 GmSSL SM4 AEAD、SM9、ZUC、X.509 检测规则并扩充 SM4 模式符号，同时增加算法/库登记。
