# 规则包

规则包的实际源文件在 `src/cryptaloom/rules/packs/`：当前 **30 个 YAML 包、421 条规则**（340 检测 + 51 算法 + 30 库）、**568 个检测符号**，由加载器、Schema 校验和检测器消费（2026-11-24 新增 Botan/Crypto++、Nettle/libgcrypt/BearSSL/NSS 与 9 个 Python 库包，并支持 C++ 类型引用线索、`auto` 初始化器推断与同词法作用域接收者类型绑定；v1.4 新增 Java JCA 33 条与 Provider/BC 13 条）。C++ 方法伪符号目前只有 Botan 包登记的 3 条规则（`Botan::PK_Signer::sign_message`、`Botan::PK_Verifier::verify_message`、`Botan::AutoSeeded_RNG::randomize`）；其他 C++ 库尚未登记 `Type::method`，不能据此宣称通用方法覆盖。本目录只保留规则 JSON Schema 与写作示例，不是规则源文件。

| 文件（位于 `src/cryptaloom/rules/packs/`） | 内容 |
|---|---|
| `crypto.algorithms.yaml` | 算法注册表（`algorithm` 节点；v0.7 增补 SM9/ZUC；2026-11-24 增补 Argon2id/Argon2i/XSalsa20） |
| `crypto.libraries.yaml` | 库注册表（`library` / `package` 节点；v0.7 增加版本适用范围；2026-11-24 增补 Botan/Crypto++） |
| `crypto.libraries.extended.yaml` | 库注册表扩展（Nettle、libgcrypt、BearSSL、NSS） |
| `crypto.libraries.python_extended.yaml` | 库注册表扩展（PyOpenSSL、PyJWT、passlib、argon2-cffi、bcrypt、python-jose、M2Crypto、ecdsa、rsa） |
| `crypto.api.python.stdlib.yaml` | Python `hashlib` / `hmac` / `ssl` / `secrets` |
| `crypto.api.python.cryptography.yaml` | Python `cryptography` |
| `crypto.api.python.pycryptodome.yaml` | Python `Crypto` / `Cryptodome` |
| `crypto.api.python.pynacl.yaml` | Python PyNaCl（SecretBox、Ed25519、X25519、SealedBox） |
| `crypto.api.python.pyopenssl.yaml` | Python pyOpenSSL（X509、PKey、签名/验签） |
| `crypto.api.python.pyjwt.yaml` | Python PyJWT（encode/decode 与算法参数） |
| `crypto.api.python.passlib.yaml` | Python passlib（口令哈希上下文与算法） |
| `crypto.api.python.argon2_cffi.yaml` | Python argon2-cffi（PasswordHasher、低层 hash_secret） |
| `crypto.api.python.bcrypt.yaml` | Python bcrypt（bcrypt/kdf 口令哈希） |
| `crypto.api.python.python_jose.yaml` | Python python-jose（JWT/JWE 与算法） |
| `crypto.api.python.m2crypto.yaml` | Python M2Crypto（EVP、RSA、X509） |
| `crypto.api.python.ecdsa.yaml` | Python ecdsa（曲线签名/验签） |
| `crypto.api.python.rsa.yaml` | Python rsa（PKCS#1 v1.5 / OAEP / PSS） |
| `crypto.api.c.openssl.yaml` | C/C++ OpenSSL |
| `crypto.api.c.gmssl.yaml` | C/C++ GmSSL 3.x（SM2/SM3/SM4/SM9/ZUC/X.509；规则存在 ≠ 国密合规结论） |
| `crypto.api.c.mbedtls.yaml` | C/C++ Mbed TLS 3.x/4.x（摘要、AEAD、ECDSA、TLS、CTR-DRBG） |
| `crypto.api.c.libsodium.yaml` | C/C++ libsodium 1.0.x（ChaCha20-Poly1305、Ed25519、Argon2i/Argon2id） |
| `crypto.api.c.wolfssl.yaml` | C/C++ wolfSSL/wolfCrypt（TLS、SHA-256、AES-GCM、Ed25519） |
| `crypto.api.c.nettle.yaml` | C Nettle（哈希、HMAC、AES、RSA、ECDSA） |
| `crypto.api.c.libgcrypt.yaml` | C libgcrypt（摘要、MAC、对称加解密、公钥） |
| `crypto.api.c.bearssl.yaml` | C BearSSL（哈希、HMAC、AES-GCM/CCM、ECDSA） |
| `crypto.api.c.nss.yaml` | C NSS（PK11 对称、哈希、HMAC、公钥） |
| `crypto.api.cpp.botan.yaml` | C++ Botan（RNG、哈希/分组密码/MAC 工厂、PK 签名验签、TLS） |
| `crypto.api.cpp.cryptopp.yaml` | C++ Crypto++（哈希/对称/MAC 类型、RSA/ECDSA、AES-GCM） |
| `crypto.api.java.jca.yaml` | Java JCA/JCE 33 条（Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom） |
| `crypto.api.java.provider_bc.yaml` | Java Provider/Bouncy Castle 13 条（Provider 注册/查询、BC/PQC Provider、SM2Signer、SM3Digest、SM4Engine、AESEngine） |

`_schema/` 提供 JSON Schema 与词表；`_examples/` 是规则写作示例。规则语义、置信度与边界见 `docs/rules-authoring.md`、`docs/rules-coverage.md`、`docs/detection-boundaries.md`。
