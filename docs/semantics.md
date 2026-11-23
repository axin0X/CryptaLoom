# 密码学语义识别说明（v0.3–v0.5；v1.1.5 增补语义规则，v1.1.7 契约未变）

| 项目 | 内容 |
|---|---|
| 状态 | v0.3 已实现用途/操作枚举、参数提取、C0–C4 证据与状态模型、SQLite v3、API 与 Web UI 展示；v0.4 增加清单/图，v0.5 增加去重资产与报告，语义规则本身未改 |
| 上游依据 | `docs/PROJECT_PLAN_V1.md` §12 v0.3、§12 v0.5 |
| 代码映射 | `core/enums.py`、`core/models.py`、`detection/{python,c}_detector.py`、`detection/engine.py`、`semantic/evaluator.py` |
| 配套文档 | [`rules-coverage.md`](./rules-coverage.md)、[`detection-boundaries.md`](./detection-boundaries.md)、[ADR-0007](./adr/0007-semantic-evidence-and-c3.md) |

这份文档回答：**一条 API 命中如何变成带用途、参数、依据和限制的语义结论**，以及哪些情况必须说 `unknown`。它不回答「系统安不安全」「是否满足合规要求」。

---

## 1. 从命中到语义

```text
源码文件
  → Python AST / C++ Tree-sitter 解析器
  → Hit(symbol, arguments, receiver, context)
  → semantic/evaluator.py（按 rule_id 精确判定）
  → Finding(algorithm, usage, operation, parameters, semantic_basis,
            unknown_fields, confidence_level, finding_status,
            review_status, evidence_types, limitations)
  → SQLite v3 → API → Web UI
```

关键设计：**语义层不搜索源码文本，也不从名字猜用途**。它只读取检测器从已解析调用中结构化保留下来的参数、接收者与局部绑定；所有细化规则按 `rule.rule_id` 精确匹配。因此：

- `private_key.sign(...)` 在接收者来源未知时不匹配；
- `rsa_private.sign(...)` 只有在该变量由已知 RSA 私钥工厂在同一作用域内赋值时才匹配；
- `EVP_DigestSignInit(ctx, EVP_sha256(), ...)` 可以提取 `digest=sha256`，但签名算法仍是 `unknown`，因为摘要参数不能证明 `EVP_PKEY` 是 RSA、ECDSA 还是 SM2。

---

## 2. 受控词表

### 2.1 用途 `UsageType`

`digital_signature`、`signature_verification`、`public_key_encryption`、`public_key_decryption`、`key_exchange`、`key_encapsulation`、`symmetric_encryption`、`symmetric_decryption`、`message_digest`、`mac`、`aead`、`kdf`、`random`、`certificate`、`protocol`、`unknown`。

`unknown` 是一等答案。构造函数、模式对象或方向未定的 API 不能因为名字像「签名」就写死用途。

### 2.2 统一操作 `OperationType`

`OperationType` 是给客户端分组用的统一操作轴，与更细的 `UsageType` 并存：

| `UsageType` | `OperationType` |
|---|---|
| `digital_signature` | `sign` |
| `signature_verification` | `verify` |
| `public_key_encryption` / `symmetric_encryption` / `aead` | `encrypt` |
| `public_key_decryption` / `symmetric_decryption` | `decrypt` |
| `key_exchange` | `key_exchange` |
| `key_encapsulation` | `key_encapsulation` |
| `message_digest` | `hash` |
| `mac` | `mac` |
| `kdf` | `kdf` |
| `random` | `random` |
| `certificate` | `certificate` |
| `protocol` | `protocol` |
| （构造器显式声明） | `configuration` |
| `unknown` | `unknown` |

规则可以通过 `semantic.operation_type` 覆盖推导值；未显式填写时由用途自动推导。构造器必须显式写 `configuration`：`padding.PSS(...)`、`padding.OAEP(...)`、`padding.PKCS1v15(...)`、`EC.ECDSA(...)`、`Cipher(...)`、`AES.new(...)` 只构建参数对象，不执行 sign/encrypt。规则包 Schema、`/api/rules`、`rules list --json` 均暴露该字段。规则原有的自由文本 `semantic.operation`（如 `rsassa_pss_padding`、`derive_shared_secret`）保留作细分描述，不参与分组。

### 2.3 `not_applicable` 与 `unknown` 的区别

`algorithm` 允许两个保留值：

| 值 | 含义 | 是否进入 `unknown_fields` |
|---|---|---|
| `unknown` | 算法存在，但当前证据不能证明 | 是，触发 `needs_review` |
| `not_applicable` | 该 API 不选择具体算法（熵源、TLS 上下文） | 否，已判定结论 |

`os.urandom`、`secrets.token_*`、`RAND_bytes`、`SSLContext`、`SSL_CTX_new` 等规则写 `algorithm: not_applicable`。`RuleRegistry.unresolved_references()` 也对其放行，不会要求算法注册表登记一个并不存在的算法。

### 2.4 参数来源 `ArgumentKind`

| 值 | 含义 | 能否直接成为参数值 |
|---|---|---|
| `literal` | 字面量 | 能 |
| `nested_call` | 嵌套调用，如 `padding.PSS(...)`、`EVP_sha256()` | 仅在能证明其限定名/文本时规范化后使用 |
| `constant` | C 侧常量名，如 `RSA_PKCS1_OAEP_PADDING` | 仅在登记别名内使用 |
| `name` | 变量名 | 不能；保持 `unknown` 并写明原因 |
| `expression` | 未求值表达式 | 不能 |
| `omitted` | 调用未提供 | 不能 |
| `unknown` | 检测器无法分类 | 不能 |

`ExtractedParameter` 同时保存 `name`、可选 `value`、`kind`、截断至 80 字符的 `expression`、可选 `unknown_reason` 与 `sensitive`。敏感参数不保存源表达式。

---

## 3. 证据、状态与复核是三根轴

| 轴 | 字段 | 回答的问题 |
|---|---|---|
| 证据强度 | `confidence_level` (C0–C4) | 证据有多强？ |
| 事实状态 | `finding_status` | 这条结论是哪一类事实？ |
| 人工流程 | `review_status` | 是否已复核、是否需要复核？ |

三者互不替代。`review_status=needs_review` **不会**把已确认的调用降成 `candidate`；`confidence_level=C3` 也不代表风险更高或已运行。

### 3.1 v0.3 实际产生的组合

| 情形 | `finding_status` | `confidence_level` | `evidence_types` |
|---|---|---|---|
| 文件完全未解析，仅标识符记号命中 | `candidate` | C0 | `SOURCE_TEXT` |
| 文件有语法错误但找到调用节点 | `candidate` | C1 | `AST_CALL` |
| 解析成功，规则封顶 C2 | `confirmed_static` | C2 | `AST_CALL` |
| 解析成功，规则封顶 C3 且检测器证明局部绑定 | `confirmed_static` | C3 | `AST_CALL` + `DATA_FLOW` |
| 规则封顶 C3 但局部绑定不足 | `confirmed_static` | C2 | `AST_CALL` |

引擎的 `_MAX_STATIC_CONFIDENCE_RANK = 3`。**静态扫描不产生 C4**；C4 只留给 `RUNTIME_TRACE` 或 `TEST_RESULT`。规则若要达到 C3，必须声明 `DATA_FLOW` 证据要求；仅有 `AST_CALL` 的规则最高 C2。

### 3.2 C0–C4 在本版的含义

| 级别 | 本版解释 |
|---|---|
| C0 | 只有文本/记号线索，不能声称调用 |
| C1 | 解析到调用，但语法降级或规则主动封顶 |
| C2 | 精确 AST 调用点；用途来自规则语义，参数来自可证明实参 |
| C3 | C2 加上同一作用域内的工厂/公钥派生的有限数据流 |
| C4 | 运行时观测或测试验证；本版不产出 |

---

## 4. 局部数据流与伪符号

Python 检测器在同一作用域内追踪两类绑定：

1. `cryptography.hazmat.primitives.asymmetric.rsa.generate_private_key(...)` → `crypto.rsa.private_key`
2. `cryptography.hazmat.primitives.asymmetric.ec.generate_private_key(...)` → `crypto.ec.private_key`
3. 对已绑定私钥调用 `.public_key()` → 对应的 `public_key`

当调用 `.sign()`、`.verify()`、`.encrypt()`、`.decrypt()`、`.exchange()` 的接收者可追溯到上述绑定时，检测器发出内部伪符号并写入 `Hit.context`（工厂调用参数）：

| 伪符号 | 语义 |
|---|---|
| `crypto.rsa.private_key.sign` | RSA 签名 |
| `crypto.rsa.public_key.verify` | RSA 验签 |
| `crypto.rsa.public_key.encrypt` | RSA 公钥加密 |
| `crypto.rsa.private_key.decrypt` | RSA 私钥解密 |
| `crypto.ec.private_key.sign` | ECDSA 签名 |
| `crypto.ec.public_key.verify` | ECDSA 验签 |
| `crypto.ec.private_key.exchange` / `crypto.ec.public_key.exchange` | ECDH 密钥交换 |

伪符号只在检测器内部使用，不是用户可写的正则，也不匹配裸 `sign()`。接收者来自函数参数、全局变量、`getattr`、跨函数返回值，或同一变量被重新赋值为不同目标时，绑定视为不可用，最多给出 C2 或不命中。

### 4.1 Python 遮蔽模型

导入别名只有在没有被本地名字遮蔽时才解析。检测器按 AST 建立作用域区间，收集：

- 模块级 `def`/`class`/赋值/`for`/`with`/`except`/`match` 绑定名，并按语句行生效；
- 函数参数、局部赋值、`AugAssign`/`AnnAssign`、嵌套 `def`/`class` 名；
- lambda 参数、comprehension 目标名、海象运算符目标。

`_qualify` 在遮蔽名上直接返回 `None`；绑定表按行、按函数作用域解析，A 函数的工厂绑定不会污染 B 函数的同名参数。模块级重绑定对函数内的调用也生效（函数可能在重绑定之后才执行），这是保守取舍：宁可少报，也不把本地同名对象当成库调用。模型不做控制流、类型推断或 `global`/`nonlocal` 语义，相关漏报在 `detection-boundaries.md` 登记。

详见 [ADR-0007](./adr/0007-semantic-evidence-and-c3.md)。

---

## 5. 参数提取目录

| 规则族 | 提取的参数 |
|---|---|
| `hashlib.new` | `algorithm`（字符串实参可证明时规范化为 `sha256` 等） |
| `hashlib.kdf` | PBKDF2：`digest`、`iterations`；scrypt：`n`、`r`、`p` |
| `hmac.new` / `hmac.digest` / `hash_sha256` | `digest`；`hmac.new(..., "sha256")` 得到 `algorithm=hmac-sha256` |
| `cryptography.padding_pss` | `mgf_digest`、`salt_length`（位置或关键字实参均可） |
| `cryptography.padding_oaep` | `digest`、`mgf_digest`、`label_present` |
| `cryptography.rsa_keygen` | `public_exponent`、`key_size` |
| RSA 本地绑定方法 | `key_size`、`public_exponent`、`padding`（PSS/OAEP/PKCS1v15/none） |
| ECDSA/ECDH 本地绑定方法 | `curve`、`digest` |
| `cryptography.kdf_hkdf` | `digest`、`length`、`salt_present`、`info_present` |
| `cryptography.cipher` / PyCryptodome `AES.new` | `algorithm`、`key_size`、`mode` |
| `cryptography` AESGCM / ChaCha20Poly1305 | 算法由符号确定；构造器记 `configuration`，不推断方向 |
| `cryptography` Ed25519 / X25519 密钥对象 | 算法由符号确定；生成/导入不等同于签名或交换 |
| OpenSSL EVP digest / sign / verify / MAC | `digest`；签名算法保持 `unknown` |
| OpenSSL EVP cipher / `PKCS5_PBKDF2_HMAC*` | `algorithm`、`key_size`、`mode`、`iterations`、`key_length`、`prf` |
| OpenSSL `EVP_PKEY_keygen*` / `EVP_MAC_*` | 不提取算法（由上下文决定）；`EVP_MAC_fetch` 的参数是算法名，不做库归属推断 |
| OpenSSL TLS 上下文 | `protocol`；算法记 `not_applicable` |
| Python 熵源 | `bytes_requested`（`secrets.token_urlsafe` 等有参调用）；算法记 `not_applicable` |
| `RSA_public_encrypt` / `RSA_private_decrypt` | `algorithm=rsa`、`padding` |
| GmSSL SM2 | `user_id`、`is_initiator` |
| GmSSL `sm3_pbkdf2` | `iterations`、`key_length`、`kdf=pbkdf2`、`prf=sm3` |

动态值不会被猜成字面量。例如 `RSA_public_encrypt(..., padding)` 中的变量会生成 `padding` 参数对象，`value=None`、`kind=name`、`unknown_reason` 写明「来自变量，静态分析不能确定值」，并把 `padding` 加入 `unknown_fields`。

---

## 6. 关键用途互斥矩阵

| 场景 | 正例规则 | 结果 | 明确不是 |
|---|---|---|---|
| RSA 私钥签名 | `...cryptography.rsa_sign` | `rsa` / `digital_signature` / `sign` / C3 | 不是验签、不是加密 |
| RSA 公钥验签 | `...cryptography.rsa_verify` | `rsa` / `signature_verification` / `verify` / C3 | 不是签名 |
| RSA 公钥加密 | `...cryptography.rsa_encrypt` | `rsa` / `public_key_encryption` / `encrypt` / C3 | 不是签名；PSS/OAEP 不混用 |
| RSA 私钥解密 | `...cryptography.rsa_decrypt` | `rsa` / `public_key_decryption` / `decrypt` / C3 | 不是签名 |
| ECDSA 构造 | `...cryptography.ecdsa` | `ec` / `digital_signature` / `operation=configuration` | 不猜 sign 还是 verify |
| PSS / OAEP 构造 | `...padding_pss` / `...padding_oaep` | `rsa` / 签名或加密族 / `configuration` | 不写成 sign/encrypt，不证明执行 |
| AESGCM / ChaCha20Poly1305 构造 | `...aesgcm` / `...chacha20poly1305` | `aes`/`chacha20` / `aead` / `configuration` | 不写成 encrypt/decrypt |
| Ed25519 / X25519 密钥对象 | `...ed25519_key` / `...x25519_key` | `ed25519`/`x25519` / 签名或交换族 / `configuration` | 生成密钥不等于签名/交换 |
| ECDSA 签名/验签 | `...ecdsa_sign` / `...ecdsa_verify` | `sign` / `verify` / C3 | 不是 ECDH |
| ECDH 构造与交换 | `...cryptography.ecdh` / `...ecdh_exchange` | `key_exchange` / C2 或 C3 | 不是 ECDSA |
| SM2 签名/验签 | `crypto.api.c.gmssl.sm2_sign` / `sm2_verify` | `digital_signature` / `signature_verification` | 不是加密 |
| SM2 加密/解密 | `sm2_encrypt` / `sm2_do_decrypt` | `public_key_encryption` / `public_key_decryption` | 不是签名 |
| SM2 密钥交换 | `sm2_do_ecdh`、`sm2_ecdh`、`sm2_key_exchange*` | `key_exchange` | 确认消息不算独立验签规则 |
| 通用 EVP 签名 | `crypto.api.c.openssl.digest_sign` | `usage=digital_signature`、`digest=sha256`、`algorithm=unknown` | 摘要参数不冒充签名算法 |

每条规则的正例、负例、边界断言在 `tests/integration/test_semantic_rules.py` 与 `tests/integration/test_rule_coverage.py` 中逐条执行。

---

## 7. `unknown` 与限制记录

以下情况会把字段加入 `unknown_fields`，并把 `review_status` 设为 `needs_review`：

- 规则本身写 `usage: unknown` 或 `algorithm: unknown`；
- 操作方向未定（如 `Cipher(...)`、`PKCS1v15`、`ECDSA(...)` 的 `usage`，但它们的 `operation` 仍是已判定的 `configuration`）；
- 文件解析失败（`source_parse`）；
- 规则声明了 C3 但检测器无法证明局部数据流时，`confidence_level` 降为 C2；语义 verdict 保留，不伪造 `unknown`。

参数缺失或来自变量时，`parameters` 中对应条目带 `unknown_reason`，并写入 `limitations`；它**不单独**把 `unknown_fields` 撑开，也不因此强制 `needs_review`。复核状态只看语义关键字段：`algorithm`、`usage`、`operation` 与 `source_parse`。这是为了避免“一个可选参数没写就整条命中变红”，参数级不确定仍完整展示。

相反，`algorithm: not_applicable` **不会**进入 `unknown_fields`：熵源/TLS 上下文确实没有算法可选，这是已判定事实，不是缺失。`operation: configuration` 本身也不会触发复核；如果 `usage` 仍未知（如 `PKCS1v15`），只有 `usage` 进入未知字段。

`Finding.limitations` 至少包含规则自带限制和固定句：

> 静态分析无法证明代码在运行时实际执行

此外还会追加解析降级原因和每个无法确定的参数原因。`semantic_basis` 记录判定依据，例如「规则 X 将精确符号 Y 定义为 algorithm/usage/operation」「接收者由已知 RSA 工厂绑定，方法参数确定 padding=pss」。UI 的语义命中表会展示这些信息。

---

## 8. 接口与持久化

SQLite 迁移 v3 为 `findings` 增加：

| 列 | 内容 |
|---|---|
| `operation` | 统一操作字符串 |
| `parameters` | `ExtractedParameter` 数组的 JSON |
| `semantic_basis` | 判定依据数组 JSON |
| `unknown_fields` | 未知字段数组 JSON |
| `evidence_types` | 证据类型数组 JSON |

同时新增 `(scan_id, operation)` 与 `(scan_id, review_status)` 索引。

`GET /api/scans/{scan_id}/findings` 返回完整语义字段；counts 额外给出 `by_operation` 与 `by_usage`。`GET /api/rules` 返回规则的 `operation_type` 与 `api_role`。Web UI 扫描详情新增「密码语义命中」表格，展示算法、用途、操作、参数、证据、状态、依据与限制。

---

## 9. 验收映射

| 任务书要求 | 落点 |
|---|---|
| 统一用途枚举 | `UsageType` + `OperationType`；`test_semantic_models.py` |
| 用途语义、参数、方向 | `semantic/evaluator.py`；`test_semantic_rules.py` 逐规则断言 |
| RSA / ECDSA / SM2 不混淆 | 6 个专项测试，见第 6 节 |
| 有限导入/变量/封装追踪 | `detection/python_detector.py` 的 `_BindingTable` 与伪符号 |
| C0–C4 + 三轴分离 | `core/enums.py`、`core/models.py`、模型测试 |
| `unknown`/`needs_review`、不臆测 | 第 7 节与 `test_unknown_semantics_force_review_without_downgrading_the_call` |
| UI 展示算法、用途、参数、证据、限制 | `apps/web/src/pages/ScanHistory.tsx`、前端测试 |
| 明示静态分析不能证明运行时 | 固定 `STATIC_RUNTIME_LIMITATION`，写入每条 finding |

完整测试与命令输出见 [`reports/v1.0-acceptance-report.md`](./reports/v1.0-acceptance-report.md)。

---

## 10. 本版仍有的边界

- 跨函数封装链、全局变量、函数参数接收者、类实例字段和返回值传播均不追踪；
- C/C++ 只对常量 `#if 0` / `#if 1` 求值；v1.2 起同文件函数式单层宏可证明展开、局部可证明函数指针可追踪（命中带 provenance），对象式别名/复杂宏/未赋值指针仍漏报；未知条件保持活跃可能带来额外命中；`#include` 只作为线索记录，不做链接期来源判断；
- Python 遮蔽模型按 AST 作用域与行号近似，不做控制流、类型推断或 `global`/`nonlocal` 语义；被遮蔽的名字一律不解析（保守漏报）；
- 不解析依赖清单、配置文件和证书内容；没有依赖图、资产去重、PQC/国密评估或迁移规划；
- 没有运行时追踪，因此没有 C4；
- 参数提取只覆盖上表列出的调用形态；其他写法返回 `unknown`，不扩展宽泛规则来「提高覆盖率」。
