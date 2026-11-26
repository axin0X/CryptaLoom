# 检测边界与结论规范

| 项目 | 内容 |
|---|---|
| 状态 | P0 冻结；§1–§9 自 v0.1 起生效，§10 自 v0.2 起生效，§11 自 v0.3 起由语义层与测试强制，§12 自 v0.4 起由图校验/测试强制，§13 自 v0.5 起由资产/报告测试强制，§14 自 v0.7 起由 Guomi 评估测试强制；附录 A 汇总 v0.3–v0.5 语义契约（原独立语义文档已并入） |
| 上游依据 | `docs/archive/PROJECT_PLAN_V1.md` §5、§9、§11、§12 v0.3–v0.5、§A.2 |
| 代码映射 | `core/enums.py`（`ConfidenceLevel`、`FindingStatus`、`ReviewStatus`、`EvidenceType`、`UsageType`、`OperationType`、`ArgumentKind`、`GraphNodeKind`、`GraphRelation`）、`core/models.py` 校验器、`detection/engine.py` 置信度策略、`detection/{python,c}_detector.py`、`semantic/evaluator.py`、`inventory/`、`services/reports.py` |
| 配套文档 | `rules-coverage.md`（规则清单与夹具矩阵）、`rules-authoring.md`（规则写作契约）、`architecture/overview.md`（图与分层）、`reports/v1.0-acceptance-report.md`（资产/报告验收） |

这份文档规定 CryptaLoom **可以说什麼、不可以说什么**。任何实现、报告、UI 文案、提交说明都受其约束。

---

## 1. 为什么需要这份文档

静态分析能看到的是「代码里写了什么」，而不是「运行时真的用了什么」。配置文件出现某算法，不代表握手会协商到它；二进制里存在某实现，不代表应用调用了它；依赖清单里有某密码库，不代表代码在用它。

因此每一个结论都必须回答三个问题：

1. 依据是什么类型的证据？
2. 覆盖了什么范围？
3. 没有证明什么？

答不出任一项，就必须降级为 `unknown` / `candidate` / `needs_review`。

---

## 2. 事实层次（`finding_status`）

| 状态 | 允许声称 | 不允许声称 |
|---|---|---|
| `candidate` | 「存在线索，尚未确认」 | 「代码调用了该 API」 |
| `confirmed_static` | 「在指定位置识别到可信的 API 调用」 | 「该路径在运行时被执行」 |
| `configured` | 「配置中显式声明/启用了该算法或协议」 | 「实际连接协商到了该算法」 |
| `runtime_observed` | 「在记录的运行场景中观察到该行为」 | 「所有场景都会如此」 |
| `test_validated` | 「在记录的环境与用例下通过验证」 | 「生产环境已验证」「系统整体安全」 |
| `unknown` | 「当前工具无法可靠判断」 | 任何具体算法/用途断言 |
| `suppressed` | 「已按流程隐藏该发现」 | 「该发现不存在」 |

---

## 3. 证据类型与可支撑强度

| 证据类型 | 典型来源 | 可支撑上限 | 说明 |
|---|---|---|---|
| `SOURCE_TEXT` | 源码文本、注释、字符串 | C1 | 只能作为线索，永不单独确认调用 |
| `IMPORT_REFERENCE` | import / using / 链接库名 | C1 | 证明「引用了」，不证明「调用了」 |
| `DEPENDENCY_MANIFEST` | requirements / package.json / CMake | C1（依赖类） | 证明依赖存在，不证明使用 |
| `AST_CALL` | 语法树调用表达式 | C2–C3 | 可确认调用点；用途需语义分析 |
| `TYPE_REFERENCE` | 语法树中的类型声明/构造 | C1 | 证明类型使用，不证明方法已执行 |
| `BYTECODE_CALL` | JAR class 字节码中的调用指令 | C1（固定 candidate） | 证明字节码存在调用，不证明运行时执行；当前不建图 |
| `CALL_GRAPH` | 跨函数调用链 | C3 | 需说明链路完整性 |
| `DATA_FLOW` | 参数流向（如算法参数来自配置） | C3 | 需说明追踪深度限制 |
| `CONFIGURATION` | YAML/JSON/nginx/openssl.cnf | C1–C3 | 配置声明强于文本，弱于运行 |
| `CERTIFICATE` | X.509 解析结果 | C2–C3 | 证书算法 ≠ 协议实际使用 |
| `BINARY_SYMBOL` | 符号/字符串/特征 | C1–C2 | 只能证明「能力存在」 |
| `NETWORK_PROBE` | 用户授权的主动探测 | C3–C4 | 仅限探测的端点与时刻 |
| `RUNTIME_TRACE` | 运行时追踪 | C3–C4 | 仅限追踪的场景 |
| `TEST_RESULT` | 单元/互操作测试 | C4 | 仅限用例与环境下 |
| `MANUAL_REVIEW` | 人工复核结论 | 不定 | 必须记录复核人与依据 |

规则若要声明 `confidence_requirement: C2`，其 `evidence_requirements` 必须包含能支撑 C2 的类型（通常是 `AST_CALL`）。v0.2 起在规则加载时校验。v0.3 起，声明 C3 还必须包含 `DATA_FLOW` 或 `CALL_GRAPH`，且由检测器实际证明；仅有规则声明不能升档。

---

## 4. 置信度定义

| 级别 | 名称 | 判定条件 | 示例 |
|---|---|---|---|
| C0 | 候选 | 仅弱线索（文本、注释、文件名） | 注释里出现 `RSA` |
| C1 | 符号关联 | 识别到 import / 符号 / 依赖引用 | `from cryptography.hazmat... import rsa` |
| C2 | API 调用 | AST 中识别到可信 API 调用并有上下文 | `rsa.generate_private_key(...)` |
| C3 | 语义关联 | 调用链、参数流或配置共同支持用途判断 | 追踪到签名函数并使用 RSA-2048 参数 |
| C4 | 场景观测/验证 | 有运行时观测或测试验证证据 | 握手抓包显示协商 TLS_AES_128_GCM_SHA256 |

补充规则：

- 置信度只描述**证据强度**，与算法强度、风险、合规状态无关；
- C4 **不得**被解释为「全系统已证明使用」；
- 缺少证据时宁可给低级别，不得为了「看起来完整」而升档；
- 同一资产可有多个证据，按最强者定级，但所有证据都要保留可追溯。

---

## 5. 禁止的推理

| 禁止 | 原因 |
|---|---|
| 「文件里出现 `RSA` 字样 → 使用 RSA」 | 注释/字符串/变量名不是调用 |
| 「依赖了 `openssl` → 使用了 RSA」 | 依赖存在不等于调用，更不指向具体算法 |
| 「二进制含 SM4 符号 → 应用在用 SM4」 | 只能是能力探测 |
| 「配置写了 `TLSv1.3` → 实际握手用 TLS 1.3」 | 配置是声明，不是观测 |
| 「发现 SM2/SM3/SM4 → 已满足国密合规」 | 合规需评估与认证，不是扫描结论 |
| 「未发现某算法 → 该算法不存在」 | 扫描范围有限，未覆盖不等于不存在 |
| 「发现传统公钥算法 → 系统当前可被攻破」 | 需要威胁模型、用途、数据寿命等上下文 |
| 「PQC + 国密同时启用 → 安全混合方案」 | 混合方案需要协议依据与验证记录 |
| 「测试通过 → 全系统安全」 | 测试仅覆盖记录的环境与用例 |

---

## 6. 覆盖范围披露（强制）

任何报告、UI 页面、CI 输出都必须附上：

1. 实际扫描路径与排除项；
2. 支持的语言与分析器版本；
3. 文件数量、是否因限制被截断（`scope.truncated`）；
4. 解析失败的文件清单；
5. 未覆盖能力（二进制、运行时、网络探测等是否启用）；
6. 规则包版本与规则数量；
7. 扫描时间与扫描器版本。

缺少这些信息时，「未发现」会被误读为「不存在」，这是本项目最严重的一类误导。

---

## 7. 用语规范

| 场景 | ✅ 推荐 | ❌ 禁止 |
|---|---|---|
| 识别到调用 | 「在 `src/auth/sign.py:42` 识别到签名 API 调用（C2）」 | 「系统使用 RSA 签名」 |
| 仅文本线索 | 「文件中出现 `SM4` 字符串（C0 候选）」 | 「发现 SM4 加密」 |
| 配置证据 | 「配置声明启用 TLS 1.3（C2）」 | 「流量已使用 TLS 1.3」 |
| 依赖证据 | 「依赖 `openssl 3.0`（依赖存在，未确认调用）」 | 「使用 OpenSSL 实现」 |
| 评估结论 | 「RSA 签名用途存在 PQC 迁移候选，需人工确认协议兼容性」 | 「必须迁移到 ML-DSA」 |
| 验证结论 | 「在 Windows 11 / OpenSSL 3.2 下签名互操作测试通过」 | 「迁移已完成且安全」 |
| 合规 | 「未发现国密算法使用」 | 「不满足国密要求」 |

---

## 8. 产品能力边界

CryptaLoom 是辅助发现、分析与验证的工程工具。它：

- 不是官方认证工具，不出具国密合规结论；
- 不替代商用密码应用安全性评估、渗透测试、代码审计或正式合规审查；
- 不承诺对所有语言、密码库与协议 100% 覆盖；
- 不承诺在缺乏基准测试时给出固定速度或准确率数字。

如引用准确率/召回率，必须同时公开测试集定义、样本数量、版本与已知边界（PROJECT_PLAN §13.2）。

---

## 9. 实现检查清单（每个功能合并前）

- [ ] 新结论是否写明证据类型与来源位置？
- [ ] 是否声明了 `scope`（扫描范围/测试场景/端点）？
- [ ] 是否写了 `limitations`（该结论不能证明什么）？
- [ ] `confidence_level` 与 `finding_status` 组合是否合法（模型会强制）？
- [ ] 无法判断时是否输出 `unknown` 而不是默认值？
- [ ] 报告/UI 是否披露未覆盖范围？
- [ ] 是否避免了「发现即风险」「测试即安全」的措辞？

---

## 10. v0.2 静态检测器的已知边界（v0.3 在 §11 扩展）

本节记录**已实现检测器的真实误报与漏报**，每一条都有对应夹具与断言。原则：边界可以被接受，但不可以被隐藏。任何一条数字变化都必须更新 `tests/integration/test_rule_coverage.py` 中的登记值。

### 10.1 漏报（存在调用但不会报告）

| 类别 | 具体现象 | 成因 | 固定方式 |
|---|---|---|---|
| 宏别名（剩余） | 对象式 `#define SIGN sm2_sign`、字符串化/拼接宏体、多层展开、跨文件宏 | v1.2 已展开同文件函数式单层宏（宏体为单个已知符号调用、无 `#`/`##`）；其余仍不可证明 | `c/openssl_macro_negative.c`、`c/gmssl_boundary.c` |
| 函数指针（剩余） | 参数指针、文件作用域未赋值指针、重赋值后的间接调用 | v1.2 已追踪同函数内由已知符号赋值的局部指针（命中保留书写被调名，目标写入 provenance）；其余静默 | `c/openssl_macro_boundary.c` |
| 同名但不同函数 | `sm2_sign_local(...)` 不匹配 `sm2_sign` | 符号级精确匹配（这是特性，不是缺陷） | 同上 |
| 接收者方法（剩余） | `private_key.sign(...)` 接收者无法证明时 | 接收者类型未知；若按裸名 `sign` 建规则会在任何项目里匹配所有对象。v1.2 起可证明绑定/内联构造接收者以伪符号命中（C3）；2026-11-24 增加多级 fluent 接收者链与**显式参数类型注解**（`key: RSAPrivateKey`，含 `Optional[...]` 单目标），未注解函数参数、类字段、跨函数返回值、重赋值/遮蔽与未知接收者仍静默；注解/链式证明只给 C2，不升 C3 | `python/cryptography_boundary.py`、`python/cryptography_v13_boundary.py` |
| C++ 方法接收者（剩余） | `auto [s,v] = ...; s.sign_message(...)`、`this->signer.sign_message(...)`、类字段/跨函数接收者，以及未登记 `Type::method` 的库 | 只绑定同一词法作用域内简单标识符、唯一可证明的 crypto 类型；候选命名空间包括 `using namespace` 与当前节点所在 `namespace`，单类型 `using Ns::Type;` 映射为完全限定名（目标须在规则索引、歧义不解析）；结构化绑定、字段、`this->`、跨函数、未知参数及 `using X = ...` / `typedef` 别名仍不绑定。当前仅 Botan 包登记 3 条方法伪符号规则，其他 C++ 库没有 | `cpp/botan_positive.cpp`、`cpp/botan_boundary.cpp`、`test_c_detector.py` |
| 未导入的名字 | `padding.PSS()` 在 `padding` 未导入时 | 不假设未绑定的名字属于某个库 | `python/cryptography_boundary.py`、`test_python_detector.py::test_unimported_name_is_not_assumed_to_be_a_library` |
| 动态取属性（降级而非静默） | `getattr(hashlib, name)(...)` | v1.2 起以 `crypto.hashlib.dynamic` 伪符号记录为 C1 候选，`algorithm=unknown`、`needs_review`；不猜测具体摘要 | `python/stdlib_v12_boundary.py`、`test_v12_quality_hardening.py::TestEngineSemantics::test_dynamic_dispatch_is_candidate_c1` |
| 语法错误的文件 | 只能给出 C0/`SOURCE_TEXT` 候选，且命中可能不全 | `ast` 无法解析，降级为标识符记号 | `python/stdlib_syntax_error.py` |
| 其他语言 | Go/Rust/JS/TS 不解析；Java 已支持源码 JCA/BC 与 JAR 常见字节码，但不等同于完整 Java 语义 | 无解析器/无规则 | `test_detection_engine.py::test_languages_without_rules_are_skipped` |
| Java 动态算法/Provider | `Signature.getInstance(name)`、动态 Provider 不确认具体算法/Provider | 参数不是常量或无法证明 | `java/jca/JcaBoundary.java`、`java/provider/ProviderBoundary.java` |
| Java 自定义同名类 | 项目自己的 `Signature`/`Cipher` 没有 `java.*`/`javax.*`/`org.bouncycastle.*` import 或 FQN 时不按库规则命中 | 归属不可证明 | `java/jca/JcaNegative.java`、`test_java_detector.py` |
| Java 反射/动态代理 | `Method.invoke`、反射创建 `Cipher` 不建模 | 无数据流/反射解析 | `test_java_detector.py`、`test_java_jar.py` |
| 参数里的算法 | `EVP_DigestInit_ex(ctx, EVP_sha256(), NULL)` 只报 digest，不报 sha256 | 无参数流分析 | `c/openssl_digest_positive.c` |
| 调用链上游 | 项目自己的 `sign_buffer()` 包装了 `EVP_DigestSign`，只报内部调用点 | 无调用图 | `c/openssl_keyexchange_boundary.c` |
| 头文件来源 | 仍不解析声明体与链接目标，不能证明 `EVP_*` 最终链接到哪个实现 | 2026-11-22 起所有已登记 C/C++ 库要求正向头文件或源码树证据；`semantic_basis` 记录 `attribution:<library>:public_header` / `project_internal_header` / `symbol_only`，只有前两者可 confirmed | `test_detection_engine.py::TestLibraryAttribution`；裸符号与外部密码库头文件均降级 candidate/C1 |

2026-11-24 的 C++ 方法绑定只在本词法作用域、简单标识符接收者、唯一 crypto 类型且规则显式登记 `Type::method` 时生效。Botan 实测新增 157 条中 148 条在 `src/tests/`、6 条在 `src/examples/`、3 条在 `src/cli/`，`src/lib/` 为 0；这是“真实 API 调用可被识别”的证据，不是“独立消费者项目或所有 C++ 库的方法调用已覆盖”的证据。80 条 candidate 来自常规解析失败后的恢复解析，统一为 C1，不能计入 confirmed 精度。同轮后续修正中，词法命名空间解析使 Botan `src/lib` 再 +6 confirmed C2，单类型 `using Ns::Type;` 使 Crypto++ 生产源码 +10 C1 candidate；两项都是局部类型证据，仍不外推为 C++ 全库覆盖。

### 10.2 误报（报告了但不应报告）

| 类别 | 具体现象 | 成因 | 固定方式 |
|---|---|---|---|
| 非常量死分支 | `#ifdef FEATURE` / `#if MACRO` 的未选分支仍可能被报告 | 常规解析成功时未知条件保持活跃；常规解析失败时屏蔽条件指令重解析，两个分支同时可见，命中降级 candidate/C1 | `c/openssl_modern_boundary.c`；`test_c_detector.py::test_conditional_directives_are_blanked_to_recover_a_parse` |
| 同名自研函数 | 项目自己实现 `RSA_public_encrypt` 且同时包含 `openssl/` 头文件时，仍可能被当作 OpenSSL | 头文件是声明来源证据，不是链接证明 | 规则 `limitations` 声明；裸头文件外调用已不再 confirmed |

**已修复，不再是误报：**

- `#if 0` 死分支：三值预处理器丢弃常量假分支，相关夹具从“各登记 1 例”改为 0 命中；
- Python 局部遮蔽：`def md5(...)`、参数、赋值、lambda、comprehension 目标遮蔽 import 后不再命中；旧 `test_local_definition_shadowing_is_a_known_limitation` 已改为断言 0 命中。

**v1.2 质量加固（2026-11-23）收窄的漏报：**

- 同文件函数式宏单层展开：`HASH_ONCE(...)` → `EVP_Digest(...)` 等可证明宏调用现在命中，provenance 记录宏名与 `#define` 行；
- 局部可证明函数指针：`fn = EVP_Digest; fn(...)` 现在命中（symbol 保留 `fn`）；
- Python 绑定失效语义：重赋值/遮蔽使旧绑定失效，歧义绑定静默，纯标注 `AnnAssign` 不构成绑定——消除「过期绑定误命中」；
- 内联构造接收者：`AESGCM(key).encrypt(...)`、`HKDF(...).derive(...)` 无需变量绑定即可证明；
- AEAD/Cipher/KDF/Fernet 方法生命周期、Ed448/X448、哈希族补全等 87 条新规则（见 `rules-coverage.md` §3）。

**不接受**的误报（已用测试挡住，不允许回退）：

- 注释、文档字符串、普通字符串里的 API 名；
- 只 import 不调用；
- 只引用类/函数但不调用（`factory = padding.PSS`）；
- 名字是更长标识符的前缀（`hashlib.md5_extra`）；
- 函数定义本身（`def md5(...)`）。

### 10.3 置信度与状态的实际映射（v0.2 基线）

| 情形 | `finding_status` | `confidence_level` | `evidence_type` |
|---|---|---|---|
| 解析成功，规则封顶 ≥ C2 | `confirmed_static` | C2 | `AST_CALL` |
| 解析成功，规则封顶为 C1 | `candidate` | C1 | `AST_CALL` |
| 文件有语法错误但找到调用节点 | `candidate` | C1 | `AST_CALL` |
| 文件完全无法解析（仅记号匹配） | `candidate` | C0 | `SOURCE_TEXT` |

这是 v0.2 的历史策略：引擎当时拒绝产出 C3/C4（`_MAX_STATIC_CONFIDENCE_RANK = 2`），`Finding` 模型拒绝 `degraded=True` 与其他任何组合。v0.3 在 §11 用**受限局部数据流**解锁 C3，但静态扫描仍不产出 C4；本节其余误报/漏报条目继续有效。

### 10.4 覆盖披露的实现位置

第 6 节要求的七项披露，在 v0.2 的落点：

| 要求 | 落点 |
|---|---|
| 扫描路径与排除项 | `ScanScope.scanned_paths` / `excluded_paths`（各上限 200，完整列表在 `scan_entries`） |
| 语言与分析器版本 | `ScanScope.languages`、`ScanRun.scanner_version` |
| 文件数与截断 | `ScanScope.file_count` / `truncated`、`summary.files_scanned` |
| 解析失败清单 | `summary.files_parse_failed` + `ScanRun.errors` 中的 `path: parse error: ...` |
| 未覆盖能力 | `GET /api/summary` 的 `detection.languages`、`detection.note` |
| 规则包版本与数量 | `ScanRun.rule_pack_versions`、`summary.rules_loaded`/`rules_evaluated`、`GET /api/summary` 的 `detection` 分类计数、`GET /api/rules` |
| 扫描时间与版本 | `ScanRun.started_at` / `finished_at` / `scanner_version` |

扫描状态同时承担披露责任：解析失败、读取失败、命中数触顶任一发生，状态即为 `partial` 而非 `completed`（`services/scans.py::_execute`）。

### 10.5 `.gitignore` 支持边界

`ScanConfig.respect_gitignore` 默认为 `true`。文件发现器只读取**项目根目录及子目录内**的 `.gitignore`，不读取全局 git 配置、`.git/info/exclude` 或用户 home 下的排除文件——扫描范围只能来自被授权目录里的可见文件。

支持的语法子集：注释与空行、`!` 反转、`/` 锚定到声明文件所在目录、结尾 `/` 表示仅目录、`*`、`**`、`?` 与 `[...]`。匹配按 POSIX 相对路径进行，同一文件内后写的规则覆盖先写的；子目录的 `.gitignore` 覆盖父目录规则。被忽略的文件计入 `summary.files_gitignored`，被整棵剪掉的目录计入 `summary.dirs_gitignored`，两者都同时写入 `scan_entries`；文本输出显示为 `gitignored N files, M dirs (from .gitignore)`。关闭该选项必须显式修改设置，此时生成代码与 vendor 目录会重新进入扫描范围。

明确不支持：转义的前导 `\#` / `\!`、pattern 内部的反斜杠转义，以及非独立路径段的 `**`。这些 pattern 会按普通字符处理，可能被解释为与 git 不同的范围；不会因为"看起来像 gitignore"而假装完全兼容。

---

## 11. v0.3 语义与证据边界

本节覆盖 §10 未涉及的语义判定；完整词表、参数目录、互斥矩阵与接口见附录 A。

### 11.1 v0.3 实际产物

| 情形 | `finding_status` | `confidence_level` | `evidence_types` |
|---|---|---|---|
| 完全未解析，仅记号匹配 | `candidate` | C0 | `SOURCE_TEXT` |
| 文件有语法错误但找到调用节点 | `candidate` | C1 | `AST_CALL` |
| 解析成功，规则封顶 C2 | `confirmed_static` | C2 | `AST_CALL` |
| 规则封顶 C3 且局部绑定被证明 | `confirmed_static` | C3 | `AST_CALL` + `DATA_FLOW` |
| 规则封顶 C3 但绑定不足 | `confirmed_static` | C2 | `AST_CALL` |
| JAR 字节码常见 JCA/BC 调用 | `candidate` | C1 | `BYTECODE_CALL` |

C3 的准入条件（缺一不可）：规则声明 `confidence_requirement: C3` 且包含 `DATA_FLOW`；文件解析成功；接收者在同一作用域内由已知工厂赋值（RSA/EC/AEAD/Cipher/KDF/Fernet/Ed25519/X25519/Ed448/X448 等），或由该私钥 `.public_key()` 派生，或为内联构造（`AESGCM(key).encrypt(...)`）；绑定无歧义且在使用行仍有效（v1.2 失效语义）。显式参数注解只证明接收者“是什么类型”，不是工厂赋值，不能单独把规则升到 C3；未经证明时降为 C2，不升档、不猜测。引擎 `_MAX_STATIC_CONFIDENCE_RANK = 3`，**静态扫描不产生 C4**。

### 11.2 C3 仍不覆盖的接收者

| 写法 | 结果 | 原因 |
|---|---|---|
| `key = make_key(); key.sign(...)` | 不触发 RSA/ECDSA 伪符号 | 不跨函数追踪返回值 |
| `def f(key): key.sign(...)` | 不触发 | 无注解的函数参数不是已证明绑定 |
| `def f(key: RSAPrivateKey): key.sign(...)` | 触发 RSA 签名（C2，不升 C3） | 显式参数注解证明类型，但不是工厂数据流 |
| `self.key.sign(...)` | 不触发 | 不建模对象字段 |
| `getattr(obj, "sign")(...)` | 不触发（hashlib 动态分发除外，见下） | 不是静态调用表达式；`getattr(hashlib, name)(...)` 以 C1 候选记录 |
| `p = rsa_private; p = ec_private; p.sign(...)` | 方法伪符号静默（构造调用仍命中） | 同一变量被赋值为不同工厂目标，绑定歧义（v1.2 起保守静默，不再降 C2 命中） |
| 已知工厂在另一函数内赋值并返回 | 不触发 | 无跨函数数据流 |

这些是有意的漏报；用裸 `sign` 规则覆盖它们会制造大量误报，违反 ADR-0006。

C++ 的局部接收者绑定是 **C2/C1** 证据，不是 C3 `DATA_FLOW`：它只证明调用表达式与接收者类型，不追踪运行时对象来源。因此 `Botan::PK_Signer::sign_message` 的 confirmed 仍是 C2；80 条恢复解析候选保持 C1。单类型 `using` 声明只补全类型名，不改变证据等级；Python 显式参数注解同理，只升到 C2。

### 11.3 语义侧的误报与漏报

| 类别 | 现象 | 方向 | 边界 |
|---|---|---|---|
| 摘要冒充签名算法 | `EVP_DigestSignInit(ctx, EVP_sha256(), ...)` | 防止误报 | 只提取 `digest=sha256`，`algorithm=unknown` 且 `needs_review` |
| 动态 padding | `RSA_public_encrypt(..., padding)` | 防止误报 | 生成 `padding` 参数但值为 `unknown`，不猜 PKCS#1 v1.5 |
| 方向未定的构造 | `Cipher(...)`、`PKCS1v15(...)`、`ECDSA(...)` | 防止误报 | `operation=configuration`；`usage` 未定时才 `unknown` 并进入复核 |
| 现代 AEAD/密钥构造 | `AESGCM(...)`、`ChaCha20Poly1305(...)`、`Ed25519PrivateKey.generate()` | 防止误报 | 只证明构造，`operation=configuration`，不写 encrypt/sign |
| 变量算法名 | `hashlib.new(algo)` | 防止误报 | `algorithm=unknown`；字面量 `"sha256"` 才提取 |
| 熵源/TLS 上下文 | `os.urandom`、`SSL_CTX_new` | 防止误报 | `algorithm=not_applicable`，不进入 `unknown_fields` |
| 自定义同名函数 | 项目自己实现 `RAND_bytes` | 既有误报 | `#include` 只作为线索写入 `limitations` |
| 宏别名与函数指针 | C 侧剩余漏报 | 部分收窄 | v1.2 展开同文件函数式单层宏、追踪局部可证明指针；对象式别名/复杂宏/未赋值指针仍漏报 |
| SM2 确认消息 | `sm2_key_exchange_verify_confirm` | 分类边界 | 归入 `key_exchange`，不新建验签规则 |
| 变量长度/ initiator | `sm2_*` 动态实参 | 防止误报 | 参数值 `unknown`，保留原因 |

### 11.4 `unknown` 与复核

`algorithm`、`usage`、`operation` 或 `source_parse` 无法确定时：

1. 字段进入 `unknown_fields`；
2. `review_status = needs_review`；
3. `limitations` 追加具体原因；
4. **不降低** `confidence_level` 或改变 `finding_status`——调用仍是调用，只是语义未定；
5. 报告与 UI 展示未知字段，不允许静默填默认值。

参数值（变量、表达式、未提供）无法确定时，`parameters` 对应条目带 `unknown_reason`，并写入 `limitations`；它**不单独**把 `unknown_fields` 撑开，也不因此强制复核。复核状态只看 `algorithm`、`usage`、`operation` 与 `source_parse`，避免一个可选参数没写就让整条命中变红。

`algorithm=not_applicable` 是例外：熵源/TLS 上下文不选择算法，这是已判定事实；它不进入 `unknown_fields`，也不强制复核。`operation=configuration` 同理是已判定操作，不因“不是 sign/encrypt”而视为未知。

`confidence_level` 只描述证据强度，与算法强度、风险等级、合规状态无关；这一句已写入 CLI 报告与 Web UI 文案。

### 11.5 静态证据无法证明的内容

每条 finding 固定包含：

> 静态分析无法证明代码在运行时实际执行

因此以下结论永远不由静态扫描产出：路径是否执行、密钥是否真实使用、协议是否协商到某算法、系统是否满足国密或 PQC 要求、发现即代表可利用。v0.5 已实现跨扫描去重资产与资产/图节点；v0.6/v0.7 的评估是只读策略层，不改变这一边界。v0.4 的图只记录清单/调用/库归属关系，不把依赖存在当成使用。

### 11.6 C/C++ 头文件解析归一化边界

`.h` 的常见语义是 C 头文件，但真实 C++ 项目大量使用同一后缀。检测器按以下顺序处理：

1. `.h` 先用 C 语法解析；只有出现 ERROR/missing 节点时才用 C++ 语法重试；
2. 两棵树按错误节点数比较，少者胜；平局保留 C，避免无依据地切换语言；
3. `.c` 文件不启用 C++ 回退，避免把 C 源文件按 C++ 语义解析；
4. 解析视图会清空 ABI/声明/属性标注（如 `Foundation_API`、`*_EXPORT`、`__declspec(dllexport)`、`*_DEPRECATED`、`*_BEGIN_NAMESPACE`、`EXTERN_C_BEGIN`、`extern template class`）和 `__cdecl` 等调用约定，并把 `namespace A::B {` 降为单级命名空间；改写只发生在声明位置，`FN_NOEXCEPT = 256`、`WIN32_FILE_ATTRIBUTE_DATA` 这类值/类型保持原样，原始行号、excerpt 和命中符号来自原文；
5. 预处理器行不参与归一化，`#define` 不会被当成宏使用。

这不是通用宏展开。归一化本身不展开宏体；v1.2 另有一条**独立的可证明宏展开通道**（同文件函数式宏、宏体为单个已知符号调用、无 `#`/`##`、单层、非死分支），命中带 provenance。以下边界仍然存在：

- `#define SIGN sm2_sign`（对象式别名）后的 `SIGN()` 仍是漏报；字符串化/拼接/多层/跨文件宏同样不展开；
- 宏参数中若嵌入密码调用（例如某个声明宏的参数里调用 `EVP_DigestInit_ex`），该调用可能随整行被清空；
- `parse_ok=true` 只表示所选语法树没有 ERROR/missing 节点，不表示预处理后的语义完整、调用图完整或运行时执行；
- Poco 1.15.4 修复后仍有 430/7,628 个文件解析失败，说明该归一化不是无条件的 C++ 兼容层。

### 11.7 条件编译恢复解析与库归属证据门（2026-11-22）

常规解析有 ERROR/missing 时，检测器会把 `#if`/`#ifdef`/`#ifndef`/`#elif`/`#else`/`#endif` 行替换为等长空格后重解析一次。替换保留行号，两个分支的调用都会进入 AST，因此：

- 重解析成功只表示“语法可读”，不表示“该分支会被编译”；
- 来自恢复解析的每个 hit 都带 `preprocessor_relaxed=true`，引擎强制 `candidate`/C1，并在 `limitations` 写明原因；
- `#if 0` 仍按三值常量求值丢弃，不会因屏蔽指令而复活；
- 该回退只在错误数严格减少时生效，不会用更差的树替换原始结果。

OpenSSL 规则的库归属从“裸符号匹配”收紧为“正向头文件证据门”；2026-11-22 的复扫又把同一原则推广到所有已登记的 C/C++ 库（OpenSSL、GmSSL、Mbed TLS、libsodium、wolfSSL）：

| 证据 | `semantic_basis` | 结果 |
|---|---|---|
| 本库公开头文件（`openssl/`、`gmssl/`、`mbedtls/`、`sodium`、`wolfssl/`、`wolfcrypt/`） | `attribution:<library>:public_header` | 可按规则上限 confirmed |
| 本地引号 include 链最终指向本库公开头文件（如 libsodium 测试的 `cmptest.h` → `sodium.h`） | `attribution:<library>:public_header` | 可按规则上限 confirmed；include 解析有界且限制在扫描根内，绝对路径与 `..` 被拒绝 |
| 本库源码树内的实现路径（OpenSSL `crypto/`/`ssl/`/`providers/`、libsodium `src/libsodium/`、Mbed TLS `library/`、wolfSSL `wolfcrypt/src/`） | `attribution:<library>:project_internal_header` | 可按规则上限 confirmed |
| 其他密码库头文件（botan/wolfssl/mbedtls/cryptopp/libsodium 等） | `attribution:<library>:symbol_only` | 强制 candidate/C1 |
| 没有任何上述证据 | `attribution:<library>:symbol_only` | 强制 candidate/C1 |

这不是完整的声明级 provenance：仍不解析头文件里的函数声明、不读 `compile_commands.json`、不证明链接实现。它消除的是“只凭同名符号就确认某个库”的误报路径；引号 include 链只记录“公开头文件在依赖闭包中出现”，不等于该声明确实在当前编译单元生效。Tongsuo 等 API 兼容分支仍记为 `library=openssl`，因为源码符号无法区分，见 §10 与 `crypto.libraries` 的备注。

### 11.8 Java/JCA 与 JAR 字节码边界（v1.4，2026-11-25）

| 情形 | 行为 |
|---|---|
| Java 源码 `Signature.getInstance("SHA256withRSA")` | `configuration`；真正签名要等同对象 `sign(...)`，不把 `getInstance` 说成已签名 |
| `Cipher.getInstance("AES/GCM/NoPadding")` + `init(ENCRYPT_MODE)` + `doFinal` | 只有同一变量可证明 `init` 模式时，`doFinal` 才记 `encrypt`/`decrypt`；否则方向 unknown |
| `Signature.getInstance(name)` | 算法 unknown、`needs_review`；不猜具体算法 |
| `private static final String ALG = "AES"; Cipher.getInstance(ALG)` | 同类字段常量参与参数求值；支持字符串拼接、整型/布尔运算、括号、cast、一元正负和条件表达式。跨类 `public static final`、`String.format`、枚举 `name()` 尚未求值，保留 unknown |
| `import java.security.*;` + 项目内同名 `Signature` | wildcard import 不能覆盖项目内同名类；FQN 优先于 wildcard；仅在 import/FQN 能证明归属时命中 JCA/BC |
| `EngineFactory.CIPHER.getInstance(...)` 等跨类泛型字段接收者 | 接收者类型尚未解析，保留 unknown；不把未知接收者按短名猜成 `Cipher` |
| `new SecretKeySpec(...)` / `new IvParameterSpec(...)` / `new PBEKeySpec(...)` | 记录为密钥/IV/口令规格构造资产；用途需后续 `Cipher`/`Mac` 上下文归因，当前保留 `usage unknown` |
| `SecureRandom.nextBytes(...)` | 用途 `random`，`algorithm=not_applicable`；PRNG 实现由实例决定，不把具体 PRNG 算法归到每次调用 |
| `SM2Engine.init(boolean)` / `GCMBlockCipher.init(boolean)` | 布尔方向可证明时才把加密/解密传到 `processBlock`；方向未知保留 unknown |
| 项目自定义 `Signature`/`Cipher`，无 JCA/BC import 或 FQN | 不命中；不按短类名推断库归属 |
| `Security.addProvider(new BouncyCastleProvider())` | Provider 注册/构造只记配置，不等于使用 BC 算法 |
| Maven/Gradle 含 `bcprov` | 只生成依赖边，不生成 confirmed 算法资产 |
| `jar inspect` 读到 `Cipher.doFinal` | `candidate` / C1 / `BYTECODE_CALL`，不进入 `CALLS_API`、不冒充源码 confirmed |
| JAR 中反射/动态分派/跨方法别名 | 不建模；保留已知漏报 |

JAR 读取有独立资源上限与恶意 archive 负例；不加载 JVM、不执行 class、不落盘解压、不读取私钥或密钥库。JAR 当前不进入 `scan` walker/API/报告，只通过 `cryptaloom jar inspect` 使用。

真实语料有效性边界：`benchmarks/corpus/real-java.json` 的 5 个固定版本项目只提供 yield/parse 基线和逐条抽样核验，没有逐调用点人工真值，因此不能据此计算项目级 precision/recall；`usage unknown` 增加表示新增了密钥规格、流包装器等尚未归因用途的资产，不等于漏检。

## 12. v0.4 图边界

1. **依赖存在 ≠ 已使用**：`depends_on` 只证明清单或锁文件写了该包；`link_hint` 只证明构建文件写了链接目标名。两者不得产生算法节点，也不得带 `rule_id`。
2. **API 节点只来自确认调用**：只有 `confirmed_static` finding 能产生 `calls_api`、`uses_library`、`implements_algorithm`；候选/降级命中不建边。
3. **不解引用（剩余）**：`calls_api` 不解析不可证明的函数指针、对象式宏别名、反射或动态导入；v1.2 起可证明的函数式宏展开与局部指针追踪命中属于 confirmed finding，正常建边并带 provenance。`uses_library` 来自规则声明的库归属，不证明实际链接来源。
4. **不建包间传递树**：锁文件通常没有父依赖，v0.4 只建项目→包的 `depends_on`，不伪造 package→package 边。
5. **清单只读数据**：`setup.py`、`conanfile.py` 不执行；不支持格式只记 warning，不静默成功。
6. **图完整性**：去重、悬空端点拒绝、环检测、4000/8000 限额；任何截断或丢弃都写入扫描 warnings/errors。
7. **图节点不是资产**：v0.5 图中已有 `asset` 节点，但它只是去重资产的图端点；资产总数必须来自 `asset_inventory`，不能把 `graph show` 的节点数当作资产数。
8. **图页有界**：首屏请求 400 节点/800 边，点击节点才请求局部邻域；普通 API 上限 2,000/5,000，报告/内部图服务仍可到 4,000/8,000。未做 4,000 节点浏览器压测，不能据此宣称任意浏览器不卡顿。

## 13. v0.5 资产与报告边界

1. **资产身份不含行号/源码/参数值**：路径、最内层 scope、同作用域调用序号、symbol、算法、用途、操作、库构成身份；参数从 unknown 变 known、行号漂移只更新同一资产。
2. **current 只认最近一次检测扫描**：删除源码后资产转为历史；`include_stale=false` 的默认清单不返回历史资产，人工 accepted/rejected 保留。
3. **报告资产是时点快照**：completed/partial 单扫描报告使用 `findings.for_project_through_scan`，不是报告生成时的项目当前清单；failed/cancelled 扫描没有发布资产投影，报告改用项目当前权威基线，并在 `asset_scope=project_current`、`asset_as_of_scan_id=null` 中说明。图若不是所选扫描的图，`graph_matches_selected_scan=false` 并显示 warning。
4. **PQC 与 Guomi 是独立策略层**：PQC 从 v0.6 起按用途生成迁移评估，但不等于迁移完成、参数集选定、合规或当前可被攻破；Guomi 从 v0.7 起是独立 profile，`compliance_claimed` 固定为 `false`，候选不等于改造完成。
5. **协议/证书/调用链的采集边界**：项目级扫描不采集运行时协议，协议过滤为空态、证书无图节点、详情显示“未采集”；依赖清单只证明声明。v0.7 的 SM2 证书与 TLCP 配置只在 CLI 显式传参时做静态检查，且不验证签名、信任、吊销或主机名。
6. **导出范围**：资产页导出的是全量 JSON/HTML 报告；没有“当前筛选结果 CSV”。
7. **最终状态最后写**：扫描先以 `running` 完成 entries、findings、图和资产投影，再写 `completed/partial/cancelled`；finalisation 任何异常都落为 `failed`，资产投影替换失败时旧资产基线保留。最终状态写入与资产投影仍是独立事务，跨表原子性不在本轮承诺内（见优化记录 L2）。

## 14. v0.7 Guomi 适配评估边界

1. **评估不是合规认证**：每条 Guomi 评估固定 `status=evaluated`、`compliance_claimed=false`；不输出“符合 GM/T”“通过密评”“满足等保”等结论，也不替代商用密码应用安全性评估。
2. **候选不是替换指令**：所有候选 `requires_manual_decision=true`；引擎不选择 SM2 曲线/摘要组合、SM4 模式/填充、SM9 参数集或 TLCP 套件，也不生成迁移代码。
3. **SM2 用途必须分开**：`sm2_role` 区分 `signature`、`key_exchange`、`public_key_encryption`、`certificate`；同一 `sm2` 资产不得把签名与密钥交换合并成“国密已覆盖”。
4. **证书只解析结构**：只报告 DER 指纹、版本、序列号、签名 OID/名称、issuer/subject、有效期、公钥算法/曲线、`is_sm2`、CA、keyUsage、SAN、self_issued 与 warnings；链只按 issuer/subject 名称链接，不验证密码学签名、信任锚、吊销、策略或主机名。篡改证书可能仍被“解析成功”，因此解析成功不等于证书可信。
5. **TLCP 只做静态配置检查**：识别协议列表、密码套件、曲线、证书/私钥路径、客户端认证、`conf_command` 等文本；`has_tlcp_evidence` 只表示配置文本出现 TLCP/SM2/SM4/GMSSL 标记，不证明服务已启用 TLCP、套件可协商或双证书配置正确。
6. **工具探测仅显式触发**：只有 `--probe-tools` 才执行本机 `gmssl`/`tongsuo`/`openssl --version`。不联网、不下载、不执行密码运算；版本未知或缺失时降级为静态证据，不推断能力。探测结果只代表当前机器当前 PATH，不代表目标部署环境。
7. **网络端点不探测**：v0.7 不发起 TLS/TLCP 握手、不扫描端口、不读取远程证书；任何“协议实际支持国密”的判断都必须由后续验证阶段在授权环境中完成。
8. **上下文缺失保持 unknown**：部署协议、目标运行时、密钥管理约束、数据格式约束缺失时进入 `unknowns` 与人工复核，不填默认值，也不因缺失而宣称“不适用”。
9. **五类影响是审查清单**：`interface`、`certificate`、`protocol`、`key_management`、`data_format` 是候选必须说明的影响面，不是已完成的改造项；报告与 UI 不得把它们渲染成进度条或完成状态。
10. **证据来源可核查**：规则包、规则版本、标准来源与 `context_digest` 随结论返回；外部工具缺失时结论只基于规则、证书与配置静态证据，并在 `limitations` 中写明。

---

## 附录 A：密码学语义识别与参数目录

本附录保留 v0.3–v0.5 语义层的完整词表、局部数据流、参数目录与接口；§11 只保留边界结论。原 `docs/semantics.md` 已并入此处。

### A.1 从命中到语义

```text
源码文件
  → Python AST / C++ Tree-sitter 解析器
  → Hit(symbol, arguments, receiver, context)
  → semantic/evaluator.py（按 rule_id 精确判定）
  → Finding(algorithm, usage, operation, parameters, semantic_basis,
            unknown_fields, confidence_level, finding_status,
            review_status, evidence_types, limitations)
  → SQLite（v3 新增语义列，当前 schema v8）→ API → Web UI
```

关键设计：**语义层不搜索源码文本，也不从名字猜用途**。它只读取检测器从已解析调用中结构化保留下来的参数、接收者与局部绑定；所有细化规则按 `rule.rule_id` 精确匹配。因此：

- `private_key.sign(...)` 在接收者来源未知时不匹配；
- `rsa_private.sign(...)` 只有在该变量由已知 RSA 私钥工厂在同一作用域内赋值时才匹配；
- `EVP_DigestSignInit(ctx, EVP_sha256(), ...)` 可以提取 `digest=sha256`，但签名算法仍是 `unknown`，因为摘要参数不能证明 `EVP_PKEY` 是 RSA、ECDSA 还是 SM2。

---

### A.2 受控词表

#### A.2.1 用途 `UsageType`

`digital_signature`、`signature_verification`、`public_key_encryption`、`public_key_decryption`、`key_exchange`、`key_encapsulation`、`symmetric_encryption`、`symmetric_decryption`、`message_digest`、`mac`、`aead`、`kdf`、`random`、`certificate`、`protocol`、`unknown`。

`unknown` 是一等答案。构造函数、模式对象或方向未定的 API 不能因为名字像「签名」就写死用途。

#### A.2.2 统一操作 `OperationType`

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

#### A.2.3 `not_applicable` 与 `unknown` 的区别

`algorithm` 允许两个保留值：

| 值 | 含义 | 是否进入 `unknown_fields` |
|---|---|---|
| `unknown` | 算法存在，但当前证据不能证明 | 是，触发 `needs_review` |
| `not_applicable` | 该 API 不选择具体算法（熵源、TLS 上下文） | 否，已判定结论 |

`os.urandom`、`secrets.token_*`、`RAND_bytes`、`SSLContext`、`SSL_CTX_new` 等规则写 `algorithm: not_applicable`。`RuleRegistry.unresolved_references()` 也对其放行，不会要求算法注册表登记一个并不存在的算法。

#### A.2.4 参数来源 `ArgumentKind`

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

### A.3 局部数据流与伪符号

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

伪符号只在检测器内部使用，不是用户可写的正则，也不匹配裸 `sign()`。接收者来自未注解函数参数、全局变量、`getattr`、跨函数返回值，或同一变量被重新赋值为不同目标时，绑定视为不可用，最多给出 C2 或不命中；显式参数类型注解可把未注解参数的“不可用”变为 C2 类型证据，但不建立 C3 数据流。

#### A.3.1 Python 遮蔽模型

导入别名只有在没有被本地名字遮蔽时才解析。检测器按 AST 建立作用域区间，收集：

- 模块级 `def`/`class`/赋值/`for`/`with`/`except`/`match` 绑定名，并按语句行生效；
- 函数参数、局部赋值、`AugAssign`/`AnnAssign`、嵌套 `def`/`class` 名；
- lambda 参数、comprehension 目标名、海象运算符目标。

`_qualify` 在遮蔽名上直接返回 `None`；绑定表按行、按函数作用域解析，A 函数的工厂绑定不会污染 B 函数的同名参数。参数若带显式类型注解，注解作为该参数的“类型证据”占用同名绑定；未注解参数仍以空绑定占位，阻止外层同名绑定泄漏。模块级重绑定对函数内的调用也生效（函数可能在重绑定之后才执行），这是保守取舍：宁可少报，也不把本地同名对象当成库调用。模型不做控制流推断；类型只读取显式参数注解与已知工厂，不做一般类型推断或 `global`/`nonlocal` 语义，相关漏报在 `detection-boundaries.md` 登记。

详见 [ADR-0007](decisions.md#adr-0007)。

### A.4 参数提取目录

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

### A.5 关键用途互斥矩阵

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

### A.6 接口与持久化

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

`semantic_basis` 记录判定依据，例如「规则 X 将精确符号 Y 定义为 algorithm/usage/operation」「接收者由已知 RSA 工厂绑定，方法参数确定 padding=pss」；UI 的语义命中表会展示这些信息。

### A.7 验收映射

| 任务书要求 | 落点 |
|---|---|
| 统一用途枚举 | `UsageType` + `OperationType`；`test_semantic_models.py` |
| 用途语义、参数、方向 | `semantic/evaluator.py`；`test_semantic_rules.py` 逐规则断言 |
| RSA / ECDSA / SM2 不混淆 | 附录 A.5 的互斥矩阵与 6 个专项测试 |
| 有限导入/变量/封装追踪 | `detection/python_detector.py` 的 `_BindingTable` 与伪符号（附录 A.3） |
| C0–C4 + 三轴分离 | `core/enums.py`、`core/models.py`、模型测试；§11.1 组合表 |
| `unknown`/`needs_review`、不臆测 | §11.4 与 `test_unknown_semantics_force_review_without_downgrading_the_call` |
| UI 展示算法、用途、参数、证据、限制 | `apps/web/src/pages/ScanHistory.tsx`、前端测试 |
| 明示静态分析不能证明运行时 | 固定 `STATIC_RUNTIME_LIMITATION`，写入每条 finding |

完整测试与命令输出见 [`reports/v1.0-acceptance-report.md`](reports/history.md#report-v1.0-acceptance-report)。

### A.8 本版仍有的边界

- 跨函数封装链、全局变量、未注解的函数参数、类实例字段和返回值传播均不追踪；显式参数注解只证明接收者类型，不建立 C3 数据流；
- C/C++ 只对常量 `#if 0` / `#if 1` 求值；v1.2 起同文件函数式单层宏可证明展开、局部可证明函数指针可追踪（命中带 provenance），对象式别名/复杂宏/未赋值指针仍漏报；未知条件保持活跃可能带来额外命中；`#include` 只作为线索记录，不做链接期来源判断；
- Python 遮蔽模型按 AST 作用域与行号近似，不做控制流、类型推断或 `global`/`nonlocal` 语义；被遮蔽的名字一律不解析（保守漏报）；
- 语义层本身不解析依赖清单、配置文件和证书内容；依赖图、资产去重、PQC/国密评估与迁移规划由 v0.4–v0.9 的独立层实现（见 [数据模型](architecture/overview.md#data-model)、[PQC 评估](assessments.md#assessment-pqc)、[Guomi 评估](assessments.md#assessment-guomi)、[迁移计划](assessments.md#assessment-migration)、[迁移验证](assessments.md#assessment-validation)）；
- 没有运行时追踪，因此没有 C4；
- 参数提取只覆盖附录 A.4 列出的调用形态；其他写法返回 `unknown`，不扩展宽泛规则来「提高覆盖率」。
