# 同类密码检测算法对照与真实语料消融（2026-11-24）

> 基线 HEAD：`fa61239`（`feat(detection): infer auto types and follow Python receiver chains`）。
> 本轮工作区继续新增 C++ `auto` 直接构造/花括号初始化推断与同词法作用域接收者类型绑定；**只做本地提交，不 push、不建 tag/Release、不触发托管 workflow**。
> 性质：静态检测能力评测。finding 是调用点或类型引用线索，不是漏洞、风险或合规结论。

## 1. 结论

1. **C++ `auto` 初始化器类型推断：采纳。** Botan `048552f9` 从 423 → **434** findings（114 confirmed 不变，309 → 320 candidate），新增 **11 条全部是真实类型引用**：6 条 `Botan::AutoSeeded_RNG`、3 条 `Botan::PK_Signer`、1 条 `Botan::PK_Verifier`、1 条 `Botan::TLS::Client`。删除 **0** 条，错误归属 **0** 条。新增项固定 C1/`TYPE_REFERENCE`，只证明“该类型在此声明/初始化”，不冒充执行调用，因此没有把 confirmed 数人为抬高。
2. **Python 接收者链追踪：采纳。** 7 个真实 Python 项目 533 → **546** findings（confirmed 530 → **543**，candidate 3 → 3）。新增 **13 条全部人工核验为真**：Paramiko 6 条 AES 解密器 `update`/`finalize`（C3），pyOpenSSL 5 条 `X509.sign` 与 2 条 `CertificateBuilder.sign`（C2）。删除 **0** 条，跨项目误报增量 **0** 条，增量精度 **13/13 = 100%**。
3. **C++ `auto` 直接构造/花括号初始化：采纳。** 在上一轮 434 基础上，支持 `auto signer = Botan::PK_Signer(...)` 与 `auto signer = Botan::PK_Signer{...}`，Botan 434 → **445** findings（+11：7 `PK_Signer`、4 `PK_Verifier`），confirmed 114 不变，删除 **0**，新增仍为 C1/`TYPE_REFERENCE`。
4. **C++ 同函数接收者类型绑定：采纳。** 只对同一词法作用域内可证明为唯一 crypto 类型的变量合成 `Type::method`，支持参数、局部声明、`auto` 初始化器与 range-for；lambda 可读取外层捕获，lambda 内局部不泄漏，重载按函数定义节点区分。Botan 445 → **602** findings（+157：77 `sign_message`、78 `verify_message`、2 `randomize`；confirmed 114 → **191**，candidate 331 → 411），删除 **0**。新增 157 条逐条对照源码均为真实方法调用；其中 77 条 confirmed、80 条 candidate 因 Botan 头文件 partial 解析被降级，不冒充 confirmed。
5. **合成 benchmark 无回退。** development confirmed 110/118、candidate-inclusive 117/118、precision 1.0；heldout 55/60、60/60、precision 1.0；semantic 与 library attribution 均 1.0，与改动前逐项相同。该基准没有覆盖这些真实代码形态，因此本轮增益不体现在合成分数上，但不能据此声称合成召回提高。
6. **未采纳项有明确理由。** C++ `using`/`typedef` 别名展开在真实语料中命中面过小（Botan 全库 4 个 `using X = Botan::...`，无一指向现有规则类型），不实现；完整 Java 切片/typestate 不跨语言照搬，只采纳“受限对象依赖链”原则。深度 include 闭包未做消融，保留为未验证假设，不宣称无效。

## 2. 同类工具算法对照

| 工具/项目 | 语言与机制 | 可借鉴点 | 本轮处理 |
|---|---|---|---|
| [CryptoGuard](https://arxiv.org/html/1806.06881v4) | Java；flow/context/field-sensitive 前向/后向切片；用 refinement insights 剔除常量、记账值、状态指示器等伪影响 | 从操作点回溯对象/数据依赖，但用受限规则剔除无关值；官方报告误报降低 **76%–80%**，Apache 语料精度 **98.61%**（1,277/1,295） | 不移植 Java 切片；采纳“接收者/数据依赖必须可证明、无关值不猜”的精度约束。现有 C1/C2/C3 证据分层已承担该角色 |
| [CogniCrypt / CrySL](https://eclipse.dev/cognicrypt/documentation/codeanalysis/) | Java；CrySL 规则编码参数约束、typestate、required predicate；flow/context-sensitive 分析 | 对象生命周期与接收者状态，而非单点方法名；论文报告 typestate 精度 **92.6%**、召回 **86.2%** | 采纳“对象状态链”思想：Python fluent builder 的 self-returning 方法保持接收者绑定；不做完整 typestate |
| [CryptoPyt](https://www.computer.org/csdl/proceedings-article/acsac/2024/208800b075/25bvaK3O9VK) | Python；PCAST 重写 AST 处理动态特性；精确 taint analysis、17 条规则、五类 taint detector；函数内/跨函数分析 | 明确处理 receiver object resolution 与 context-dependent code；PyCryptoBench F1 **0.80**，PCAMD 召回 **99.08%** | 采纳受限接收者链：只跟随显式登记的工厂与 self-returning 方法，未知接收者保持 unknown |
| [CBOMkit / sonar-cryptography](https://pqca.org/blog/2026/pqca-cbomkit-architecture/) | Java/Python/Go；SonarQube typed AST + **resolved symbols**；规则匹配后构造嵌套 `DetectionStore`，再映射到算法/密钥/协议语义模型 | 符号解析、嵌套检测、语义模型；不支持 C/C++ | 不照搬语言插件；采纳“声明类型缺失时从初始化器恢复类型”的解析思路，用于 C++ `auto`。现有“符号 → 语义”映射方向与其一致 |
| [CRYPTBARA](https://ssp.korea.ac.kr/assets/papers/ASE25.pdf) | Python；静态依赖分析 + LLM；显式提取 receiver object resolution 与参数流 | 上下文依赖代码需要接收者解析；两个基准 F1 **95.43% / 84%** | 作为 CryptoPyt 的旁证，不引入 LLM；只复用其“接收者解析”问题定义 |
| [IBM Quantum Safe Explorer](https://www.ibm.com/downloads/documents/ae-ar/137a1e22185bac92) | 多语言；API discovery + parameter tracing，支持 C/C++ 的 Crypto++/OpenSSL/Nettle 等 | 从 `doFinal` 回溯 `init`/`getInstance` 的参数追踪；C/C++ 也做参数证据 | 现有 C3 局部数据流已覆盖同类意图；本轮不新增参数追踪器 |

**选型原则**：优先补“真实语料中已发生、现有逻辑明确漏掉、可由局部证据证明”的缺口；不为了对齐论文而引入跨语言重实现，也不把“看起来更强”的全局分析直接塞进轻量规则引擎。

## 3. 候选、实现与取舍

### 3.1 C++ `auto` 初始化器类型推断（采纳）

问题：`auto rng = std::make_shared<Botan::AutoSeeded_RNG>()`、`auto* p = new Botan::TLS::Server(...)` 的类型只出现在初始化器，`declaration.type` 文本只有 `auto`，原 `_collect_type_hits` 提取不到。

实现（`src/cryptaloom/detection/c_detector.py`）：

- 仅处理 `declaration` 且类型文本含 `auto`；
- `auto* p = new T(...)` 从 `new_expression.type` 提取；
- `auto x = std::make_shared<T>()` / `std::make_unique<T>()` 只接受 `std::` 限定、`template_function` 名为 `make_shared`/`make_unique` 的第一个 `type_descriptor`；
- 任意工厂 `make<T>()` 不推断，避免把模板实参误当返回值；
- 结果并入原有 `_type_names` 路径，继续走命名空间解析、include/库归属与 C1/candidate 策略。

边界：不处理 `static_cast<T*>`、函数返回 `auto`、`decltype(auto)`、类型别名；这些没有“初始化器即类型”的直接证据。

### 3.2 Python 接收者链追踪（采纳）

问题：`Cipher(\n ...\n).decryptor()` 与 `CertificateBuilder().subject_name(...).sign(...)` 的接收者不是 `Name`，原逻辑只识别单层内联工厂调用，多行链或 fluent builder 会漏。

实现（`src/cryptaloom/detection/python_detector.py`）：

- `_resolve_expr_target(node, ...)`：
  - `Name` → 已有作用域绑定；
  - `Call` → 先查 `_FACTORY_TARGETS`，再递归解析 `func.value` 并用 `_METHOD_TARGETS` 追踪；
  - 只跟随显式登记的工厂/方法，深度上限 12；未知接收者返回 unknown，不按变量名或方法名猜。
- `_collect_bindings` 的接收者处理改为统一走上述解析，不再被 `qualified is not None` 卡住；fluent builder 的 self-returning 方法保持同一 target。
- `_FACTORY_TARGETS` 新增 `cryptography.x509.CertificateBuilder`、`OpenSSL.crypto.X509`；`_METHOD_TARGETS` 新增 builder 的 `subject_name`/`issuer_name`/`public_key`/`serial_number`/`not_valid_before`/`not_valid_after`/`add_extension` 与 `sign`，以及 `pyopenssl.x509.sign`。
- 规则：`cryptography` 新增 `certificate_builder_sign`（`crypto.x509.certificate_builder.sign`，C2，`AST_CALL`，`digital_signature`）；`pyopenssl.sign` 增加第二符号 `crypto.pyopenssl.x509.sign`，保持 C2/`AST_CALL`。
- `CertificateSigningRequestBuilder` 的预留映射已移除：没有对应规则，不在报告中宣称 CSR 覆盖。

### 3.3 C++ `auto` 直接构造/花括号初始化（采纳）

问题：真实 Botan 代码存在 `auto signer = Botan::PK_Signer(key, rng, opts);` 与 `auto client = Botan::TLS::Client{};`，上一轮只覆盖 `new` / `make_shared` / `make_unique`，这两类初始化器的类型仍只写在表达式里。

实现（`_auto_initializer_type_names`）：

- `auto x = T(...)`：直接构造调用，函数名就是类型名；
- `auto x = T{...}`：取 `compound_literal_expression` 的第一个类型子节点；
- 保留原有 `new T(...)` / `std::make_shared<T>()` / `std::make_unique<T>()`；
- 任意模板工厂、`std::` 以外的泛型工厂、模板函数实参仍不推断；
- 提取出的名字仍交给 `_collect_type_hits` 的规则符号表过滤，因此 `std::string`、普通函数返回类型不会误命中。

### 3.4 C++ 同词法作用域接收者类型绑定（采纳）

问题：`Botan::PK_Signer signer(...); signer.sign_message(...)` 的裸方法名 `sign_message` 在规则表里没有符号，原逻辑只按字段名匹配，不能把接收者类型带进调用匹配；若直接给裸方法加规则，会把任意对象的同名方法误报。

实现（`_collect_receiver_types` + `_function_names`）：

- 收集 `declaration` / `parameter_declaration` / `for_range_loop`，只认同一词法作用域内、可解析到唯一 crypto 类型的变量；
- 声明只在“声明行 ≤ 调用行”时生效；内层同名变量优先，找不到再向函数/外层 lambda 捕获链回退；lambda 内局部不泄漏到外层；
- 同一作用域内变量被声明为两种 crypto 类型时写入空 sentinel 并阻断回退，不猜；非 crypto 的本地声明也写 sentinel，避免遮蔽外层同名接收者后误用外层类型；
- 重载按 `function_definition` 节点区分，不共享同名函数的变量类型；
- `field_expression` 的接收者是简单标识符且命中 `(作用域, 变量)` 映射时，先返回 `Type::method`，再返回裸 `method`；
- 未传映射或接收者未知时完全保持原行为，不给裸方法规则开口子；
- 不处理字段、跨函数、`this->`、未知参数、函数指针/容器元素，保持局部可证明。

新增 3 条规则：`pk_signer_sign`、`pk_verifier_verify`、`rng_randomize`，均为 C2/`AST_CALL`。正例夹具增加带类型参数的 `signer->sign_message` / `verifier->verify_message` / `rng->randomize`，边界夹具增加 `FakeSigner::sign_message` 负例。

### 3.5 评估后未采纳

| 候选 | 证据 | 决定 |
|---|---|---|
| C++ `using`/`typedef` 别名展开 | Botan 全库仅 4 个 `using X = Botan::...`，无一指向现有规则类型；Crypto++ 仅有少量 typedef 指向 SHA/AES 等已在调用点可见的类型 | 不实现；预期真实增益极低，且会增加别名解析复杂度 |
| 完整 Java 切片 / typestate 移植 | 语言与中间表示不同；需要 Soot/Jimple 级调用图与字段敏感分析 | 不移植；只采纳“受限对象依赖链”原则 |
| 深度 local include 闭包 | 现有 `_transitive_crypto_headers` 已做单跳 local 头闭包；更深层未做同语料消融 | 未验证，不采纳；不宣称其无效 |
| LLM 语义复核 | CRYPTBARA 等使用 LLM 提升复杂语义，但引入模型依赖、成本与不可复现性 | 本轮不引入；保持确定性静态分析 |

## 4. 真实语料消融

### 4.1 C++：Botan `048552f9`

同一 checkout、同一 CLI、独立 data dir，按阶段只改变类型推断/接收者绑定逻辑。

| 阶段 | findings | confirmed | candidate | 变化 |
|---|---:|---:|---:|---:|
| 改动前 | 423 | 114 | 309 | — |
| `auto` `new`/`make_shared`/`make_unique` | 434 | 114 | 320 | +11 |
| 增加 `auto` 直接构造/花括号 | 445 | 114 | 331 | +11 |
| 增加同词法作用域接收者类型绑定 | 602 | 191 | 411 | +157 |

直接构造/花括号新增 11 条逐条核对为真实类型引用：

| 符号 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer` | 7 | `src/tests/test_dilithium.cpp:77/163/930`、`test_pubkey.cpp:353`、`test_sphincsplus.cpp:130/144/166` |
| `Botan::PK_Verifier` | 4 | `src/tests/test_dilithium.cpp:86/168/934`、`test_pubkey.cpp:354` |

这些新增仍是 C1/`TYPE_REFERENCE`，不是执行调用。

接收者绑定新增 157 条逐条对照源码行核对为真实方法调用：

| 规则 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer::sign_message` | 77 | `src/tests/test_tpm2.cpp:594`、`test_pk_sig_options.cpp:291`、`test_sphincsplus.cpp:131` |
| `Botan::PK_Verifier::verify_message` | 78 | `src/cli/perf_pk_sig.cpp:116`、`src/tests/test_concurrent_pk.cpp:110`、`test_pubkey.cpp:57/70/78` |
| `Botan::AutoSeeded_RNG::randomize` | 2 | `src/tests/test_rng_behavior.cpp:1409/1421` |

157 条中 77 条 confirmed、80 条 candidate；candidate 全部落在 Botan 头文件 partial 解析的文件里，属于解析降级，不是规则失败。逐条核对只证明“这一行确实调用了该方法”，接收者类型由同词法作用域声明/参数/`auto` 初始化器/range-for 证明；报告不把 candidate 写成 confirmed，也不把 C1 类型线索写成已执行操作。

### 4.2 Python：7 个真实项目

同一源码树、同一 CLI、独立 data dir；改动只涉及接收者链与新规则/符号。

| 项目 | 改动前 | 改动后 | 变化 | 说明 |
|---|---:|---:|---:|---|
| jwcrypto | 101 | 101 | 0 | 无回退 |
| paramiko | 57 | 63 | +6 | 6 条 AES 解密 `update`/`finalize`，C3 |
| PyJWT | 47 | 47 | 0 | 无回退 |
| PyNaCl | 250 | 250 | 0 | 3 条 candidate 保持 |
| pyOpenSSL | 36 | 43 | +7 | 5 条 `X509.sign` + 2 条 `CertificateBuilder.sign`，C2 |
| python-ecdsa | 33 | 33 | 0 | 无回退 |
| pynacl-consumer | 9 | 9 | 0 | 无回退 |
| **合计** | **533** | **546** | **+13** | confirmed 530 → 543；candidate 3 → 3 |

新增 13 条全部人工对照源码确认真实调用：

- Paramiko `paramiko/ed25519key.py:134`：`Cipher(...).decryptor()` 多行链，随后 `decryptor.update` + `finalize`；
- Paramiko `paramiko/pkey.py:657`、`729-730`：同类 AES 解密链；
- pyOpenSSL `tests/test_crypto.py:1389/1402/1413/1426/1892`：`crypto.X509().sign`；
- pyOpenSSL `tests/test_crypto.py:1694`、`tests/test_ssl.py:560`：`CertificateBuilder` fluent 链后的 `.sign`。

删除 0 条；7 个项目中 5 个 0 新增、0 删除，说明接收者链没有跨项目扩散噪声。

### 4.3 合成 benchmark

| split | 指标 | 改动前 | 改动后 |
|---|---|---:|---:|
| development | confirmed / candidate-inclusive | 110/118 (93.22%) / 117/118 (99.15%) | 相同 |
| development | confirmed precision | 1.0 | 1.0 |
| heldout | confirmed / candidate-inclusive | 55/60 (91.67%) / 60/60 (100%) | 相同 |
| heldout | confirmed precision | 1.0 | 1.0 |
| 两者 | semantic accuracy / library attribution | 1.0 / 1.0 | 1.0 / 1.0 |

合成语料没有 `auto`、fluent builder 或类型化接收者方法调用这些真实形态，因此分数中性；这是“无回退”证据，不是增益证据。增益只由 §4.1/§4.2 的真实语料承担。

## 5. 正确性边界

- C++ 类型引用新增项固定 C1 candidate，只证明类型声明/初始化器，不证明对象构造成功、参数安全或执行路径。
- C++ 方法规则只在同一词法作用域内、可解析到唯一 crypto 类型且文件解析足够时给 confirmed；字段、跨函数、`this->`、未知参数、函数指针/容器元素仍不命中。candidate 是解析降级，不冒充 confirmed。
- Python 新增项只走显式登记的工厂与 self-returning 方法；任意工厂、`getattr`、跨函数传入的 builder、重赋值/遮蔽仍保持 unknown。
- `CertificateBuilder.sign` 规则为 C2/`AST_CALL`：构造器无参数，无法形成 `DATA_FLOW` 上下文，因此不冒充 C3；接收者链只是匹配前置条件。
- 7 个 Python 项目的 13 条新增是人工逐条核验的增量真阳性；Botan 的 157 条是本地全量逐行核对方法名与接收者声明，但不等于对全部 602 条 finding 做了整体精度标注，报告不据此给出项目级 precision。
- 合成 benchmark 分数不变，不能声称“合成召回提高”；真实语料也不能外推为所有密码项目的召回率。

## 6. 回归与证据

- 定向测试：`tests/unit/test_c_detector.py`、`tests/unit/test_python_detector.py`、`tests/integration/test_rule_coverage.py`、`tests/integration/test_cli.py` 共 **1,897 passed**。
- 新增 C++ 单测：`auto make_shared`、`auto new`、`auto` 直接构造、`auto` 花括号、任意工厂负例、类型化接收者命中、未知接收者不猜、range-for 接收者、lambda 捕获外层、lambda 局部遮蔽；Python 夹具增加多行 `Cipher(...).decryptor()` 与 builder fluent 链，边界夹具增加跨函数 builder 与 `FakeSigner::sign_message` 不命中。
- 全量 `pytest` **3,828 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy src`（87 files）、`scripts/check_docs_links.py`（83 docs / 321 relative links / 0 broken）均通过。规则注册表以 `cryptaloom rules list --json` 为准：**28 packs / 373 rules / 294 api_detection / 522 symbols**。
- 证据文件：
  - `build/botan-findings-before-auto.json`、`build/crypto-oss-botan-auto-20261124.json`、`build/botan-auto-direct-20261124.json`、`build/botan-receiver-final2-20261124.json`
  - `build/python-real-before.json`、`build/python-real-after.json`、`build/python-pyopenssl-after.json`
  - `build/bench-before.json`、`build/bench-after-receiver.json`、`build/bench-after-method-final.json`
  - `build/receiver-method-audit.tsv`（157 条方法调用的逐行审计）

## 7. 参考

- CryptoGuard：<https://arxiv.org/html/1806.06881v4>、<https://dl.acm.org/doi/pdf/10.1145/3319535.3345659>
- CogniCrypt：<https://eclipse.dev/cognicrypt/documentation/codeanalysis/>、<https://arxiv.org/html/1907.02558v1>
- CryptoPyt：<https://www.computer.org/csdl/proceedings-article/acsac/2024/208800b075/25bvaK3O9VK>
- CBOMkit：<https://pqca.org/blog/2026/pqca-cbomkit-architecture/>、<https://research.ibm.com/blog/quantum-safe-cbomkit>
- CRYPTBARA：<https://ssp.korea.ac.kr/assets/papers/ASE25.pdf>
- IBM Quantum Safe Explorer：<https://www.ibm.com/downloads/documents/ae-ar/137a1e22185bac92>
