# 检测规则覆盖清单（v0.3–v1.5；2026-11-26 规则开发体验）

| 项目 | 内容 |
|---|---|
| 状态 | v0.3–v1.2.0 的 Python/C/C++ 规则之后，**v1.4（2026-11-25）新增 Java 68 条**：JCA/JCE 47 条（`crypto.api.java.jca` 1.4.7）与 Provider/Bouncy Castle 21 条（`crypto.api.java.provider_bc` 1.4.8）。当前 **30 包 / 443 条**（362 检测 / 51 算法 / 30 库，**590 个检测符号**）。v0.6/v0.7 各自新增独立策略规则包，不混入检测注册表；v1.0 未新增内置规则，增加外部规则包运行时加载 |
| 上游依据 | `docs/archive/PROJECT_PLAN_V1.md` §12 v0.2–v1.0；`docs/PROJECT_PLAN_V2.md` §v1.1.4–v1.1.5、§v1.4.1–v1.4.8、§v1.5.3 |
| 代码映射 | `src/cryptaloom/rules/packs/*.yaml`、`policies/pqc/packs/*.yaml`、`policies/guomi/packs/*.yaml`、`detection/`、`semantic/evaluator.py`、`inventory/` |
| 机器可读 | `cryptaloom rules list --json`、`GET /api/rules`（检测规则）；`cryptaloom assess pqc --json`（PQC 策略）、`cryptaloom assess guomi --json`（Guomi 策略） |
| 语义说明 | [`detection-boundaries.md`](./detection-boundaries.md)（§11 与附录 A）、[`pqc-assessment.md`](./pqc-assessment.md)、[`guomi-assessment.md`](./guomi-assessment.md) |

这份文档回答：**检测规则到底能识别什么、语义依据是什么、验证在哪里**。PQC 算法登记和迁移规则、Guomi 国密适配规则是两套独立策略包，分别见 [`pqc-assessment.md`](./pqc-assessment.md) 与 [`guomi-assessment.md`](./guomi-assessment.md)，不计入下表的 443 条检测/登记规则。v1.0 的外部规则包（`CRYPTALOOM_RULE_PACKS`）不计入内置计数，通过 `rules list` 查看实际加载的包与规则；其字段和验收要求见 [`rules-authoring.md`](./rules-authoring.md#6-外部规则包插件)。本文档不回答「系统是否安全」「是否满足国密要求」——那些不是本工具的结论（见 `docs/detection-boundaries.md` §8）。

## 1. 总览

| 指标 | 数值 |
|---|---|
| 规则包 | 30（检测包 26：Python 13、C 9、C++ 2、Java 2；注册表包 4） |
| 规则总数 | **443**（全部 `enabled: true`）：**362** `api_detection` + 51 `algorithm_registry` + **30** `library` |
| 受检符号 | **590**（只属于检测规则；注册表规则不参与匹配） |
| 分析语言 | Python、C、C++（C++ 继承 C 规则集）、Java |
| 每条规则的信噪比背书 | 1 组正例 + 1 组负例 + 1 组边界夹具（Schema 强制，缺失即加载失败） |
| 最高静态置信度 | C2：精确调用点；C3：规则要求 `DATA_FLOW` 且检测器证明局部绑定；C++ 类型引用固定 C1；C4 静态不产出 |

| 规则包 | 语言 | 规则数 | 符号数 | 包版本 | 覆盖库 |
|---|---|---|---|---|---|
| `crypto.api.python.stdlib` | python | 17 | 23 | 1.2.0 | `hashlib`、`hmac`、`os`、`secrets`、`ssl` |
| `crypto.api.python.cryptography` | python | 87 | 106 | 1.4.0 | `cryptography`（pyca/hazmat）+ RSA/ECDSA/ECDH/AEAD/KDF/Cipher/Fernet/CertificateBuilder 局部绑定伪符号 |
| `crypto.api.python.pycryptodome` | python | 25 | 25 | 1.1.0 | `Crypto.*`（PyCryptodome）+ AES/ChaCha20-Poly1305 局部绑定伪符号 |
| `crypto.api.python.pynacl` | python | 5 | 9 | 1.0.0 | PyNaCl（`nacl.secret` / `nacl.signing` / `nacl.public` 公开类构造） |
| `crypto.api.python.pyopenssl` | python | 5 | 6 | 1.2.0 | pyOpenSSL（X509、PKey、签名/验签、对称加解密） |
| `crypto.api.python.pyjwt` | python | 2 | 2 | 1.0.0 | PyJWT（`encode`/`decode` 与 `algorithm(s)` 参数） |
| `crypto.api.python.passlib` | python | 8 | 8 | 1.1.0 | passlib（bcrypt/Argon2/PBKDF2/scrypt 的 hash 与 verify） |
| `crypto.api.python.argon2_cffi` | python | 3 | 3 | 1.1.0 | argon2-cffi（`PasswordHasher`、`hash_secret`、`verify_secret`） |
| `crypto.api.python.bcrypt` | python | 3 | 3 | 1.1.0 | bcrypt（`hashpw`、`gensalt`、`checkpw`） |
| `crypto.api.python.python_jose` | python | 4 | 4 | 1.0.0 | python-jose（JWT/JWE 与算法） |
| `crypto.api.python.m2crypto` | python | 5 | 6 | 1.0.0 | M2Crypto（EVP、RSA、X509） |
| `crypto.api.python.ecdsa` | python | 2 | 3 | 1.0.0 | python-ecdsa（曲线签名/验签） |
| `crypto.api.python.rsa` | python | 5 | 5 | 1.0.0 | `rsa`（PKCS#1 v1.5 / OAEP / PSS） |
| `crypto.api.c.openssl` | c | 19 | 56 | 1.1.0 | OpenSSL / Tongsuo（EVP 高层 + 经典低层） |
| `crypto.api.c.gmssl` | c | 22 | 86 | 1.2.0 | GmSSL 3.x（SM2 / SM3 / SM4 / SM9 / ZUC，含 X.509） |
| `crypto.api.c.mbedtls` | c | 7 | 20 | 1.0.0 | Mbed TLS 3.x/4.x（SHA-256/512、AES-GCM、ECDSA、TLS、CTR-DRBG） |
| `crypto.api.c.libsodium` | c | 11 | 25 | 1.2.0 | libsodium 1.0.x（ChaCha20-Poly1305、Ed25519、Argon2i/Argon2id、sealed box） |
| `crypto.api.c.wolfssl` | c | 9 | 31 | 1.1.0 | wolfSSL/wolfCrypt（TLS、SHA-256、AES-GCM、Ed25519、DRBG） |
| `crypto.api.c.nettle` | c | 9 | 26 | 1.1.0 | Nettle（哈希、HMAC、AES 加/解密、AES-GCM 加/解密、X25519 基点乘、RSA） |
| `crypto.api.c.libgcrypt` | c | 6 | 15 | 1.0.0 | libgcrypt（摘要、MAC、对称加解密、公钥） |
| `crypto.api.c.bearssl` | c | 7 | 14 | 1.1.0 | BearSSL（哈希、AES-CBC 加/解密、ECDSA 签名/验签、RSA、TLS） |
| `crypto.api.c.nss` | c | 8 | 15 | 1.1.0 | NSS（PK11 摘要、对称上下文、签名/验签、密钥生成、公钥加/解密） |
| `crypto.api.cpp.botan` | cpp | 13 | 18 | 1.1.0 | Botan（RNG、哈希/分组密码/MAC 工厂、PK 签名验签、TLS、接收者类型化方法调用） |
| `crypto.api.cpp.cryptopp` | cpp | 12 | 13 | 1.0.0 | Crypto++（哈希/对称/MAC 类型、RSA/ECDSA、AES-GCM） |
| `crypto.api.java.jca` | java | 47 | 47 | 1.4.7 | JCA/JCE（Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom、KeyGenerator、KeyStore、CertificateFactory、SSLContext、CipherInputStream/OutputStream、SecretKeySpec、IvParameterSpec、PBEKeySpec） |
| `crypto.api.java.provider_bc` | java | 21 | 21 | 1.4.8 | JCA Provider 注册/查询、Bouncy Castle 标准/PQC Provider、SM2Signer、SM2Engine、GCMBlockCipher、OAEPEncoding、Ed25519Signer、X25519Agreement、SM3Digest、SM4Engine、AESEngine |
| `crypto.algorithms` | 语言无关 | 51 | — | 1.5.0 | 算法事实登记（不产生 finding；v0.7 增补 SM9/ZUC；v1.2 增补 SHA-224/SHAKE/scrypt/3DES/Camellia/ARIA/DES/Poly1305/Ed448/X448/DSA/DH/KBKDF/HMAC 族等 23 项；2026-11-24 增补 Argon2id/Argon2i/XSalsa20/bcrypt） |
| `crypto.libraries` | 语言无关 | 17 | — | 1.5.0 | 库事实登记（v0.7 版本范围；2026-11-22 增补 mbedtls/libsodium/wolfssl/secrets；2026-11-24 增补 pynacl/botan/cryptopp；v1.4 增补 java.jca/java.bouncycastle） |
| `crypto.libraries.extended` | 语言无关 | 4 | — | 1.0.0 | 库事实登记扩展（Nettle、libgcrypt、BearSSL、NSS） |
| `crypto.libraries.python_extended` | 语言无关 | 9 | — | 1.0.0 | 库事实登记扩展（PyOpenSSL、PyJWT、passlib、argon2-cffi、bcrypt、python-jose、M2Crypto、ecdsa、rsa） |

包版本按内容变化独立递增：v1.2 质量加固后 stdlib 为 `1.2.0`、cryptography 为 `1.3.0`、pycryptodome 为 `1.1.0`；2026-11-24 新增 `crypto.api.python.pynacl` `1.0.0`，libsodium `1.2.0`；随后扩展新增 15 个检测包（均为 `1.0.0`），`crypto.algorithms` 与 `crypto.libraries` 升至 `1.5.0`，`crypto.libraries.extended` / `crypto.libraries.python_extended` 为 `1.0.0`；算法对照后 cryptography 升至 `1.4.0`、pyopenssl 升至 `1.2.0`；v1.4 新增 `crypto.api.java.jca` `1.4.7` 与 `crypto.api.java.provider_bc` `1.4.8`（由 1.4.2/1.4.3 扩充高频 JCA/BC 规则）。扫描记录把包版本写入 `scans.rule_pack_versions`，因此「这条 finding 是哪套规则、哪个版本产生的」可回溯。

注册表回答「算法/库是什么」，检测规则回答「代码里出现了哪个符号、在做什么」。后者的 `semantic.algorithm`（非 `unknown`）与 `library` 必须能在注册表中解析，否则 `RuleRegistry.unresolved_references()` 报错。注册表规则声明 `symbols` 会被加载器拒绝。

---

## 2. 匹配与语义契约

| 语言 | `match_kind` | 匹配对象 | 说明 |
|---|---|---|---|
| Python | `qualified_call` | AST `Call` 节点的**解析后限定名** | import 别名、函数内 import；未还原的名字保持原样。v0.3 另在同一作用域追踪已知 key factory 绑定，发出内部伪符号；v1.2 扩展绑定失效语义（重赋值/遮蔽即失效）、内联构造接收者（`AESGCM(key).encrypt(...)`）、`getattr` 动态分发（C1 候选）与算法/模式描述符引用；2026-11-24 增加受限接收者链：显式登记的工厂与 self-returning fluent 方法可跨多行解析，未知接收者仍保持 unknown，深度上限 12 |
| C / C++ | `call` | `call_expression` 的**函数名** | 支持 `identifier`、`field_expression`、C++ `qualified_identifier`；裸名精确匹配，不推断头文件。v1.2 另对同文件函数式宏做单层可证明展开、对局部可证明函数指针间接调用追踪（命中保留书写被调名，解析目标写入 provenance）。2026-11-24 起，C++ 对简单标识符接收者尝试合成 `Type::method` 伪符号：仅同一词法作用域、唯一 crypto 类型、声明行早于调用行时生效；只匹配显式登记了该伪符号的规则，未知/冲突接收者不命中。当前只有 Botan 的 3 条方法规则 |
| C++ | `type_reference` | `declaration` / `parameter_declaration` / `field_declaration` / `alias_declaration` 的类型文本 | 提取具名类型（含模板实参内层类型、唯一 `using namespace` 与词法命名空间解析）；2026-11-24 对 `auto` 声明从 `new` / `std::make_shared` / `std::make_unique` / 直接构造 / `T{...}` 花括号初始化器提取类型，任意工厂模板实参不推断；命中固定 `TYPE_REFERENCE` 证据、C1 候选，不证明构造执行或参数安全 |
| Java | `java_method` | AST 中可证明接收者类型的 `MethodInvocation` / `ObjectCreation` 的 `Type.method` | import 简单名、局部变量、参数、字段、`this.field`、`new X()`、cast、工厂返回和 `var` 可解析接收者类型；项目自定义同名类没有 `java.*`/`javax.*`/`org.bouncycastle.*` import 或 FQN 时不按库规则命中。JAR 字节码不用此匹配，另走 `BYTECODE_CALL` |

不可协商的约束：

1. **符号级精确**，不使用正则/通配。`hashlib.md5_extra` 不匹配 `hashlib.md5`；`sm2_sign_local` 不匹配 `sm2_sign`。
2. **纯文本线索永不构成确认调用**。未解析文件降级为 `SOURCE_TEXT` + `candidate` + C0，由 `Finding` 模型强制。
3. **证据强度决定状态**，不由规则作者随意声明。C3 只有「规则要求 `DATA_FLOW` + 检测器证明局部绑定」同时成立才产生；否则封顶 C2。
4. **语义按 `rule_id` 精确求值**，不按变量名猜用途。参数值必须可证明；变量/表达式生成 `unknown_reason` 并进入 `needs_review`。
5. **`unknown` 不降级调用置信度**。已确认调用仍是 `confirmed_static`，只是语义字段未知且需复核。`not_applicable` 是已判定结论：熵源、TLS 上下文不选择具体算法，因此不进入 `unknown_fields`，也不强制复核。
6. **构造器不是它配置的操作**。`PSS(...)`、`Cipher(...)`、`AES.new(...)` 记 `operation_type: configuration`；方向只能由后续 sign/encrypt/decrypt 调用证明。
7. **被遮蔽的名字不解析**。Python 模块/函数参数/局部赋值/嵌套 def/class/comprehension 目标名会遮蔽 import；检测器宁可少报，也不把本地同名对象当成库调用。
8. **静态扫描不产出 C4**。每条 finding 固定附带「静态分析无法证明代码在运行时实际执行」。
9. **绑定可失效，歧义即静默**（v1.2）。工厂绑定记录生效行；哨兵重赋值（`key = None`/其他工厂）使旧绑定自该行失效；同一作用域对同一名字绑定不同工厂且无法区分时，方法伪符号静默（构造调用仍命中）。纯标注 `AnnAssign`（无值）不构成绑定。
10. **宏展开与指针追踪只认可证明情形**（v1.2）。函数式宏：同文件 `#define`、宏体为单个已知符号调用、无 `#`/`##`/字面量拼接、单层、非 `#if 0` 死分支；对象式别名不展开。函数指针：仅追踪同一函数内由已知符号赋值的局部指针，重赋值即失效，参数/文件作用域未赋值指针静默。两类命中都带 provenance 说明；指针命中保留书写被调名（如 `fn`），不替换为解析目标。
11. **类型声明不等于调用**（2026-11-24）。C++ `type_reference` 只从声明位置提取类型名，固定 C1/candidate；即使类型构造可能隐含初始化，也不升级为 confirmed，不推断模板参数的安全属性。
12. **通用 C 符号可按头文件围栏**（2026-11-24）。Nettle/libgcrypt/BearSSL/NSS 等无唯一前缀的 API 可声明 `include_hints`；文件未包含对应密码头时命中被丢弃，避免把另一个库的同名实现算作本库。OpenSSL 的 `HMAC_*` 与 GmSSL 低层符号也采用同类围栏。该围栏不构成实现归属证明。

---

## 3. Python 规则清单

### 3.1 `crypto.api.python.stdlib`（17 条 / 23 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.hashlib.md5` | `hashlib.md5` | md5 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha1` | `hashlib.sha1` | sha1 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha256` | `hashlib.sha256` | sha256 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha512` | `hashlib.sha512` | sha512 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha3_256` | `hashlib.sha3_256` | sha3-256 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha384` | `hashlib.sha384` | sha384 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.blake2` | `hashlib.blake2b`、`hashlib.blake2s` | blake2b / blake2s | message_digest | hash | C2 |
| `crypto.api.python.hashlib.new` | `hashlib.new` | 由实参提取 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.kdf` | `hashlib.pbkdf2_hmac`、`hashlib.scrypt` | pbkdf2 / scrypt | kdf | kdf | C2 |
| `crypto.api.python.hmac.digest` | `hmac.new`、`hmac.digest` | `hmac-<digest>`（由实参提取） | mac | mac | C2 |
| `crypto.api.python.random.source` | `os.urandom` | not_applicable | random | random | C2 |
| `crypto.api.python.random.secrets` | `secrets.token_bytes`、`secrets.token_hex`、`secrets.token_urlsafe` | not_applicable | random | random | C2 |
| `crypto.api.python.ssl.context` | `ssl.SSLContext`、`ssl.create_default_context` | not_applicable | protocol | configuration | C2 |
| `crypto.api.python.hashlib.sha224` | `hashlib.sha224` | sha224 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha3_384` | `hashlib.sha3_384` | sha3-384 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.sha3_512` | `hashlib.sha3_512` | sha3-512 | message_digest | hash | C2 |
| `crypto.api.python.hashlib.dynamic_dispatch` | `crypto.hashlib.dynamic`* | unknown | message_digest | hash | C1 |

`hashlib.new` 的算法来自可证明的字符串实参时提取；变量实参保持 `unknown`。`hashlib.blake2b` / `blake2s` 由符号本身确定变体，不靠参数猜。`hmac.new(..., "sha256")` 提取底层摘要为 `hmac-sha256`；摘要参数是变量时保持 `unknown`。

\* `crypto.hashlib.dynamic` 是 `getattr(hashlib, name)(...)` 动态分发的内部伪符号：算法名不可静态证明，固定 `algorithm=unknown`、C1 候选、`needs_review`，不猜测具体摘要。

### 3.2 `crypto.api.python.cryptography`（87 条 / 106 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.cryptography.padding_pss` | `...padding.PSS` | rsa | digital_signature | configuration | C2 |
| `crypto.api.python.cryptography.padding_oaep` | `...padding.OAEP` | rsa | public_key_encryption | configuration | C2 |
| `crypto.api.python.cryptography.padding_pkcs1v15` | `...padding.PKCS1v15` | rsa | unknown（构造方向未定） | configuration | C2 |
| `crypto.api.python.cryptography.hash_sha256` | `...hashes.SHA256` | sha256 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha384` | `...hashes.SHA384` | sha384 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.rsa_keygen` | `...rsa.generate_private_key` | rsa | unknown | unknown | C2 |
| `crypto.api.python.cryptography.ec_keygen` | `...ec.generate_private_key` | ec | unknown | unknown | C2 |
| `crypto.api.python.cryptography.ecdh` | `...ec.ECDH` | ec | key_exchange | key_exchange | C2 |
| `crypto.api.python.cryptography.ecdsa` | `...ec.ECDSA` | ec | digital_signature | configuration | C2 |
| `crypto.api.python.cryptography.kdf_hkdf` | `...kdf.hkdf.HKDF` | hkdf | kdf | kdf | C2 |
| `crypto.api.python.cryptography.cipher` | `...ciphers.Cipher` | 由实参提取 | unknown（构造方向未定） | configuration | C2 |
| `crypto.api.python.cryptography.aesgcm` | `...ciphers.aead.AESGCM` | aes | aead | configuration | C2 |
| `crypto.api.python.cryptography.chacha20poly1305` | `...ciphers.aead.ChaCha20Poly1305` | chacha20 | aead | configuration | C2 |
| `crypto.api.python.cryptography.ed25519_key` | `...ed25519.Ed25519PrivateKey.generate`、`...Ed25519PublicKey.from_public_bytes` | ed25519 | digital_signature | configuration | C2 |
| `crypto.api.python.cryptography.x25519_key` | `...x25519.X25519PrivateKey.generate`、`...X25519PublicKey.from_public_bytes` | x25519 | key_exchange | configuration | C2 |
| `crypto.api.python.cryptography.rsa_sign` | `crypto.rsa.private_key.sign`* | rsa | digital_signature | sign | C3 |
| `crypto.api.python.cryptography.rsa_verify` | `crypto.rsa.public_key.verify`* | rsa | signature_verification | verify | C3 |
| `crypto.api.python.cryptography.rsa_encrypt` | `crypto.rsa.public_key.encrypt`* | rsa | public_key_encryption | encrypt | C3 |
| `crypto.api.python.cryptography.rsa_decrypt` | `crypto.rsa.private_key.decrypt`* | rsa | public_key_decryption | decrypt | C3 |
| `crypto.api.python.cryptography.ecdsa_sign` | `crypto.ec.private_key.sign`* | ec | digital_signature | sign | C3 |
| `crypto.api.python.cryptography.ecdsa_verify` | `crypto.ec.public_key.verify`* | ec | signature_verification | verify | C3 |
| `crypto.api.python.cryptography.ecdh_exchange` | `crypto.ec.private_key.exchange`*、`crypto.ec.public_key.exchange`* | ec | key_exchange | key_exchange | C3 |

v1.2 质量加固新增 64 条（哈希族补全、AEAD 全家族构造+方法、Cipher 加解密生命周期、KDF 构造+derive、Ed448/X448、Fernet、DSA/DH、CMAC/Poly1305/HMAC、描述符引用、密钥/证书加载）：

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.cryptography.aesccm` | `...ciphers.aead.AESCCM` | aes | aead | configuration | C2 |
| `crypto.api.python.cryptography.aesccm_decrypt` | `crypto.aesccm.aead.decrypt`* | aes | aead | decrypt | C3 |
| `crypto.api.python.cryptography.aesccm_encrypt` | `crypto.aesccm.aead.encrypt`* | aes | aead | encrypt | C3 |
| `crypto.api.python.cryptography.aesgcm_decrypt` | `crypto.aesgcm.aead.decrypt`* | aes | aead | decrypt | C3 |
| `crypto.api.python.cryptography.aesgcm_encrypt` | `crypto.aesgcm.aead.encrypt`* | aes | aead | encrypt | C3 |
| `crypto.api.python.cryptography.aesgcmsiv` | `...ciphers.aead.AESGCMSIV` | aes | aead | configuration | C2 |
| `crypto.api.python.cryptography.aesgcmsiv_decrypt` | `crypto.aesgcmsiv.aead.decrypt`* | aes | aead | decrypt | C3 |
| `crypto.api.python.cryptography.aesgcmsiv_encrypt` | `crypto.aesgcmsiv.aead.encrypt`* | aes | aead | encrypt | C3 |
| `crypto.api.python.cryptography.aesocb3` | `...ciphers.aead.AESOCB3` | aes | aead | configuration | C2 |
| `crypto.api.python.cryptography.aesocb3_decrypt` | `crypto.aesocb3.aead.decrypt`* | aes | aead | decrypt | C3 |
| `crypto.api.python.cryptography.aesocb3_encrypt` | `crypto.aesocb3.aead.encrypt`* | aes | aead | encrypt | C3 |
| `crypto.api.python.cryptography.aessiv` | `...ciphers.aead.AESSIV` | aes | aead | configuration | C2 |
| `crypto.api.python.cryptography.aessiv_decrypt` | `crypto.aessiv.aead.decrypt`* | aes | aead | decrypt | C3 |
| `crypto.api.python.cryptography.aessiv_encrypt` | `crypto.aessiv.aead.encrypt`* | aes | aead | encrypt | C3 |
| `crypto.api.python.cryptography.algorithm_descriptor` | `...ciphers.algorithms.AES`、`...ciphers.algorithms.Camellia`、`...ciphers.algorithms.ARIA`、`...ciphers.algorithms.ChaCha20`、`...ciphers.algorithms.TripleDES`、`...ciphers.algorithms.SM4` | unknown | unknown | configuration | C2 |
| `crypto.api.python.cryptography.chacha20poly1305_decrypt` | `crypto.chacha20poly1305.aead.decrypt`* | chacha20 | aead | decrypt | C3 |
| `crypto.api.python.cryptography.chacha20poly1305_encrypt` | `crypto.chacha20poly1305.aead.encrypt`* | chacha20 | aead | encrypt | C3 |
| `crypto.api.python.cryptography.cipher_dec_finalize` | `crypto.cipher.decryptor.finalize`* | unknown | symmetric_decryption | decrypt | C3 |
| `crypto.api.python.cryptography.cipher_dec_update` | `crypto.cipher.decryptor.update`* | unknown | symmetric_decryption | decrypt | C3 |
| `crypto.api.python.cryptography.cipher_decryptor` | `crypto.cipher.instance.decryptor`* | unknown | symmetric_decryption | configuration | C3 |
| `crypto.api.python.cryptography.cipher_enc_finalize` | `crypto.cipher.encryptor.finalize`* | unknown | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.cryptography.cipher_enc_update` | `crypto.cipher.encryptor.update`* | unknown | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.cryptography.cipher_encryptor` | `crypto.cipher.instance.encryptor`* | unknown | symmetric_encryption | configuration | C3 |
| `crypto.api.python.cryptography.cmac` | `...cmac.CMAC` | unknown | mac | configuration | C2 |
| `crypto.api.python.cryptography.concatkdf_derive` | `crypto.concatkdf.instance.derive`* | concatkdf | kdf | kdf | C3 |
| `crypto.api.python.cryptography.dh_params` | `...asymmetric.dh.generate_parameters` | dh | key_exchange | configuration | C2 |
| `crypto.api.python.cryptography.dsa_keygen` | `...asymmetric.dsa.generate_private_key` | dsa | digital_signature | configuration | C2 |
| `crypto.api.python.cryptography.ed25519_sign` | `crypto.ed25519.private_key.sign`* | ed25519 | digital_signature | sign | C3 |
| `crypto.api.python.cryptography.ed25519_verify` | `crypto.ed25519.public_key.verify`* | ed25519 | signature_verification | verify | C3 |
| `crypto.api.python.cryptography.ed448_key` | `...asymmetric.ed448.Ed448PrivateKey.generate`、`...asymmetric.ed448.Ed448PrivateKey.from_private_bytes`、`...asymmetric.ed448.Ed448PublicKey.from_public_bytes` | ed448 | digital_signature | configuration | C2 |
| `crypto.api.python.cryptography.ed448_sign` | `crypto.ed448.private_key.sign`* | ed448 | digital_signature | sign | C3 |
| `crypto.api.python.cryptography.ed448_verify` | `crypto.ed448.public_key.verify`* | ed448 | signature_verification | verify | C3 |
| `crypto.api.python.cryptography.fernet` | `...fernet.Fernet` | fernet | symmetric_encryption | configuration | C2 |
| `crypto.api.python.cryptography.fernet_decrypt` | `crypto.fernet.cipher.decrypt`* | fernet | symmetric_decryption | decrypt | C3 |
| `crypto.api.python.cryptography.fernet_encrypt` | `crypto.fernet.cipher.encrypt`* | fernet | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.cryptography.fernet_keygen` | `...fernet.Fernet.generate_key` | fernet | symmetric_encryption | configuration | C2 |
| `crypto.api.python.cryptography.hash_blake2b` | `...hashes.BLAKE2b` | blake2b | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_blake2s` | `...hashes.BLAKE2s` | blake2s | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_md5` | `...hashes.MD5` | md5 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha1` | `...hashes.SHA1` | sha1 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha224` | `...hashes.SHA224` | sha224 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha3_256` | `...hashes.SHA3_256` | sha3-256 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha3_384` | `...hashes.SHA3_384` | sha3-384 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha3_512` | `...hashes.SHA3_512` | sha3-512 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sha512` | `...hashes.SHA512` | sha512 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_shake128` | `...hashes.SHAKE128` | shake128 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_shake256` | `...hashes.SHAKE256` | shake256 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hash_sm3` | `...hashes.SM3` | sm3 | message_digest | hash | C2 |
| `crypto.api.python.cryptography.hkdf_derive` | `crypto.hkdf.instance.derive`* | hkdf | kdf | kdf | C3 |
| `crypto.api.python.cryptography.hkdfexpand_derive` | `crypto.hkdfexpand.instance.derive`* | hkdf | kdf | kdf | C3 |
| `crypto.api.python.cryptography.hmac_hmac` | `...hmac.HMAC` | unknown | mac | configuration | C2 |
| `crypto.api.python.cryptography.kbkdf_derive` | `crypto.kbkdf.instance.derive`* | kbkdf | kdf | kdf | C3 |
| `crypto.api.python.cryptography.kdf_concatkdf` | `...kdf.concatkdf.ConcatKDFHash` | concatkdf | kdf | configuration | C2 |
| `crypto.api.python.cryptography.kdf_hkdfexpand` | `...kdf.hkdf.HKDFExpand` | hkdf | kdf | configuration | C2 |
| `crypto.api.python.cryptography.kdf_kbkdf` | `...kdf.kbkdf.KBKDFHMAC` | kbkdf | kdf | configuration | C2 |
| `crypto.api.python.cryptography.kdf_pbkdf2hmac` | `...kdf.pbkdf2.PBKDF2HMAC` | pbkdf2 | kdf | configuration | C2 |
| `crypto.api.python.cryptography.mode_descriptor` | `...ciphers.modes.CBC`、`...ciphers.modes.CTR`、`...ciphers.modes.ECB`、`...ciphers.modes.OFB`、`...ciphers.modes.CFB`、`...ciphers.modes.GCM` | not_applicable | unknown | configuration | C2 |
| `crypto.api.python.cryptography.pbkdf2hmac_derive` | `crypto.pbkdf2hmac.instance.derive`* | pbkdf2 | kdf | kdf | C3 |
| `crypto.api.python.cryptography.poly1305` | `...poly1305.Poly1305` | poly1305 | mac | configuration | C2 |
| `crypto.api.python.cryptography.serialization_load` | `...serialization.load_pem_private_key`、`...serialization.load_der_private_key` | unknown | unknown | configuration | C2 |
| `crypto.api.python.cryptography.x25519_exchange` | `crypto.x25519.private_key.exchange`* | x25519 | key_exchange | key_exchange | C3 |
| `crypto.api.python.cryptography.x448_exchange` | `crypto.x448.private_key.exchange`* | x448 | key_exchange | key_exchange | C3 |
| `crypto.api.python.cryptography.x448_key` | `...asymmetric.x448.X448PrivateKey.generate`、`...asymmetric.x448.X448PrivateKey.from_private_bytes`、`...asymmetric.x448.X448PublicKey.from_public_bytes` | x448 | key_exchange | configuration | C2 |
| `crypto.api.python.cryptography.x509_load` | `...x509.load_pem_x509_certificate`、`...x509.load_der_x509_certificate` | unknown | certificate | certificate | C2 |

\* 内部伪符号：只有检测器证明接收者来自同一作用域内的已知工厂（或其 `.public_key()` 派生、内联构造）才发出。裸 `sign()`、未知接收者、函数参数均不命中；`getattr` 动态分发仅 stdlib 以 C1 候选记录。绑定可失效：重赋值/遮蔽使旧绑定失效，歧义绑定静默（见 §2 第 9 条）。`ecdsa` 构造器的用途可以是 `digital_signature`，但 `operation=configuration`，因为同一对象可 sign 或 verify。

现代 AEAD/密钥规则只证明“构造了该方案/该密钥对象”，不把 `AESGCM(key)` 记成 encrypt、不把 `Ed25519PrivateKey.generate()` 记成 sign；方向与执行由后续 `encrypt`/`decrypt`/`sign`/`verify` 调用证明。`algorithm_descriptor`/`mode_descriptor` 是引用型命中：证明代码引用了该算法/模式描述符，`usage=unknown`，不推断操作方向。

2026-11-24 接收者链追踪补充 1 条（包 `1.4.0`）：

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.cryptography.certificate_builder_sign` | `crypto.x509.certificate_builder.sign`* | unknown | digital_signature | certificate_builder_sign | C2 |

\* 接收者须由 `CertificateBuilder()` 构造或 `subject_name`/`issuer_name`/`public_key`/`serial_number`/`not_valid_*`/`add_extension` 链式返回同一对象证明；跨函数参数与重赋值保持 unknown。规则只证明 `sign` 被调用，不证明密钥类型、摘要或填充安全。

### 3.3 `crypto.api.python.pycryptodome`（25 条 / 25 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.pycryptodome.aes` | `Crypto.Cipher.AES.new` | aes | unknown（模式≠方向） | configuration | C2 |
| `crypto.api.python.pycryptodome.chacha20poly1305` | `Crypto.Cipher.ChaCha20_Poly1305.new` | chacha20 | aead | configuration | C2 |
| `crypto.api.python.pycryptodome.md5` | `Crypto.Hash.MD5.new` | md5 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha256` | `Crypto.Hash.SHA256.new` | sha256 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.rsa_keygen` | `Crypto.PublicKey.RSA.generate` | rsa | unknown | unknown | C2 |
| `crypto.api.python.pycryptodome.pbkdf2` | `Crypto.Protocol.KDF.PBKDF2` | pbkdf2 | kdf | kdf | C2 |

v1.2 质量加固新增 19 条（哈希族补全、ChaCha20/DES3 构造、AES 与 ChaCha20-Poly1305 加解密生命周期伪符号）：

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.pycryptodome.aes_decrypt` | `crypto.pcd.aes.cipher.decrypt`* | aes | symmetric_decryption | decrypt | C3 |
| `crypto.api.python.pycryptodome.aes_encrypt` | `crypto.pcd.aes.cipher.encrypt`* | aes | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.pycryptodome.aes_finalize` | `crypto.pcd.aes.cipher.finalize`* | aes | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.pycryptodome.aes_update` | `crypto.pcd.aes.cipher.update`* | aes | symmetric_encryption | encrypt | C3 |
| `crypto.api.python.pycryptodome.blake2b` | `Crypto.Hash.BLAKE2b.new` | blake2b | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.blake2s` | `Crypto.Hash.BLAKE2s.new` | blake2s | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.chacha20` | `Crypto.Cipher.ChaCha20.new` | chacha20 | symmetric_encryption | configuration | C2 |
| `crypto.api.python.pycryptodome.chacha20poly1305_decrypt` | `crypto.pcd.chacha20poly1305.aead.decrypt`* | chacha20 | aead | decrypt | C3 |
| `crypto.api.python.pycryptodome.chacha20poly1305_encrypt` | `crypto.pcd.chacha20poly1305.aead.encrypt`* | chacha20 | aead | encrypt | C3 |
| `crypto.api.python.pycryptodome.chacha20poly1305_finalize` | `crypto.pcd.chacha20poly1305.aead.finalize`* | chacha20 | aead | encrypt | C3 |
| `crypto.api.python.pycryptodome.chacha20poly1305_update` | `crypto.pcd.chacha20poly1305.aead.update`* | chacha20 | aead | encrypt | C3 |
| `crypto.api.python.pycryptodome.des3` | `Crypto.Cipher.DES3.new` | 3des | unknown | configuration | C2 |
| `crypto.api.python.pycryptodome.sha1` | `Crypto.Hash.SHA1.new` | sha1 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha224` | `Crypto.Hash.SHA224.new` | sha224 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha384` | `Crypto.Hash.SHA384.new` | sha384 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha3_256` | `Crypto.Hash.SHA3_256.new` | sha3-256 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha3_384` | `Crypto.Hash.SHA3_384.new` | sha3-384 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha3_512` | `Crypto.Hash.SHA3_512.new` | sha3-512 | message_digest | hash | C2 |
| `crypto.api.python.pycryptodome.sha512` | `Crypto.Hash.SHA512.new` | sha512 | message_digest | hash | C2 |

\* 内部伪符号：接收者须由同一作用域内 `AES.new(...)` / `ChaCha20_Poly1305.new(...)` 绑定证明。`update`/`finalize` 的方向按加密侧记录（PyCryptodome 的 AEAD `update` 只喂入待加密/待认证数据）；`decrypt` 由方法名证明。

### 3.4 `crypto.api.python.pynacl`（5 条 / 9 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.pynacl.secretbox` | `nacl.secret.SecretBox` | xsalsa20 | aead | configuration | C2 |
| `crypto.api.python.pynacl.signing_key` | `nacl.signing.SigningKey`、`nacl.signing.SigningKey.generate` | ed25519 | digital_signature | configuration | C2 |
| `crypto.api.python.pynacl.verify_key` | `nacl.signing.VerifyKey` | ed25519 | signature_verification | configuration | C2 |
| `crypto.api.python.pynacl.key_exchange` | `nacl.public.PrivateKey`、`nacl.public.PrivateKey.generate`、`nacl.public.PublicKey`、`nacl.public.Box` | x25519 | key_exchange | configuration | C2 |
| `crypto.api.python.pynacl.sealed_box` | `nacl.public.SealedBox` | x25519 | public_key_encryption | configuration | C2 |

`nacl.public.Box` 同时使用 X25519 与 XSalsa20-Poly1305，规则只登记密钥交换原语；构造器不证明后续执行了密钥交换或加解密。`SecretBox` 的 XSalsa20-Poly1305 由类身份确定，`SigningKey`/`VerifyKey` 固定为 Ed25519。PyNaCl 仓库自身的 `tests/` 不在项目扫描范围，规则命中由 `pynacl_positive.py` 与消费者样本验证；底层 `nacl.bindings` 的 cffi 函数不展开。

### 3.5 2026-11-24 新增 Python 库包（37 条）

#### `crypto.api.python.pyopenssl`（5 条 / 6 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.pyopenssl.sign` | `OpenSSL.crypto.sign`、`crypto.pyopenssl.x509.sign`* | unknown | digital_signature | sign | C2 |
| `crypto.api.python.pyopenssl.verify` | `OpenSSL.crypto.verify` | unknown | signature_verification | verify | C2 |
| `crypto.api.python.pyopenssl.encrypt` | `OpenSSL.crypto.encrypt` | unknown | symmetric_encryption | encrypt | C2 |
| `crypto.api.python.pyopenssl.decrypt` | `OpenSSL.crypto.decrypt` | unknown | symmetric_decryption | decrypt | C2 |
| `crypto.api.python.pyopenssl.pkey` | `OpenSSL.crypto.PKey` | unknown | unknown | configuration | C2 |

\* `crypto.pyopenssl.x509.sign`：`crypto.X509()` 构造或同一作用域绑定的 `X509` 接收者调用 `.sign(...)` 时发出，复用 `OpenSSL.crypto.sign` 的 C2/`AST_CALL` 口径；接收者不可证明时不命中。

#### `crypto.api.python.pyjwt` (2 条 / 2 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.pyjwt.encode` | `jwt.encode` | unknown | digital_signature | sign | C2 |
| `crypto.api.python.pyjwt.decode` | `jwt.decode` | unknown | signature_verification | verify | C2 |

#### `crypto.api.python.passlib` (8 条 / 8 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.passlib.bcrypt_hash` | `passlib.hash.bcrypt.hash` | bcrypt | kdf | kdf | C2 |
| `crypto.api.python.passlib.bcrypt_verify` | `passlib.hash.bcrypt.verify` | bcrypt | kdf | verify | C2 |
| `crypto.api.python.passlib.argon2_hash` | `passlib.hash.argon2.hash` | argon2id | kdf | kdf | C2 |
| `crypto.api.python.passlib.argon2_verify` | `passlib.hash.argon2.verify` | argon2id | kdf | verify | C2 |
| `crypto.api.python.passlib.pbkdf2_sha256_hash` | `passlib.hash.pbkdf2_sha256.hash` | pbkdf2 | kdf | kdf | C2 |
| `crypto.api.python.passlib.pbkdf2_sha256_verify` | `passlib.hash.pbkdf2_sha256.verify` | pbkdf2 | kdf | verify | C2 |
| `crypto.api.python.passlib.scrypt_hash` | `passlib.hash.scrypt.hash` | scrypt | kdf | kdf | C2 |
| `crypto.api.python.passlib.scrypt_verify` | `passlib.hash.scrypt.verify` | scrypt | kdf | verify | C2 |

#### `crypto.api.python.argon2_cffi` (3 条 / 3 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.argon2_cffi.password_hasher` | `argon2.PasswordHasher` | argon2id | kdf | configuration | C2 |
| `crypto.api.python.argon2_cffi.hash_secret` | `argon2.low_level.hash_secret` | unknown | kdf | kdf | C2 |
| `crypto.api.python.argon2_cffi.verify_secret` | `argon2.low_level.verify_secret` | unknown | kdf | verify | C2 |

#### `crypto.api.python.bcrypt` (3 条 / 3 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.bcrypt.hashpw` | `bcrypt.hashpw` | bcrypt | kdf | kdf | C2 |
| `crypto.api.python.bcrypt.gensalt` | `bcrypt.gensalt` | bcrypt | kdf | configuration | C2 |
| `crypto.api.python.bcrypt.check` | `bcrypt.checkpw` | bcrypt | unknown | verify | C2 |

#### `crypto.api.python.python_jose` (4 条 / 4 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.python_jose.jwt_encode` | `jose.jwt.encode` | unknown | digital_signature | sign | C2 |
| `crypto.api.python.python_jose.jwt_decode` | `jose.jwt.decode` | unknown | signature_verification | verify | C2 |
| `crypto.api.python.python_jose.jws_sign` | `jose.jws.sign` | unknown | digital_signature | sign | C2 |
| `crypto.api.python.python_jose.jws_verify` | `jose.jws.verify` | unknown | signature_verification | verify | C2 |

#### `crypto.api.python.m2crypto` (5 条 / 6 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.m2crypto.rsa` | `M2Crypto.RSA.load_key`、`M2Crypto.RSA.load_pub_key` | rsa | unknown | configuration | C2 |
| `crypto.api.python.m2crypto.ec` | `M2Crypto.EC.load_key` | ec | unknown | configuration | C2 |
| `crypto.api.python.m2crypto.dh` | `M2Crypto.DH.load_params` | dh | key_exchange | configuration | C2 |
| `crypto.api.python.m2crypto.digest` | `M2Crypto.EVP.MessageDigest` | unknown | message_digest | configuration | C2 |
| `crypto.api.python.m2crypto.x509` | `M2Crypto.X509.load_cert` | not_applicable | certificate | certificate | C2 |

#### `crypto.api.python.ecdsa` (2 条 / 3 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.ecdsa.signing_key` | `ecdsa.SigningKey.generate`、`ecdsa.SigningKey.from_pem` | ec | digital_signature | configuration | C2 |
| `crypto.api.python.ecdsa.verifying_key` | `ecdsa.VerifyingKey.from_public_key_recovery` | ec | signature_verification | configuration | C2 |

#### `crypto.api.python.rsa` (5 条 / 5 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.python.rsa.newkeys` | `rsa.newkeys` | rsa | unknown | configuration | C2 |
| `crypto.api.python.rsa.sign` | `rsa.sign` | rsa | digital_signature | sign | C2 |
| `crypto.api.python.rsa.verify` | `rsa.verify` | rsa | signature_verification | verify | C2 |
| `crypto.api.python.rsa.encrypt` | `rsa.encrypt` | rsa | public_key_encryption | encrypt | C2 |
| `crypto.api.python.rsa.decrypt` | `rsa.decrypt` | rsa | public_key_decryption | decrypt | C2 |

---

## 4. C / C++ 规则清单

C++ 单向继承 C 规则（`_INHERITS_FROM[cpp] = (c,)`），因此 **98 条** C 检测规则对 `.cpp` 同样生效；C 不继承 C++ 规则。另有 **25 条** C++ 专属规则：**6 条 `call` + 19 条 `type_reference`**（`crypto.api.cpp.botan` 13 条 / `crypto.api.cpp.cryptopp` 12 条）。

### 4.1 `crypto.api.c.openssl`（19 条 / 56 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.openssl.digest_sign` | `EVP_DigestSignInit`、`EVP_DigestSign`、`EVP_DigestSignFinal` | unknown | digital_signature | sign | C2 |
| `crypto.api.c.openssl.digest_verify` | `EVP_DigestVerifyInit`、`EVP_DigestVerify`、`EVP_DigestVerifyFinal` | unknown | signature_verification | verify | C2 |
| `crypto.api.c.openssl.symmetric_encrypt` | `EVP_EncryptInit_ex`、`EVP_EncryptInit_ex2`、`EVP_EncryptUpdate`、`EVP_EncryptFinal_ex` | 由 EVP_CIPHER 实参提取 | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.openssl.symmetric_decrypt` | `EVP_DecryptInit_ex`、`EVP_DecryptInit_ex2`、`EVP_DecryptUpdate`、`EVP_DecryptFinal_ex` | 由 EVP_CIPHER 实参提取 | symmetric_decryption | decrypt | C2 |
| `crypto.api.c.openssl.key_exchange` | `EVP_PKEY_derive_init`、`EVP_PKEY_derive_set_peer`、`EVP_PKEY_derive` | unknown | key_exchange | key_exchange | C2 |
| `crypto.api.c.openssl.ecdh` | `ECDH_compute_key` | ecdh | key_exchange | key_exchange | C2 |
| `crypto.api.c.openssl.public_key_encrypt` | `EVP_PKEY_encrypt`、`RSA_public_encrypt` | RSA_ 符号为 rsa，其余 unknown | public_key_encryption | encrypt | C2 |
| `crypto.api.c.openssl.public_key_decrypt` | `EVP_PKEY_decrypt`、`RSA_private_decrypt` | RSA_ 符号为 rsa，其余 unknown | public_key_decryption | decrypt | C2 |
| `crypto.api.c.openssl.digest` | `EVP_DigestInit_ex`、`EVP_DigestUpdate`、`EVP_DigestFinal_ex`、`EVP_Digest` | 由 EVP_MD 实参提取 | message_digest | hash | C2 |
| `crypto.api.c.openssl.mac` | `HMAC_Init_ex`、`HMAC_Update`、`HMAC_Final`、`HMAC` | 由 EVP_MD 实参提取 | mac | mac | C2 |
| `crypto.api.c.openssl.pbkdf2` | `PKCS5_PBKDF2_HMAC`、`PKCS5_PBKDF2_HMAC_SHA1` | pbkdf2 | kdf | kdf | C2 |
| `crypto.api.c.openssl.random` | `RAND_bytes`、`RAND_priv_bytes` | not_applicable | random | random | C2 |
| `crypto.api.c.openssl.md5` | `MD5_Init`、`MD5_Update`、`MD5_Final`、`MD5` | md5 | message_digest | hash | C2 |
| `crypto.api.c.openssl.sha1` | `SHA1_Init`、`SHA1_Update`、`SHA1_Final`、`SHA1` | sha1 | message_digest | hash | C2 |
| `crypto.api.c.openssl.certificate_verify` | `X509_verify` | unknown | certificate | certificate | C2 |
| `crypto.api.c.openssl.rsa_keygen` | `RSA_generate_key_ex`、`RSA_generate_key` | rsa | unknown | unknown | C2 |
| `crypto.api.c.openssl.pkey_keygen` | `EVP_PKEY_keygen_init`、`EVP_PKEY_keygen` | unknown | unknown | unknown | C2 |
| `crypto.api.c.openssl.mac_evp` | `EVP_MAC_fetch`、`EVP_MAC_CTX_new`、`EVP_MAC_init`、`EVP_MAC_update`、`EVP_MAC_final` | unknown | mac | mac | C2 |
| `crypto.api.c.openssl.tls_context` | `SSL_CTX_new`、`TLS_method`、`TLS_server_method`、`TLS_client_method` | not_applicable | protocol | configuration | C2 |

EVP 签名/验签的摘要参数可提取为 `digest`，但签名算法仍是 `unknown`：`EVP_sha256()` 不能证明 `EVP_PKEY` 是 RSA、ECDSA 还是 SM2。`RSA_public_encrypt` 的 padding 来自第 5 个实参；变量保持 unknown，不再错误声称固定 PKCS#1 v1.5。`EVP_PKEY_keygen_init` 只是上下文构造，单独出现不证明生成了密钥；`EVP_MAC_fetch` 同理只证明算法实现被取用，不证明 MAC 已计算。

### 4.2 `crypto.api.c.gmssl`（22 条 / 86 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.gmssl.sm2_sign` | `sm2_sign`、`sm2_sign_init`、`sm2_sign_update`、`sm2_sign_finish`、`sm2_do_sign` | sm2 | digital_signature | sign | C2 |
| `crypto.api.c.gmssl.sm2_verify` | `sm2_verify`、`sm2_verify_init`、`sm2_verify_update`、`sm2_verify_finish`、`sm2_do_verify` | sm2 | signature_verification | verify | C2 |
| `crypto.api.c.gmssl.sm2_encrypt` | `sm2_encrypt`、`sm2_encrypt_ex`、`sm2_do_encrypt` | sm2 | public_key_encryption | encrypt | C2 |
| `crypto.api.c.gmssl.sm2_decrypt` | `sm2_do_decrypt` | sm2 | public_key_decryption | decrypt | C2 |
| `crypto.api.c.gmssl.sm2_ecdh` | `sm2_do_ecdh`、`sm2_ecdh` | sm2 | key_exchange | key_exchange | C2 |
| `crypto.api.c.gmssl.sm2_key_exchange` | `sm2_key_exchange`、`sm2_key_exchange_compute_confirm`、`sm2_key_exchange_verify_confirm` | sm2 | key_exchange | key_exchange | C2 |
| `crypto.api.c.gmssl.sm3` | `sm3_init`、`sm3_update`、`sm3_finish` | sm3 | message_digest | hash | C2 |
| `crypto.api.c.gmssl.sm3_hmac` | `sm3_hmac_init`、`sm3_hmac_update`、`sm3_hmac_finish` | sm3-hmac | mac | mac | C2 |
| `crypto.api.c.gmssl.sm3_pbkdf2` | `sm3_pbkdf2` | sm3 | kdf | derive_key | C2 |
| `crypto.api.c.gmssl.sm4_encrypt` | `sm4_set_encrypt_key`、`sm4_encrypt`、`sm4_encrypt_blocks`、`sm4_cbc_encrypt_blocks`、`sm4_cbc_padding_encrypt`、`sm4_ctr_encrypt`、`sm4_cfb_encrypt`、`sm4_ofb_encrypt`、`sm4_xts_encrypt` | sm4 | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.gmssl.sm4_decrypt` | `sm4_set_decrypt_key`、`sm4_cbc_decrypt_blocks`、`sm4_cbc_padding_decrypt`、`sm4_cfb_decrypt`、`sm4_xts_decrypt` | sm4 | symmetric_decryption | decrypt | C2 |
| `crypto.api.c.gmssl.sm4_aead_encrypt` | `sm4_gcm_encrypt`、`sm4_ccm_encrypt` | sm4 | aead | encrypt | C2 |
| `crypto.api.c.gmssl.sm4_aead_decrypt` | `sm4_gcm_decrypt`、`sm4_ccm_decrypt` | sm4 | aead | decrypt | C2 |
| `crypto.api.c.gmssl.sm9_sign` | `sm9_sign_init`、`sm9_sign_update`、`sm9_sign_finish`、`sm9_do_sign` | sm9 | digital_signature | sign | C2 |
| `crypto.api.c.gmssl.sm9_verify` | `sm9_verify_init`、`sm9_verify_update`、`sm9_verify_finish`、`sm9_do_verify` | sm9 | signature_verification | verify | C2 |
| `crypto.api.c.gmssl.sm9_encrypt` | `sm9_encrypt`、`sm9_do_encrypt` | sm9 | public_key_encryption | encrypt | C2 |
| `crypto.api.c.gmssl.sm9_decrypt` | `sm9_decrypt`、`sm9_do_decrypt` | sm9 | public_key_decryption | decrypt | C2 |
| `crypto.api.c.gmssl.sm9_kem` | `sm9_kem_encrypt`、`sm9_kem_decrypt` | sm9 | key_encapsulation | key_encapsulation | C2 |
| `crypto.api.c.gmssl.sm9_key_exchange` | `sm9_key_exchange`、`sm9_key_exchange_compute_confirm`、`sm9_key_exchange_verify_confirm`、`sm9_exch_step_1A`、`sm9_exch_step_1B`、`sm9_exch_step_2A` | sm9 | key_exchange | key_exchange | C2 |
| `crypto.api.c.gmssl.zuc_encrypt` | `zuc_init`、`zuc_generate_keystream`、`zuc_generate_keyword`、`zuc_encrypt`、`zuc_encrypt_init`、`zuc_encrypt_update`、`zuc_encrypt_finish`、`zuc_eea_encrypt`、`zuc256_init`、`zuc256_generate_keystream`、`zuc256_generate_keyword` | zuc / zuc256 | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.gmssl.zuc_mac` | `zuc_mac_init`、`zuc_mac_update`、`zuc_mac_finish`、`zuc_eia_generate_mac`、`zuc256_mac_init`、`zuc256_mac_update`、`zuc256_mac_finish` | zuc / zuc256 | mac | mac | C2 |
| `crypto.api.c.gmssl.x509_cert` | `x509_cert_new_from_file`、`x509_certs_new_from_file`、`x509_cert_get_details`、`x509_certs_verify_tlcp` | sm2 | certificate | certificate | C2 |

符号取自 GmSSL 3.x 的公开头文件 `include/gmssl/{sm2,sm3,sm4,sm9,zuc,x509_cer}.h` 真实声明。密钥交换的确认消息属于同一密钥建立流程，不拆成独立验签规则；SM2 ECDH 原语与带身份确认的 SM2 密钥交换协议分开登记。SM4 的 GCM/CCM 认证加密与普通分组加密分开，ZUC-128/ZUC-256 按符号前缀区分。X.509 规则只证明调用了证书接口，证书内容由 Guomi 证书检查器独立解析。

---

### 4.3 Mbed TLS / libsodium / wolfSSL（27 条 / 76 符号）

三个独立 C 包只匹配本库公开 API，库归属由符号名与公开头文件证据共同支撑；`symbol_only` 强制 candidate/C1。逐符号清单如下（v1.1.4 新增的行以包版本 1.1.0 标记）。

**`crypto.api.c.mbedtls`（7 条 / 20 符号，1.0.0）**

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.mbedtls.sha256` | `mbedtls_sha256_starts`、`mbedtls_sha256_update`、`mbedtls_sha256_finish`、`mbedtls_sha256_ret` | sha256 | message_digest | hash | C2 |
| `crypto.api.c.mbedtls.sha512` | `mbedtls_sha512_starts`、`mbedtls_sha512_update`、`mbedtls_sha512_finish`、`mbedtls_sha512_ret` | sha512 | message_digest | hash | C2 |
| `crypto.api.c.mbedtls.aes_gcm_encrypt` | `mbedtls_gcm_encrypt` | aes | aead | encrypt | C2 |
| `crypto.api.c.mbedtls.aes_gcm_decrypt` | `mbedtls_gcm_decrypt` | aes | aead | encrypt | C2 |
| `crypto.api.c.mbedtls.ecdsa_sign` | `mbedtls_ecdsa_sign`、`mbedtls_ecdsa_sign_det_ext`、`mbedtls_ecdsa_write_signature`、`mbedtls_ecdsa_write_signature_det` | ec | digital_signature | sign | C2 |
| `crypto.api.c.mbedtls.tls_config` | `mbedtls_ssl_config_defaults`、`mbedtls_ssl_conf_min_tls_version`、`mbedtls_ssl_conf_max_tls_version`、`mbedtls_ssl_setup` | not_applicable | protocol | configuration | C2 |
| `crypto.api.c.mbedtls.ctr_drbg` | `mbedtls_ctr_drbg_random`、`mbedtls_ctr_drbg_seed` | not_applicable | random | random | C2 |

**`crypto.api.c.libsodium`（11 条 / 25 符号，1.2.0）**

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.libsodium.chacha20poly1305_encrypt` | `crypto_aead_chacha20poly1305_encrypt`、`crypto_aead_chacha20poly1305_encrypt_detached` | chacha20 | aead | encrypt | C2 |
| `crypto.api.c.libsodium.chacha20poly1305_decrypt` | `crypto_aead_chacha20poly1305_decrypt`、`crypto_aead_chacha20poly1305_decrypt_detached` | chacha20 | aead | encrypt | C2 |
| `crypto.api.c.libsodium.xchacha20poly1305_encrypt` | `crypto_aead_xchacha20poly1305_ietf_encrypt`、`crypto_aead_xchacha20poly1305_ietf_encrypt_detached` | chacha20 | aead | encrypt | C2 |
| `crypto.api.c.libsodium.xchacha20poly1305_decrypt` | `crypto_aead_xchacha20poly1305_ietf_decrypt`、`crypto_aead_xchacha20poly1305_ietf_decrypt_detached` | chacha20 | aead | encrypt | C2 |
| `crypto.api.c.libsodium.ed25519_sign` | `crypto_sign_ed25519`、`crypto_sign_ed25519_detached`、`crypto_sign_ed25519_keypair`、`crypto_sign_ed25519_seed_keypair` | ed25519 | digital_signature | sign | C2 |
| `crypto.api.c.libsodium.ed25519_verify` | `crypto_sign_ed25519_open`、`crypto_sign_ed25519_verify_detached` | ed25519 | signature_verification | verify | C2 |
| `crypto.api.c.libsodium.argon2id_pwhash` | `crypto_pwhash_argon2id`、`crypto_pwhash_argon2id_str`、`crypto_pwhash_argon2id_str_verify`、`crypto_pwhash_str` | argon2id | kdf | kdf | C2 |
| `crypto.api.c.libsodium.argon2i_pwhash` | `crypto_pwhash_argon2i`、`crypto_pwhash_argon2i_str`、`crypto_pwhash_argon2i_str_verify` | argon2i | kdf | kdf | C2 |
| `crypto.api.c.libsodium.pwhash_generic` | `crypto_pwhash`、`crypto_pwhash_str_verify` | unknown（`crypto_pwhash` 的 alg 常量/访问函数可提取为 argon2id/argon2i；`_str_verify` 保持 unknown） | kdf | kdf | C2 |
| `crypto.api.c.libsodium.init` | `sodium_init` | not_applicable | unknown | configuration | C2 |
| `crypto.api.c.libsodium.box_seal` | `crypto_box_seal` | x25519 | public_key_encryption | encrypt | C2 |

**`crypto.api.c.wolfssl`（9 条 / 31 符号，1.1.0）**

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.wolfssl.tls_context` | `wolfSSL_Init`、`wolfSSL_CTX_new`、`wolfSSL_new`、`wolfSSL_CTX_set_min_proto_version`、`wolfSSL_CTX_set_cipher_list` | not_applicable | protocol | configuration | C2 |
| `crypto.api.c.wolfssl.tls_handshake` | `wolfSSL_connect`、`wolfSSL_accept` | not_applicable | protocol | protocol | C2 |
| `crypto.api.c.wolfssl.tls_io` | `wolfSSL_write`、`wolfSSL_read` | not_applicable | protocol | protocol | C2 |
| `crypto.api.c.wolfssl.sha256` | `wc_InitSha256`、`wc_Sha256Update`、`wc_Sha256Final` | sha256 | message_digest | hash | C2 |
| `crypto.api.c.wolfssl.aes_gcm_encrypt` | `wc_AesGcmEncrypt`、`wc_AesGcmEncryptInit`、`wc_AesGcmEncryptUpdate`、`wc_AesGcmEncryptFinal` | aes | aead | encrypt | C2 |
| `crypto.api.c.wolfssl.aes_gcm_decrypt` | `wc_AesGcmDecrypt`、`wc_AesGcmDecryptInit`、`wc_AesGcmDecryptUpdate`、`wc_AesGcmDecryptFinal` | aes | aead | encrypt | C2 |
| `crypto.api.c.wolfssl.ed25519_sign` | `wc_ed25519_init`、`wc_ed25519_sign_msg`、`wc_ed25519_sign_msg_ex` | ed25519 | digital_signature | sign | C2 |
| `crypto.api.c.wolfssl.ed25519_verify` | `wc_ed25519_verify_msg`、`wc_ed25519_verify_msg_ex`、`wc_ed25519_verify_msg_init`、`wc_ed25519_verify_msg_update`、`wc_ed25519_verify_msg_final` | ed25519 | signature_verification | verify | C2 |
| `crypto.api.c.wolfssl.random` | `wc_InitRng`、`wc_RNG_GenerateBlock`、`wc_RNG_GenerateByte` | not_applicable | random | random | C2 |

### 4.4 2026-11-24 新增 C 库包（30 条）

#### `crypto.api.c.nettle`（9 条 / 26 符号）

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.nettle.sha256` | `sha256_init`、`sha256_update`、`sha256_digest` | sha256 | message_digest | hash | C2 |
| `crypto.api.c.nettle.sha512` | `sha512_init`、`sha512_update`、`sha512_digest` | sha512 | message_digest | hash | C2 |
| `crypto.api.c.nettle.aes_encrypt` | `aes128_set_encrypt_key`、`aes128_encrypt`、`aes256_set_encrypt_key`、`aes256_encrypt` | aes | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.nettle.aes_decrypt` | `aes128_set_decrypt_key`、`aes128_decrypt`、`aes256_set_decrypt_key`、`aes256_decrypt` | aes | symmetric_decryption | decrypt | C2 |
| `crypto.api.c.nettle.hmac_sha256` | `hmac_sha256_set_key`、`hmac_sha256_update`、`hmac_sha256_digest` | hmac-sha256 | mac | mac | C2 |
| `crypto.api.c.nettle.x25519` | `curve25519_mul_g` | x25519 | key_exchange | key_exchange | C2 |
| `crypto.api.c.nettle.gcm_aes_encrypt` | `gcm_aes128_encrypt`、`gcm_aes256_encrypt` | aes | aead | encrypt | C2 |
| `crypto.api.c.nettle.gcm_aes_decrypt` | `gcm_aes128_decrypt`、`gcm_aes256_decrypt` | aes | aead | decrypt | C2 |
| `crypto.api.c.nettle.rsa` | `rsa_public_key_init`、`rsa_private_key_init`、`rsa_public_key_prepare`、`rsa_private_key_prepare` | rsa | unknown | configuration | C2 |

#### `crypto.api.c.libgcrypt` (6 条 / 15 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.libgcrypt.md` | `gcry_md_open`、`gcry_md_write`、`gcry_md_read`、`gcry_md_close` | unknown | message_digest | hash | C2 |
| `crypto.api.c.libgcrypt.cipher` | `gcry_cipher_open`、`gcry_cipher_setkey`、`gcry_cipher_encrypt`、`gcry_cipher_decrypt` | unknown | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.libgcrypt.pk_sign` | `gcry_pk_sign`、`gcry_pk_sign_md` | unknown | digital_signature | sign | C2 |
| `crypto.api.c.libgcrypt.pk_verify` | `gcry_pk_verify`、`gcry_pk_verify_md` | unknown | signature_verification | verify | C2 |
| `crypto.api.c.libgcrypt.kdf` | `gcry_kdf_derive` | unknown | kdf | kdf | C2 |
| `crypto.api.c.libgcrypt.random` | `gcry_randomize`、`gcry_create_nonce` | not_applicable | random | random | C2 |

#### `crypto.api.c.bearssl` (7 条 / 14 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.bearssl.sha256` | `br_sha256_init`、`br_sha256_update`、`br_sha256_out` | sha256 | message_digest | hash | C2 |
| `crypto.api.c.bearssl.aes_cbc_encrypt` | `br_aes_ct_cbcenc_init`、`br_aes_ct_cbcenc_run` | aes | symmetric_encryption | encrypt | C2 |
| `crypto.api.c.bearssl.aes_cbc_decrypt` | `br_aes_ct_cbcdec_init`、`br_aes_ct_cbcdec_run` | aes | symmetric_decryption | decrypt | C2 |
| `crypto.api.c.bearssl.ecdsa_sign` | `br_ecdsa_sign` | ec | digital_signature | sign | C2 |
| `crypto.api.c.bearssl.ecdsa_verify` | `br_ecdsa_vrfy` | ec | signature_verification | verify | C2 |
| `crypto.api.c.bearssl.rsa` | `br_rsa_public`、`br_rsa_private` | rsa | unknown | configuration | C2 |
| `crypto.api.c.bearssl.tls` | `br_ssl_client_init_full`、`br_ssl_client_reset`、`br_ssl_engine_set_buffer` | not_applicable | protocol | protocol | C2 |

#### `crypto.api.c.nss` (8 条 / 15 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.c.nss.hash` | `HASH_Create`、`HASH_Begin`、`HASH_Update`、`HASH_End` | unknown | message_digest | hash | C2 |
| `crypto.api.c.nss.sign` | `PK11_Sign`、`PK11_SignWithMechanism` | unknown | digital_signature | sign | C2 |
| `crypto.api.c.nss.verify` | `PK11_Verify`、`PK11_VerifyWithMechanism` | unknown | signature_verification | verify | C2 |
| `crypto.api.c.nss.symmetric` | `PK11_CreateContextBySymKey`、`PK11_CipherOp` | unknown | symmetric_encryption | unknown | C2 |
| `crypto.api.c.nss.digest_op` | `PK11_DigestOp` | unknown | message_digest | hash | C2 |
| `crypto.api.c.nss.keygen` | `PK11_GenerateKeyPair`、`PK11_GenerateKeyPairWithFlags` | unknown | unknown | configuration | C2 |
| `crypto.api.c.nss.public_encrypt` | `PK11_PubEncrypt` | unknown | public_key_encryption | encrypt | C2 |
| `crypto.api.c.nss.public_decrypt` | `PK11_PubDecrypt` | unknown | public_key_decryption | decrypt | C2 |

### 4.5 C++ 专属规则包（25 条）

C++ 调用规则使用 `call`，类型声明规则使用 `type_reference`；类型命中固定 C1，不证明构造执行。方法规则使用 `call` + `Type::method` 伪符号，只有接收者被证明时才命中。**当前方法伪符号只有 Botan 的 3 条规则；这不代表其他 C++ 库的方法调用已被覆盖。**

#### `crypto.api.cpp.botan` (13 条 / 18 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.cpp.botan.rng` | `Botan::AutoSeeded_RNG` | not_applicable | random | configuration | C1 |
| `crypto.api.cpp.botan.tls_context` | `Botan::TLS::Client`、`Botan::TLS::Server` | not_applicable | protocol | configuration | C1 |
| `crypto.api.cpp.botan.pk_signer` | `Botan::PK_Signer` | unknown | digital_signature | configuration | C1 |
| `crypto.api.cpp.botan.pk_verifier` | `Botan::PK_Verifier` | unknown | signature_verification | configuration | C1 |
| `crypto.api.cpp.botan.hash_factory` | `Botan::HashFunction::create`、`Botan::HashFunction::create_or_throw` | unknown | message_digest | configuration | C2 |
| `crypto.api.cpp.botan.cipher_factory` | `Botan::Cipher_Mode::create`、`Botan::Cipher_Mode::create_or_throw` | unknown | unknown | configuration | C2 |
| `crypto.api.cpp.botan.mac_factory` | `Botan::MessageAuthenticationCode::create`、`Botan::MessageAuthenticationCode::create_or_throw` | unknown | mac | configuration | C2 |
| `crypto.api.cpp.botan.sha256_type` | `Botan::SHA_256` | sha256 | message_digest | configuration | C1 |
| `crypto.api.cpp.botan.aes_type` | `Botan::AES_128`、`Botan::AES_256` | aes | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.botan.sm4_type` | `Botan::SM4` | sm4 | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.botan.pk_signer_sign` | `Botan::PK_Signer::sign_message` | unknown | digital_signature | sign | C2 |
| `crypto.api.cpp.botan.pk_verifier_verify` | `Botan::PK_Verifier::verify_message` | unknown | signature_verification | verify | C2 |
| `crypto.api.cpp.botan.rng_randomize` | `Botan::AutoSeeded_RNG::randomize` | not_applicable | random | random | C2 |

#### `crypto.api.cpp.cryptopp` (12 条 / 13 符号)

| 规则 ID | 符号 | 算法 | 用途 | operation_type | 上限 |
|---|---|---|---|---|---|
| `crypto.api.cpp.cryptopp.sha256_type` | `CryptoPP::SHA256` | sha256 | message_digest | configuration | C1 |
| `crypto.api.cpp.cryptopp.sha1_type` | `CryptoPP::SHA1` | sha1 | message_digest | configuration | C1 |
| `crypto.api.cpp.cryptopp.sha512_type` | `CryptoPP::SHA512` | sha512 | message_digest | configuration | C1 |
| `crypto.api.cpp.cryptopp.md5_type` | `CryptoPP::MD5` | md5 | message_digest | configuration | C1 |
| `crypto.api.cpp.cryptopp.aes_type` | `CryptoPP::AES` | aes | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.cryptopp.des_type` | `CryptoPP::DES` | des | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.cryptopp.triple_des_type` | `CryptoPP::TripleDES` | 3des | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.cryptopp.sm4_type` | `CryptoPP::SM4` | sm4 | symmetric_encryption | configuration | C1 |
| `crypto.api.cpp.cryptopp.rng` | `CryptoPP::AutoSeededRandomPool` | not_applicable | random | configuration | C1 |
| `crypto.api.cpp.cryptopp.rsa_key` | `CryptoPP::RSA::PrivateKey`、`CryptoPP::RSA::PublicKey` | rsa | unknown | configuration | C1 |
| `crypto.api.cpp.cryptopp.ecdsa_signer` | `CryptoPP::ECDSA` | ec | digital_signature | configuration | C1 |
| `crypto.api.cpp.cryptopp.pbkdf2_type` | `CryptoPP::PKCS5_PBKDF2_HMAC` | pbkdf2 | kdf | configuration | C1 |

### 4A. Java 规则清单（68 条 / 68 符号）

Java 规则使用 `java_method`，按 `Type.method` 精确匹配。**对象创建/`getInstance` 只证明配置，不证明算法已执行**；真正执行由 `sign`/`verify`/`doFinal`/`generateSecret`/`processBlock`/`generateSignature` 等调用证明。动态算法字符串、动态 Provider、项目自定义同名类没有 import/FQN 时保持 unknown 或静默。`static final` 同类字段常量（字符串拼接、整型/布尔运算、括号与 cast）会参与参数求值；wildcard import 不能覆盖项目内同名类。JAR 字节码不使用本表的 `java_method` 规则，而是由 `jar inspect` 的 `BYTECODE_CALL` 独立匹配同一批符号。

#### `crypto.api.java.jca`（47 条 / 47 符号）

| API 族 | 规则 | 符号 | 语义要点 | 上限 |
|---|---|---|---|---|
| Signature | `get_instance` / `init_sign` / `init_verify` / `update` / `sign` / `verify` | `Signature.getInstance`、`initSign`、`initVerify`、`update`、`sign`、`verify` | `getInstance` = configuration；`initSign`/`initVerify` 配置角色；`sign`/`verify` 才执行签名/验签 | C2 |
| Cipher | `get_instance` / `init` / `update` / `do_final` | `Cipher.getInstance`、`init`、`update`、`doFinal` | transformation 从常量字符串提取；方向只在同变量 `init` 的 `ENCRYPT_MODE` / `DECRYPT_MODE` 可证明时确定 | C2 |
| MessageDigest | `get_instance` / `update` / `digest` | `MessageDigest.getInstance`、`update`、`digest` | `digest` 才执行摘要；动态算法 unknown | C2 |
| Mac | `get_instance` / `init` / `update` / `do_final` | `Mac.getInstance`、`init`、`update`、`doFinal` | `doFinal` 才执行 MAC；算法从常量提取 | C2 |
| KeyAgreement | `get_instance` / `init` / `do_phase` / `generate_secret` | `KeyAgreement.getInstance`、`init`、`doPhase`、`generateSecret` | 协商算法与私钥用法分层；`generateSecret` 为密钥协商 | C2 |
| KeyPairGenerator | `get_instance` / `initialize` / `generate_key_pair` | `KeyPairGenerator.getInstance`、`initialize`、`generateKeyPair` | 密钥生成使用 `key_generation` | C2 |
| KeyFactory | `get_instance` / `generate_public` / `generate_private` | `KeyFactory.getInstance`、`generatePublic`、`generatePrivate` | 密钥转换/生成，不证明密钥用途 | C2 |
| SecretKeyFactory | `get_instance` / `generate_secret` | `SecretKeyFactory.getInstance`、`generateSecret` | 对称密钥派生/转换 | C2 |
| SecureRandom | `constructor` / `next_bytes` / `generate_seed` / `set_seed` | `SecureRandom.<init>`、`nextBytes`、`generateSeed`、`setSeed` | 随机源使用 `random`；PRNG 实现由实例决定，`nextBytes`/`generateSeed` 的 `algorithm` 为 `not_applicable`；`setSeed` 不证明熵质量 | C2 |
| KeyGenerator | `get_instance` / `init` / `generate_key` | `KeyGenerator.getInstance`、`init`、`generateKey` | `getInstance` 的算法配置与 `generateKey` 的密钥生成分层 | C2 |
| KeyStore | `get_instance` / `load` | `KeyStore.getInstance`、`load` | 密钥库类型与加载是配置/持久化事实，不证明其中密钥用途 | C2 |
| CertificateFactory | `get_instance` / `generate_certificate` | `CertificateFactory.getInstance`、`generateCertificate` | 证书解析/生成，不证明证书内算法被使用 | C2 |
| SSLContext | `get_instance` / `init` | `SSLContext.getInstance`、`init` | `getInstance` 的 `protocol` 参数按 `protocol` 用途记录；`init` 只配置上下文 | C2 |
| 流包装器 | `cipher_input_stream.constructor` / `cipher_output_stream.constructor` | `CipherInputStream.<init>`、`CipherOutputStream.<init>` | 包装已配置的 `Cipher`；算法沿用其上下文，未知时保留 unknown，不改成 `not_applicable` | C2 |
| 密钥规格 | `secret_key_spec.constructor` / `iv_parameter_spec.constructor` / `pbe_key_spec.constructor` | `SecretKeySpec.<init>`、`IvParameterSpec.<init>`、`PBEKeySpec.<init>` | 密钥/IV/口令规格构造是资产线索，用途需由后续 `Cipher`/`Mac` 上下文归因，当前保留 `usage unknown` | C2 |

#### `crypto.api.java.provider_bc`（21 条 / 21 符号）

| 规则组 | 规则 | 符号 | 语义要点 | 上限 |
|---|---|---|---|---|
| JCA Provider | `security_add_provider` / `security_insert_provider_at` / `security_remove_provider` / `security_get_provider` | `Security.addProvider`、`insertProviderAt`、`removeProvider`、`getProvider` | 注册/查询 Provider 是配置事实，不等于使用其中算法 | C2 |
| Bouncy Castle Provider | `bouncycastle.provider.constructor` / `bouncycastle.pqc_provider.constructor` | `BouncyCastleProvider.<init>`、PQC Provider 构造 | Provider 存在/构造只记配置；依赖存在不等于算法使用 | C2 |
| SM2Signer | `constructor` / `generate_signature` / `verify_signature` | `SM2Signer.<init>`、`generateSignature`、`verifySignature` | 构造为配置；签名/验签才执行 | C2 |
| SM2Engine | `constructor` / `init` / `process_block` | `SM2Engine.<init>`、`init`、`processBlock` | `init(boolean)` 推断加密/解密并传到 `processBlock`；方向未知时保留 unknown | C2 |
| GCMBlockCipher | `constructor` / `process_block` | `GCMBlockCipher.<init>`、`processBlock` | 用途固定 `aead`；`init(boolean)` 推断加密/解密 | C2 |
| OAEPEncoding | `constructor` / `process_block` | `OAEPEncoding.<init>`、`processBlock` | 包装 RSA 引擎；方向未知时 `operation` 保留 unknown | C2 |
| Ed25519Signer | `generate_signature` | `Ed25519Signer.generateSignature` | 执行 Ed25519 签名 | C2 |
| X25519Agreement | `calculate_agreement` | `X25519Agreement.calculateAgreement` | 执行 X25519 密钥协商 | C2 |
| SM3Digest | `constructor` / `do_final` | `SM3Digest.<init>`、`doFinal` | 构造为配置；`doFinal` 执行摘要 | C2 |
| SM4Engine | `constructor` | `SM4Engine.<init>` | 分组密码引擎构造，配置线索 | C2 |
| AESEngine | `constructor` | `AESEngine.<init>` | 分组密码引擎构造，配置线索 | C2 |

夹具：`tests/fixtures/detection/java/jca/`、`tests/fixtures/detection/java/provider/`；每条规则都有一组正例、负例与边界例，统一由 `test_rule_coverage.py` 和 `test_semantic_rules.py` 校验。

---

## 5. Fixture 矩阵

正例必须让每条规则的每个符号真实调用；负例必须整体零命中；边界夹具固定误报/漏报与未知值行为。

### 5.1 Python（57 个夹具）

| 夹具 | 角色 | 命中 | 覆盖规则 |
|---|---|---|---|
| `python/stdlib_positive.py` | 正例 | 19 | 13 |
| `python/stdlib_negative.py` | 负例 | 0 | — |
| `python/stdlib_alias.py` | 边界：别名解析 | 5 | 5 |
| `python/stdlib_syntax_error.py` | 边界：C0 降级 | 3 | 3（全部 `degraded`） |
| `python/stdlib_v12_positive.py` | 正例：SHA-224/SHA-3 变体/动态分发 | 4 | 4 |
| `python/stdlib_v12_negative.py` | 负例 | 0 | — |
| `python/stdlib_v12_boundary.py` | 边界：动态分发 C1/遮蔽 | 2 | 2 |
| `python/cryptography_positive.py` | 正例（v0.2 API） | 16 | 12 |
| `python/cryptography_negative.py` | 负例 | 0 | — |
| `python/cryptography_boundary.py` | 边界 | 4 | 2 |
| `python/cryptography_semantic_positive.py` | 正例：RSA/ECDSA/ECDH 用途与参数 | 27 | 14 |
| `python/cryptography_semantic_negative.py` | 负例：裸方法名/未知接收者/字符串 | 0 | — |
| `python/cryptography_modern_positive.py` | 正例：AESGCM/ChaCha20/Ed25519/X25519/SHA-384 | 7 | 5 |
| `python/cryptography_modern_negative.py` | 负例：只导入/字符串/同名本地函数 | 0 | — |
| `python/cryptography_modern_boundary.py` | 边界：别名、参数遮蔽、`getattr`、嵌套摘要 | 2 | 2 |
| `python/cryptography_v13_positive.py` | 正例：v1.2 新增 64 条全家族 + 接收者链 | 121 | 72 |
| `python/cryptography_v13_negative.py` | 负例 | 0 | — |
| `python/cryptography_v13_boundary.py` | 边界：绑定失效/歧义/内联/描述符 | 9 | 8 |
| `python/pycryptodome_positive.py` | 正例 | 5 | 5 |
| `python/pycryptodome_negative.py` | 负例 | 0 | — |
| `python/pycryptodome_boundary.py` | 边界 | 2 | 2 |
| `python/pycryptodome_modern_positive.py` | 正例：ChaCha20_Poly1305 | 1 | 1 |
| `python/pycryptodome_modern_negative.py` | 负例 | 0 | — |
| `python/pycryptodome_modern_boundary.py` | 边界：别名、参数遮蔽、`getattr` | 1 | 1 |
| `python/pycryptodome_v12_positive.py` | 正例：哈希族/ChaCha20/DES3/生命周期 | 21 | 21 |
| `python/pycryptodome_v12_negative.py` | 负例 | 0 | — |
| `python/pycryptodome_v12_boundary.py` | 边界：绑定失效/未知接收者 | 4 | 2 |
| `python/pyopenssl_positive.py` | 正例 | 6 | 5 |
| `python/pyopenssl_negative.py` | 负例 | 0 | — |
| `python/pyopenssl_boundary.py` | 边界 | 2 | — |
| `python/pyjwt_positive.py` | 正例 | 2 | — |
| `python/pyjwt_negative.py` | 负例 | 0 | — |
| `python/pyjwt_boundary.py` | 边界 | 2 | — |
| `python/passlib_positive.py` | 正例 | 8 | — |
| `python/passlib_negative.py` | 负例 | 0 | — |
| `python/passlib_boundary.py` | 边界 | 2 | — |
| `python/argon2_cffi_positive.py` | 正例 | 3 | — |
| `python/argon2_cffi_negative.py` | 负例 | 0 | — |
| `python/argon2_cffi_boundary.py` | 边界 | 1 | — |
| `python/bcrypt_positive.py` | 正例 | 3 | — |
| `python/bcrypt_negative.py` | 负例 | 0 | — |
| `python/bcrypt_boundary.py` | 边界 | 2 | — |
| `python/python_jose_positive.py` | 正例 | 4 | — |
| `python/python_jose_negative.py` | 负例 | 0 | — |
| `python/python_jose_boundary.py` | 边界 | 1 | — |
| `python/m2crypto_positive.py` | 正例 | 6 | — |
| `python/m2crypto_negative.py` | 负例 | 0 | — |
| `python/m2crypto_boundary.py` | 边界 | 1 | — |
| `python/ecdsa_positive.py` | 正例 | 3 | — |
| `python/ecdsa_negative.py` | 负例 | 0 | — |
| `python/ecdsa_boundary.py` | 边界 | 1 | — |
| `python/rsa_positive.py` | 正例 | 5 | — |
| `python/rsa_negative.py` | 负例 | 0 | — |
| `python/rsa_boundary.py` | 边界 | 1 | — |

### 5.2 C（49 个夹具）

| 夹具 | 角色 | 命中 | 覆盖规则 |
|---|---|---|---|
| `c/gmssl_positive.c` | 正例 | 27 | 9 |
| `c/gmssl_negative.c` | 负例 | 0 | — |
| `c/gmssl_boundary.c` | 边界：函数式宏展开命中；对象式别名/`#if 0` 死分支静默 | 1 | 1 |
| `c/gmssl_keyexchange_positive.c` | 正例：SM2 密钥交换 | 5 | 2 |
| `c/gmssl_keyexchange_boundary.c` | 边界：动态参数/宏别名 | 1 | 1 |
| `c/gmssl_v07_positive.c` | 正例：SM4 AEAD、SM9 全用途、ZUC、X.509 | 60 | 13 |
| `c/gmssl_v07_boundary.c` | 边界：参数遮蔽/同名局部函数 | 0 | — |
| `c/openssl_sign_positive.c` | 正例 | 8 | 3 |
| `c/openssl_sign_negative.c` | 负例 | 0 | — |
| `c/openssl_sign_boundary.c` | 边界：函数式宏展开命中；`#if 0` 死分支静默 | 1 | 1 |
| `c/openssl_cipher_positive.c` | 正例 | 8 | 2 |
| `c/openssl_cipher_negative.c` | 负例 | 0 | — |
| `c/openssl_cipher_boundary.c` | 边界：函数式宏展开命中；未赋值指针静默 | 1 | 1 |
| `c/openssl_digest_positive.c` | 正例 | 17 | 5 |
| `c/openssl_digest_negative.c` | 负例 | 0 | — |
| `c/openssl_digest_boundary.c` | 边界：函数式宏展开命中 | 1 | 1 |
| `c/openssl_kdf_positive.c` | 正例 | 4 | 2 |
| `c/openssl_kdf_negative.c` | 负例 | 0 | — |
| `c/openssl_kdf_boundary.c` | 边界：函数式宏展开命中 | 1 | 1 |
| `c/openssl_keyexchange_positive.c` | 正例（含 ECDH 独立规则） | 8 | 4 |
| `c/openssl_keyexchange_negative.c` | 负例 | 0 | — |
| `c/openssl_keyexchange_boundary.c` | 边界：函数式宏展开命中 | 1 | 1 |
| `c/openssl_modern_positive.c` | 正例：keygen / EVP_MAC / TLS context | 13 | 3 |
| `c/openssl_modern_negative.c` | 负例 | 0 | — |
| `c/openssl_modern_boundary.c` | 边界：函数式宏展开 2 命中；对象式别名漏报，未知 `#ifdef` 保持活跃 | 2 | 1 |
| `c/openssl_macro_positive.c` | 正例：函数式宏单层展开 + 局部函数指针追踪 | 3 | 2 |
| `c/openssl_macro_negative.c` | 负例：对象式别名/字符串化/拼接/跨文件宏 | 0 | — |
| `c/openssl_macro_boundary.c` | 边界：重赋值指针失效；参数指针静默 | 1 | 1 |
| `c/mbedtls_positive.c` | 正例：SHA-256/512、AES-GCM、ECDSA、TLS、CTR-DRBG | 20 | 7 |
| `c/mbedtls_negative.c` | 负例 | 0 | — |
| `c/mbedtls_boundary.c` | 边界：宏别名；`#if 0` 死分支 | 0 | — |
| `c/libsodium_positive.c` | 正例：ChaCha20/XChaCha20-Poly1305、Ed25519、Argon2i/Argon2id（含 `crypto_pwhash_alg_*()` 形态）、sealed box | 26 | 11 |
| `c/libsodium_negative.c` | 负例 | 0 | — |
| `c/libsodium_boundary.c` | 边界：宏别名；`#if 0` 死分支 | 0 | — |
| `c/wolfssl_positive.c` | 正例：TLS、SHA-256、AES-GCM、Ed25519、DRBG | 31 | 9 |
| `c/wolfssl_negative.c` | 负例 | 0 | — |
| `c/wolfssl_boundary.c` | 边界：宏别名；`#if 0` 死分支 | 0 | — |
| `c/nettle_positive.c` | 正例 | 27 | — |
| `c/nettle_negative.c` | 负例 | 0 | — |
| `c/nettle_boundary.c` | 边界 | 0 | — |
| `c/libgcrypt_positive.c` | 正例 | 15 | — |
| `c/libgcrypt_negative.c` | 负例 | 0 | — |
| `c/libgcrypt_boundary.c` | 边界 | 0 | — |
| `c/bearssl_positive.c` | 正例 | 14 | — |
| `c/bearssl_negative.c` | 负例 | 0 | — |
| `c/bearssl_boundary.c` | 边界 | 0 | — |
| `c/nss_positive.c` | 正例 | 15 | — |
| `c/nss_negative.c` | 负例 | 0 | — |
| `c/nss_boundary.c` | 边界 | 0 | — |

注：Python 57 个 + C 49 个 + C++ 6 个 = 112 个夹具文件。v1.2 质量加固后，多个 C 边界夹具的函数式宏调用成为预期命中（单层可证明展开），对象式别名、字符串化/拼接宏、未赋值/重赋值指针仍固定为静默漏报。`#if 0` 死分支不命中。表中命中数为 2026-11-23 实测（`detect_python`/`detect_c` 全规则求值），准确值以 `test_rule_coverage` 实际输出为准。

### 5.3 C++（6 个夹具）

| 夹具 | 角色 | 命中 | 覆盖规则 |
|---|---|---|---|
| `cpp/botan_positive.cpp` | 正例 | 21 | — |
| `cpp/botan_negative.cpp` | 负例 | 0 | — |
| `cpp/botan_boundary.cpp` | 边界 | 0 | — |
| `cpp/cryptopp_positive.cpp` | 正例 | 15 | — |
| `cpp/cryptopp_negative.cpp` | 负例 | 0 | — |
| `cpp/cryptopp_boundary.cpp` | 边界 | 1 | — |

### 5.4 Java（9 个源码夹具 + 1 个 JAR）

| 夹具 | 角色 | 说明 |
|---|---|---|
| `java/Structure.java` | 结构正例 | package/import、类/接口/枚举/record、字段、构造器、方法、参数、局部变量、增强 for、对象创建、方法调用、字符串 |
| `java/Broken.java` | 解析失败 | 语法错误不崩溃，记录 parse error |
| `路径 测试/SpacePath.java` | 路径 | 中文与空格路径 |
| `java/jca/JcaPositive.java` | 正例 | Signature/Cipher/MessageDigest/Mac/KeyAgreement/KeyPairGenerator 等 |
| `java/jca/JcaConstants.java` | 正例/边界 | `static final` 字符串拼接、Provider 常量、Cipher 模式常量 |
| `java/jca/WildcardShadow.java` | 负例 | wildcard import + 项目内同名 `Signature` 不误命中 |
| `java/jca/JavaHighFrequencyPositive.java` | 正例 | KeyGenerator/KeyStore/CertificateFactory/SSLContext/流包装器/密钥规格 14 条新规则 |
| `java/jca/JcaNegative.java` | 负例 | 无 JCA 调用、自定义同名对象 |
| `java/jca/JcaBoundary.java` | 边界 | 动态算法、动态方向、自定义同名类 |
| `java/provider/ProviderPositive.java` | 正例 | Provider 注册/查询、BC/PQC Provider、SM2Signer/SM3Digest/SM4Engine/AESEngine |
| `java/provider/JavaHighFrequencyBcPositive.java` | 正例 | SM2Engine/GCMBlockCipher/OAEPEncoding/Ed25519Signer/X25519Agreement 8 条新规则 |
| `java/provider/ProviderNegative.java` | 负例 | 无 Provider/BC 调用 |
| `java/provider/ProviderBoundary.java` | 边界 | 动态 Provider、自定义 Provider、依赖存在但未调用算法 |
| `java/jar/cryptaloom-jca.jar` | JAR | 5 classes；Manifest、`pom.properties`、假 `secret/private.p12` 资源；用于字节码与恶意 archive 负例 |

注：Python 57 个 + C 49 个 + C++ 6 个 + Java 9 个源码夹具 = 121 个夹具文件（另有 1 个 JAR）。Java 的每条规则同时受 `test_rule_coverage.py`、`test_semantic_rules.py` 与 `test_java_jar.py` 约束；JAR 字节码命中固定 `BYTECODE_CALL` / C1 candidate。

---

## 6. 测试如何守住承诺

| 文件 | 例数 | 覆盖内容 |
|---|---|---|
| `tests/integration/test_rule_coverage.py` | 1315 | 规则 ↔ 夹具矩阵、符号完整性、匹配契约、死分支边界；Java 规则纳入同一契约 |
| `tests/integration/test_semantic_rules.py` | 641 | 逐规则语义 verdict、负例零命中、边界可分析、RSA/ECDSA/SM2 互斥、modern AEAD/密钥、参数与 unknown、Java JCA/Provider 语义、SQLite/API |
| `tests/unit/test_v12_quality_hardening.py` | 65 | v1.2 质量加固：绑定失效/歧义/内联接收者、getattr 动态分发、描述符引用、宏展开/指针追踪契约、AEAD/KDF/Fernet 语义、CBOM 新族、扫描上限 |
| `tests/unit/test_semantic_models.py` | 12 | C0/C2/C3/C4 证据匹配、三轴分离、unknown→needs_review、configuration / not_applicable |
| `tests/unit/test_python_detector.py` | 45 | import 别名、遮蔽、`getattr`、降级、参数与局部绑定、多级 fluent 链、显式参数注解与 `Optional`/`Union` 边界 |
| `tests/unit/test_c_detector.py` | 84 | 裸调用、成员调用、C++ 限定名、参数节点、`#if 0`、条件编译放宽、include 线索与传递证据、函数式宏展开、类型引用与命名空间解析、`using Ns::Type;` 声明、`auto` 直接/花括号、类型化接收者、未知接收者、range-for、lambda 捕获/遮蔽 |
| `tests/unit/test_java_detector.py` | 11 | Java AST、import/类型解析、局部变量、`this.field`、cast、工厂返回、`var`、自定义同名类、空格路径、解析失败 |
| `tests/unit/test_java_manifests.py` | 5 | Maven 多模块/parent/properties/dependencyManagement/scope/optional/profile/DTD 负例、Gradle Groovy/Kotlin/动态版本/lockfile、库映射 |
| `tests/unit/test_java_jar.py` | 8 | JAR 元数据、JCA/BC 发现、动态算法 unknown、自定义类不误报、Zip Slip/duplicate/symlink、zip bomb、上限、坏 class、CLI |
| `tests/unit/test_rule_loader.py` | 36 | YAML/JSON 加载、结构校验、版本闸门 |
| `tests/unit/test_rule_schema.py` | 24 | Schema 与 30 包一致、`evidence_type`/`operation_type`/`usage_type` 词表 parity |
| `tests/unit/test_rule_registry.py` | 15 | `rule_id` 唯一性、语言继承、引用解析 |
| `tests/integration/test_detection_engine.py` | 30 | 置信度策略、C3 条件、库归属证据、条件编译候选、计数、上限 |
| `tests/integration/test_scan_detection.py` | 16 | 落库、迁移 v3/v4、重扫、跨进程安全 |
| `tests/integration/test_scan_service.py` | 15 | 同步扫描、取消、恢复、后台线程 + spawn 池 |
| `tests/integration/test_parallel_detection.py` | 2 | 串并行结果一致、不可读文件 |
| `tests/integration/test_cli.py::TestRulesCommand` | 3 | `rules list` 文本 / JSON / verbose |

最近一次完整验证（2026-11-26，Windows 11 / Python 3.14.10；Linux 源码复跑见 [v1.5 汇总](reports/v1.5-summary.md)）：

```text
pytest -q
  4505 passed, 2 skipped
```

> 历史证据：v1.1.7 收口（2026-11-22）为 1,991 passed / 2 skipped、覆盖率 86%；v1.2.0 运行时更新重跑为 1,989 passed / 2 skipped、覆盖率 86.48%，见 [`development/environment.md`](development/environment.md)。

---

## 7. 已知误报 / 漏报

完整清单见 `docs/detection-boundaries.md` §10–§11。与本清单直接相关的部分：

| 类别 | 现象 | 方向 | 是否被测试固定 |
|---|---|---|---|
| 非常量死分支 | `#if FEATURE`/`#ifdef` 的未选分支仍可能被报告 | 保守误报 | 是（未知条件保持活跃） |
| 宏别名 | 对象式 `#define SIGN sm2_sign`、字符串化/拼接/多层宏仍不可见；**同文件函数式单层宏 v1.2 已展开** | 漏报（剩余部分） | 是 |
| 函数指针 | 参数/文件作用域未赋值指针、重赋值后仍漏报；**同函数内已知符号赋值的局部指针 v1.2 已追踪**（保留书写被调名） | 漏报（剩余部分） | 是 |
| 同名局部函数 | `sm2_sign_local` 不匹配 `sm2_sign` | 正确行为 | 是 |
| 未知接收者方法 | `some_key.sign(...)` 不触发伪符号规则 | 有意漏报 | 是 |
| Java 动态算法/Provider | `Signature.getInstance(name)`、动态 Provider 不确认具体算法/Provider | 有意 unknown | 是 |
| Java 自定义同名类 | 项目自己的 `Signature`/`Cipher` 没有 JCA/BC import 或 FQN 时不按库规则命中 | 正确行为（保守漏报） | 是 |
| Java 反射/动态代理 | `Method.invoke`、反射创建 `Cipher` 不建模 | 有意漏报 | 是 |
| JAR 复杂分派 | 字节码不解析跨方法别名、反射、复杂栈合并 | 有意漏报 | 是（`test_java_jar.py`） |
| 跨函数工厂 | `make_key()` 返回值再 `.sign()` | 有意漏报 | 是（文档披露） |
| 同 scope 歧义绑定 | 同一名字先后绑定不同工厂且无法区分时方法伪符号静默 | 有意漏报（保守） | 是 |
| 未导入名字 | `padding.PSS()` 若从未导入，不假设属于某库 | 正确行为 | 是 |
| 被遮蔽的 Python 名 | 参数/局部赋值/lambda/嵌套 def 遮蔽 import 后不命中 | 正确行为（保守漏报） | 是 |
| 语法错误文件 | 只能给出 C0/`SOURCE_TEXT` 候选 | 降级 | 是 |
| 字符串/注释中的调用 | 不算命中 | 正确行为 | 是 |
| 变量 padding / 动态长度 | 参数对象存在但值 `unknown` | 正确行为 | 是 |
| include 线索 | `#include <openssl/...>` 只写入 limitations | 不证明库归属 | 是 |

---

## 8. 检测规则明确不覆盖的部分（v0.7 基线；2026-11-22 补注；v1.2/v1.4 更新）

| 缺口 | 说明 |
|---|---|
| 其他语言 | Go / Rust / JS / TS 只发现不解析；Java 已支持源码 JCA/BC 与 JAR 常见字节码，但不等同于完整 Java 语义 |
| 其他密码库 | LibreSSL、BoringSSL、Node `crypto`、Go `crypto/*` 无规则；Botan、Crypto++、Nettle、libgcrypt、BearSSL、NSS、Mbed TLS、libsodium、wolfSSL、PyNaCl、BouncyCastle/JCA 已覆盖常用 API，但不是全量 API。C++ 方法伪符号目前只有 Botan 的 3 条规则 |
| Java 运行时行为 | 不建跨函数调用图、不展开反射/动态代理/复杂别名；JAR 不进入 `scan`/图/报告，只通过 `jar inspect` 只读检查 |
| 配置文件与依赖清单 | 检测规则不读取配置；依赖清单由 `inventory` 解析成图边，不产生 API 命中 |
| 证书内容 | 不解析 X.509；`X509_verify` 只是 API 调用 |
| 调用链 | 不跨函数、不跟踪返回值、不建模类字段；C3 仅限同作用域局部绑定 |
| 运行时 | 无 tracing / 探测，不产出 C4 |
| 资产聚合 | v0.5 已实现跨扫描去重资产；但资产仍只来自静态 findings，不等于运行时资产或完整调用链 |
| 策略评估与迁移 | PQC/Guomi 评估由独立 `policies/*` 包提供，迁移计划与验证是 v0.8/v0.9 功能；它们不属于检测规则覆盖范围 |
| `#include` 推理 | 只记录密码相关头文件作为线索，不区分同名库函数与自研函数 |

---

## 9. 复现与核对

```powershell
# 规则清单（人读，含 operation_type）
python -m cryptaloom rules list --verbose

# 规则清单（机读）
python -m cryptaloom rules list --json

# 规则 ↔ 夹具矩阵
python -m pytest tests/integration/test_rule_coverage.py -q

# 语义验收矩阵
python -m pytest tests/integration/test_semantic_rules.py tests/unit/test_semantic_models.py -q

# 单条规则
python -m pytest tests/integration/test_semantic_rules.py -k "rsa_sign" -q

# Java 规则 / 清单 / JAR / 端到端
python -m pytest tests/unit/test_java_detector.py tests/unit/test_java_manifests.py tests/unit/test_java_jar.py tests/integration/test_java_e2e.py -q
python scripts/benchmark_java.py --output docs/reports/benchmarks/java-latest.json
python -m cryptaloom jar inspect tests/fixtures/detection/java/jar/cryptaloom-jca.jar
```

`rules list --verbose` 会打印每条规则的符号、`match_kind`、算法、用途、`operation_type`、证据上限和三个夹具路径，可与本文档逐行对照。
