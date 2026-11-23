# 规则包编写指南（v0.2–v0.7 基线；v1.1.7 仍适用）

| 项目 | 内容 |
|---|---|
| 状态 | v0.7 沿用已实现的加载器、注册表、Schema、Python/C/C++ 检测器、语义求值器、受限 C3 与库存图解析；规则为 10 包 / **253 条**（194 检测 / 47 算法 / 12 库，**365 个检测符号**），v0.7 新增 GmSSL SM4 AEAD、SM9、ZUC、X.509 检测规则并扩充 SM4 模式符号；2026-11-22 新增 Mbed TLS / libsodium / wolfSSL 三个独立 C 包，v1.1.4/v1.1.5 又补 wolfSSL RNG、libsodium sealed box、stdlib `random.secrets`、cryptography EC keygen 与 secrets 库登记；v1.2 质量加固（2026-11-23）新增 87 条 Python 检测规则与 23 条算法登记 |
| Schema | [`rules/_schema/rule-pack.schema.json`](../rules/_schema/rule-pack.schema.json) |
| 模板 | [`rules/_examples/template-rule-pack.yaml`](../rules/_examples/template-rule-pack.yaml)（`enabled: false`，不参与运行） |
| Python 契约 | `cryptaloom.core.models.RuleDefinition` / `RulePack` / `SemanticEvidence` |
| 内置包 | `src/cryptaloom/rules/packs/*.yaml`（10 包 / **253 条**规则 = 194 检测 / 47 算法 / 12 库，**365 个检测符号**，见 `docs/rules-coverage.md`） |
| 相关测试 | `test_rule_schema.py`、`test_rule_loader.py`、`test_rule_registry.py`、`test_rule_coverage.py`、`test_semantic_rules.py`、`test_semantic_models.py` |

本文档描述**一条规则要进仓库必须满足什么**。规则是真实执行的：写错符号就会漏报，写着宽泛匹配就会污染命中量；语义规则还必须说明用途依据和未知边界。每条要求都由代码或测试强制，不是建议。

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

规则作者**不能**通过声明 `sign` 来覆盖未知接收者；伪符号由检测器在证明绑定后发出。绑定条件与边界见 `docs/semantics.md` §4 与 ADR-0007。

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
| `call` | **仅 C / C++** | 与 `call_expression` 的函数名精确比较（`identifier`、`field_expression`、C++ `qualified_identifier`）。不做宏展开、不做 `#include` 推理 |

两条硬约束（`RuleDefinition._check_match_kind` 强制）：

- Python 规则**不得**用 `call`。裸名 `sign` 会在任何项目里匹配任何对象的同名方法，这正是 v0.2 禁止的「为扩大命中量而放宽匹配」。
- C/C++ 规则**不得**用 `qualified_call`。这些 API 没有 Python 那种 import 绑定，`::` 限定由 C++ 查询单独处理。

`effective_match_kind` 会给出实际使用的比较方式（未显式声明时 Python 默认 `qualified_call`，C/C++ 默认 `call`），但 `api_detection` 规则必须显式写出来。

### 2.5 `symbols` 的写法

| 语言 | 写法 | 示例 |
|---|---|---|
| Python | **完整限定名**，从模块根开始，不含 `python.` 前缀 | `hashlib.md5`、`Crypto.Cipher.AES.new`、`cryptography.hazmat.primitives.asymmetric.padding.PSS` |
| C/C++ | **裸函数名**，不含命名空间、不含括号 | `EVP_DigestSignInit`、`sm4_cbc_encrypt_blocks` |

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
6. C3 规则的正例必须在**同一作用域**内用已知工厂创建接收者；变量复用导致目标歧义时应改成独立变量名，而不是放宽绑定规则。负例应包含裸方法名、未知接收者、字符串/注释中的 API 名。

## 4. 本地校验

```powershell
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

1. **新增规则**：新 `rule_id`，`rule_version: 1`；
2. **修改符号/语义/`match_kind`**：`rule_version + 1`，并在提交说明中写理由；
3. **仅修正文案/笔误**：可不递增，但需在提交说明中标注；
4. **停用规则**：`enabled: false` 并保留历史，不删除（审计需要）；
5. **新增/升级规则包**：递增 `rule_pack_version`；扫描记录会写入该版本号，历史 finding 因此可回溯；
6. **提升 `min_engine_version`**：加载器会拒绝在更低版本引擎上加载该包，避免"规则已更新、代码没更新"的静默不一致。

评审必须检查：

- [ ] 正例、负例、边界三类夹具齐备，且正例覆盖每个符号；
- [ ] `confidence_requirement` 与 `evidence_requirements` 匹配（`SOURCE_TEXT` 不能支撑 C2；C3 必须有数据流证据且检测器能证明）；
- [ ] `match_kind` 与语言匹配；
- [ ] `semantic.algorithm` / `usage` / `operation_type` 不靠库名、变量名或注释臆测；方向未定时写 `unknown`，不选择算法的 API 写 `not_applicable`，构造器写 `configuration`；
- [ ] C3 规则只使用检测器生成的内部伪符号，正例在同一作用域内证明局部绑定；
- [ ] 正例断言语义依据，负例整体零命中，动态参数保持 `unknown_reason` 并写入 `limitations`；`algorithm` / `usage` / `operation` / `source_parse` 未定时进入 `unknown_fields` 与 `needs_review`；`not_applicable` 与 `configuration` 的断言应确认不进入 `unknown_fields`；
- [ ] `limitations` 写清了「没有证明什么」，且不是模板复制；
- [ ] `references` 可核查（标准编号 / 官方文档版本 / 上游头文件路径）；
- [ ] 未把单条规则宣传为「完整覆盖」或「准确率 N%」。

## 6. 命名词表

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

## 7. 扩展路线

| 能力 | 状态 |
|---|---|
| 规则包加载、版本校验、启停 | ✅ v0.2 |
| Python AST / Tree-sitter C/C++ 解析与符号匹配 | ✅ v0.2 |
| 规则 ↔ 夹具矩阵自动验证 | ✅ v0.2 |
| 语义规则（用途/参数提取、C0–C3 证据与状态） | ✅ v0.3 |
| 清单解析与图边（`DEPENDENCY_MANIFEST` 证据，由 inventory 产生，不写进规则包） | ✅ v0.4 |
| 跨扫描去重资产、报告与八页 UI | ✅ v0.5 资产/报告；v0.6 增加 PQC 评估页；v0.7 增加 Guomi 评估页与证书/TLCP/工具证据，由 `inventory.assets` / `services.reports` / `policies.pqc` / `policies.guomi` 实现；检测包随 v0.7 扩充 |
| 配置与依赖清单检测规则（`CONFIGURATION` / 清单符号匹配） | 后续阶段 |
| 策略规则包（PQC / Guomi） | v0.6 / v0.7 |
| 规则包签名与来源校验 | v1.0 议题 |

## 8. 常见失败与含义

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
