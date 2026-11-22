# PQC 迁移评估（v0.6；v1.1.7 未变）

PQC 评估是一个**独立、只读、按资产用途匹配**的策略层。它读取 v0.5 已落库的 `CryptoAsset`，不会读取或改写被扫描源码，不执行目标项目，不访问网络，也不把结果写回数据库或迁移状态。

> PQC 评估回答的是“这个已确认的密码资产如何规划后量子迁移”，不是“当前是否已被攻破”，不是算法合规认证，也不是迁移完成证明。

## 1. 边界与不变量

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

## 2. 算法登记

规则包 `1.1.0` 登记 NIST 已标准化的三类算法：

| 算法 ID | 类别 | 允许用途 | 参数集 | 来源 |
|---|---|---|---|---|
| `ml-kem` | key_establishment | `key_encapsulation` | ML-KEM-512/768/1024 | FIPS 203 Final，2024-08-13 |
| `ml-dsa` | signature | `digital_signature`、`signature_verification` | ML-DSA-44/65/87 | FIPS 204 Final，2024-08-13 |
| `slh-dsa` | signature | `digital_signature`、`signature_verification` | SLH-DSA SHA2/SHAKE 128/192/256 s/f | FIPS 205 Final，2024-08-13 |

算法登记不是“此资产已使用该算法”的证据，也不会让传统算法自动消失。加载器在规则包级别强制检查候选存在、候选类别与规则类别一致，因此签名规则不能映射到 ML-KEM，哈希规则也不能映射到签名算法。

## 3. 用途分流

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

## 4. 上下文与风险因素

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

## 5. 输出契约

单资产 `PQCAssessment` 包含：

- `exposure`：`quantum_vulnerable` / `not_primary_pqc_target` / `already_standardized_pqc` / `unknown`；
- `verdict`：`migration_recommended` / `context_review` / `needs_review` / `no_unconditional_replacement`；
- `migration_status="not_started"` 与 `current_compromise_asserted=false`；
- `rationale`、`risk_factors`、`candidates`、`impacted_components`、`unknowns`、`manual_review`、`limitations`；
- `rule`：规则 ID、版本、理由与版本化来源；
- 每个候选包含标准参数集、前提、影响范围、权衡、尺寸/性能待验证项与来源，且 `requires_manual_decision=true`。

上下文与输出是不可变模型：`assessment_id` 校验资产、规则包版本、上下文摘要和规则 ID，`context_digest` 必须与内嵌上下文一致；项目级完整结果 `PQCProjectAssessment` 的 `total`、资产唯一性和共享上下文由模型校验，且 `total == len(items)`。项目评估 API 支持 `limit`/`offset`，返回独立的 `PQCProjectAssessmentPage`：`total` 是完整计数，`returned == len(items)`，`verdict_counts`/`exposure_counts` 按完整集合求和，`context_scope` 区分 `default` 与 `provided`；分页响应可被同一模型重新校验，不再把切片伪装成完整结果。资产列表/详情明确使用默认上下文，不静默继承 PQC 页面的上下文。

项目级完整结果 `PQCProjectAssessment` 附带规则包版本、上下文摘要、总数和统一限制说明；HTTP 响应使用带 `returned`/`limit`/`offset` 的 `PQCProjectAssessmentPage`，保留完整计数并只分页 `items`。JSON/HTML 报告使用同一评估结果；HTML 不加载外部脚本或远程来源，并包含候选参数集、人工复核和 PQC 规则限制。

## 6. 测试

- `tests/unit/test_pqc_rules.py`：算法登记、来源/版本/理由/三类测试完整性、候选类别、版本闸门、重复 ID、fallback 和 YAML 错误；
- `tests/unit/test_pqc_engine.py`：13 条规则的正/负/边界矩阵、RSA 双用途、Ed25519、not_applicable、SHA-2/AES/ChaCha20 无替换、HNDL 限定、上下文未知、约束检查、确定性、不可变上下文、置信度不转风险、歧义规则拒绝；
- `tests/unit/test_pqc_rules.py`：额外覆盖规则包自洽（verdict/exposure/candidates、类别/用途、加载期 matcher 重叠）和算法登记覆盖矩阵；
- `tests/integration/test_pqc_assessment.py`：真实扫描 → API/报告/CLI，验证上下文、分页（含 `PQCProjectAssessmentPage` 重新校验）、404/422、同一引擎、迁移状态。

规则包中每个算法登记和评估规则都引用对应的正例、负例和边界测试节点；`test_every_algorithm_and_rule_has_sources_rationale_and_all_test_kinds` 在加载时再次核验。

## 7. 明确未实现

- Guomi/SM2/SM3/SM4 策略和结论不在本 profile 内；v0.7 已由独立 [`guomi-assessment.md`](./guomi-assessment.md) 处理，二者不得互相复用结论；
- v0.8 只在独立编排层并列比较双目标、生成迁移任务 DAG、冲突与人工决定，见 [`migration-planning.md`](./migration-planning.md)；它不改写本 profile 的 verdict；
- 自动改码、自动参数集选择、证书/协议运行时采集；
- 迁移执行或验证闭环（v0.9）。

上述能力未实现时，界面必须区分“未评估”和“已评估但未迁移”：PQC 评估结果不得解释为已迁移、合规或当前可被攻破；Guomi 也不得被解释为国密合规认证。
