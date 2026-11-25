# 数据模型（P0–v1.2.0 开发线；v1.1.7 里程碑）

| 项目 | 内容 |
|---|---|
| 状态 | 可执行契约（Pydantic v2）+ SQLite schema v8；v0.5 增加项目级去重资产、当前/历史生命周期与图资产节点；v0.6/v0.7 增加只读 PQC/Guomi 评估契约；v0.8 增加双目标比较、迁移计划快照与人工决定持久化；v0.9 增加验证任务、运行证据、工具能力与扫描差异；v1.0 增加 SARIF 2.1.0、备份恢复与外部规则包；v1.1.7 在 `ScanRun.summary` 增加 `files_unsupported`/`findings_unknown`（附加字段，schema 不变）；v1.2.0 审计修复再增加 `files_manifest`/`entries_dropped_files`/`entries_dropped_dirs`/`source_files_dropped`/`depth_limited_dirs`（附加字段，schema 不变；旧扫描缺这些键时报告显示“未记录”，不是 0）；v1.2 增加 CycloneDX 1.7 CBOM **只读派生导出**（`cryptaloom.cbom`，消费报告 payload，不改内部契约与数据库，见 [cbom-mapping.md](cbom-mapping.md)） |
| 代码 | `src/cryptaloom/core/models.py`、`core/enums.py`、`policies/pqc/models.py`、`policies/guomi/models.py`、`migration/models.py`、`validation/models.py`、`certificates/models.py`、`storage/migrations.py` |
| 上游依据 | `docs/archive/PROJECT_PLAN_V1.md` §5、§7、§9、§12 v0.5–v0.9 |
| 不变量测试 | `tests/unit/test_models.py`、`tests/unit/test_guomi_rules.py`、`tests/unit/test_guomi_engine.py`、`tests/unit/test_guomi_certificates.py`、`tests/integration/test_v08_migration.py`、`tests/unit/test_validation_models.py`、`tests/unit/test_validation_comparison.py`、`tests/integration/test_v09_validation.py`、`tests/integration/test_graph_build.py` |

本文件说明模型**为什么这样设计**，以及哪些组合被代码明确禁止。字段级实现以代码为准，两者不一致时视为缺陷。

---

## 1. 设计原则

1. **资产 ≠ 算法名**：同一算法的签名用途与密钥传输用途是两个资产，因为迁移后果不同。
2. **四个维度独立**：证据强度（`confidence_level`）、事实类型（`finding_status`）、人工复核（`review_status`）、证据来源（`evidence_type`）不得合并为一个「风险分」。
3. **不存敏感原文**：证据只存规范化摘要与长度，仓库路径一律相对于项目根。
4. **构造期拒绝非法状态**：跨字段约束用 Pydantic 校验实现，非法对象无法被创建。
5. **`unknown` 是一等答案**：用途、算法、依赖类型都允许 `unknown`，不允许猜测。

---

## 2. 实体总览

```mermaid
erDiagram
    PROJECT ||--o{ SCAN_RUN : "has"
    PROJECT ||--o{ COMPONENT : "contains"
    PROJECT ||--o{ LIBRARY_DEPENDENCY : "depends on"
    SCAN_RUN ||--o{ CRYPTO_ASSET : "produces"
    SCAN_RUN ||--o{ EVIDENCE : "collects"
    CRYPTO_ASSET ||--o{ EVIDENCE : "supported by"
    CRYPTO_ASSET }o--|| ALGORITHM_DEFINITION : "instantiates"
    CRYPTO_ASSET }o--o| API_DEFINITION : "called via"
    CRYPTO_ASSET }o--o| COMPONENT : "located in"
    CRYPTO_ASSET ||--o{ MIGRATION_ASSESSMENT : "assessed by"
    MIGRATION_ASSESSMENT ||--o{ MIGRATION_RECOMMENDATION : "yields"
    CRYPTO_ASSET ||--o{ VALIDATION_RUN : "validated by"
    PROTOCOL_ENDPOINT }o--o{ CRYPTO_ASSET : "negotiates"
    RULE_DEFINITION ||--o{ EVIDENCE : "justifies"
```

v0.5 实际落库的实体包括 `Project`、`ScanRun`/`ScanScope`、`scan_entries`、`Finding`、`settings`、
`graph_nodes`、`graph_edges`、`graph_builds`，以及 `crypto_assets`、`asset_findings`。图和资产都是
**项目级**的：扫描按稳定 ID 更新同一张图，并从全项目 findings 重建同一份去重资产清单。

`CryptoAsset` 已不再是未落库契约。`asset_findings` 保存资产与原始 finding 的多对多证据链接；
`Finding` 仍是单次扫描观察，不能与跨扫描资产混用。图边仍必须带证据来源、类型与限制。

---

## 3. 核心实体

### 3.1 `Project`

| 字段 | 类型 | 说明 |
|---|---|---|
| `project_id` | `str` | 稳定标识，`new_id("prj")` |
| `name` | `str` | 展示名，1–200 字符 |
| `root_path` | `str` | 用户授权的绝对根路径（唯一允许存绝对路径的字段） |
| `created_at` / `updated_at` | aware datetime | 必须带时区；`updated_at >= created_at` |
| `scan_config` | `ScanConfig` | 排除目录、语言、分析器开关、大小/深度上限 |
| `platform_info` | `PlatformInfo?` | 采集平台信息，用于复现 |
| `is_fixture` | `bool` | 测试 fixture 显式标记；UI 显示 `FIXTURE`，与用户真实项目分开 |
| `asset_identity_version` | `int` | 旧项目为 0，首次读取资产时按 findings 重建并写入 2；用于迁移旧资产 ID |

`ScanConfig` 的安全默认值：`follow_symlinks=False`、`respect_gitignore=True`、`max_file_size_bytes=2 MiB`、`max_depth=64`。

### 3.2 `ScanRun` / `ScanScope`

| 字段 | 说明 |
|---|---|
| `status` | `queued` / `running` / `completed` / `partial` / `failed` / `cancelled` |
| `started_at` / `finished_at` | 终态必须有 `finished_at`；不得早于 `started_at` |
| `scanner_version` / `rule_pack_versions` | 结果可复现的前提 |
| `scope` | **实际**扫描路径、排除项、语言、文件数、字节数、`truncated` |
| `summary` | 真实计数，不允许负数；含 `files_scanned`/`files_analyzed`/`files_parsed`/`files_parse_failed`/`files_skipped`/`files_unsupported`/`findings_*`/`rules_loaded`/`rules_evaluated` 等 |
| `errors` / `warnings` | 单文件失败不隐藏 |

`scope` 描述的是「真的扫了什么」，不是「被要求扫什么」。报告必须披露 `scope`，否则读者会把「未发现」误读为「不存在」。

v1.1.7 起 `summary` 新增 `files_unsupported`（识别为 source 但语言不支持）与 `findings_unknown`（usage=unknown 的命中数）。这两个键是**附加字段**，不改变 v1.0 已有键；v1.0 写入的历史扫描没有它们。当前报告与 UI 对缺失键按 `0` 展示，这是已知限制：v1.0 历史扫描中的 0 应解读为“未记录”，不能当作“确认没有不支持文件/未知用途命中”；新扫描可直接采信。

### 3.3 `CryptoAsset`

| 字段 | 说明 |
|---|---|
| `asset_id` | `stable_id("ast", project_id, algorithm, usage, operation, library, path, symbol, scope, occurrence)`；行号、源码文本与参数值不参与身份 |
| `algorithm_id` | 引用 `AlgorithmDefinition`，可为 `alg.unknown` |
| `usage_type` / `operation` | 用途与操作分别保存，`unknown` 合法；不同用途/操作不得合并 |
| `parameters` | 密钥长度、曲线、模式、输出长度等，仅在可识别时记录；规范化参数是观察属性，不参与资产身份 |
| `component_id` / `library_id` / `protocol_id` | 可空：无法关联时必须留空而不是猜 |
| `source_locations` | 相对路径 + 行号，只保留最近一次观察的 location |
| `confidence_level` | C0–C4 |
| `finding_status` | 事实类型 |
| `review_status` | 人工复核状态 |
| `first_seen_scan_id` / `last_seen_scan_id` | 重扫保持稳定；用于 current/stale 判定 |
| `is_current` | `last_seen_scan_id` 等于项目最近一次带 findings 的扫描时为 1；删除源码后为 0 |
| `finding_count` / `unknown_fields` / `limitations` | 证据数、最强代表观察的需复核字段与不能证明的事项 |
| `asset_findings` | 资产与原始 finding 的多对多链接；报告证据与详情共用 |

扫描完成后从全项目 findings 重建资产。unknown 取最强代表观察的字段，后续扫描解析后可从
`needs_review` 回到 `unreviewed`。合法人工 accepted/rejected 在重建时保留；旧身份迁移时通过
重叠证据转移复核决定，含 unknown 的资产不能被接受或回到 unreviewed。

### 3.4 `Evidence`

| 字段 | 说明 |
|---|---|
| `evidence_type` | 15 种来源之一（见 §3.6） |
| `source_uri` | 清单文件、配置、证书或端点标识 |
| `scope` | 扫描范围 / 测试场景 / 端点范围 |
| `excerpt_digest` | `sha256:<64 hex>`，不得存原文 |
| `excerpt_length` | 摘要对应的规范化长度，便于判断片段规模 |
| `location` | 相对路径 + 行号（可空） |
| `rule_id` / `scanner_version` | 产生该证据的规则与版本 |
| `limitations` | 该证据**不能**证明什么 |
| `redacted` | 默认 `True` |

摘要在哈希前统一换行符（`CRLF`/`CR` → `LF`），否则同一文件在 Windows 与 Linux 检出后摘要不同，前后对比会失真。

### 3.5 `RuleDefinition`

| 字段 | 说明 |
|---|---|
| `rule_id` / `rule_version` | 点分命名 + 正整数版本 |
| `rule_type` | `api_detection` / `algorithm_registry` / `library` / `protocol` / `policy` |
| `symbols` | 待匹配符号，`api_detection` 必填 |
| `semantic` | 规则命中后断言的算法/用途/操作，`algorithm: unknown` 合法 |
| `confidence_requirement` | 该规则最高可支撑的置信度 |
| `evidence_requirements` | 至少一种证据类型，`api_detection` 必填 |
| `references` | 可核查来源（标准编号/文档版本） |
| `match_kind` | `qualified_call`（仅 Python）/ `call`（仅 C/C++）/ `type_reference`（仅 C++）/ `java_method`（仅 Java）；`api_detection` 必填，见 [ADR-0006](../adr/0006-rule-matching-contract.md) |
| `tests.positive` / `tests.negative` / `tests.boundary` | fixture 路径，`api_detection` 三者必填 |
| `enabled` | 是否启用 |

**质量闸门（代码强制）**：`api_detection` 规则若缺少 symbols、`match_kind`、正例、负例、边界例、`limitations`、`references` 或证据要求，构造即失败。

### 3.5.1 `Finding`（v0.3 落库）

一次扫描在某个位置命中的一条规则。它**不是** `CryptoAsset`：资产需要跨扫描去重与用途合并，`Finding` 只是「某次扫描看见了什么」。

| 字段 | 说明 |
|---|---|
| `finding_id` | 由 `scan_id + rule_id + path + line + symbol` 派生；同一行重复命中加 `-2` 后缀 |
| `scan_id` / `rule_id` / `rule_pack_id` / `rule_version` | 可回溯到规则与版本 |
| `language` / `library` / `symbol` | 命中对象 |
| `algorithm` / `usage` / `operation` | 语义结论，允许 `unknown`；`operation` 是统一操作轴 |
| `parameters` | `ExtractedParameter` 数组：值、来源类型、`unknown_reason`、敏感标记 |
| `semantic_basis` / `unknown_fields` | 判定依据与未知字段；未知字段触发 `needs_review` |
| `location` | `path` + `line_start` + `line_end` |
| `confidence_level` / `finding_status` / `review_status` | 证据强度、事实状态、人工流程三轴独立 |
| `evidence_type` / `evidence_types` | 主证据类型与完整证据列表（C3 为 `AST_CALL` + `DATA_FLOW`） |
| `excerpt_digest` / `excerpt_length` | `sha256:` 摘要 + 长度，不存原文 |
| `degraded` | 是否为降级命中（仅记号匹配） |
| `limitations` | 该条命中不能证明什么；含固定「静态分析无法证明运行时执行」 |

**不变量（模型强制）**：`degraded=True` 只允许 `SOURCE_TEXT` + `candidate` + `C0` 这一种组合；`evidence_type` 必须包含在 `evidence_types` 中；`unknown_fields` 非空时 `review_status` 必须为 `needs_review`。想让降级命中"更强"，只能让文件真正解析成功。语义字段定义见 `docs/detection-boundaries.md` 附录 A。

### 3.5.2 `GraphNode` / `GraphEdge`（v0.4 落库，v0.5 增加 `asset`）

节点按 `project_id + kind + key` 派生稳定 ID；边按两端节点、关系、证据文件与行号派生稳定 ID。
同一项目重扫时按 ID upsert，`first_seen_scan_id` 保留，未出现的旧边/旧节点被删除。

| 节点 kind | key 示例 | 含义 |
|---|---|---|
| `project` | `prj_...` | 项目根 |
| `module` | `module:src/app` | 扫描路径推导出的目录归属 |
| `source_file` | `file:src/app/sign.py` | 被扫描的源码文件 |
| `package` | `package:python:cryptography` | 清单声明的包，带生态与版本 |
| `library` | `library:openssl` | 规则注册表中的密码库 |
| `api` | `api:openssl:EVP_DigestInit_ex` | 具体 API 符号 |
| `asset` | `asset:ast_...` | 跨扫描去重后的确认调用点；属性含 `asset_id` |
| `algorithm` | `algorithm:sha256` | 已确认调用指向的算法 |
| `protocol` | `protocol:...` | v0.8 运行时证据预留；v0.5 不产出节点 |

| 边 relation | 允许的端点（source → target） | 允许的证据 | 它证明什么 / 不证明什么 |
|---|---|---|---|
| `contains` | project/module → module/source_file；source_file → asset | `SOURCE_TEXT` | 路径归属；v0.5 也连接源码文件与去重资产，不证明构建产物包含该文件 |
| `depends_on` | project → package | `DEPENDENCY_MANIFEST` | 清单声明或锁文件条目；不证明已安装/导入/调用 |
| `link_hint` | project → library | `DEPENDENCY_MANIFEST` | 构建文件的链接目标名；不证明实际链接或加载 |
| `provides_library` | package → library | `DEPENDENCY_MANIFEST` | 包名与登记库同名；版本与实际加载未验证 |
| `calls_api` | source_file → api | `AST_CALL` | 已解析的源码调用点；不证明运行时执行 |
| `uses_library` | source_file → library | `AST_CALL` | 规则声明的库归属；不证明链接来源 |
| `implements_algorithm` | api/asset → algorithm | `AST_CALL` | 该调用点/去重资产语义指向的算法；不证明强度或运行时行为 |

**负向不变量**：`depends_on` / `link_hint` 不得产生算法节点；只有 `confirmed_static` 的
`Finding` 能产生 `calls_api`、`uses_library`、`implements_algorithm`。`GraphEdge` 构造器在
模型层拒绝「API 边无 rule_id」「API 边证据不是 `AST_CALL`」「`provides_library` 证据不是
`DEPENDENCY_MANIFEST`」以及「非 API 边携带 rule_id」。

**完整性与限额**：`validate_graph` 去重边、丢弃悬空端点、按 relation 固定两端节点类型（错配即
丢弃并记 error）、检测环并丢弃闭环边、按 `max_nodes=4000` / `max_edges=8000` 截断；所有丢弃和
截断都写入扫描 warnings/errors，不静默。

---

### 3.6 证据类型

`SOURCE_TEXT`、`AST_CALL`、`TYPE_REFERENCE`、`IMPORT_REFERENCE`、`CALL_GRAPH`、`DATA_FLOW`、`DEPENDENCY_MANIFEST`、`BINARY_SYMBOL`、`BYTECODE_CALL`、`CONFIGURATION`、`CERTIFICATE`、`NETWORK_PROBE`、`RUNTIME_TRACE`、`TEST_RESULT`、`MANUAL_REVIEW`。

类型决定「能支撑多强的结论」：例如 `SOURCE_TEXT` 最高只能支撑 C1，`DATA_FLOW` 在 v0.3 的受限局部绑定条件下支撑 C3，`RUNTIME_TRACE` / `TEST_RESULT` 才能支撑 C4。静态扫描不产出 C4。

### 3.7 策略与验证实体

| 实体 | 关键点 |
|---|---|
| `MigrationAssessment` | 每个 profile（`pqc` / `guomi`）一行；`verdict` 由策略包定义，P0 不预设词表；必须带 `rationale` 与 `unknowns`。v0.8 的 `pqc+guomi` 不是第三套 verdict，而是两套结果并列 + `AssetComparison` |
| `MigrationRecommendation` | 候选方案 + 前提 + 影响范围；`requires_manual_decision` 默认 `True` |
| `ValidationRun` | v0.9 运行记录；保存环境、输入版本、脱敏命令、退出码、日志摘要与 digest、检查、范围、比较结果；`passed`/`failed` 必须有 `finished_at` |
| `AlgorithmDefinition` / `ApiDefinition` | 算法与 API 的登记信息，含 `references` |
| `LibraryDependency` | `kind` 区分 `direct` / `transitive` / `static_link` / `unknown` |
| `Component` / `ProtocolEndpoint` | 业务模块与协议端点（端点未被授权时不得探测） |

### 3.8 v0.6 PQC 策略契约

| 实体 | 关键点 |
|---|---|
| `PQCRulePack` | 独立 `pqc` profile、语义版本、`min_engine_version`；算法 ID 与规则 ID 唯一；恰好一条 fallback |
| `PQCAlgorithmDefinition` | 类别、允许用途、标准参数集、理由、前提、影响、权衡、来源与正/负/边界测试 |
| `PQCAssessmentRule` | 按 `algorithm_id + UsageType` 匹配；候选类别必须与规则类别一致；来源/版本/理由/测试必填 |
| `PQCAssessmentContext` | 保密年限、迁移周期、协议、性能与尺寸约束；缺失字段保留 `null`，摘要为规范化 JSON 的 SHA-256 |
| `PQCAssessment` | 固定 `migration_status=not_started`、`current_compromise_asserted=false`；含风险因素、候选、未知、人工复核、规则追溯 |
| `PQCProjectAssessment` | 项目级规则包版本、上下文摘要、资产总数与逐资产结果；不落库 |

`PQCCategory` 固定为 `signature` / `key_establishment` / `hash` / `symmetric` / `unknown`。哈希和对称规则不得声明候选；签名和密钥建立候选只能来自对应类别。所有候选 `requires_manual_decision=True`，引擎不选择 ML-KEM/ML-DSA/SLH-DSA 的具体参数集。

### 3.9 v0.7 Guomi 策略契约

| 实体 | 关键点 |
|---|---|
| `GuomiRulePack` | 独立 `guomi` profile、语义版本、`min_engine_version`；算法 ID 与规则 ID 唯一；恰好一条 fallback；规则匹配键 `(algorithm, UsageType)` 不得歧义 |
| `GuomiAlgorithmDefinition` | 候选族及其允许用途、参数集、理由、前提、五类影响、权衡、来源与正/负/边界测试；它表示可评估候选，不表示资产已在用 |
| `GuomiAssessmentRule` | `category` 必须与所路由的 `UsageType` 一致；`guomi_candidate` 必须是传统算法暴露且带候选，`already_guomi` 必须是国密暴露且不带候选，`needs_review` 不得带候选 |
| `GuomiAssessmentContext` | 部署协议、目标运行时（`gmssl`/`tongsuo`/`openssl`/`other`/`unknown`）、密钥管理约束、数据格式约束；缺失保留 `None`，约束去重排序，摘要为规范化 JSON 的 SHA-256 |
| `GuomiAssessment` | 固定 `profile=guomi`、`status=evaluated`、`compliance_claimed=false`；含 `sm2_role`、候选、五类影响、unknown、人工复核、规则追溯；`assessment_id` 必须由资产、规则包版本、上下文摘要和规则 ID 重算一致 |
| `GuomiProjectAssessment` | 项目级规则包版本、上下文摘要、总数、逐资产结果、verdict/exposure 计数；不落库；逐资产必须共享同一上下文与摘要 |
| `GuomiProjectAssessmentPage` | API 分页视图；`context_scope` 区分 `default`/`provided`，保留完整 `total`，只对 `items` 分页 |

`GuomiCategory` 固定为 `signature` / `key_establishment` / `hash` / `symmetric` / `certificate` / `protocol` / `unknown`；`GuomiImpactScope` 固定为 `interface` / `certificate` / `protocol` / `key_management` / `data_format`，每个登记算法必须覆盖全部五类。`sm2_role` 只取 `signature` / `key_exchange` / `public_key_encryption` / `certificate`；SM2 的签名、密钥交换、公钥加密与证书不得按算法名合并。证书记录 `SM2Certificate`、名称链 `SM2CertificateChain` 与文件报告 `SM2CertificateFileReport` 都是只读值对象，不写入 SQLite。

### 3.10 v0.8 双目标与迁移计划契约

| 实体 | 关键点 |
|---|---|
| `DualAssetAssessment` | 嵌入完整 `CryptoAsset`、可选 `PQCAssessment`/`GuomiAssessment`、可选 `AssetComparison`；profile 形状由构造器强制：`pqc` 不得带 Guomi，`guomi` 不得带 PQC，`pqc+guomi` 必须三者齐全；嵌入评估的 `asset_id` 必须一致 |
| `DualProjectAssessment` | 两套规则包身份分别保留；`total` 等于逐资产数、资产 ID 唯一、item profile 一致；`compliance_claimed` 固定 `false`；分页版 `DualProjectAssessmentPage` 只切 `items` |
| `TargetOption` | 一侧原始 verdict/exposure/候选摘要/unknown；PQC 候选不得携带 Guomi `role` |
| `AssetComparison` | 恰好一条 PQC + 一条 Guomi option；7 个 `DifferenceDimension` 必须齐全且唯一；冲突 ID、共享前置 ID 在资产内唯一；`requires_manual_decision=True` |
| `SharedPrerequisite` / `PlanConflict` | 共享前置至少一个维度并带两侧 rule id；冲突固定 5 类、严重度 `blocking`/`review`，必须给出 resolution |
| `MixedSchemeAnalysis` | 固定 `status=review_required`、`automatic_activation=False`、`safe_to_enable=False`；没有 `is_safe`/`may_enable` 字段；标准引用、安全证据、协议要求、限制均非空 |
| `PlanTask` / `PlanTaskSource` / `TaskTrace` | 任务 ID 唯一；`source.asset_id` 必须等于任务资产；定向任务只能追溯匹配 profile，`shared` 任务至少两条 trace；每任务至少一条 trace，且 trace 唯一；不得自依赖 |
| `TaskDependencyEdge` | 与全部 `depends_on` 完全一致；端点必须是本计划任务 |
| `PlanTask` 状态输入 | `TaskBlocker` 四类：`unknown_fact`/`conflict`/`protocol_proof`/`manual_decision`；人工决定只解除 `manual_decision` |
| `ImpactGraph` | 节点 6 类（asset/component/library/protocol/source/task），边 `affects`/`has_task`；节点 ID 唯一、边端点存在；未截断时必须覆盖全部任务 |
| `PlanDecision` | `(project_id, plan_version, task_id)` 稳定决定 ID；拒绝必须 `not_applicable`，接受不得 `not_applicable`；`updated_at >= decided_at` |
| `MigrationPlan` | 不可变快照；`plan_id` 由项目与版本稳定生成；拓扑序覆盖全部任务且不违反依赖；摘要任务数与任务列表一致；`computed_input_digest` 排除 digest/生成时间/创建状态/决定 |
| `MigrationPlanView` / `MigrationPlanPage` | 快照 + 最新决定 + 计算任务状态；页面只切任务，状态必须与返回任务一一对应 |
| `MigrationRulePack` | 独立 `pqc+guomi` profile、语义版本、最低引擎版本；3 条 curated mixed scheme，scheme ID 唯一 |
| `DualAssetAssessment.limitations` | 至少一条；组合层必须声明“并列保留、不改变 verdict、不推断安全” |
| `compliance_claimed` | 双目标项目评估与页面固定 `false` |

### 3.11 v0.9 验证契约

| 实体 | 关键点 |
|---|---|
| `FunctionalTestTemplate` | 固定 `template_id`、`test_type`、输入修订与 covered/not_covered；内置模板 ID 为 `signature-roundtrip-v1`、`public-key-encryption-roundtrip-v1`、`kem-roundtrip-v1`、`tls-handshake-v1`；无适用模板用 `not-applicable-v1` |
| `ValidationInput` | 只存输入修订、长度与 SHA-256 digest，不存密钥/共享秘密；digest 必须是合法 sha256 |
| `ValidationTarget` | 具体候选资产、源算法、用途、目标族与参数集；不把源资产算法当作目标算法 |
| `NetworkTarget` | `host/port/server_name` + `authorization` 固定 `True`；host 不得含协议、斜杠、空格或以 `-` 开头；只能由调用方显式构造 |
| `ToolCapability` | `adapter_id`、显示名、可执行路径、版本、`available`/`missing`/`error`、签名/KEM 算法、支持的测试类型、探测命令、限制与探测时间；缺失不得伪造能力 |
| `ValidationCheck` / `CommandRecord` | 检查 ID/描述/是否通过/观察摘要；命令 argv 脱敏、退出码、期望退出码、`success`/`expected_failure`/`unexpected_failure`/`timeout`、stdout/stderr 摘要与 digest |
| `ValidationEnvironment` | Python、平台、主机名摘要、工具版本；同一环境之外不得复用旧结论 |
| `ValidationScope` | covered/not_covered 与固定 `system_security_claimed=False`、说明“通过仅限记录环境与用例” |
| `ScanMigrationPair` | 同一路径上不同算法资产的 source/target 配对；目标算法必须属于计划目标族，不能以同 asset_id 冒充迁移 |
| `ScanComparison` | 五类差异 `migrated`/`remaining`/`uncovered`/`new`/`removed`；计数自洽；`coverage_complete` 需 after scan completed 且未截断 |
| `ValidationTaskView` | 计划任务、template_id、目标、运行状态、证据状态、最新运行、运行次数、原因；状态与证据分离 |
| `ValidationRunRecord` | 运行 ID、计划/任务、模板、测试类型、适配器、状态与证据状态、时间、输入、目标、检查、命令、范围、比较、限制、日志 digest；`passed` 证据必须带完整比较且目标 migrated |
| `ValidationPlanSummary` / `ValidationPlanView` / `ValidationReport` | 六态计数与证据计数；只汇总每任务最新运行，报告固定 `system_security_claimed=false` |
| `not_applicable` 运行 | 不得带 commands/checks；证据状态必须为 `not_applicable`；工具缺失或模板不适用时仍保留限制 |

---

## 4. 置信度与状态的合法组合

`FindingStatus.allowed_confidence` 是唯一权威表，代码在构造 `CryptoAsset` 时强制：

| finding_status | 允许的 confidence | 含义 |
|---|---|---|
| `candidate` | C0, C1, C2 | 有线索但未确认为调用 |
| `confirmed_static` | C2, C3 | AST 调用已确认 |
| `configured` | C1, C2, C3 | 配置显式声明 |
| `runtime_observed` | C3, C4 | 特定场景观测到 |
| `test_validated` | C4 | 指定用例验证通过 |
| `unknown` | C0, C1 | 无法可靠判断 |
| `suppressed` | 任意 | 工作流状态，不改变证据强度 |

被拒绝的示例（均有测试）：`candidate + C4`、`test_validated + C3`、`confirmed_static + C0`、`runtime_observed + C2`、`unknown + C3`。

**置信度不是风险**：C4 表示「证据充分」，C0 表示「证据弱」，两者都不表示风险高低。

---

## 5. 标识符方案

| 前缀 | 用途 | 生成方式 |
|---|---|---|
| `prj` | 项目 | `new_id` |
| `scn` | 扫描任务 | `new_id` |
| `ast` | 密码资产 | `stable_id("ast", project_id, algorithm, usage, operation, library, path, symbol, scope, occurrence)`；v0.5 已落库 |
| `evd` | 证据 | `stable_id` |
| `nod` | 图节点 | `stable_id("nod", project_id, kind, key)` |
| `edg` | 图边 | `stable_id("edg", project_id, relation, source, target, source_uri, path, line, rule_id)` |
| `pqc` | PQC 评估 | `stable_id("pqc", asset_id, rule_pack_version, context_digest, rule_id)`；不落库 |
| `guomi` | Guomi 评估 | `stable_id("guomi", asset_id, rule_pack_version, context_digest, rule_id)`；不落库 |
| `gmcert` | SM2 证书 | `certificate_id` 由证书 DER 摘要派生；证书链 `stable_id("gmcert", *sorted(certificate_ids))`；不落库 |
| `gmtlcp` | TLCP 静态配置报告 | `stable_id("gmtlcp", source, content_digest)`；不落库 |
| `dual` | 双目标单资产结果 | `stable_id("dual", asset_id, profile, assessment_id[, guomi_assessment_id, pack_version])`；不落库 |
| `cmp` | 资产比较 | `stable_id("cmp", asset_id, pqc_assessment_id, guomi_assessment_id, pack_version, outcome)`；不落库 |
| `prereq` / `conf` | 共享前置 / 冲突 | `stable_id` 基于资产、维度或冲突类型与两侧 rule id；不落库 |
| `mplan` | 迁移计划 | `stable_id("mplan", project_id, str(plan_version))`；落库 |
| `task` / `block` / `edge` | 计划任务 / 阻塞项 / 依赖边 | `stable_id` 基于计划、资产、目标、阶段或两端任务；随快照落库 |
| `dec` | 人工决定 | `stable_id("dec", project_id, str(plan_version), task_id)`；落库 |
| `imp` / `iedge` | 影响图节点 / 边 | 随计划快照落库 |
| `val` | 验证任务 | `new_id` |

- 前缀规则：`^[a-z][a-z0-9]{1,11}$`，非法前缀直接抛 `InvalidIdentifierError`；
- `stable_id` 用 `\x1f` 连接参与字段，避免 `("ab","c")` 与 `("a","bc")` 碰撞；
- 稳定性要求：同一项目的同一发现在重新扫描后应得到相同 `asset_id`，否则 v0.9 的前后对比会失效。

---

## 6. 时间、路径与编码约定

| 约定 | 规则 |
|---|---|
| 时区 | 所有时间戳存 UTC 且必须带时区；裸 `datetime` 被拒绝 |
| 路径存储 | 仓库内路径一律相对根、正斜杠、不含 `..`；绝对路径只出现在 `Project.root_path` |
| 路径比较 | 解析符号链接后比较；Windows 大小写不敏感 |
| 显示 | 报告与 UI 统一正斜杠，Windows 与 Linux 输出可直接对比 |
| 编码 | 文本按 UTF-8 处理；无法解码的文件记录为错误而不是猜测 |
| 换行 | 摘要前统一为 `LF` |

---

## 7. 版本与演进

- 模型演进需在 `CHANGELOG.md` 记录；破坏性变更必须新增 ADR 并给出迁移方案（v0.4 引入 SQLite 后尤其重要）；
- 数据库 schema 版本与包版本分离，v0.1 引入首版迁移脚本；
- 新增枚举值属于兼容变更，但删除/重命名枚举值属于破坏性变更；
- 规则包 Schema 变更需同步更新 `rules/_schema/rule-pack.schema.json` 与 `tests/unit/test_rule_schema.py` 的词表一致性测试。

---

## 8. 落地状态（含未落地部分）

| 规划对象 | 状态 |
|---|---|
| 持久化表结构 / SQLite DDL | ✅ 已落地：迁移 v8 含 `crypto_assets` / `asset_findings`、`findings.scope`、`projects.is_fixture` / `asset_identity_version`、`migration_plans` / `migration_plan_decisions`、`validation_runs`，以及项目/扫描/findings/settings/图表 |
| `Finding` 落库 | ✅ 已落地（v0.3）：位置、语义字段、状态/置信度/复核三轴、证据列表、摘要、`degraded`、`limitations` |
| `GraphNode` / `GraphEdge` 落库 | ✅ 已落地（v0.4）：项目级增量图、证据边、去重/环检测/限额 |
| 清单解析（Python/Node/C） | ✅ 首批：pyproject/requirements/poetry/Pipfile/setup.cfg；package.json/package-lock/pnpm；CMake/conan/vcpkg/meson/Makefile；不执行 setup.py/conanfile.py |
| `CryptoAsset` / 证据链接落库（去重资产） | ✅ 已落地（v0.5）：项目级稳定 ID、跨扫描聚合、多对多 `asset_findings`；`Evidence` 独立实体仍未落库 |
| 图边表（`contains`、`calls_api`、`uses_library`、`implements_algorithm` 等） | ✅ 已落地（v0.4；v0.5 增加 `source_file → asset`） |
| 报告序列化格式 | ✅ JSON/HTML 已落地（v0.5）；v0.6/v0.7 增加 PQC/Guomi 项目级与逐资产章节；SARIF 2.1.0 已落地（v1.0，`report_schema=cryptaloom.report/v1`）；v1.1.7 四种格式共用 `coverage.statistics`/`findings_breakdown`/`rule_coverage` |
| PQC 评估契约 | ✅ 已落地（v0.6）：独立规则包、用途匹配、上下文摘要、固定未迁移状态；只读不落库 |
| Guomi 评估契约 | ✅ 已落地（v0.7）：独立规则包、SM2 用途、五类影响、固定 `compliance_claimed=false`；只读不落库 |
| 双目标比较契约 | ✅ 已落地（v0.8）：`DualAssetAssessment`/`AssetComparison`；不落库，计划快照内嵌 |
| 迁移计划与人工决定 | ✅ 已落地（v0.8）：`migration_plans.snapshot` 存不可变计划，`migration_plan_decisions` 按 `(project_id, plan_version, task_id)` 存最新人工决定；无“迁移完成”状态 |
| 验证闭环 | ✅ 已落地（v0.9）：`validation_runs` 保存运行快照；功能模板、工具探测、协议握手、扫描差异与证据状态已完成；GmSSL/Tongsuo/liboqs 适配器待真实安装环境复验 |
| SM2 证书 / TLCP 静态证据 | ✅ 已落地（v0.7）：手写 DER/PEM 解析、名称链、TLCP 配置检查、显式工具探测；仅 CLI 暴露，不落库 |
| 数据库迁移框架 | ✅ 已落地（Python 描述的版本化迁移，只向前） |
