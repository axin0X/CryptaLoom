# 规则开发指南（编写 / 外部包 / 版本与发布）

| 项目 | 内容 |
|---|---|
| 状态 | v0.7 沿用已实现的加载器、注册表、Schema、Python/C/C++/Java 检测器、语义求值器、受限 C3 与库存图解析；当前规则包数、规则数、符号数与逐条状态以 [`rules-coverage.md`](rules-coverage.md) 为准，本文不复制计数。2026-11-22 新增 Mbed TLS / libsodium / wolfSSL 三个独立 C 包；v1.1.4/v1.1.5 补 wolfSSL RNG、libsodium sealed box、stdlib `random.secrets`、cryptography EC keygen 与 secrets 库登记；v1.2 质量加固（2026-11-23）新增 87 条 Python 检测规则与 23 条算法登记；2026-11-24 新增 C++ 类型引用检测、Botan/Crypto++、C 的 Nettle/libgcrypt/BearSSL/NSS 与 9 个 Python 库包，以及 CertificateBuilder.sign、接收者链、C++ 词法命名空间/`using Ns::Type;` 类型解析、Python 显式参数注解与 Botan 类型化方法调用；v1.4（2026-11-25）新增 JCA 47 条与 Provider/BC 21 条 Java 规则 |
| Schema | [`rules/_schema/rule-pack.schema.json`](../rules/_schema/rule-pack.schema.json) |
| 模板 | [`rules/_examples/template-rule-pack.yaml`](../rules/_examples/template-rule-pack.yaml)（`enabled: false`，不参与运行） |
| Python 契约 | `cryptaloom.core.models.RuleDefinition` / `RulePack` / `SemanticEvidence` |
| 内置包 | `src/cryptaloom/rules/packs/*.yaml`（包数与规则数见 [`rules-coverage.md`](rules-coverage.md)） |
| 相关测试 | `test_rule_schema.py`、`test_rule_loader.py`、`test_rule_registry.py`、`test_rule_coverage.py`、`test_semantic_rules.py`、`test_semantic_models.py`、`test_rule_plugins.py` |

本文档是**规则从编写到发布的一站式契约**：一条内置规则要满足什么、一条外部规则包如何加载与失败、版本如何递增、评审与回滚怎么做。规则是真实执行的：写错符号就会漏报，写着宽泛匹配就会污染命中量；语义规则还必须说明用途依据和未知边界。每条要求都由代码或测试强制，不是建议。

---

## 1. 规则包结构

```yaml
rule_pack_id: crypto.api.python.cryptography   # 小写点分，3–64 字符
rule_pack_version: 1.0.0                       # 语义化版本
description: Python cryptography 库 API 识别规则
min_engine_version: 0.2.0                      # 能评估该包的最低引擎版本
rules:
  - rule_id: crypto.api.python.cryptography.padding_pss
    rule_version: 1
    rule_type: api_detection
    language: python
    library: cryptography
    symbols:
      - cryptography.hazmat.primitives.asymmetric.padding.PSS
    match_kind: qualified_call
    semantic:
      algorithm: rsa
      usage: digital_signature
      operation: rsassa_pss_padding   # 可选自由文本，细分同用途下的操作
      operation_type: sign            # 可选；未填时由 usage 自动推导
    confidence_requirement: C2
    evidence_requirements:
      - AST_CALL
    limitations:
      - "仅确认调用了 PSS 填充构造，未证明密钥长度、摘要算法与调用路径在运行时执行。"
    references:
      - identifier: "cryptography-docs"
        title: "cryptography: asymmetric padding"
        version: "42.x"
        url: "https://cryptography.io/en/latest/hazmat/primitives/asymmetric/padding/"
    tests:
      positive:
        - tests/fixtures/detection/python/cryptography_positive.py
      negative:
        - tests/fixtures/detection/python/cryptography_negative.py
      boundary:
        - tests/fixtures/detection/python/cryptography_boundary.py
    enabled: true
```

v0.3 的 C3 规则把内部伪符号写成 `symbols`，并显式要求数据流证据：

```yaml
- rule_id: crypto.api.python.cryptography.rsa_sign
  rule_type: api_detection
  language: python
  symbols: [crypto.rsa.private_key.sign]   # 检测器证明局部绑定后才发出
  match_kind: qualified_call
  semantic:
    algorithm: rsa
    usage: digital_signature
    operation: sign
    operation_type: sign
  confidence_requirement: C3
  evidence_requirements: [AST_CALL, DATA_FLOW]
```

规则作者**不能**通过声明 `sign` 来覆盖未知接收者；伪符号由检测器在证明绑定后发出。绑定条件与边界见 [`detection-boundaries.md`](detection-boundaries.md) 的语义附录与 ADR-0007。

## 2. 字段规则

### 2.1 必填

| 字段 | 规则 |
|---|---|
| `rule_id` | 小写点分，≤128 字符；建议 `crypto.<类型>.<语言>.<库>.<用途>`；**跨包唯一**（注册表构造时冲突即报错） |
| `rule_version` | 正整数，**内容变更必须递增** |
| `rule_type` | `api_detection` / `algorithm_registry` / `library`；`protocol` 与 `policy` 虽在枚举中保留，但当前引擎不计算，加载即拒绝 |
| `confidence_requirement` | 仅检测规则必填；C0–C4，表示命中后**能达到**的最高置信度 |
| `evidence_requirements` | 仅检测规则必填；至少一项，且必须包含能支撑 `confidence_requirement` 的证据类型 |
| `references` | 检测规则必填；注册表规则可选但应有来源；无来源不得声称权威 |
| `tests.positive` / `tests.negative` / `tests.boundary` | 仅检测规则必填，各至少一条 |

### 2.2 注册表规则载荷

- `algorithm_registry` 必须携带 `algorithm_entry`（`algorithm_id`、`name`、`family`），不得声明 `symbols`；
- `library` 必须携带 `library_entry`（`library_id`、`name`、`ecosystem`），不得声明 `symbols`；
- 检测规则的 `semantic.algorithm`（`unknown` 除外）与 `library` 必须能解析到对应登记项。二者是事实登记，不是匹配器，因此没有证据/夹具要求，也永远不会产生 finding。

### 2.3 `api_detection` 附加要求（缺一即加载失败）

`RuleDefinition._check_quality_gate` 在构造时强制，错误信息会指出缺哪一项：

| 要求 | 缺失时的含义 |
|---|---|
| `symbols` 非空 | 规则没有任何匹配对象 |
| `tests.positive` 非空 | 没有证据表明它能命中 |
| `tests.negative` 非空 | 没有证据表明它不误报 |
| `tests.boundary` 非空 | **说不清自己的边界，等于没测过边界** |
| `evidence_requirements` 非空 | 无法判断该命中能支撑什么 |
| `limitations` 非空 | 没说清「不能证明什么」 |
| `references` 非空 | 无来源却声称权威 |
| `match_kind` 显式声明 | 匹配契约含糊，别名解析行为不可预期 |

### 2.4 `match_kind`：匹配契约

| 值 | 适用语言 | 语义 |
|---|---|---|
| `qualified_call` | **仅 Python** | 用 import 表把 `import hashlib as h`、`from hmac import new as m`、函数内 import 都还原成限定名，再与 `symbols` 精确比较。无法还原的名字保持原样，**不假设**它属于某个库 |
| `call` | **仅 C / C++** | 与 `call_expression` 的函数名精确比较（`identifier`、`field_expression`、C++ `qualified_identifier`）。C++ 的简单标识符接收者若能在同一词法作用域内证明为唯一 crypto 类型，会合成 `Type::method` 伪符号；只有显式登记该伪符号的规则才命中，裸方法名规则不允许。不做 `#include` 推理 |
| `type_reference` | **仅 C++** | 从 `declaration` / `parameter_declaration` / `field_declaration` / `alias_declaration` 的类型文本提取具名类型，支持模板实参内层类型；`auto` 声明还可从 `new` / `std::make_shared` / `std::make_unique` / 直接构造 / 花括号初始化器恢复类型。命中固定为 `TYPE_REFERENCE` 证据、C1 候选，绝不升级为已执行调用 |
| `java_method` | **仅 Java** | 与 Java AST 的**类型/方法二元组**精确比较（如 `Signature.getInstance`、`Cipher.doFinal`、`SM2Signer.generateSignature`）。接收者类型必须由 import/局部变量/参数/字段/`new`/cast/工厂返回或 `var` 证明；项目自定义同名类没有 `java.*`/`javax.*`/`org.bouncycastle.*` import 或 FQN 时不命中。JAR 字节码使用独立 `BYTECODE_CALL`，不会走源码 AST 规则 |

三条硬约束（`RuleDefinition._check_match_kind` 强制）：

- Python 规则**不得**用 `call` / `type_reference`。裸名 `sign` 会在任何项目里匹配任何对象的同名方法，这正是 v0.2 禁止的「为扩大命中量而放宽匹配」。
- C/C++ 规则**不得**用 `qualified_call`；`type_reference` 只允许 C++，C 规则不得使用。C++ 的 `::` 限定调用与类型名由独立查询解析，不做 `#include` 推理。
- Java 规则**必须**用 `java_method`；`language: java` 与非 `java_method` 的组合会在加载时被拒绝。

`type_reference` 的置信度上限是 **C1（candidate）**：`Botan::AutoSeeded_RNG rng;` 只证明声明了该类型，不证明构造函数执行、参数安全或运行路径。`auto signer = Botan::PK_Signer(...)` 和 `auto signer = Botan::PK_Signer{...}` 同样只是类型线索，不能写成调用。规则必须写 `evidence_requirements: [TYPE_REFERENCE]`，不得声明 `AST_CALL`。

C++ 方法规则要写 `match_kind: call`，`symbols` 写 `Type::method`（例如 `Botan::PK_Signer::sign_message`），证据写 `AST_CALL`，并只在接收者由同一词法作用域声明/参数/`auto` 初始化器/range-for 证明为唯一类型时命中。不能登记裸方法名（`sign_message`）来覆盖未知接收者；当前只有 Botan 包登记了 3 条此类规则，其他库需要逐条补 `Type::method` 符号与正/负/边界夹具。结构化绑定 `auto [a,b] = ...`、字段、`this->`、跨函数接收者仍是未覆盖边界，不要写进规则能力声明。

`effective_match_kind` 会给出实际使用的比较方式（未显式声明时 Python 默认 `qualified_call`，C/C++ 默认 `call`），但 `api_detection` 规则必须显式写出来。Java 规则必须显式写 `java_method`。

### 2.4a `include_hints`：C/C++ 的通用符号作用域围栏

C 的裸函数名没有命名空间。`sha256_init`、`curve25519_mul` 这类通用名字会被多个库（甚至被扫描项目自己的实现）复用，单靠符号名会造成跨库误报。`include_hints` 是可选字符串数组：

```yaml
  include_hints: [nettle/]
```

- 只有文件已记录的密码相关 `#include` 中至少一项包含任一 hint 时，该规则才保留命中；未声明则不受影响。
- 它只是**作用域围栏**，不把 include 升级为「实现归属证明」；命中仍是静态证据，限制照常适用。
- 适用于无唯一前缀的 C API（Nettle、libgcrypt、BearSSL、NSS）。有唯一符号前缀的库（OpenSSL `EVP_*`、GmSSL `sm*_`）不需要它。
- Python 规则不得使用；C/C++ 规则应优先用真实安装头路径（如 `nettle/`、`gcrypt.h`、`bearssl`、`pk11pub.h`）。

### 2.5 `symbols` 的写法

| 语言 | 写法 | 示例 |
|---|---|---|
| Python | **完整限定名**，从模块根开始，不含 `python.` 前缀 | `hashlib.md5`、`Crypto.Cipher.AES.new`、`cryptography.hazmat.primitives.asymmetric.padding.PSS` |
| C/C++ | **裸函数名**，不含命名空间、不含括号 | `EVP_DigestSignInit`、`sm4_cbc_encrypt_blocks` |
| C++ 类型引用 | **具名类型**，可含命名空间与模板实参内层类型；不含变量名 | `Botan::AutoSeeded_RNG`、`Botan::TLS::Client`、`CryptoPP::SHA256` |
| Java | **类型名 + 方法名**，用点连接；不含参数列表 | `Signature.getInstance`、`Cipher.doFinal`、`SM2Signer.generateSignature` |

禁止：

- 通配或正则：`hashlib.md*`、`EVP_.*`（`test_rule_coverage.py::test_rules_never_declare_a_pattern_or_regex` 会拒绝含 `*` / `|` 的符号）；
- 只写短名：`md5`、`PSS`（无法区分库函数与同名局部函数）；
- 把参数值当符号：`EVP_sha256`（它是另一个调用，应由别的规则或参数流处理）。

### 2.6 `semantic`：只写你能证明的

| 字段 | 约束 |
|---|---|
| `algorithm` | 允许 `unknown` 与 `not_applicable`。符号本身锁定算法时写具体值（`hashlib.md5` → `md5`）；算法由实参决定但当前不可证明时写 `unknown`；该 API 根本不选择算法时（`os.urandom`、`SSL_CTX_new`）写 `not_applicable`，它不进入 `unknown_fields`。可由实参证明时由求值器细化，不写进规则 |
| `usage` | 取自 `UsageType`。方向不由符号决定时写 `unknown`（例如 `Cipher`、`PKCS1v15`、`ECDSA(...)` 的构造） |
| `operation` | 可选自由文本，用于同用途下的细分（如 `mac_compute`、`rsassa_pss_padding`） |
| `operation_type` | 取自 `OperationType`；未填写时由 `usage.operation_type` 推导。构造器显式写 `configuration`，不得把“构造参数对象”写成 sign/encrypt；它用于 API/UI 的统一分组，不能替代更细的 `operation` |

`semantic/evaluator.py` 按 `rule_id` 精确附加参数与依据：它不搜索源码文本，也不从变量名推断。规则作者写 `usage: digital_signature` 表示「这个 API 属于签名族」，不等于「签名已执行」；方向未定时仍应写 `unknown` 让 `review_status=needs_review`。

### 2.7 `limitations`

每条规则至少一条，说明它**不能**证明什么。库级共性可以复述，但**不能全是模板句**（`test_rule_coverage.py::test_limitations_are_rule_specific` 会检查）。可写：

- 「初始化 API 不代表运行时执行该路径」；
- 「算法由另一个调用的参数决定，本规则不断言算法」；
- 「不区分同名自研函数与库函数」；
- 「版本适用范围：>= x.y，更早版本未验证」。

## 3. Fixture 要求

| 类型 | 必须证明 | 判定方式 |
|---|---|---|
| `positive` | 规则确实能命中真实调用形态，且**每个符号都至少被调用一次** | `test_rule_coverage.py` 逐符号检查 |
| `negative` | 该文件**整体零命中**（不是"本规则静默"） | 整文件 `hits == []` |
| `boundary` | 边界行为与登记值一致：死代码、宏别名、函数指针、接收者方法、未导入名、语法错误、动态参数 | 命中数与登记值逐条比对 |
| 语义正例 | 每条检测规则都要产生完整 verdict（算法/用途/操作/依据/限制），关键用途互斥 | `test_semantic_rules.py` 逐规则断言 |
| 语义负例 | 同一负例必须整体零语义 finding | `test_semantic_rules.py` 逐规则断言 |

约定：

1. 路径相对仓库根，必须真实存在；
2. 必须是合成代码，禁止提交真实私钥、证书或客户代码；
3. 命名描述**场景**而非结论（`openssl_sign_boundary.c`，不是 `bad_code.c`）；
4. 负例优先覆盖最易误报的写法：注释、文档字符串、普通字符串、只 import 不调用、`def` 同名函数、`getattr` 动态取属性、更长标识符的前缀。
5. 语言决定扩展名与目录：Python → `tests/fixtures/detection/python/*.py`，C → `tests/fixtures/detection/c/*.c`。`tests/fixtures/detection` 已被 ruff 排除，因为其中部分文件**故意**非法（Python 2 语法）。
6. C3 规则的正例必须在**同一作用域**内用已知工厂创建接收者；变量复用导致目标歧义时应改成独立变量名，而不是放宽绑定规则。负例应包含裸方法名、未知接收者、字符串/注释中的 API 名。C++ 方法规则的正例必须给出同一词法作用域内的类型化接收者（参数、局部声明、`auto` 或 range-for），负例至少包含 `FakeSigner::sign_message` 这类同名不同类型调用。

## 4. 本地校验

先跑规则包级校验；它不启动扫描，能最快暴露 Schema、质量门、ID 冲突和夹具路径问题：

```powershell
# 0. 内置包的结构 / 质量门 / 全局 ID 冲突
.\.venv\Scripts\python.exe -m cryptaloom rules validate

# 0b. 候选包（可重复传文件或目录）；--fixtures-root 同时校验夹具存在
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml --fixtures-root .

# 1. Schema、词表一致性、质量闸门
.\.venv\Scripts\python.exe -m pytest tests\unit\test_rule_schema.py tests\unit\test_rule_loader.py -v

# 2. 规则 ↔ 夹具矩阵（正例覆盖每个符号、负例整体干净、边界命中数符合登记）
.\.venv\Scripts\python.exe -m pytest tests\integration\test_rule_coverage.py -v

# 3. 只看某一条规则
.\.venv\Scripts\python.exe -m pytest tests\integration\test_rule_coverage.py -k "digest_sign" -v

# 4. 语义 verdict、未知字段与三轴模型
.\.venv\Scripts\python.exe -m pytest tests\integration\test_semantic_rules.py tests\unit\test_semantic_models.py -v

# 5. 人工核对加载结果
.\.venv\Scripts\python.exe -m cryptaloom rules list --verbose
```

```bash
.venv/bin/python -m cryptaloom rules validate
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml --fixtures-root .
.venv/bin/python -m pytest tests/unit/test_rule_schema.py tests/unit/test_rule_loader.py tests/integration/test_rule_coverage.py tests/integration/test_semantic_rules.py tests/unit/test_semantic_models.py -v
.venv/bin/python -m cryptaloom rules list --verbose
```

单独校验某个包的 Schema（Python REPL）：

```python
import json, yaml
from jsonschema import Draft202012Validator

schema = json.load(open("rules/_schema/rule-pack.schema.json", encoding="utf-8"))
pack = yaml.safe_load(
    open("src/cryptaloom/rules/packs/crypto.api.c.openssl.yaml", encoding="utf-8")
)
Draft202012Validator(schema).validate(pack)
```

加载失败时错误信息会带包路径与字段定位，例如：

```
src/cryptaloom/rules/packs/x.yaml: rules.0.tests.boundary: api_detection rules
must reference a boundary fixture: a rule that cannot name its edge case has not been tested at one
```

## 5. 版本与评审流程

### 5.1 版本层级

| 层级 | 字段 | 何时递增 |
|---|---|---|
| 引擎 | `cryptaloom.__version__` | 规则加载器/匹配语义/报告契约变更，或常规版本发布 |
| 规则包 | `rule_pack_version` | 包内新增、删除、重命名规则，或质量门/依赖变化 |
| 单条规则 | `rule_version` | 该规则的符号、语义、证据要求或限制变化 |
| 数据库 | schema version | 持久化表/列/索引变化；v1.0 固定 v8 |

三者独立：修改一条规则通常递增 `rule_version` 和 `rule_pack_version`，不必然升级数据库。

### 5.2 变更分类

- **新增**：使用新 `rule_id`，`rule_version: 1`，同时递增 `rule_pack_version` 并补齐三类夹具。
- **修正（patch）**：错别字、引用 URL 更新、限制说明澄清，且**不改变匹配结果**。`rule_version` 可不变，`rule_pack_version` 递增 patch。
- **行为变更（minor）**：符号、语言、匹配方式、用途/操作、参数提取或证据要求变化。必须递增 `rule_version`，`rule_pack_version` 递增 minor，并增加/更新正例、负例、边界例。
- **停用**：`enabled: false` 并保留历史，不删除（审计需要）。
- **删除或替换（major）**：删除规则、改变 `rule_id`、合并规则或改变包 ID。必须：
  - 在 `CHANGELOG` 和规则包说明中列出旧→新映射；
  - 至少保留一个版本的弃用说明；
  - 不得静默删除后让历史扫描结果失去追溯；
  - 若数据库/报告字段依赖规则 ID，先评估兼容性。

### 5.3 提交清单

- [ ] 规则 YAML/JSON 和 `rule_version` 变更；
- [ ] 正例、负例、边界 fixture；
- [ ] 规则来源（标准/官方文档/源码位置）和核验日期；
- [ ] `limitations` 明确写出不能证明什么；
- [ ] 运行 `pytest tests/unit/test_rule_loader.py` 和相关检测测试；
- [ ] 更新 `docs/rules-coverage.md`（规则数量、符号数、包版本）；
- [ ] 更新 `CHANGELOG.md`；
- [ ] 若影响 PQC/Guomi 策略，更新对应策略文档和覆盖矩阵。

### 5.4 质量门

内置与外部包共用：

- `api_detection` 必须有至少一个符号、正例、负例、边界例、证据要求和限制；
- `algorithm_registry` 不能带匹配符号；
- `library` 不能带匹配符号；
- `protocol`/`policy` 规则在当前引擎不支持，加载即失败；
- Python 规则禁止裸 `call`；
- 包内 `rule_id` 唯一，全局 `rule_id` 唯一；
- `min_engine_version` 不得高于当前引擎。

### 5.5 评审必须检查

- [ ] 正例、负例、边界三类夹具齐备，且正例覆盖每个符号；
- [ ] `confidence_requirement` 与 `evidence_requirements` 匹配（`SOURCE_TEXT` 不能支撑 C2；C3 必须有数据流证据且检测器能证明）；
- [ ] `match_kind` 与语言匹配；
- [ ] `semantic.algorithm` / `usage` / `operation_type` 不靠库名、变量名或注释臆测；方向未定时写 `unknown`，不选择算法的 API 写 `not_applicable`，构造器写 `configuration`；
- [ ] C3 规则只使用检测器生成的内部伪符号，正例在同一作用域内证明局部绑定；
- [ ] 正例断言语义依据，负例整体零命中，动态参数保持 `unknown_reason` 并写入 `limitations`；`algorithm` / `usage` / `operation` / `source_parse` 未定时进入 `unknown_fields` 与 `needs_review`；`not_applicable` 与 `configuration` 的断言应确认不进入 `unknown_fields`；
- [ ] `limitations` 写清了「没有证明什么」，且不是模板复制；
- [ ] `references` 可核查（标准编号 / 官方文档版本 / 上游头文件路径）；
- [ ] 未把单条规则宣传为「完整覆盖」或「准确率 N%」。

### 5.6 发布与回滚

1. 规则变更随下一个版本发布，不从主分支直接覆盖用户安装；
2. 发布说明列出包版本、规则版本和迁移影响；
3. 用户可用 `cryptaloom rules list --verbose` 核对实际加载版本；
4. 回滚时恢复上一版本 wheel/规则包，不修改历史扫描记录；
5. 若规则变更导致误报，优先修正规则并增加负例，不要删除用户已经产生的报告。

## 6. 外部规则包（插件）

CryptaLoom 的“插件”是**数据型规则包**，不是可执行 Python 插件。外部包不能注册新代码、不能执行命令、不能修改服务层；它只能声明额外的检测规则，并与内置规则一起通过 Pydantic 模型、质量门和重复 ID 校验。

### 6.1 加载方式

```powershell
$env:CRYPTALOOM_RULE_PACKS = "D:\rules\team-pack;D:\rules\vendor-pack"
cryptaloom rules list --verbose
```

```bash
export CRYPTALOOM_RULE_PACKS="$HOME/rules/team-pack:$HOME/rules/vendor-pack"
cryptaloom rules list --verbose
```

变量值是操作系统路径分隔符分隔的目录列表（Windows `;`，Linux `:`）。每个目录下的所有 `.yaml`、`.yml`、`.json` 文件都会被当作独立 pack 加载。

加载顺序：内置包先加载，外部包按文件名排序后追加。CLI、API、`rules list`、`doctor` 和扫描使用同一个 `build_runtime_registry()`。

### 6.2 失败语义

以下任一情况会**启动失败**，不会部分应用：

- 目录不存在或为空；
- YAML/JSON 语法错误或不符合规则包 Schema；
- `min_engine_version` 高于当前 `cryptaloom --version`；
- 外部包与内置包 `rule_pack_id` 相同；
- 两个包声明同一 `rule_id`；
- `api_detection` 规则缺符号、正例、负例、边界例、证据要求、限制或引用；
- `algorithm_registry`/`library` 规则缺对应 payload，或把符号塞进登记规则。

CLI 会以 `error: ...` 和配置错误退出码退出；`serve` 会在绑定端口前失败。这样可以避免“部分规则生效”导致不可复现的扫描结果。

### 6.3 最小外部包

```yaml
rule_pack_id: example.python.sha256
rule_pack_version: 1.0.0
description: Example external pack
min_engine_version: 1.0.0

rules:
  - rule_id: example.python.sha256.constructor
    rule_version: 1
    rule_type: api_detection
    language: python
    library: hashlib
    symbols:
      - hashlib.sha256
    match_kind: qualified_call
    semantic:
      algorithm: sha256
      usage: message_digest
      operation: hash_construction
      operation_type: hash
    confidence_requirement: C2
    evidence_requirements:
      - AST_CALL
    limitations:
      - A call to hashlib.sha256 does not prove the digest protects a security decision.
    references:
      - identifier: Python docs
        title: hashlib
        url: https://docs.python.org/3/library/hashlib.html
    tests:
      positive:
        - fixtures/positive.py
      negative:
        - fixtures/negative.py
      boundary:
        - fixtures/boundary.py
```

`tests` 中的路径是相对于 pack 作者的测试仓库；运行时模型只要求声明非空，不会执行或读取这些文件。发布外部包前，作者必须自己运行正例、负例和边界测试。

### 6.4 标识符与版本

- `rule_pack_id` 只能是小写字母开头的 `a-z0-9._-` 组合；
- `rule_pack_version` 必须是 `X.Y.Z`；
- `rule_id` 必须全局唯一，建议 `<vendor>.<language>.<algorithm>.<api>`；
- `rule_version` 是整数，规则语义或匹配范围变化时递增；
- `min_engine_version` 只能声明**实际依赖**的最低引擎版本，不要一律写 `99.0.0` 来“锁死”。

### 6.5 外部包自身规则

- 匹配契约与字段要求同第 2 节：Python 只允许 `qualified_call`，C/C++ 用 `call`，符号必须精确，语义诚实写 `unknown`，每条规则写明不能证明什么；
- 外部包作者独立维护版本；CryptaLoom 只负责加载和校验。不要在核心仓库中加入未经用户明确启用的外部目录；CI 不自动拉取网络规则包；
- 开发与验证流程：在独立目录创建 pack 与三类 fixture → `cryptaloom rules validate <pack> --fixtures-root <repo>` 确认声明/质量门/ID 与夹具路径 → `rules list --verbose` 确认加载 → 在测试项目扫描核对位置/参数/证据/限制 → 运行自己的 fixture 测试或内置质量测试 → 在 PR/发布说明记录 pack id、版本、变更、来源与验证日期 → 发布保留旧包、按版本升级，不覆盖已发布版本。

### 6.6 安全边界

- 外部包是数据，不是代码；如果某个需求必须写 Python 逻辑，应该走核心仓库的代码评审和 ADR，而不是插件。
- 不提供远程下载、插件市场或自动更新；用户必须显式设置目录。
- 规则包中的 URL、标题和描述会进入报告，不能包含密钥、客户名或未公开漏洞细节。
- 外部包的发现仍然是静态识别，不产生风险评分、合规结论或运行时证明。

## 7. 命名词表

| 维度 | 取值来源 |
|---|---|
| `rule_type` | `RuleType` |
| `language` | `SourceLanguage` |
| `match_kind` | `MatchKind` |
| `semantic.usage` | `UsageType` |
| `semantic.operation_type` | `OperationType` |
| `evidence_requirements` | `EvidenceType` |
| `confidence_requirement` | `ConfidenceLevel` |

`tests/unit/test_rule_schema.py::TestVocabularyParity` 保证 JSON Schema 与 Python 枚举完全一致：改一处必须改另一处，否则 CI 失败。

## 8. 扩展路线

| 能力 | 状态 |
|---|---|
| 规则包加载、版本校验、启停 | ✅ v0.2 |
| Python AST / Tree-sitter C/C++ 解析与符号匹配 | ✅ v0.2 |
| 规则 ↔ 夹具矩阵自动验证 | ✅ v0.2 |
| 语义规则（用途/参数提取、C0–C3 证据与状态） | ✅ v0.3 |
| 清单解析与图边（`DEPENDENCY_MANIFEST` 证据，由 inventory 产生，不写进规则包） | ✅ v0.4 |
| 跨扫描去重资产、报告与八页 UI | ✅ v0.5 资产/报告；v0.6 增加 PQC 评估页；v0.7 增加 Guomi 评估页与证书/TLCP/工具证据 |
| 配置与依赖清单检测规则（`CONFIGURATION` / 清单符号匹配） | 后续阶段 |
| 策略规则包（PQC / Guomi） | v0.6 / v0.7 |
| 规则包签名与来源校验 | v1.0 议题 |

## 9. 常见失败与含义

| 报错关键字 | 含义 | 处理 |
|---|---|---|
| `must declare at least one symbol` | `api_detection` 没有 `symbols` | 补符号 |
| `must reference a boundary fixture` | 缺边界夹具 | 补 `tests.boundary` |
| `must declare match_kind` | 缺匹配契约 | 按语言补 `qualified_call` / `call` |
| `must cite at least one reference` | 无来源 | 补 `references` |
| `must state what they cannot prove` | 缺 `limitations` | 写清不能证明什么 |
| `python rules must use qualified_call` | Python 规则用了 `call` | 改成完整限定名 + `qualified_call` |
| `c/c++ rules must use call matching` | C/C++ 规则用了 `qualified_call` | 改成裸函数名 + `call` |
| `defined in both` | 同一 `rule_id` 出现在两个包 | 重命名，`rule_id` 全库唯一 |
| `pack requires engine >=` | `min_engine_version` 高于当前引擎 | 升级引擎或降低该字段 |

---

<a id="quickstart"></a>

## 规则开发快速开始

| 项目 | 内容 |
|---|---|
| 适用读者 | 想给 CryptaLoom 增加一条检测规则的外部贡献者 |
| 工作模板 | [`rules/_examples/minimal-python-pack`](../rules/_examples/minimal-python-pack) |
| 完整契约 | [rules-authoring.md](rules-authoring.md)（字段、质量门、版本、外部包） |
| Schema | [`rules/_schema/rule-pack.schema.json`](../rules/_schema/rule-pack.schema.json) |
| 校验命令 | `cryptaloom rules validate` |

规则是**数据，不是可执行插件**：它只能声明符号、语义、证据要求和夹具，不能注册新检测器、执行命令或修改服务层。当前不提供插件市场、账号系统或远程自动更新。

---

### 1. 复制最小模板

```powershell
Copy-Item -Recurse rules\_examples\minimal-python-pack $env:TEMP\my-first-pack
```

```bash
cp -r rules/_examples/minimal-python-pack /tmp/my-first-pack
```

模板包含：

```text
rule-pack.yaml
fixtures/positive.py
fixtures/negative.py
fixtures/boundary.py
```

先不要改符号，直接验证它。预期输出：

```text
validated 1 rule packs (1 rules: 1 api_detection, 0 algorithms, 0 libraries)
```

### 2. 选一条真实 API，写最小规则

一条 `api_detection` 规则至少要有这些字段：

```yaml
rule_pack_id: example.python.hashlib_sha256      # 全库唯一，a-z0-9._-
rule_pack_version: 1.0.0                         # 语义化版本
description: 一句话说明这个包识别什么
min_engine_version: 1.2.0                        # 不能高于当前引擎
rules:
  - rule_id: example.python.hashlib_sha256.constructor  # 全库唯一，建议含包前缀
    rule_version: 1
    rule_type: api_detection
    language: python
    library: hashlib
    symbols: [hashlib.sha256]                    # 完整限定名，禁止通配/正则
    match_kind: qualified_call                   # Python 必须用这个
    semantic:
      algorithm: sha256
      usage: message_digest
      operation: hash_construction
      operation_type: hash
    confidence_requirement: C2
    evidence_requirements: [AST_CALL]
    limitations:
      - "构造 sha256 对象不等于摘要已计算或用于安全决策。"
      - "未解析 update() 的字节内容，也未区分同名自研函数。"
    references:
      - identifier: python-hashlib
        title: "Python docs: hashlib"
        version: "3.14"
        url: "https://docs.python.org/3/library/hashlib.html"
    tests:
      positive: [rules/_examples/minimal-python-pack/fixtures/positive.py]
      negative: [rules/_examples/minimal-python-pack/fixtures/negative.py]
      boundary: [rules/_examples/minimal-python-pack/fixtures/boundary.py]
    enabled: true
```

#### 字段速查

| 字段 | 要求 |
|---|---|
| `rule_id` | 全局唯一；小写点分；建议 `crypto./vendor.<语言>.<库>.<用途>` |
| `rule_type` | `api_detection` / `algorithm_registry` / `library`；`protocol`/`policy` 当前不支持 |
| `language` + `match_kind` | Python=`qualified_call`；C/C++=`call`；C++ 类型引用=`type_reference`；Java=`java_method` |
| `symbols` | 精确符号，不含括号；Python 用完整限定名，Java 用 `Type.method` |
| `semantic.algorithm` | 符号锁定算法时写具体值；由参数决定但不可证明写 `unknown`；不选择算法写 `not_applicable` |
| `semantic.usage` / `operation_type` | 方向未定写 `unknown`；构造参数对象写 `configuration`；不要从变量名猜 |
| `confidence_requirement` + `evidence_requirements` | C2 至少 `AST_CALL`；C3 必须有 `DATA_FLOW` 且检测器能证明局部绑定 |
| `limitations` | 至少一条，写“不能证明什么”，不能只抄模板句 |
| `references` | 至少一条可核查来源（官方文档、标准编号、上游头文件） |
| `tests.positive/negative/boundary` | 三项都非空；正例覆盖每个符号；负例整文件零命中 |

注册表规则（`algorithm_registry` / `library`）不需要夹具，但必须带 `algorithm_entry` / `library_entry`，且不能声明 `symbols`。

### 3. 写三个夹具

#### 正例

必须真实调用每个符号，且能被当前语言匹配器解析：

```python
import hashlib


def digest_demo(payload: bytes) -> bytes:
    return hashlib.sha256(payload).digest()
```

#### 负例

整文件必须零命中。至少覆盖注释、字符串、同名自研函数和“只导入不调用”：

```python
"""Mentions hashlib.sha256 but does not call it."""


def sha256(value: str) -> str:
    return value[::-1]


DOCUMENTATION = "hashlib.sha256() would be called here."
MESSAGE = sha256("not a digest")
```

#### 边界例

边界例不是“另一个正例”，而是记录当前能力**做不到**的形态，例如：

```python
import hashlib


def dynamic_constructor():
    return getattr(hashlib, "sha256")  # 动态取属性，不升级为构造调用
```

边界文件可以产生零命中；如果会产生命中，必须在规则评审中解释每个命中来自哪条证据。

### 4. 本地验证

#### 规则结构、质量门、ID 冲突

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml
```

`rules validate` 会做与运行时相同的 Pydantic 解析、质量门和全局 `rule_id` / `rule_pack_id` 冲突检查。没有传路径时校验内置 30 个包。

#### 夹具文件是否真的存在

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml --fixtures-root .
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml --fixtures-root .
```

`--fixtures-root` 会把 `tests.*` 中的相对路径按该目录解析；任一文件缺失即失败。外部包如果夹具不在仓库根下，传入自己的根目录。

#### 行为验证

```powershell
.\.venv\Scripts\python.exe -m pytest tests\integration\test_rule_coverage.py -q
.\.venv\Scripts\python.exe -m pytest tests\integration\test_semantic_rules.py -q
```

```bash
.venv/bin/python -m pytest tests/integration/test_rule_coverage.py tests/integration/test_semantic_rules.py -q
```

`rules validate` 只证明声明完整、可加载、无冲突；它**不运行检测器**。正例是否命中、负例是否零命中、边界的命中数是否符合登记，由 `test_rule_coverage.py` 证明。提交前必须两类都跑。

#### 机器可读输出

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate --json
```

返回 `valid`、候选包数/规则数、错误列表；校验失败退出码为 `2`。

### 5. 常见拒绝与修正

| 报错/现象 | 原因 | 修正 |
|---|---|---|
| `must declare at least one symbol` | 检测规则没写 `symbols` | 补精确符号 |
| `must reference a boundary fixture` | 缺边界例 | 补 `tests.boundary` |
| `must declare match_kind` | 没写匹配契约 | 按语言补 |
| `must cite at least one reference` | 没来源 | 补官方文档/标准 |
| `must state what they cannot prove` | 缺限制 | 写清不能证明什么 |
| `python rules must use qualified_call` | Python 用了 `call` | 改成完整限定名 |
| `c/c++ rules must use call matching` | C/C++ 用了 `qualified_call` | 改成裸函数名 + `call` |
| `defined in both` | `rule_id` 重复 | 换唯一 ID |
| `positive fixture not found` | 夹具路径不存在 | 改路径或补文件 |
| `pack requires engine >=` | `min_engine_version` 过高 | 降低或升级引擎 |

缺失必要测试的规则**无法通过验证**：删掉 `tests.boundary`、把 `tests.positive` 设为空，或声明一个不存在的夹具路径，`rules validate` 都会拒绝。

### 6. 版本、兼容与弃用

| 层级 | 何时变更 |
|---|---|
| `rule_pack_version` | 包内新增/删除/重命名规则，或质量门/依赖变化 |
| `rule_version` | 该规则的符号、语义、证据要求或限制变化 |
| `min_engine_version` | 规则实际依赖的最低引擎版本；不要写 `99.0.0` 锁死 |
| 引擎版本 | 加载器、匹配语义或报告契约变化 |

- **新增**：新 `rule_id`，`rule_version: 1`，补三类夹具，提升包 minor。
- **修正**：不改变匹配结果时可保留 `rule_version`，提升包 patch。
- **行为变更**：提升 `rule_version` 和包 minor，更新三类夹具。
- **停用**：`enabled: false` 并保留历史；不删除。
- **删除/替换**：在 `CHANGELOG` 和包说明写出旧→新映射，至少保留一个版本的弃用说明，不能静默删除。

外部包同样走 `load_rule_pack` 与 `RuleRegistry` 校验；与内置包 ID 冲突、`min_engine_version` 过高、缺质量门字段都会**启动失败**，不会部分生效。

### 7. 提交与评审

提交前：

- [ ] 规则 YAML、`rule_version`、`rule_pack_version` 已更新；
- [ ] 正例覆盖每个符号，负例整文件零命中，边界例记录限制；
- [ ] `rules validate --fixtures-root .` 通过；
- [ ] `test_rule_coverage.py` 与 `test_semantic_rules.py` 通过；
- [ ] 更新 `docs/rules-coverage.md` 与 `CHANGELOG.md`；
- [ ] `limitations` 写清不能证明什么，`references` 可核查；
- [ ] 没有把静态识别宣传成运行时证明或完整覆盖。

提交说明使用 `feat(rules): ...` / `fix(rules): ...`，并在 PR 描述中写：规则 ID、包版本、来源、验证日期、夹具路径、已知边界。Issue/PR 模板见 [.github](../.github)。
