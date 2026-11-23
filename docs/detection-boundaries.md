# 检测边界与结论规范

| 项目 | 内容 |
|---|---|
| 状态 | P0 冻结；§1–§9 自 v0.1 起生效，§10 自 v0.2 起生效，§11 自 v0.3 起由语义层与测试强制，§12 自 v0.4 起由图校验/测试强制，§13 自 v0.5 起由资产/报告测试强制 |
| 上游依据 | `docs/PROJECT_PLAN_V1.md` §5、§9、§11、§12 v0.3–v0.5、§A.2 |
| 代码映射 | `core/enums.py`（`ConfidenceLevel`、`FindingStatus`、`ReviewStatus`、`EvidenceType`、`UsageType`、`OperationType`、`ArgumentKind`、`GraphNodeKind`、`GraphRelation`）、`core/models.py` 校验器、`detection/engine.py` 置信度策略、`detection/{python,c}_detector.py`、`semantic/evaluator.py`、`inventory/`、`services/reports.py` |
| 配套文档 | `docs/semantics.md`（v0.3 语义、参数与证据）、`docs/dependency-analysis.md`（v0.4/v0.5 图边界）、`docs/rules-coverage.md`（规则清单与夹具矩阵）、`docs/rules-authoring.md`（规则写作契约）、`docs/reports/v1.0-acceptance-report.md`（资产/报告验收） |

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
| 接收者方法（剩余） | `private_key.sign(...)` 接收者无法证明时 | 接收者类型未知；若按裸名 `sign` 建规则会在任何项目里匹配所有对象。v1.2 起可证明绑定/内联构造接收者以伪符号命中（C3） | `python/cryptography_boundary.py`、`python/cryptography_v13_boundary.py` |
| 未导入的名字 | `padding.PSS()` 在 `padding` 未导入时 | 不假设未绑定的名字属于某个库 | `python/cryptography_boundary.py`、`test_python_detector.py::test_unimported_name_is_not_assumed_to_be_a_library` |
| 动态取属性（降级而非静默） | `getattr(hashlib, name)(...)` | v1.2 起以 `crypto.hashlib.dynamic` 伪符号记录为 C1 候选，`algorithm=unknown`、`needs_review`；不猜测具体摘要 | `python/stdlib_v12_boundary.py`、`test_v12_quality_hardening.py::TestEngineSemantics::test_dynamic_dispatch_is_candidate_c1` |
| 语法错误的文件 | 只能给出 C0/`SOURCE_TEXT` 候选，且命中可能不全 | `ast` 无法解析，降级为标识符记号 | `python/stdlib_syntax_error.py` |
| 其他语言 | Java/Go/Rust/JS/TS 不解析 | 无解析器 | `test_detection_engine.py::test_languages_without_rules_are_skipped` |
| 参数里的算法 | `EVP_DigestInit_ex(ctx, EVP_sha256(), NULL)` 只报 digest，不报 sha256 | 无参数流分析 | `c/openssl_digest_positive.c` |
| 调用链上游 | 项目自己的 `sign_buffer()` 包装了 `EVP_DigestSign`，只报内部调用点 | 无调用图 | `c/openssl_keyexchange_boundary.c` |
| 头文件来源 | 仍不解析声明体与链接目标，不能证明 `EVP_*` 最终链接到哪个实现 | 2026-11-22 起所有已登记 C/C++ 库要求正向头文件或源码树证据；`semantic_basis` 记录 `attribution:<library>:public_header` / `project_internal_header` / `symbol_only`，只有前两者可 confirmed | `test_detection_engine.py::TestLibraryAttribution`；裸符号与外部密码库头文件均降级 candidate/C1 |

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

本节覆盖 §10 未涉及的语义判定。完整词表与参数目录见 `docs/semantics.md`。

### 11.1 v0.3 实际产物

| 情形 | `finding_status` | `confidence_level` | `evidence_types` |
|---|---|---|---|
| 完全未解析，仅记号匹配 | `candidate` | C0 | `SOURCE_TEXT` |
| 文件有语法错误但找到调用节点 | `candidate` | C1 | `AST_CALL` |
| 解析成功，规则封顶 C2 | `confirmed_static` | C2 | `AST_CALL` |
| 规则封顶 C3 且局部绑定被证明 | `confirmed_static` | C3 | `AST_CALL` + `DATA_FLOW` |
| 规则封顶 C3 但绑定不足 | `confirmed_static` | C2 | `AST_CALL` |

C3 的准入条件（缺一不可）：规则声明 `confidence_requirement: C3` 且包含 `DATA_FLOW`；文件解析成功；接收者在同一作用域内由已知工厂赋值（RSA/EC/AEAD/Cipher/KDF/Fernet/Ed25519/X25519/Ed448/X448 等），或由该私钥 `.public_key()` 派生，或为内联构造（`AESGCM(key).encrypt(...)`）；绑定无歧义且在使用行仍有效（v1.2 失效语义）。未经证明时降为 C2，不升档、不猜测。引擎 `_MAX_STATIC_CONFIDENCE_RANK = 3`，**静态扫描不产生 C4**。

### 11.2 C3 仍不覆盖的接收者

| 写法 | 结果 | 原因 |
|---|---|---|
| `key = make_key(); key.sign(...)` | 不触发 RSA/ECDSA 伪符号 | 不跨函数追踪返回值 |
| `def f(key): key.sign(...)` | 不触发 | 函数参数不是已证明绑定 |
| `self.key.sign(...)` | 不触发 | 不建模对象字段 |
| `getattr(obj, "sign")(...)` | 不触发（hashlib 动态分发除外，见下） | 不是静态调用表达式；`getattr(hashlib, name)(...)` 以 C1 候选记录 |
| `p = rsa_private; p = ec_private; p.sign(...)` | 方法伪符号静默（构造调用仍命中） | 同一变量被赋值为不同工厂目标，绑定歧义（v1.2 起保守静默，不再降 C2 命中） |
| 已知工厂在另一函数内赋值并返回 | 不触发 | 无跨函数数据流 |

这些是有意的漏报；用裸 `sign` 规则覆盖它们会制造大量误报，违反 ADR-0006。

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
