# 同类密码检测算法对照、真实语料消融与通用性复核（2026-11-24）

> 复核范围：`fa61239`（上一轮：`auto` 指针/智能指针推断与 Python 接收者链）与 `dc86fc9`（第一轮：C++ `auto` 直接构造/花括号推断与同词法作用域接收者绑定）；第二轮 `548d787` 基线 → `d7b7609`（C++ 词法命名空间）、`3173abd`（Python 多级 fluent 链）、`692f9d2`（C++ `using Ns::Type;`）、`c381086`（Python 显式参数注解），文档同步 `10dbf64`。
> 本地对照基线：`fa61239`；第一轮检测改动提交：`dc86fc9`；第二轮基线：`548d787`。**只做本地提交，不 push、不建 tag/Release、不触发托管 workflow**。
> 性质：静态检测能力评测。finding 是调用点或类型引用线索，不是漏洞、风险或合规结论。

## 1. 结论

1. **C++ `auto` 初始化器类型推断：采纳，但只增加 C1 线索。** Botan `048552f9` 从 423 → **434** findings（114 confirmed 不变，309 → 320 candidate），新增 **11 条全部是真实类型引用**：6 条 `Botan::AutoSeeded_RNG`、3 条 `Botan::PK_Signer`、1 条 `Botan::PK_Verifier`、1 条 `Botan::TLS::Client`。位置为 **6 条 `src/examples/`、4 条 `src/lib/`、1 条 `src/tests/`**；全部 C1/candidate。删除 **0** 条，错误归属 **0** 条。新增项固定 C1/`TYPE_REFERENCE`，只证明“该类型在此声明/初始化”，不冒充执行调用，因此没有把 confirmed 数人为抬高。
2. **Python 接收者链追踪：采纳，但增益集中在两个库。** 7 个真实 Python 项目 533 → **546** findings（confirmed 530 → **543**，candidate 3 → 3）。新增 **13 条全部人工核验为真**：Paramiko 6 条 AES 解密器 `update`/`finalize`（C3，均在 `paramiko/` 源码实现），pyOpenSSL 5 条 `X509.sign` 与 2 条 `CertificateBuilder.sign`（C2，均在 `tests/`）。删除 **0** 条，跨项目误报增量 **0** 条，增量精度 **13/13 = 100%**；但 7 个项目中 5 个零变化。
3. **C++ `auto` 直接构造/花括号初始化：真实但边际。** 在上一轮 434 基础上，支持 `auto signer = Botan::PK_Signer(...)` 与 `auto signer = Botan::PK_Signer{...}`，Botan 434 → **445** findings（+11：7 `PK_Signer`、4 `PK_Verifier`），confirmed 114 不变，删除 **0**；**11 条全部位于 `src/tests/`**，仍为 C1/`TYPE_REFERENCE`。它扩大了类型线索召回，但没有增加 confirmed 证据。
4. **C++ 同词法作用域接收者类型绑定：本轮主要增益，但分布高度集中。** 只对同一词法作用域内可证明为唯一 crypto 类型的变量合成 `Type::method`，支持参数、局部声明、`auto` 初始化器与 range-for；lambda 可读取外层捕获，lambda 内局部不泄漏，重载按函数定义节点区分。Botan 445 → **602** findings（+157：77 `sign_message`、78 `verify_message`、2 `randomize`；confirmed 114 → **191**，candidate 331 → 411），删除 **0**。157 条逐行对照源码均为真实方法调用；其中 77 条 confirmed、80 条 candidate 因常规解析失败后的恢复解析被降级，不冒充 confirmed。位置为 **`src/tests/` 148、`src/examples/` 6、`src/cli/` 3、`src/lib/` 0，共 19 个文件**。
5. **真实有效，但不能外推为普遍能力。** 上述增益在本轮已测真实语料上可复现、0 删除；但 C++ 方法调用 148/157 落在 Botan 自身测试，直接构造 11/11 也全在测试，C++ 方法规则目前只有 Botan 包登记 3 条；Crypto++ 在第一轮扫描 35 → 35，因为语料没有可推断的 `auto`/智能指针形态，属于“没有机会”，不是“引擎无效”；第二轮 `using Ns::Type;` 声明解析后为 35 → 45（+10 C1 类型引用）。通用的是机制，不是当前规则覆盖和真实语料证据。详见 §5 与 §1.1。
6. **合成 benchmark 无回退。** development confirmed 110/118、candidate-inclusive 117/118、precision 1.0；heldout 55/60、60/60、precision 1.0；semantic 与 library attribution 均 1.0，与改动前逐项相同。该基准没有覆盖这些真实代码形态，因此本轮增益不体现在合成分数上，但不能据此声称合成召回提高。
7. **未采纳项有明确理由。** C++ `using X = ...` / `typedef` 别名展开在真实语料中命中面过小（Botan 全库 4 个 `using X = Botan::...`，无一指向现有规则类型），不实现；**`using Ns::Type;` 导入声明已单独采纳**（Crypto++ +10 C1）。Python `self.<attr>` 字段绑定在 7 个项目零增量，已回退；函数返回值注解/`cast`、`isinstance` 收窄在探针中未形成稳定真实增益，保留为未验证假设。完整 Java 切片/typestate 不跨语言照搬，只采纳“受限对象依赖链”原则；深度 include 闭包未做消融，不宣称无效。

## 1.1 第二轮：接收者与类型模型校准（2026-11-24）

在同一 9 个真实项目（Botan、Crypto++ + 7 个 Python 项目）上，以 `548d787` 为基线、四项分别复扫并按 SQLite 全量键对比，最终合并为 **1,183 → 1,207**：

| 项目 | 前 | 后 | 总增量 | confirmed | candidate |
|---|---:|---:|---:|---:|---:|
| Botan | 602 | 608 | +6 | +6 | 0 |
| Crypto++ | 35 | 45 | +10 | 0 | +10 |
| PyJWT | 47 | 52 | +5 | +5 | 0 |
| pyOpenSSL | 43 | 46 | +3 | +3 | 0 |
| 其余 5 个项目 | 456 | 456 | 0 | 0 | 0 |
| **合计** | **1,183** | **1,207** | **+24（+2.03%）** | **734 → 748（+14，+1.91%）** | **449 → 459（+10，+2.23%）** |

四项各自贡献：

1. **C++ 词法命名空间接收者**（`d7b7609`）：`_collect_receiver_types` 把当前节点所在 `namespace` 与 `using namespace` 一起参与解析；Botan +6 confirmed C2，全部在 `src/lib` 生产代码（`keypair/keypair.cpp` 62/67/74、`tls/tls_callbacks.cpp` 168/178、`x509/x509_obj.cpp` 160）；Crypto++ 0 增减。
2. **Python 多级 fluent 接收者链**（`3173abd`）：对任意 `ast.Attribute` 调用先解析 `node.func.value` 再拼 `target.attr`；7 项目 546 → 549，pyOpenSSL +3 confirmed C2（`tests/test_ssl.py` 241/257/281），其余 6 项目零变化；曾同时实现的 `self.<attr>` 字段绑定零增量，已回退。
3. **C++ `using Ns::Type;` 导入声明**（`692f9d2`）：短名映射到完全限定名，歧义不解析；Crypto++ 35 → 45，+10 C1 类型引用（`scrypt.cpp:92` 的 `PKCS5_PBKDF2_HMAC<SHA256>`、`donna_32/64.cpp` 的 `SHA512` 等），Botan 608 → 608；C1 不等于已执行操作。
4. **Python 显式参数注解**（`c381086`）：`key: RSAPrivateKey`（含 `Optional[...]` 单目标）作为类型证据；`Union` 多目标、重赋值后失配保持静默；PyJWT +5 confirmed C2（`jwt/algorithms.py` 683/688/761/914/926），其余 6 项目零变化；注解只到 C2，不升 C3。

质量口径：24 条新增全部人工核验为真实命中，**0 条新增误报、0 条旧命中删除**；**21/24 在生产源码，3/24 在 pyOpenSSL 测试**；confirmed 中 11/14 在生产源码。增幅集中：Crypto++ +28.6%、PyJWT +10.6%、pyOpenSSL +7.0%、Botan +1.0%；其余 5 个项目完全不变。因此这是“局部类型/接收者盲点”的真实增量，不是全局检出能力提升；C1 的 10 条不能计入 confirmed 操作覆盖。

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

### 3.4 C++ 同词法作用域接收者类型绑定（采纳，当前仅 Botan 方法规则）

问题：`Botan::PK_Signer signer(...); signer.sign_message(...)` 的裸方法名 `sign_message` 在规则表里没有符号，原逻辑只按字段名匹配，不能把接收者类型带进调用匹配；若直接给裸方法加规则，会把任意对象的同名方法误报。

实现（`_collect_receiver_types` + `_function_names`）：

- 收集 `declaration` / `parameter_declaration` / `for_range_loop`，只认同一词法作用域内、可解析到唯一 crypto 类型的变量；
- 声明只在“声明行 ≤ 调用行”时生效；内层同名变量优先，找不到再向函数/外层 lambda 捕获链回退；lambda 内局部不泄漏到外层；
- 同一作用域内变量被声明为两种 crypto 类型时写入空 sentinel 并阻断回退，不猜；非 crypto 的本地声明也写 sentinel，避免遮蔽外层同名接收者后误用外层类型；
- 重载按 `function_definition` 节点区分，不共享同名函数的变量类型；
- `field_expression` 的接收者是简单标识符且命中 `(作用域, 变量)` 映射时，先返回 `Type::method`，再返回裸 `method`；
- 未传映射或接收者未知时完全保持原行为，不给裸方法规则开口子；
- 不处理字段、跨函数、`this->`、未知参数、函数指针/容器元素，保持局部可证明。

新增 3 条规则：`pk_signer_sign`、`pk_verifier_verify`、`rng_randomize`，均为 C2/`AST_CALL`。正例夹具增加带类型参数的 `signer->sign_message` / `verifier->verify_message` / `rng->randomize`，边界夹具增加 `FakeSigner::sign_message` 负例。**这三条是目前唯一登记的方法伪符号规则，位于 Botan 包；其他 C++ 库没有同类规则，因此本报告不把“接收者绑定”写成“C++ 方法调用已普遍覆盖”。**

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

上一轮 `auto` `new`/`make_shared`/`make_unique` 新增 11 条：**6 条 `src/examples/`、4 条 `src/lib/`、1 条 `src/tests/`**（6 `AutoSeeded_RNG`、3 `PK_Signer`、1 `PK_Verifier`、1 `TLS::Client`），全部 C1/candidate，confirmed 不变。本轮直接构造/花括号新增 11 条逐条核对为真实类型引用，且**全部位于 `src/tests/`**：

| 符号 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer` | 7 | `src/tests/test_dilithium.cpp:77/163/930`、`test_pubkey.cpp:353`、`test_sphincsplus.cpp:130/144/166` |
| `Botan::PK_Verifier` | 4 | `src/tests/test_dilithium.cpp:86/168/934`、`test_pubkey.cpp:354` |

这些新增仍是 C1/`TYPE_REFERENCE`，不是执行调用。

接收者绑定新增 157 条逐条对照源码行核对为真实方法调用，位置如下：

| 位置 | 总数 | confirmed | candidate | 文件数 |
|---|---:|---:|---:|---:|
| `src/tests/` | 148 | 68 | 80 | 15 |
| `src/examples/` | 6 | 6 | 0 | 3 |
| `src/cli/` | 3 | 3 | 0 | 1 |
| `src/lib/` | 0 | 0 | 0 | 0 |
| **合计** | **157** | **77** | **80** | **19** |

| 规则 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer::sign_message` | 77 | `src/tests/test_tpm2.cpp:594`、`test_pk_sig_options.cpp:291`、`test_sphincsplus.cpp:131` |
| `Botan::PK_Verifier::verify_message` | 78 | `src/cli/perf_pk_sig.cpp:116`、`src/tests/test_concurrent_pk.cpp:110`、`test_pubkey.cpp:57/70/78` |
| `Botan::AutoSeeded_RNG::randomize` | 2 | `src/tests/test_rng_behavior.cpp:1409/1421` |

最终扫描 `scn_532fc4bd8a204c8a8aecf4b2` 的状态是 **partial**：1,651 个文件被分析、134 个文件解析失败。157 条中 77 条 confirmed、80 条 candidate；**80 条 candidate 全部是“常规解析失败 → 屏蔽条件编译指令后恢复解析”产生的 C1 线索**（其中 35 条同时记 `source_parse` 未知），不是规则失败。逐行核对只证明“这一行确实调用了该方法”；接收者类型由同词法作用域声明/参数/`auto` 初始化器/range-for 绑定，未做编译级独立验证。报告不把 candidate 写成 confirmed，也不把 C1 类型线索写成已执行操作。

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

**但位置集中**：13 条中 **6 条在 Paramiko 源码实现**（`paramiko/ed25519key.py`、`paramiko/pkey.py`，C3），**7 条在 pyOpenSSL 测试**（`tests/test_crypto.py`、`tests/test_ssl.py`，C2）；其余 5 个项目零新增。这个结果证明登记过的 `cryptography`/pyOpenSSL 形态可被解析，不证明一般 Python 项目的接收者链召回。

### 4.3 合成 benchmark

| split | 指标 | 改动前 | 改动后 |
|---|---|---:|---:|
| development | confirmed / candidate-inclusive | 110/118 (93.22%) / 117/118 (99.15%) | 相同 |
| development | confirmed precision | 1.0 | 1.0 |
| heldout | confirmed / candidate-inclusive | 55/60 (91.67%) / 60/60 (100%) | 相同 |
| heldout | confirmed precision | 1.0 | 1.0 |
| 两者 | semantic accuracy / library attribution | 1.0 / 1.0 | 1.0 / 1.0 |

合成语料没有 `auto`、fluent builder 或类型化接收者方法调用这些真实形态，因此分数中性；这是“无回退”证据，不是增益证据。增益只由 §4.1/§4.2 的真实语料承担。

## 5. 有效性与通用性复核

### 5.1 判定口径

本报告把两件事分开：

- **真实有效**：在固定的真实语料上，改动产生可复核的增量；增量是真实调用/类型引用而不是靠降级或放宽匹配堆出来的；删除为 0；合成分数无回退。
- **通用**：同一机制能在**未参与调参的库、项目或语言形态**上产生同类证据。只有“机制可移植”而没有跨库/跨项目实测，不算“覆盖通用”。

按这个口径，本轮结论是：**内部有效性成立，外部通用性证据不足**。

### 5.2 C++ 证据范围

| 改动 | 真实增量 | 位置分布 | 证据等级 | 判断 |
|---|---:|---|---|---|
| `auto` `new`/`make_shared`/`make_unique`（上一轮） | +11 | 6 examples / 4 lib / 1 test | 全部 C1/candidate | 真实类型线索；confirmed 不变 |
| `auto` 直接构造/花括号（本轮） | +11 | 11 tests | 全部 C1/candidate | 真实但边际；不提高 confirmed |
| 同词法作用域接收者绑定（本轮） | +157 | 148 tests / 6 examples / 3 cli / **0 lib** | 77 C2 confirmed + 80 C1 candidate | 本轮主要增益，但集中在 Botan 自身测试/示例/CLI |

接收者绑定的 157 条不是靠“裸方法名”扩出来的：规则符号是 `Botan::PK_Signer::sign_message` 这类 `Type::method`，只有接收者在同一词法作用域内被证明为唯一 crypto 类型时才合成；`FakeSigner::sign_message` 负例保持 0 命中。逐行审计 157 行，方法名与规则名不匹配数为 0，0 删除。

限制同样明确：

- **148/157 在 `src/tests/`，`src/lib/` 为 0**。它证明 Botan 自身测试里的 API 调用可被规则识别，不等于独立消费者项目或库实现代码已被覆盖。
- **80 条 candidate 不是“规则失败”**，而是常规解析失败后由恢复解析产生的 C1 线索；最终扫描本身是 `partial`（1,651 个文件分析、134 个解析失败）。它们不能计入 confirmed 精度。
- **方法伪符号目前只有 Botan 包的 3 条规则**（`pk_signer_sign`、`pk_verifier_verify`、`rng_randomize`）。其他 C++ 库没有 `Type::method` 规则；引擎能绑定接收者，不等于规则覆盖了那些库。

### 5.3 Python 证据范围

7 个真实项目合计 533 → 546（+13，confirmed +13，删除 0）；增量 13/13 人工核验为真。但分布是：

- **6 条在 Paramiko 源码实现**：`paramiko/ed25519key.py:134`、`paramiko/pkey.py:657/729-730`，多行 `Cipher(...).decryptor()` 后的 `update`/`finalize`，C3；
- **7 条在 pyOpenSSL 测试**：`tests/test_crypto.py` 的 5 条 `X509.sign` 与 2 条 `CertificateBuilder.sign`，C2；
- **5/7 项目零新增**：jwcrypto、PyJWT、PyNaCl、python-ecdsa、pynacl-consumer 均无变化。

接收者链依赖 `_FACTORY_TARGETS` / `_METHOD_TARGETS` 显式登记，不是任意工厂/任意 fluent 方法的通用推断。当前真实语料只在这两个库产生增益，不能写成“Python 接收者链普遍提升召回”。

### 5.4 Crypto++ 的零增量是“没有机会”，不是“引擎无效”

Crypto++ 基线 `scn_46f38031e9004ab683be0e32` 与当前 `scn_441a1c8947f749269bd67763` 都是 **35 findings / 0 confirmed / 35 candidate**，差异 **0 added / 0 removed**（23 `sha1_type`、6 `des_type`、5 `aes_type`、1 `sha256_type`）。

在 Crypto++ checkout 中，`auto x = CryptoPP::...`、`make_shared`、`make_unique` 的计数为 **0**；它没有本轮可推断的初始化器形态。反过来，Botan 中同类形态大量存在。因此 Crypto++ 的 35 → 35 只能说明“本语料没有触发机会”，不能说明 `auto`/接收者逻辑对 Crypto++ 无效，也不能说明它已覆盖 Crypto++。

### 5.5 通用性结论

| 维度 | 结论 | 依据 |
|---|---|---|
| 机制通用 | **是（有限）** | `auto` 推断与接收者绑定不绑定具体库；`Demo::Client` 单测证明任意已登记类型可走同一路径 |
| C++ 规则覆盖通用 | **否** | 方法伪符号只有 Botan 3 条；直接/花括号只在 Botan 找到真实形态 |
| Python 规则覆盖通用 | **否** | 显式登记表；7 个项目中只有 2 个产生增量，5 个零变化 |
| 外部有效性 | **弱** | 无独立 Botan 消费者项目；方法调用 0 条落在 `src/lib/`；Python 增量一半在测试 |
| 合成基准 | **中性** | 分数逐项不变，只能证明无回退 |
| 性能 | **未形成结论** | Botan 单次扫描约 5.37 s → 5.64 s（约 +5%），样本数为 1，含噪声，不作正式性能结论 |

因此对外应表述为：**“在已测真实语料上，C++ 接收者绑定为 Botan 的 3 类方法调用带来 157 条增量；`auto` 直接构造带来 11 条 C1 线索；Python 接收者链在 Paramiko/pyOpenSSL 上带来 13 条增量。”** 不应写成“C++/Python 方法调用检测普遍增强”。

### 5.6 后续验证优先级

1. **跨库方法规则**：为第二个 C++ 库补 1–2 条 `Type::method` 规则，验证接收者绑定不是 Botan 专用；否则文档必须保留“仅 Botan”限定。
2. **独立消费者语料**：找一个真实使用 Botan 的消费者项目（不是 Botan 自身测试/示例）复扫，观察 157 条形态是否复现。
3. **Python 第二组消费者**：选不使用 `cryptography`/pyOpenSSL 的项目，验证显式登记表是否仍只有 0 增量；不要把 13 条当作 Python 总体召回。
4. **结构绑定/字段接收者**：`auto [signer, verifier] = ...`、`this->`、类字段仍是已知盲区，不应在文档中写成已解决。

## 6. 正确性边界

- C++ 类型引用新增项固定 C1 candidate，只证明类型声明/初始化器，不证明对象构造成功、参数安全或执行路径。
- C++ 方法规则只在同一词法作用域内、可解析到唯一 crypto 类型且文件解析足够时给 confirmed；字段、跨函数、`this->`、未知参数、函数指针/容器元素仍不命中。candidate 是解析降级，不冒充 confirmed。
- Python 新增项只走显式登记的工厂与 self-returning 方法；任意工厂、`getattr`、跨函数传入的 builder、重赋值/遮蔽仍保持 unknown。
- `CertificateBuilder.sign` 规则为 C2/`AST_CALL`：构造器无参数，无法形成 `DATA_FLOW` 上下文，因此不冒充 C3；接收者链只是匹配前置条件。
- 7 个 Python 项目的 13 条新增是人工逐条核验的增量真阳性；Botan 的 157 条是本地逐行核对方法名、接收者类型由实现绑定，未做编译级独立验证；这不等于对全部 602 条 finding 做了整体精度标注，报告不据此给出项目级 precision。
- 合成 benchmark 分数不变，不能声称“合成召回提高”；真实语料也不能外推为所有密码项目的召回率。

## 7. 回归与证据

- 定向测试：`tests/unit/test_c_detector.py`、`tests/unit/test_python_detector.py`、`tests/integration/test_rule_coverage.py`、`tests/integration/test_cli.py` 共 **1,937 passed**。
- 新增 C++ 单测：`auto make_shared`、`auto new`、`auto` 直接构造、`auto` 花括号、任意工厂负例、类型化接收者命中、未知接收者不猜、range-for 接收者、lambda 捕获外层、lambda 局部遮蔽；Python 夹具增加多行 `Cipher(...).decryptor()` 与 builder fluent 链，边界夹具增加跨函数 builder 与 `FakeSigner::sign_message` 不命中。
- 全量 `pytest` **3,836 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy src`（87 files）、`scripts/check_docs_links.py --anchors` 均通过。规则注册表以 `cryptaloom rules list --json` 为准：**28 packs / 373 rules / 294 api_detection / 522 symbols**。
- 证据文件：
  - 第一轮：`build/botan-findings-before-auto.json`、`build/crypto-oss-botan-auto-20261124.json`、`build/botan-auto-direct-20261124.json`、`build/botan-receiver-final2-20261124.json`
  - 第二轮：`build/exp-namespace-before.json`、`build/exp-namespace-after.json`、`build/cpp-before-using.json`、`build/exp-using-after.json`、`build/python-self-after/`、`build/python-annotations-after/`
  - `build/cryptopp-after-receiver-20261124.json`（Crypto++ 35 → 35 对照）
  - `build/python-real-before.json`、`build/python-real-after.json`、`build/python-pyopenssl-after.json`
  - `build/bench-before.json`、`build/bench-after-receiver.json`、`build/bench-after-method-final.json`
  - `build/receiver-method-audit.tsv`（157 条方法调用的逐行审计）

## 8. 参考

- CryptoGuard：<https://arxiv.org/html/1806.06881v4>、<https://dl.acm.org/doi/pdf/10.1145/3319535.3345659>
- CogniCrypt：<https://eclipse.dev/cognicrypt/documentation/codeanalysis/>、<https://arxiv.org/html/1907.02558v1>
- CryptoPyt：<https://www.computer.org/csdl/proceedings-article/acsac/2024/208800b075/25bvaK3O9VK>
- CBOMkit：<https://pqca.org/blog/2026/pqca-cbomkit-architecture/>、<https://research.ibm.com/blog/quantum-safe-cbomkit>
- CRYPTBARA：<https://ssp.korea.ac.kr/assets/papers/ASE25.pdf>
- IBM Quantum Safe Explorer：<https://www.ibm.com/downloads/documents/ae-ar/137a1e22185bac92>
