# 检测规则

内置规则覆盖 Python、C、C++、Java 四类语言，当前 **30 个包、443 条规则、590 个检测符号**。本页只列包级汇总；逐条规则（含 `operation_type`、`semantic`、`limitations`）以 `src/cryptaloom/rules/packs/*.yaml` 为准，用 `cryptaloom rules list --verbose` 查看加载结果。

| 指标 | 数值 |
|---|---|
| 规则包 | 30（检测包 26：Python 13、C 9、C++ 2、Java 2；注册表包 4） |
| 规则 | 443：362 `api_detection` + 51 `algorithm_registry` + 30 `library` |
| 检测符号 | 590（仅检测规则，注册表规则不参与匹配） |
| 语言 | Python、C、C++（继承 C 规则集）、Java |
| 质量门 | 每条规则必须有正例、负例、边界夹具；缺失即加载失败 |
| 最高静态置信度 | C2 精确调用点；C3 需规则声明 `DATA_FLOW` 且检测器证明局部绑定；C++ 类型引用固定 C1 |

| 规则包 | 语言 | 条数 | 符号 | 版本 | 覆盖 |
|---|---|---|---|---|---|
| `crypto.api.python.stdlib` | python | 17 | 23 | 1.2.0 | `hashlib`、`hmac`、`os`、`secrets`、`ssl` |
| `crypto.api.python.cryptography` | python | 87 | 106 | 1.4.0 | pyca/cryptography：Cipher、RSA/ECDSA/ECDH、AEAD、KDF、Fernet、CertificateBuilder |
| `crypto.api.python.pycryptodome` | python | 25 | 25 | 1.1.0 | `Crypto.*`：AES、ChaCha20-Poly1305 等 |
| `crypto.api.python.pynacl` | python | 5 | 9 | 1.0.0 | `nacl.secret` / `signing` / `public` 公开类 |
| `crypto.api.python.pyopenssl` | python | 5 | 6 | 1.2.0 | X509、PKey、签名验签、对称加解密 |
| `crypto.api.python.pyjwt` | python | 2 | 2 | 1.0.0 | `encode` / `decode` 与 `algorithm(s)` |
| `crypto.api.python.passlib` | python | 8 | 8 | 1.1.0 | bcrypt / Argon2 / PBKDF2 / scrypt 的 hash 与 verify |
| `crypto.api.python.argon2_cffi` | python | 3 | 3 | 1.1.0 | `PasswordHasher`、`hash_secret`、`verify_secret` |
| `crypto.api.python.bcrypt` | python | 3 | 3 | 1.1.0 | `hashpw`、`gensalt`、`checkpw` |
| `crypto.api.python.python_jose` | python | 4 | 4 | 1.0.0 | JWT / JWE 与算法参数 |
| `crypto.api.python.m2crypto` | python | 5 | 6 | 1.0.0 | EVP、RSA、X509 |
| `crypto.api.python.ecdsa` | python | 2 | 3 | 1.0.0 | 曲线签名与验签 |
| `crypto.api.python.rsa` | python | 5 | 5 | 1.0.0 | PKCS#1 v1.5 / OAEP / PSS |
| `crypto.api.c.openssl` | c | 19 | 56 | 1.1.0 | OpenSSL / Tongsuo，EVP 高层与经典低层 |
| `crypto.api.c.gmssl` | c | 22 | 86 | 1.2.0 | GmSSL 3.x：SM2 / SM3 / SM4 / SM9 / ZUC |
| `crypto.api.c.mbedtls` | c | 7 | 20 | 1.0.0 | SHA-2、AES-GCM、ECDSA、TLS、CTR-DRBG |
| `crypto.api.c.libsodium` | c | 11 | 25 | 1.2.0 | ChaCha20-Poly1305、Ed25519、Argon2i/id、sealed box |
| `crypto.api.c.wolfssl` | c | 9 | 31 | 1.1.0 | TLS、SHA-256、AES-GCM、Ed25519、DRBG |
| `crypto.api.c.nettle` | c | 9 | 26 | 1.1.0 | 哈希、HMAC、AES、AES-GCM、X25519 基点乘、RSA |
| `crypto.api.c.libgcrypt` | c | 6 | 15 | 1.0.0 | 摘要、MAC、对称、公钥 |
| `crypto.api.c.bearssl` | c | 7 | 14 | 1.1.0 | 哈希、AES-CBC、ECDSA、RSA、TLS |
| `crypto.api.c.nss` | c | 8 | 15 | 1.1.0 | PK11 摘要、对称上下文、签名验签、密钥生成 |
| `crypto.api.cpp.botan` | cpp | 13 | 18 | 1.1.0 | 工厂式哈希/分组/MAC、PK 签名验签、TLS、类型化调用 |
| `crypto.api.cpp.cryptopp` | cpp | 12 | 13 | 1.0.0 | 哈希/对称/MAC 类型、RSA/ECDSA、AES-GCM |
| `crypto.api.java.jca` | java | 47 | 47 | 1.4.7 | Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyStore 等 |
| `crypto.api.java.provider_bc` | java | 21 | 21 | 1.4.8 | Provider 注册、Bouncy Castle、SM2Signer、SM2Engine、GCMBlockCipher |
| `crypto.algorithms` | — | 51 | — | 1.5.0 | 算法事实登记，不产生 finding |
| `crypto.libraries` | — | 17 | — | 1.5.0 | 库事实登记 |
| `crypto.libraries.extended` | — | 4 | — | 1.0.0 | Nettle、libgcrypt、BearSSL、NSS |
| `crypto.libraries.python_extended` | — | 9 | — | 1.0.0 | 九个 Python 第三方库 |

## 契约

- 注册表回答「算法/库是什么」，检测规则回答「代码里出现了哪个符号、在做什么」。检测规则的 `semantic.algorithm` 与 `library` 必须能在注册表解析，否则 `RuleRegistry.unresolved_references()` 报错。
- `getInstance` 之类只记配置，`sign` / `verify` / `doFinal` 才记执行；方向未定的接口保持 `operation_type: unknown`。
- 扫描记录写入 `scans.rule_pack_versions`，可以回溯每条 finding 由哪套规则、哪个版本产生。
- 外部规则包通过 `CRYPTALOOM_RULE_PACKS` 加载，不计入内置计数。写法见[规则开发指南](rules-authoring.md)。

## 已知不覆盖

动态拼接的算法名、反射/注册表间接调用、二进制文件内的算法使用、运行时密钥材料。静态命中不等于运行时在执行；「没有发现」也不等于「没有使用密码学」。测试如何守住这些承诺见 [tests/README](../tests/README.md)。
