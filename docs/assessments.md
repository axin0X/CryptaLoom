# PQC、Guomi、迁移与验证评估

> **合并说明（2026-11-27）：** 四套引擎的契约、输入输出、状态机与限制合并到本文件；它们仍是独立引擎，不能互相替代。
> PQC 与 Guomi 各用独立规则包；迁移计划只读消费两套评估；验证从计划派生任务。候选不是替换指令，计划接受不是迁移完成，单次验证不是系统安全，Guomi 候选不是合规认证。
> 四节可按需阅读：PQC → Guomi → 迁移 → 验证；实现代码与测试路径保留在各节原文中。

<a id="assessment-pqc"></a>

## PQC 迁移评估（v0.6；v1.1.7 未变）

PQC 评估是一个**独立、只读、按资产用途匹配**的策略层。它读取 v0.5 已落库的 `CryptoAsset`，不会读取或改写被扫描源码，不执行目标项目，不访问网络，也不把结果写回数据库或迁移状态。

> PQC 评估回答的是“这个已确认的密码资产如何规划后量子迁移”，不是“当前是否已被攻破”，不是算法合规认证，也不是迁移完成证明。

### 1. 边界与不变量

| 不变量 | 实现 |
|---|---|
| PQC 与检测规则独立 | 规则包位于 `src/cryptaloom/policies/pqc/packs/`，不进入 `rules/` API 检测注册表 |
| 用途优先 | 只按 `algorithm_id + UsageType` 匹配，不按算法名称做一对一替换 |
| 输出只读 | 不修改源码、数据库 schema 或资产；不新增表 |
| 迁移状态独立 | 所有评估固定 `migration_status=not_started` |
| 不宣称当前可攻破 | 所有评估固定 `current_compromise_asserted=false` |
| 证据强度不转风险 | `confidence_level` 原样保留；评估不从 C0–C4 推导风险分 |
| 缺失信息不猜测 | 可选上下文缺失时进入 `unknowns` 和 `manual_review` |
| 确定性 | 资产按 ID 排序；评估 ID 由资产、规则包版本、上下文摘要和规则 ID 生成 |
| 不自动选参数集 | 候选返回标准参数集全集，具体选择需要人工评审与实测 |

### 2. 算法登记

规则包 `1.1.0` 登记 NIST 已标准化的三类算法：

| 算法 ID | 类别 | 允许用途 | 参数集 | 来源 |
|---|---|---|---|---|
| `ml-kem` | key_establishment | `key_encapsulation` | ML-KEM-512/768/1024 | FIPS 203 Final，2024-08-13 |
| `ml-dsa` | signature | `digital_signature`、`signature_verification` | ML-DSA-44/65/87 | FIPS 204 Final，2024-08-13 |
| `slh-dsa` | signature | `digital_signature`、`signature_verification` | SLH-DSA SHA2/SHAKE 128/192/256 s/f | FIPS 205 Final，2024-08-13 |

算法登记不是“此资产已使用该算法”的证据，也不会让传统算法自动消失。加载器在规则包级别强制检查候选存在、候选类别与规则类别一致，因此签名规则不能映射到 ML-KEM，哈希规则也不能映射到签名算法。

### 3. 用途分流

| 规则 | 匹配资产用途 | 结论 | 候选 |
|---|---|---|---|
| `pqc.signature.rsa` | RSA 签名/验证 | `migration_recommended` | ML-DSA、SLH-DSA |
| `pqc.signature.ecdsa_dsa` | EC/ECDSA/DSA/Ed25519 签名/验证 | `migration_recommended` | ML-DSA、SLH-DSA |
| `pqc.key_establishment.rsa` | RSA 公钥加密/解密/密钥交换 | `migration_recommended` | ML-KEM |
| `pqc.key_establishment.ecdh_dh` | EC/ECDH/DH/X25519 密钥交换 | `migration_recommended` | ML-KEM |
| `pqc.hash.sha2_sha3` | SHA-2/SHA-3 摘要、MAC、KDF | `no_unconditional_replacement` | 无 |
| `pqc.hash.extended` | HKDF/PBKDF2/BLAKE2 摘要、MAC、KDF | `no_unconditional_replacement` | 无 |
| `pqc.hash.legacy` | MD5/SHA-1 摘要、MAC | `needs_review`（传统强度问题，不是 PQC 替换） | 无 |
| `pqc.symmetric.aes` | AES 加解密、AEAD | `no_unconditional_replacement` | 无 |
| `pqc.symmetric.chacha20` | ChaCha20 加解密、AEAD | `no_unconditional_replacement` | 无 |
| `pqc.out_of_scope.not_applicable` | `not_applicable` 的随机数/证书/协议上下文 | `no_unconditional_replacement` | 无 |
| `pqc.standardized.ml_kem` | 已标识的 ML-KEM | `context_review` | 无 |
| `pqc.standardized.signatures` | 已标识的 ML-DSA/SLH-DSA | `context_review` | 无 |
| `pqc.fallback.unknown` | 未覆盖算法/用途 | `needs_review` | 无 |

同一个 `rsa` 资产在签名用途下得到 ML-DSA/SLH-DSA 候选，在公钥加密/密钥传输用途下得到 ML-KEM；同一 `ec` 在签名和密钥交换用途下同样分开。SHA-2/SHA-3、HKDF/PBKDF2/BLAKE2、AES 与 ChaCha20 不会生成 PQC 算法替换候选；规则只要求复核其构造、参数、协议与安全目标。

`crypto.algorithms.yaml` 是覆盖矩阵的来源：除显式标记为 v0.7 延期的 SM2/SM3/SM4 组合外，每个已登记算法×用途都必须匹配非 fallback 规则，否则单元测试失败。`not_applicable` 不落入 unknown，因为它表示 API 不选择具体算法，而不是缺少算法事实。

### 4. 上下文与风险因素

可选上下文：

- `data_confidentiality_years`：保护数据需要保密多久；
- `migration_duration_years`：预计迁移周期；
- `deployment_protocol`：实际部署协议；
- `performance_constraints`：性能约束列表；
- `max_signature_bytes` / `max_public_key_bytes` / `max_ciphertext_bytes`：编码后尺寸上限。

由此产生：

- `harvest_now_decrypt_later`：只在**密钥建立/传输**资产且数据保密年限 > 0 时产生，明确注明“不表示当前数据已经被攻破”；
- `migration_duration`：存在迁移周期时产生；
- `migration_window_exceeded`：密钥建立资产且迁移周期大于数据保密期限时产生；
- `candidate_performance_and_size_fit`：存在性能/尺寸约束时进入 unknown，候选附待验证检查，未实测不会自动淘汰；
- `deployment_protocol` / `data_confidentiality_years` / `migration_duration_years`：缺失时进入 unknown，不填默认值。

哈希和对称资产的量子风险模型与签名/KEM 不同，HNDL 不会被误套到哈希、AES 或签名路径。

### 5. 输出契约

单资产 `PQCAssessment` 包含：

- `exposure`：`quantum_vulnerable` / `not_primary_pqc_target` / `already_standardized_pqc` / `unknown`；
- `verdict`：`migration_recommended` / `context_review` / `needs_review` / `no_unconditional_replacement`；
- `migration_status="not_started"` 与 `current_compromise_asserted=false`；
- `rationale`、`risk_factors`、`candidates`、`impacted_components`、`unknowns`、`manual_review`、`limitations`；
- `rule`：规则 ID、版本、理由与版本化来源；
- 每个候选包含标准参数集、前提、影响范围、权衡、尺寸/性能待验证项与来源，且 `requires_manual_decision=true`。

上下文与输出是不可变模型：`assessment_id` 校验资产、规则包版本、上下文摘要和规则 ID，`context_digest` 必须与内嵌上下文一致；项目级完整结果 `PQCProjectAssessment` 的 `total`、资产唯一性和共享上下文由模型校验，且 `total == len(items)`。项目评估 API 支持 `limit`/`offset`，返回独立的 `PQCProjectAssessmentPage`：`total` 是完整计数，`returned == len(items)`，`verdict_counts`/`exposure_counts` 按完整集合求和，`context_scope` 区分 `default` 与 `provided`；分页响应可被同一模型重新校验，不再把切片伪装成完整结果。资产列表/详情明确使用默认上下文，不静默继承 PQC 页面的上下文。

项目级完整结果 `PQCProjectAssessment` 附带规则包版本、上下文摘要、总数和统一限制说明；HTTP 响应使用带 `returned`/`limit`/`offset` 的 `PQCProjectAssessmentPage`，保留完整计数并只分页 `items`。JSON/HTML 报告使用同一评估结果；HTML 不加载外部脚本或远程来源，并包含候选参数集、人工复核和 PQC 规则限制。

### 6. 测试

- `tests/unit/test_pqc_rules.py`：算法登记、来源/版本/理由/三类测试完整性、候选类别、版本闸门、重复 ID、fallback 和 YAML 错误；
- `tests/unit/test_pqc_engine.py`：13 条规则的正/负/边界矩阵、RSA 双用途、Ed25519、not_applicable、SHA-2/AES/ChaCha20 无替换、HNDL 限定、上下文未知、约束检查、确定性、不可变上下文、置信度不转风险、歧义规则拒绝；
- `tests/unit/test_pqc_rules.py`：额外覆盖规则包自洽（verdict/exposure/candidates、类别/用途、加载期 matcher 重叠）和算法登记覆盖矩阵；
- `tests/integration/test_pqc_assessment.py`：真实扫描 → API/报告/CLI，验证上下文、分页（含 `PQCProjectAssessmentPage` 重新校验）、404/422、同一引擎、迁移状态。

规则包中每个算法登记和评估规则都引用对应的正例、负例和边界测试节点；`test_every_algorithm_and_rule_has_sources_rationale_and_all_test_kinds` 在加载时再次核验。

### 7. 明确未实现

- Guomi/SM2/SM3/SM4 策略和结论不在本 profile 内；v0.7 已由独立的 [Guomi 评估](#assessment-guomi) 处理，二者不得互相复用结论；
- v0.8 只在独立编排层并列比较双目标、生成迁移任务 DAG、冲突与人工决定，见 [迁移计划](#assessment-migration)；它不改写本 profile 的 verdict；
- 自动改码、自动参数集选择、证书/协议运行时采集；
- 迁移执行或验证闭环（v0.9）。

上述能力未实现时，界面必须区分“未评估”和“已评估但未迁移”：PQC 评估结果不得解释为已迁移、合规或当前可被攻破；Guomi 也不得被解释为国密合规认证。

---

<a id="assessment-guomi"></a>

## Guomi 国密适配评估（v0.7；v1.1.7 未变）

本节说明 CryptaLoom v0.7 的独立 Guomi 工程评估：它复用 v0.5 的密码资产模型，但不复用 PQC 迁移结论，也不把静态发现解释为国密合规认证。

> **v0.8 双目标说明**：`pqc+guomi` 评估与迁移计划只在编排层并列引用本节的 `GuomiAssessment`，不会改写其 verdict、候选或限制，也不会把 PQC 与 Guomi 候选合并成新的安全结论。混合方案评审、任务 DAG 与人工决定见 [迁移计划](#assessment-migration)。

### 1. 目标与非目标

**目标**

- 按资产算法、用途、参数和可选部署上下文，给出 **SM2 / SM3 / SM4 / SM9 / ZUC / TLCP** 工程候选。
- 把 SM2 的签名、公钥加密、密钥交换和证书用途分开记录。
- 记录 SM4 的模式、填充、认证、密钥长度和 IV/nonce 上下文；缺失即 `unknown`。
- 给出接口、证书、协议、密钥管理、数据格式五类影响，以及前提、权衡、未知项和人工复核。
- 提供 SM2 证书结构/名称链、TLCP 静态配置、GmSSL/Tongsuo/OpenSSL 版本探测的基础证据。
- 规则和来源版本化、可追溯，评估可复现。

**非目标**

- 不输出“已通过国密合规认证”“密码产品认证”“协议安全证明”或“替换完成”。
- 不自动选择参数集、不自动改码、不自动改配置、不发起网络探测。
- 不验证 SM2 证书签名、信任锚、吊销状态、主机名或证书策略。
- 不证明静态配置就是运行时生效值，也不证明端点实际完成 TLCP 握手。
- 不把 PQC 的 `migration_status`、候选或结论复用到 Guomi，反之亦然。

### 2. 独立 profile

| 项目 | 值 |
|---|---|
| profile | `guomi` |
| 规则包 | `cryptaloom.guomi.policy` |
| 规则包版本 | `1.0.0` |
| 最低引擎版本 | `0.7.0` |
| 输出状态 | `evaluated` |
| 合规声明 | 固定 `compliance_claimed=false` |

Guomi 与 PQC 共用 `CryptoAsset`、扫描结果和报告资产快照，但使用不同规则包、不同候选与不同输出契约。资产列表/详情可以同时携带 `pqc_assessment` 与 `guomi_assessment`；两个字段互不覆盖。

### 3. 算法登记

规则包登记 8 个算法/协议族。它们是**候选或复核对象**，不是“资产已经使用”的证据。

| algorithm_id | 名称 | 用途 | 参数集（仅登记，不自动选择） | 主要来源 |
|---|---|---|---|---|
| `sm2` | SM2 | 签名/验签、公钥加密/解密、密钥交换、证书 | `sm2p256v1` | GB/T 32918.1/2/3/4-2016、GB/T 32918.5-2017 |
| `sm9` | SM9 | 签名/验签、加密/解密、密钥交换、KEM | `SM9-GM/T-0044-2025` | GM/T 0044.1–5-2025 |
| `sm3` | SM3 | 摘要、KDF 摘要组件 | `SM3-256` | GB/T 32905-2016 |
| `sm3-hmac` | HMAC-SM3 | MAC | `HMAC-SM3` | GB/T 32905-2016（HMAC 构造另行评审） |
| `sm4` | SM4 | 对称加密/解密、AEAD | `SM4-128` | GB/T 32907-2016 |
| `zuc` | ZUC-128 | 机密性、完整性/MAC | `ZUC-128` | GM/T 0001.1–3-2012 |
| `zuc256` | ZUC-256 | 机密性、完整性/MAC | `ZUC-256` | GM/T 0001.4-2024 |
| `tlcp` | TLCP | 传输层协议 | `TLCP-1.1` | GB/T 38636-2020 |

每个条目都包含 `registry_version`、`rationale`、`preconditions`、五类 `impacts`、`tradeoffs`、`references` 和正/负/边界测试引用。加载器会拒绝缺少这些内容的规则包。

### 4. 用途分流

#### 4.1 SM2 用途

| 资产用途 | 规则示例 | `sm2_role` | 说明 |
|---|---|---|---|
| `digital_signature` / `signature_verification` | `guomi.signature.rsa`、`guomi.signature.ec` | `signature` | 只能评审 SM2/SM9 签名，不能复用加密流程 |
| `public_key_encryption` / `public_key_decryption` | `guomi.key_establishment.rsa` | `public_key_encryption` | 评审 SM2 公钥加密或 SM9 标识加密 |
| `key_exchange` | `guomi.key_establishment.ecdh`、`guomi.key_establishment.rsa` | `key_exchange` | 评审 SM2/SM9 密钥交换；不等同签名 |
| `certificate` | `guomi.certificate.x509`、SM2 标准规则 | `certificate` | 证书结构、链和用途需单独核验 |

同一算法 `rsa` 在签名、公钥加密和密钥交换用途下会得到不同规则、不同候选和不同 `sm2_role`。这由引擎测试和真实扫描集成测试锁定。

#### 4.2 其他用途

- 传统摘要/KDF 摘要 → `sm3`；传统 HMAC → `sm3-hmac`，裸 SM3 不替代 MAC。
- AES/DES/3DES → `sm4`；RC4/ChaCha20 等流密码 → `zuc` / `zuc256`。
- X.509 证书 → `sm2` 证书候选；TLS 协议上下文 → `tlcp`。
- 熵源等 `not_applicable` API → `not_applicable`，但仍需独立评审随机性。
- 已标识的 SM2/SM3/SM4/SM9/ZUC/TLCP → `already_guomi`，只做复核，不生成替换候选。

### 5. 上下文与未知项

`GuomiAssessmentContext` 只有四个可选字段：

| 字段 | 作用 | 缺失行为 |
|---|---|---|
| `deployment_protocol` | 部署协议/TLCP profile | 候选加入 `deployment_protocol` unknown |
| `target_runtime` | `gmssl` / `tongsuo` / `openssl` / `other` / `unknown` | `guomi_candidate` 加入 `target_runtime` unknown |
| `key_management_constraints` | 密钥管理约束（最多 16 项） | 不生成密钥生命周期方案，保留人工复核 |
| `data_format_constraints` | 数据格式约束（最多 16 项） | 要求验证编码、长度与历史兼容性 |

上下文规范化排序后计算 SHA-256，`context_digest` 与 `assessment_id` 绑定审计输入；`context_scope` 在 CLI/API 中标记 `default` 或 `provided`。

引擎保留资产已有的 `unknown_fields`，并补充：

- `unsupported_algorithm_or_usage`（fallback）
- `target_runtime`、`deployment_protocol`
- `sm2_or_sm9_user_id`（SM2/SM9 签名缺少 user_id）
- `sm4_mode`、`sm4_key_size`、`sm4_authentication`（SM4 缺少上下文）
- `zuc_mode`、`zuc_iv_size`（ZUC 缺少模式/IV 上下文）

未知项不会被猜成默认值；它们进入 `manual_review`。

### 6. SM2 证书基础解析

实现位置：`src/cryptaloom/certificates/`。

**支持**

- 单 DER 证书、单 PEM 证书、PEM bundle（多个证书块）。
- 记录 DER 长度与完整 `sha256:` 指纹；`certificate_id` 必须等于指纹。
- 版本、序列号、签名算法 OID/名称、issuer/subject 及规范化 key、有效期、公钥算法/曲线、`is_sm2`、CA 标志、keyUsage、SAN、self-issued、解析警告。
- 链只按 issuer/subject 名称链接，linkage 记录 `matched_by_name`、`self_issued`、`duplicate_subject`、`issuer_not_in_chain`、`unknown`。
- 坏 PEM 块不会遮蔽同一文件中的好块；单个尾随 DER 字节会报错。

**不支持**

- 不验证 SM2 签名、证书路径、信任锚、吊销（CRL/OCSP）、主机名、证书策略或密钥用途合规性。
- 名称链完整不等于可信链；`linkage_complete` 只表示名称链接未发现断点。
- 多个 `--certificate` 文件各自解析、各自建链，不做跨文件链接；需要完整层级时请把同一链的证书放在一个 PEM bundle 中。
- 不支持把多个 DER 证书直接拼接成一个字节流；请使用 PEM bundle 或分开传入。

CLI 通过 `--certificate PATH`（可重复）输出 `CertificateSummary`；文件读取失败、解析失败或链不完整记为 `partial`，错误原文保留，不静默丢弃。路径和诊断错误不套用 `ShortText` 的 200 字符显示上限，避免长路径本身把证据摘要变成校验失败。

### 7. TLCP 静态配置检查

实现位置：`src/cryptaloom/adapters/tlcp.py`。

**支持**

- OpenSSL 风格 `key = value`、nginx/apache 风格 directive、section 栈、引号、分号和注释。
- 识别 `protocols`、`ciphers`、`curves`、`certificate`、`private_key`、`verify_client`、`verify_depth`、`conf_command`。
- 支持 `ssl_conf_command Ciphersuites ...` 这类嵌套套件命令；未识别的 `ssl_*`/`tls_*`/`tlcp_*` directive 保留在 `unknown_keys`，不会静默丢弃。
- Windows 盘符路径（`C:\pki\leaf.pem`、`C:/pki/leaf.pem`）和带空格的引号路径不会被冒号分隔逻辑截断。
- 报告包含 `report_id`（`gmtlcp_` 前缀）、内容 SHA-256、值及来源行、findings、section 数、未知键和证据范围。
- findings 覆盖未发现 TLCP、过时协议、无国密密码套件标记、证书缺少私钥、曲线证据缺失等。
- `has_tlcp_evidence` 只在 protocols/ciphers 中出现 TLCP/SM2/SM4/GMSSL 时为真。

**边界**

- 只读静态文本；不建立网络连接、不验证运行时生效值、不验证证书与私钥匹配、不执行握手。
- 用户显式传入 `--tlcp-config` 才检查；本版本没有端点探测开关。
- 端点探测属于后续版本能力；即使未来增加，也必须显式授权目标并记录范围。

### 8. 外部工具探测与降级

实现位置：`src/cryptaloom/adapters/guomi_tools.py`。

- 仅在用户显式传入 `--probe-tools` 时探测本机 `gmssl`、`tongsuo`、`openssl`。
- 只执行 `<tool> --version`，超时 5 秒，`shell=False`，不下载、不安装、不联网、不执行密码运算。
- 状态：`available`（解析到版本）、`version_unknown`（存在但版本不可解析，或无法执行）、`absent`（未找到；显式路径不存在时也归入此状态，不回退到同名 PATH 查找）。
- 能力标记仅由工具名称/版本元数据推断：GmSSL 含 SM2/SM3/SM4/SM9/ZUC/TLCP/X.509/SM4-AEAD/SM9-KEM；Tongsuo 与 OpenSSL 为更保守子集。
- 缺失或版本未知时，评估降级为规则、证书和 TLCP 静态证据，并保留 `TOOL_LIMITATION`。

能力标记不是第三方认证，也不代表逐项 API 已可用。

### 9. 输出契约

`GuomiAssessment` 关键字段：

| 字段 | 含义 |
|---|---|
| `profile` | 固定 `guomi` |
| `status` | 固定 `evaluated` |
| `exposure` | `traditional_algorithm` / `guomi_algorithm` / `not_guomi_target` / `unknown` |
| `verdict` | `guomi_candidate` / `already_guomi` / `needs_review` / `not_applicable` |
| `compliance_claimed` | 固定 `false` |
| `sm2_role` | 仅 `signature` / `key_exchange` / `public_key_encryption` / `certificate`；无 SM2 用途或 fallback 时为 null |
| `candidates` | 算法、角色、参数集登记、理由、前提、五类影响、权衡、约束检查、来源；`requires_manual_decision=true` |
| `unknowns` / `manual_review` / `limitations` | 未知事实、人工复核和证据边界 |
| `rule` | `rule_id`、版本、理由、来源 |
| `context_digest` / `assessment_id` | 上下文摘要与审计身份绑定 |

`GuomiProjectAssessment` 增加 `verdict_counts`、`exposure_counts` 和项目级 limitation；API 分页使用 `GuomiProjectAssessmentPage`，保留完整 `total`/计数，只分页 `items`。

### 10. 入口

| 入口 | 行为 |
|---|---|
| `cryptaloom assess guomi PROJECT_ID` | 文本摘要或 `--json`；支持 `--protocol`、`--target-runtime`、`--key-constraint`、`--data-format`、`--certificate`、`--tlcp-config`、`--probe-tools` |
| `POST /api/projects/{project_id}/assessments/guomi` | 可选上下文对象；`limit`/`offset` 分页；不存在项目 404，非法字段 422 |
| `GET /api/assets` / `GET /api/assets/{asset_id}` | 每项含默认上下文 Guomi 评估 |
| JSON/HTML 报告 | 项目级 Guomi 摘要 + 逐资产 `guomi_assessment` + 详情中的候选/五类影响/未知/复核/限制 |
| Web `#/guomi` | 项目选择、上下文表单、结论分布、SM2 用途、候选与五类影响、未知/复核、来源 |

证书、TLCP 和工具探测证据目前通过 CLI 显式提供，不进入项目级 API 响应；这避免把本地文件路径或工具探测结果无意暴露给 Web 客户端。

### 11. 测试与可复现性

| 层次 | 覆盖 |
|---|---|
| 规则/引擎 | 135 个用例：23 条规则正/负/边界、8 个算法登记、SM2 四用途 role、五类 impact、SM4/ZUC/SM9 unknown、上下文审计绑定、与 PQC 独立 |
| 复杂样例 | 10 个用例：528 个算法/用途路由矩阵、5,000 个混合资产、209 张证书层级、120 section TLCP、分页契约 |
| 证书 | 32 个用例：结构、KU/CA、完整链、leaf-only、重复 subject、坏 PEM、尾随 DER、ID、时区、v1 RSA、坏时间、长字段、多字节 OID、2,000 次确定性变异 |
| TLCP/工具 | 16 个用例：OpenSSL/nginx 语法、Windows 盘符/引号路径、findings、无 TLCP、证书/私钥配对、显式路径探测 |
| 集成 | 6 个用例：真实扫描 API 分页、资产列表/详情、CLI JSON/文本、坏证书与 TLCP 配置降级、HTML 报告 |
| 前端 | Guomi 页面真实请求、候选/影响展示、失败不渲染假数据；资产抽屉默认上下文 |

所有规则引用的测试路径都在规则包中可核查。测试不依赖本机安装 OpenSSL/GmSSL。

### 12. 明确限制

- 静态分析不能证明代码在运行时执行，也不能证明所有路径已覆盖。
- Guomi 候选不是替换指令，参数集登记不代表选型。
- 证书名称链不是信任链；TLCP 静态配置不是握手结果。
- 多文件证书只各自建链，不做跨文件链接；拼接 DER bundle 不支持，完整层级请使用同一 PEM bundle。
- API 的 `limit` 只减少分页序列化，项目评估仍需遍历全部资产以保留完整计数；10 万级资产需要另行设计流式/预聚合。
- `not_applicable` 是“已判定无具体算法”的哨兵；当前用于协议/证书上下文规则，资产生成器不应把普通未知资产随意标成该哨兵。
- 工具版本探测不是能力测试，也不是供应链认证。
- 任何输出都不构成国密合规认证、密码产品认证或协议安全证明。

---

<a id="assessment-migration"></a>

## 双目标迁移决策与计划编排（v0.8；v1.1.7 未变）

本节说明 CryptaLoom v0.8 的 PQC + Guomi 双目标决策层：它把两套**已经完成、互不改写**的独立评估并列呈现，在两者之上生成差异、共同前置、冲突、混合方案评审要求和人工决策 DAG；它不合并 verdict，不自动选算法或参数集，不修改代码、配置、证书或密钥。

### 1. 目标与非目标

**目标**

- 支持 `pqc`、`guomi`、`pqc+guomi` 三种 profile；后者的逐资产结果同时嵌入 `PQCAssessment` 与 `GuomiAssessment`，不翻译成统一词表。
- 固定输出 7 个差异维度：候选、接口、证书、协议、密钥管理、数据格式、部署；每个维度分别保留两侧声明。
- 从两套候选和上下文生成共享前置任务、阻塞/评审冲突、未知项和混合方案评审要求。
- 生成任务 DAG，表达 `depends_on`、阻塞项和拓扑序；每项任务保留资产与规则追溯。
- 持久化人工接受/拒绝、理由、负责人、状态和计划版本；计划快照生成后不可变。
- 输出 JSON/HTML 迁移路线报告与影响范围图。

**非目标**

- 不把 `pqc+guomi` 解释为一个合并后的算法、协议或安全结论。
- 不因 PQC 与 Guomi 候选同时存在而判定混合方案安全，不自动启用混合密钥建立、双签名或双证书链。
- 不自动选择参数集、不自动改码、不自动改配置、不自动签发/轮换证书或密钥。
- 不把“任务已接受”或“决定已记录”表述为迁移完成；执行与验证闭环属于后续阶段。
- 不宣称合规认证、协议安全证明或运行时行为。

### 2. 分层与数据流

```text
CryptoAsset（v0.5 去重资产）
  ├─ PQCEngine → PQCAssessment（v0.6，保持原契约）
  └─ GuomiEngine → GuomiAssessment（v0.7，保持原契约）
        ↓
DualComparisonEngine（v0.8，只读两套结果）
  → DualAssetAssessment { pqc, guomi, comparison }
        ↓
MigrationPlanner（v0.8）
  → MigrationPlan（不可变快照：tasks / edges / topological_order / impact_graph）
        ↓
MigrationService（人工决策、状态、digest 校验）
  → MigrationPlanView / MigrationPlanPage
        ↓
JSON/HTML 迁移路线报告、`#/migration` 页面
```

组合层不重新执行任一规则，不修改 `verdict`、`exposure`、候选参数集或 unknown。`DualAssetAssessment` 的构造器强制 profile 形状：`pqc` 只能有 PQC，`guomi` 只能有 Guomi，`pqc+guomi` 必须同时有两套评估和 `AssetComparison`。

### 3. 双目标评估契约

| 类型 | 作用 |
|---|---|
| `DualAssetAssessment` | 单资产双目标结果；嵌入完整 `CryptoAsset`、可选 `PQCAssessment`/`GuomiAssessment` 和 `AssetComparison` |
| `DualProjectAssessment` | 项目级不可分页结果；携带两套规则包身份、上下文范围、结论/冲突计数、`compliance_claimed=false` |
| `DualProjectAssessmentPage` | API 分页响应；`total`/`returned`/`limit`/`offset` 自洽，只分页 `items` |
| `TargetOption` | 一侧的原始 verdict、exposure、候选摘要和 unknown；Guomi 候选额外保留 `role`，PQC 候选带 `role` 会被拒绝 |
| `AssetComparison` | 两侧并列结果 + 7 维差异 + 共享前置 + 冲突 + 未知 + 混合方案 |

`compliance_claimed` 在所有双目标响应中固定为 `false`；`pqc_context_scope`/`guomi_context_scope` 分别取 `default`/`provided`/`not_selected`，不因另一侧填写上下文而改变。

### 4. 比较结果

#### 4.1 `outcome`

| 值 | 含义 |
|---|---|
| `complementary` | 两侧均有候选，但用途不属于签名替代或密钥建立联合评审（例如不同用途的补充路径） |
| `alternative` | 两侧均有签名候选；默认是替代目标，只有明确双签名协议与安全证据后才可能并行 |
| `hybrid_review` | 两侧均有密钥建立/封装/公钥加密候选；必须联合评审组合器与协议 profile |
| `single_target` | 只有一侧提出候选；不能推断另一侧等价或可替代 |
| `already_multi_target` | PQC 侧已标准化且 Guomi 侧已是国密算法，无需新增替换候选 |
| `no_action` | PQC `no_unconditional_replacement` 且 Guomi `not_applicable` |
| `unknown` | 其余组合；缺失事实保持未知 |

`outcome` 只是编排分类，不是新的安全结论。

#### 4.2 七个差异维度

`candidate`、`interface`、`certificate`、`protocol`、`key_management`、`data_format`、`deployment` 全部必须出现且唯一。每项同时含 `pqc_summary`、`guomi_summary`、`shared` 与 `difference`：

- PQC 的候选影响文本按关键词归入五个影响维度，原文不改写；部署维度直接取 PQC 上下文的协议、保密年限、迁移周期、性能与尺寸约束。
- Guomi 的接口/证书/协议/密钥管理/数据格式直接取候选的 `impacts`；部署维度取 Guomi 上下文的协议、运行时、密钥管理和数据格式约束。
- 一侧无声明时写“无 PQC/Guomi 候选”，不推断等价；结构化说明缺失时写“规则未提供结构化说明，需人工补齐”。

#### 4.3 共享前置与冲突

共享前置按“两侧同一维度都有声明”生成，并额外生成“共同确认实际部署协议、互操作边界与失败关闭策略”。每个 `SharedPrerequisite` 同时携带两侧 rule id。

冲突类型与严重度：

| 类型 | 严重度 | 触发条件 |
|---|---|---|
| `exclusive_candidates` | `review` | 签名/验签两侧都有候选：默认替代，不默认并行 |
| `hybrid_proof_required` | `blocking` | 密钥交换/封装/公钥加解密两侧都有候选：并列启用不是安全证明 |
| `dual_certificate_chain` | `blocking` | 证书用途两侧都有候选：双链信任锚与路径验证未定义 |
| `deployment_protocol_mismatch` | `blocking` | 两套上下文协议不同：未证明可共存于同一部署路径 |
| `unknown_context` | `review` | 任一侧仍有 unknown：补齐事实后重新评估 |

未知项不填默认值；冲突只生成阻塞/评审门，不自动消除。

### 5. 混合方案规则

规则包 `cryptaloom.migration.dual_target` 1.0.0（最低引擎 `0.8.0`）只含 3 条 curated 混合方案：

| scheme_id | pattern | 组合 | 标准依据 |
|---|---|---|---|
| `mixed.hybrid_key_establishment` | `hybrid_key_establishment` | ML-KEM + SM2/SM9 | FIPS 203、GB/T 32918.3-2016、NIST SP 800-56C Rev.2、NIST IR 8547 |
| `mixed.parallel_signatures` | `parallel_signatures` | ML-DSA/SLH-DSA + SM2/SM9 | FIPS 204/205、GB/T 32918.2-2016、NIST IR 8547 |
| `mixed.dual_certificate_chains` | `dual_certificate_chains` | ML-DSA/SLH-DSA + SM2 | RFC 5280、GB/T 32918.1-2016、NIST IR 8547 |

只有资产用途、PQC 候选集合、Guomi 候选集合都落在规则声明的集合内时才生成 `MixedSchemeAnalysis`。输出固定：

- `status="review_required"`
- `automatic_activation=false`
- `safe_to_enable=false`
- 非空 `protocol_basis`、`required_security_evidence`、`protocol_requirements`、`limitations`

模型没有 `is_safe` 或 `may_enable` 字段。标准只定义原语、密钥派生或迁移原则，不构成任意组合器的安全证明；没有规则依据的组合不输出分析。

### 6. 任务 DAG

#### 6.1 任务来源

每个可行动资产（PQC `migration_recommended`/`context_review`/`needs_review`，Guomi `guomi_candidate`/`needs_review`）最多生成：

| target | phase | kind | 说明 |
|---|---|---|---|
| `shared` | `context` | `shared_prerequisite` | 共同前置；至少两条 trace（PQC + Guomi） |
| `pqc` / `guomi` | `review` | `candidate_review` | 评审候选与 unknown；有共同前置时依赖它 |
| `pqc` / `guomi` | `design` | `design` | 人工设计接口/证书/协议变更；依赖 review |
| `pqc` / `guomi` | `handoff` | `handoff` | 交接人工实施；依赖 design |
| `shared` | `review` | `conflict_gate` | 阻塞冲突门 |
| `shared` | `review` | `protocol_proof` | 混合方案协议/组合器证明评审 |
| `shared` | `review` | `combined_review` | 两侧候选关系的联合评审 |

`PlanTaskSource` 保存 `asset_id`、算法、用途、component/library/protocol 线索和 `TaskTrace`。每条 trace 含 `profile`、`assessment_id`、`rule_id`、`rule_version`、`rule_pack_id/version`、`candidate_ids`；共享任务必须至少两条 trace，定向任务只能追溯匹配 profile。

`TaskBlocker` 类型：`unknown_fact`、`conflict`、`protocol_proof`、`manual_decision`。阻塞项带 `required_evidence`，人工决定记录只解除 `manual_decision` 阻塞。

#### 6.2 DAG 不变量

- 任务 ID 唯一；`depends_on` 只能引用本计划任务，不能自依赖。
- `TaskDependencyEdge` 与全部 `depends_on` 完全一致，不能多也不能少。
- `topological_order` 覆盖全部任务且每项恰好一次；任何依赖必须排在被依赖任务之后。
- 未截断的影响图必须包含全部任务节点；`ImpactGraph` 的边端点必须存在。
- 计划 ID 由 `(project_id, plan_version)` 稳定生成；任务版本必须等于计划版本，任务资产必须属于评估资产集合。

#### 6.3 不可变快照与 digest

`MigrationPlan.input_digest` 覆盖除 `input_digest`、`generated_at`、`status`、`decisions` 外的完整快照，使用排序键、紧凑分隔符的 JSON 计算 `sha256:`。读取时 `MigrationService.view()` 重新计算并比对，不匹配抛 `StorageError`。

同一 `(project_id, plan_version)`：

- 输入完全一致：返回原计划与同一 digest，不重复写库；
- 输入不同：拒绝并要求新计划版本（HTTP 409 / CLI 冲突）；
- 新版本不会改写旧版本快照；重新扫描也不会回写历史计划。

### 7. 人工决定与状态

`PlanDecision` 字段：`decision_id`、`project_id`、`plan_id`、`plan_version`、`task_id`、`decision`（accepted/rejected）、`reason`（3–1000 字符）、`owner`（1–120 字符）、`status`、`decided_at`、`updated_at`。

约束：

- 拒绝必须 `status=not_applicable`，拒绝不是进度；
- 接受不能 `not_applicable`；
- `updated_at >= decided_at`；同一任务重复决定保留首次 `decided_at`，更新 `updated_at`；
- 决定 ID 由 `(project_id, plan_version, task_id)` 稳定生成；主键也是这三元组。

计划状态（`plan_status`，读取时计算）：

| 值 | 条件 |
|---|---|
| `blocked_by_evidence` | 任一任务存在非人工决定的生效阻塞项 |
| `needs_decision` | 无任务或无决定 |
| `decision_in_progress` | 决定数少于任务数 |
| `decisions_recorded` | 每个任务都有决定，且无证据阻塞 |

快照内的 `status` 字段固定为创建态 `needs_decision`；对外展示和报告使用计算后的 `plan_status`。系统没有“迁移完成”状态。

任务有效状态：拒绝 → `not_applicable`；接受且 `done` 但有未满足依赖 → `blocked`；有未满足依赖/生效阻塞 → `blocked`；无决定 → `not_started`；否则取决定状态。

### 8. 报告与影响范围图

`MigrationReportService` 输出 `cryptaloom.migration-report/v1`：

- `plan`：计划 ID、项目、版本、profile、`plan_status`、生成时间、`input_digest`、迁移规则包、上下文范围；
- `rule_packs`：PQC/Guomi 规则包 ID 与版本；
- `summary`：资产、任务、冲突、unknown、混合方案、影响组件、决定计数；
- `route`：拓扑任务 + 决定 + 有效状态 + 未满足依赖 + 被拒祖先 + 生效阻塞；
- `assessment` / `comparisons`：完整双目标评估与逐资产比较；
- `impact_graph`：节点 `asset`/`component`/`library`/`protocol`/`source`/`task`，边 `affects`/`has_task`；
- `controls`：`automatic_code_change=false`、`automatic_config_change=false`、`automatic_mixed_scheme_activation=false`、`validation_loop_implemented=false`。

影响图最多 2,000 节点 / 4,000 边，超出标记 `truncated=true` 并附限制；HTML 最多渲染 1,200 任务和 250 资产比较，超出明确提示改用 JSON。影响关系来自已发现的 component/library/protocol/source 线索，不证明运行时调用。

### 9. 持久化

SQLite schema 升至 **v7**，新增：

| 表 | 关键列 |
|---|---|
| `migration_plans` | `project_id`、`plan_version`、`plan_id`、`profile`、`input_digest`、`generated_at`、`summary`、`snapshot`；`(project_id, plan_version)` 唯一 |
| `migration_plan_decisions` | `project_id`、`plan_version`、`plan_id`、`task_id`、`decision_id`、`decision`、`reason`、`owner`、`status`、`decided_at`、`updated_at`；主键 `(project_id, plan_version, task_id)`，外键级联计划 |

`MigrationPlanRepository` 提供 `add`/`get`/`find`/`list_for_project`/`decisions`/`decision`/`upsert_decision`；`delete_all_data()` 先清理两张新表。计划快照与决定分开保存，因此重新读取时能把历史计划与最新人工决定合并展示，而不改写快照。

### 10. 入口

#### 10.1 API

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/projects/{id}/assessments/combined` | `DualAssessmentRequest`：`profile` + 可选 `pqc_context`/`guomi_context`；`limit` 1–500、`offset` ≥0 |
| `POST` | `/api/projects/{id}/migration-plans` | `MigrationPlanCreateRequest`：`plan_version` + 同一评估上下文；返回 `MigrationPlanPage` |
| `GET` | `/api/projects/{id}/migration-plans` | 计划版本列表 |
| `GET` | `/api/projects/{id}/migration-plans/{version}` | 分页计划页 |
| `GET` | `/api/projects/{id}/migration-plans/{version}/snapshot` | 完整 `MigrationPlanView`（DAG、边、拓扑序、影响图、评估、决定） |
| `PUT` | `/api/projects/{id}/migration-plans/{version}/tasks/{task_id}/decision` | `TaskDecisionRequest`：`decision`、`reason`、`owner`、`status`；返回 `DecisionUpdateResponse` |
| `GET` | `/api/projects/{id}/migration-plans/{version}/report?format=json\|html` | 附件下载，文件名 `cryptaloom-{project}-plan-v{version}.{ext}` |

profile 与上下文必须匹配：`profile=pqc` 携带 `guomi_context`、`profile=guomi` 携带 `pqc_context` 均返回 422。未知字段、负数、非法 plan version 一律 422；不存在项目/计划/任务 404；同版本不同输入 409。

#### 10.2 CLI

```text
cryptaloom plan create PROJECT_ID [--plan-version N] [--profile pqc|guomi|pqc+guomi]
    [PQC 上下文参数] [Guomi 上下文参数] [--json] [--limit N] [--offset N]
cryptaloom plan show PROJECT_ID PLAN_VERSION [--json] [--limit N] [--offset N]
cryptaloom plan decide PROJECT_ID PLAN_VERSION TASK_ID
    --decision accept|reject --reason TEXT --owner TEXT [--status STATUS] [--json]
cryptaloom plan report PROJECT_ID PLAN_VERSION [--format json|html] [--output PATH]
cryptaloom plan list PROJECT_ID [--json]
```

`decide` 默认拒绝 `not_applicable`、接受 `not_started`；显式 `--status` 仍受“拒绝必须 not_applicable、接受不能 not_applicable”约束。

#### 10.3 Web

`#/migration` 页面提供项目/Profile/两套上下文/计划版本表单、双目标比较摘要与逐资产详情（两列独立 verdict、7 维差异、共同前置、冲突、unknown、混合方案限制）、计划摘要、任务表、人工决策表单、JSON/HTML 报告下载和 SVG 影响范围图。影响图最多渲染 120 节点，超出显示截断提示。

### 11. 验收映射

| 任务书要求 | 实现与证据 |
|---|---|
| 支持 `pqc`/`guomi`/`pqc+guomi` | `DualAssetAssessment` 形状校验；集成测试覆盖 profile 错配 422 |
| 同资产并列两套独立评估 | 嵌入原始 `PQCAssessment`/`GuomiAssessment`；测试断言两套 verdict 与候选都存在 |
| 候选差异、接口/证书/协议依赖、部署冲突、共同前置 | 7 维差异、`SharedPrerequisite`、5 类 `PlanConflict`；测试检查 7 维齐全与非空 |
| 迁移任务 DAG | `PlanTask`/`TaskDependencyEdge`/`topological_order`；测试断言依赖先于任务且拓扑覆盖全部 |
| 人工接受/拒绝、理由、负责人、状态、计划版本 | `PlanDecision` + SQLite v7；测试验证接受与拒绝持久化、拒绝 not_applicable |
| 混合方案仅在有规则依据时分析，明确证明与协议适配 | 3 条 curated scheme；字段固定 `review_required`/`automatic_activation=false`/`safe_to_enable=false` |
| 迁移路线报告与影响范围图 | JSON `cryptaloom.migration-report/v1` + 自包含 HTML + SVG 影响图 |
| 不合并 verdict、任务可回溯、冲突未知显式、不自动改码/配置 | 模型/服务/报告 `controls` 与集成测试固定断言 |

测试与全量验证数据见 [v1.0 验收报告](reports/history.md#report-v1.0-acceptance-report)。

### 12. 边界

- 双目标结果不是“两套方案都安全”，也不是“必须同时迁移”。
- 混合方案评审任务只说明需要哪些证据与协议适配，不提供实现、配置或参数集。
- 人工接受只表示计划层同意进入下一步，不表示代码已改、证书已换、协议已上线或验证已通过。
- 计划比较基于扫描发现与用户上下文；未发现的资产、未提供的协议事实不会被推理补齐。
- 影响图是静态线索图，不是运行时调用图或爆炸半径证明。

---

<a id="assessment-validation"></a>

## 迁移验证闭环（v0.9；v1.1.7 未变）

本节说明 CryptaLoom v0.9 的验证层：它把 v0.8 迁移计划中的任务派生为**可执行验证任务**，调用本机已探测到的外部工具或内置适配器，保存环境、命令、退出码、输出摘要和固定输入版本，并用迁移前后扫描差异约束证据状态。验证是**有范围、有环境、可复现**的测试记录，不是全系统安全证明。

### 1. 目标与非目标

**目标**

- 从不可变迁移计划派生验证任务，保留计划任务、资产、模板和适配器的追溯关系。
- 提供签名/验签、公钥加密/解密、KEM 封装/解封装、TLS 握手四类固定模板。
- 只使用真实探测到版本与能力的工具；缺失、版本失败或能力不可读时显式降级。
- 保存测试环境、命令（脱敏 argv）、退出码、stdout/stderr 摘要与 digest、固定输入版本和结果。
- 仅在调用方显式授权一个 `HOST:PORT` 时执行协议握手；未授权不建立任何连接。
- 比较迁移前后扫描资产，区分 `migrated`、`remaining`、`uncovered`、`new`、`removed`。
- 用六态验证状态与测试范围披露约束结论，迁移状态由证据更新，不由点击直接完成。

**非目标**

- 不把某项测试通过解释为整个项目、协议或部署路径安全；`system_security_claimed` 固定为 `false`。
- 不自动修改源码、配置、证书、密钥或部署；不执行远程探测扫描。
- 不把“计划任务已接受”或“验证任务已运行”当作迁移完成。
- 不对未安装的 GmSSL/Tongsuo/liboqs 伪造通过结果。
- 不覆盖模板未列出的路径、算法参数集或运行时配置。

### 2. 分层与数据流

```text
MigrationPlan（v0.8 不可变快照）
  → ValidationService.derive_tasks()
      → ValidationTaskView（计划任务 + 模板 + 目标 + 适配器候选）
          → ToolDetector（版本 / 算法列表 / help 能力探测）
          → ValidationAdapter（固定 argv、超时、临时目录、输出摘要）
              → AdapterOutcome（checks / commands / covered_cases / limitations）
          → ScanComparisonEngine（before/after 资产差异）
              → ValidationRunRecord（六态 + 证据状态 + 范围 + 对比）
                  → SQLite validation_runs（JSON snapshot）
                  → CLI / API / Web #/validation / JSON 报告
```

任务的**执行状态**（`not_started`/`running`/`passed`/`failed`/`partial`/`not_applicable`）与**证据状态**分开。执行通过只说明记录的命令在该环境成功；证据通过还要求完整、可归属的迁移后扫描证明目标资产已迁移。

### 3. 验证任务派生

`ValidationService` 读取项目当前迁移计划，按 `PlanTask` 派生验证任务：

| 计划任务类型 | 验证目标 |
|---|---|
| `candidate_review` 等带明确候选的任务 | 按资产用途选择功能模板；目标族与参数集取计划候选 |
| `protocol_proof` | `tls-handshake-v1`；仅在显式授权目标时可执行 |
| 无候选、无对应模板或目标不适用 | `not-applicable-v1`，记录原因 |
| 人工拒绝/不适用的计划任务 | 仍保留派生记录，证据不因点击改变 |

同一计划版本的任务集合稳定可复现；重新运行只新增运行记录，不改写历史运行。任务 ID 同时支持计划任务 ID 和派生的 `validation_task_id`，API/Web 使用后者。

### 4. 功能测试模板

| template_id | 覆盖用例 | 固定输入版本 |
|---|---|---|
| `signature-roundtrip-v1` | 生成密钥、导出公钥、签名、原始消息验签、篡改签名拒绝、篡改消息拒绝 | `signature-message-v1` |
| `public-key-encryption-roundtrip-v1` | 生成密钥、导出公钥、公钥加密、私钥解密恢复原文、篡改密文不恢复原文 | `encryption-message-v1` |
| `kem-roundtrip-v1` | 生成 KEM 密钥、封装共享秘密、解封装恢复相同秘密、篡改密文不恢复相同秘密 | `kem-context-v1` |
| `tls-handshake-v1` | TCP/TLS 握手完成、记录协议版本、记录密码套件 | `tls-handshake-v1` |

固定输入是模板内的常量，运行记录保存其修订号、长度与 SHA-256 digest，不保存消息原文以外的密钥、共享秘密或完整日志。模板同时声明 `covered_cases` 与 `not_covered`；`ValidationScope` 必须原样披露两者，并固定 `system_security_claimed=false`。

参数集映射是显式表，不做算法名猜测：

| 目标族 | 默认参数集 |
|---|---|
| `ml-dsa` | `ML-DSA-65` |
| `ml-kem` | `ML-KEM-768` |
| `slh-dsa` | `SLH-DSA-SHAKE-128s` |
| `sm2` | `SM2` |
| `rsa` | `RSA-2048` |
| `ecdsa` | `P-256` |
| `ed25519` | `ED25519` |

### 5. 外部工具探测与适配器

#### 5.1 探测

`ToolDetector` 对 OpenSSL、GmSSL、Tongsuo、liboqs 分别记录：

- `status`：`available` / `missing` / `error`；
- 可执行路径与版本；
- 签名算法、KEM 算法、可支持的验证类型；
- 探测命令（argv、退出码、输出摘要与 digest）；
- 缺失/失败/能力不可读的原因。

发现顺序：显式覆盖（`CRYPTALOOM_OPENSSL` 等环境变量或调用参数）→ `PATH` → 平台常见安装位置。Windows 上 OpenSSL 还会检查 Git for Windows 的 `usr/bin/openssl.exe` 等路径。仅找到文件不算可用：版本命令必须成功，算法列表或 help 必须可读。

#### 5.2 适配器

| adapter_id | 执行方式 | 覆盖 |
|---|---|---|
| `openssl` | 固定 `genpkey`/`pkey`/`pkeyutl`/`dgst`/`s_client` argv | 签名、加密、KEM、TLS 握手 |
| `tongsuo` | 与 OpenSSL 共用命令适配器，独立探测 | 同 OpenSSL，按实际能力裁剪 |
| `gmssl` | `sm2keygen`/`sm2sign`/`sm2verify`/`sm2encrypt`/`sm2decrypt` | SM2 签名、SM2 加密 |
| `liboqs` | 进程内 `oqs.KeyEncapsulation` | ML-KEM 封装/解封装 |

所有外部命令使用 `shell=False`、固定参数、超时、独立临时目录；继承的 `OPENSSL_CONF`/`OPENSSL_MODULES`/`GMSSL_CONF` 会被移除。临时路径在持久化 argv 中替换为 `<tmp>`，GmSSL 密码替换为 `<redacted>`；stdout/stderr 只保留有界摘要，完整输出只计算 digest。

显式 `--adapter` 指向不可用工具时返回配置错误；`auto` 下没有可用工具时记录 `not_applicable` 运行，不执行命令，并写明缺失原因。

#### 5.3 网络握手

`NetworkTarget` 只能由调用方显式构造，`authorization` 固定为 `True`。CLI 仅在传入 `--authorize-network HOST:PORT` 时创建目标，支持 `[IPv6]:port`；API 请求必须同时提供 `network_authorized=true`、host 与 port。未授权时：

- 不构造网络目标；
- 不执行任何探测或连接；
- 握手任务记录 `not_applicable` 与限制。

执行后也只记录本次授权目标的握手结果，不扫描其他端口，不证明目标强制 PQC、国密或混合 profile。

### 6. 迁移前后扫描差异

`ScanComparisonEngine` 读取两次扫描的资产投影与 analysed paths，输出：

| 类别 | 含义 |
|---|---|
| `migrated` | 同一路径上存在不同算法资产的配对，目标算法属于计划目标族；用 `ScanMigrationPair` 保留 source/target |
| `remaining` | 源算法资产仍在迁移后范围中 |
| `uncovered` | 源资产所在路径未被迁移后扫描覆盖，或 after scan 非 `completed`/路径被截断 |
| `new` | 迁移后出现的、不在 before 资产中的资产 |
| `removed` | 迁移前存在、迁移后范围内未观察到的资产；不等于删除证明 |

`coverage_complete` 仅在 after scan 为 `completed` 且 scope 未截断时为真。路径截断或扫描不完整时，消失的源资产只归 `uncovered`，不能声称已迁移。比较只处理已持久化扫描，不触发新扫描。

### 7. 六态与证据规则

`ValidationStatus`：`not_started` / `running` / `passed` / `failed` / `partial` / `not_applicable`。

证据状态由服务判定：

| 条件 | 证据状态 |
|---|---|
| 功能测试所有检查通过 + 完整 after scan + 目标资产在 `migrated` 且不在 `remaining`/`uncovered` | `passed` |
| 功能测试通过，但缺少完整 after scan、目标未迁移或目标仍存在/未覆盖 | `partial` |
| 任一步骤失败、检查失败、超时或非预期退出码 | `failed` |
| 无适用模板、目标、工具或算法，未执行测试 | `not_applicable` |
| 协议握手完成（即使协议/套件都记录） | 最高只能 `partial`；单次握手不构成迁移证据 |

`ValidationRunRecord` 在模型层强制：`passed` 证据必须带具体目标、完整比较和 migrated 配对；`not_applicable` 不得带命令或检查；`failed` 必须带错误或失败检查；`partial` 必须有检查、比较或错误之一。运行记录不保存 `not_started` 证据。

人工 `PlanDecision` 只改变计划视图，不改变运行记录和证据状态。重复运行保留全部历史；计划视图汇总每个任务的最新运行，不把所有历史运行拼接成新的通过结论。

### 8. 持久化与 API

SQLite schema 升至 **v8**，新增 `validation_runs`：

- 索引列：`run_id`、`project_id`、`plan_id`、`plan_version`、`task_id`、`validation_task_id`、`template_id`、`test_type`、`adapter_id`、`status`、`evidence_status`、`started_at`、`finished_at`、`log_digest`；
- `snapshot` 保存完整 `ValidationRunRecord`：环境、输入、目标、检查、命令、范围、限制、比较结果；
- 外键指向 `migration_plans(plan_id)` 与 `projects(project_id)`；`delete_all_data()` 先清理该表。

API：

| 方法 | 路径 |
|---|---|
| `GET` | `/api/validation/tools?refresh=` |
| `GET` | `/api/projects/{project_id}/validation-plans/{plan_version}` |
| `GET` | `/api/projects/{project_id}/validation-plans/{plan_version}/tasks/{task_id}` |
| `POST` | `/api/projects/{project_id}/validation-plans/{plan_version}/tasks/{task_id}/run` |
| `GET` | `/api/projects/{project_id}/validation-plans/{plan_version}/runs` |
| `GET` | `/api/validation-runs/{run_id}` |
| `GET` | `/api/projects/{project_id}/validation-plans/{plan_version}/report` |
| `POST` | `/api/projects/{project_id}/validation/compare` |

运行请求可带 `adapter`、`before_scan_id`、`after_scan_id`、`refresh_tools`；网络目标必须 `network_authorized=true` 且提供 host/port，SNI 可选。

### 9. CLI 与 Web

```powershell
cryptaloom validation tools --json
cryptaloom validation tasks <project_id> --plan-version 1 --json
cryptaloom validation run <project_id> --plan-version 1 --task <validation_task_id> --refresh --json
cryptaloom validation runs <project_id> --plan-version 1 --detail --json
cryptaloom validation compare <project_id> --before-scan <scan_id> --after-scan <scan_id> --json
cryptaloom validation report <project_id> --plan-version 1 --output validation-report.json
```

`validation run` 退出码：成功 0；测试失败 5；证据仅 `partial` 6；`not_applicable` 返回 0 但输出明确限制。`validation compare` 拒绝相同扫描 ID，要求两次真实持久化扫描。

Web `#/validation` 页面提供工具卡、计划范围与限制、任务表、运行面板、输入版本、检查、命令、范围、比较计数与日志 digest。仅协议握手任务显示网络授权输入，并明确提示未授权不会连接。

### 10. 可复现性与已知限制

- 记录环境包括 Python、平台、主机名摘要、工具版本与探测输出；同一用例换环境必须重新记录，不能沿用旧结论。
- 固定输入与模板版本可复跑；外部工具构建差异、算法参数集缺失或系统配置不同会导致不同的真实结果，失败必须保留。
- 当前静态扫描规则不自然产生 ML-DSA/ML-KEM 目标资产；真实迁移证据要求项目在迁移后扫描中确实出现目标算法资产。没有真实 after scan 时证据只能 `partial`。
- GmSSL/Tongsuo/liboqs 适配器按各自 CLI/API 编写，但本机未安装这些工具，未做真实端到端验证；对应路径只能在安装后的环境执行并重新记录。
- SLH-DSA 映射到 `SLH-DSA-SHAKE-128s`，是否被具体 OpenSSL 构建支持由探测列表决定，不能假定。
- 任何“测试通过”只适用于记录的环境、工具版本、参数集和模板用例；不是全系统安全结论，也不替代协议安全证明、合规认证或运行时观测。

## 附录：国密标准目录与技术证据映射（v1.6）

v1.6 新增独立包 `cryptaloom.guomi_evidence`，把“标准条目”和“技术证据”分开记录；它不新增扫描器，也不输出密评结论。

**标准目录（v1.6.1）**

- `packs/standards.yaml`：22 条标准，覆盖 GB/T 39786-2021、GB/T 43206-2023、GM/T 0115-2021、GM/T 0116-2021、GB/T 38636-2020、GM/T 0015-2023、GB/T 32918.1–5、GB/T 32905-2016、GB/T 32907-2016、GM/T 0001.1–4、GM/T 0044.1–5-2025。
- 每条记录包含 `standard_id`、标题、`kind`、`role`、状态、发布/实施日期、被替代标准、范围、官方来源 URL、核验日期和备注；`verification_date` 为 `2026-11-27`。
- 官方来源必须是标准条目详情页或官方公告页，不接受 `searchText=`/`gbQuery`/`stdHBQuery` 形式的检索页；`status=current` 的标准必须有 `effective_at` 且不晚于目录 `verification_date`，避免未来生效标准被标成现行。
- `role` 明确区分要求、测评、过程、协议、证书和算法标准。`GM/T 0116-2021` 只作为测评过程指南，不作为 Control/Evidence 来源；`GM/T 0015-2023` 只作为证书格式依据，不作为 TLCP 协议依据。
- 修正现有 Guomi 规则包引用：SM2 补齐第 3 部分密钥交换和第 5 部分参数定义；SM9 补齐第 5 部分；TLCP 只引用 GB/T 38636-2020，证书规则改用独立的证书格式引用。

**Control/Evidence 映射（v1.6.2）**

- `packs/mapping.yaml`：`cryptaloom.guomi.evidence_mapping` 1.0.0，12 个控制项，只覆盖 GB/T 39786-2021 第三级/第四级技术子集（应用与数据安全、网络与通信安全、设备和计算安全）。
- 控制项上限：6 个 `evidence_observed`、5 个 `manual_review`、1 个 `not_assessable`；`device.executable_integrity` 明确不可评估，因为需要签名、发布链、安装包或运行时校验证据。
- 证据来源只允许项目资产、SM2 证书结构和 TLCP 静态配置。`review_status=rejected` 或 `finding_status=suppressed` 的资产不进入证据范围，也不计入 `scope.source_asset_count`；工具探测只写入范围，不作为控制项证据；不发起网络连接。
- 状态只有 `evidence_observed`、`no_evidence_in_scope`、`manual_review`、`not_assessable`；`evidence_observed` 只表示观察到直接技术证据，不表示控制项符合。`no_evidence_in_scope` 不能写成“证据缺失/控制项未实施”。
- 每条控制项的 `rationale` 分别统计直接国密、支持性/候选和传统算法证据；逐条 `evidence` 引用新增 `evidence_role`（`direct` / `supporting` / `ambiguous` / `traditional`），使 JSON 消费方可机读区分证据角色。传统算法列在证据上下文中，但不计入直接国密数量。
- 报告固定 `compliance_claimed=false`，没有 score、pass、fail 字段；`report_id` 由项目、目录 ID/版本、映射 ID/版本、上下文摘要和输入摘要确定，`input_digest` 不包含文件路径正文。

**入口**

```powershell
cryptaloom standards guomi --json
cryptaloom assess guomi-evidence <project_id> --level 3 --json
cryptaloom assess guomi-evidence <project_id> --certificate server.pem --tlcp-config tlcp.cnf
```

- `GET /api/standards/guomi` 返回标准目录。
- `POST /api/projects/{project_id}/assessments/guomi-evidence?level=3` 只用项目资产；HTTP 接口不接收证书/TLCP 文件路径，因此证书和 TLCP 范围会显示为 `not_requested`，需要这些证据时使用 CLI。
- 映射层不覆盖物理、管理、人员、建设运行、应急处置、密码产品认证、密码服务资质、HSM/KMS、真实 TLCP 握手和证书信任链；这些边界必须由人工评审。
