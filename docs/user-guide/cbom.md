# CBOM 导出（CycloneDX 1.7）

CryptaLoom 可以把扫描结果派生为 **CycloneDX 1.7 CBOM**（Cryptography Bill of Materials，
ECMA-424 第 2 版），供 Dependency-Track 等供应链/安全工具消费。内部 JSON 报告仍是唯一事实源；
CBOM 是只读派生输出，不修改数据库。字段契约见 [CBOM 字段映射](#cbom-mapping)，
版本决策见 [ADR-0018](../decisions.md#adr-0018)。

- 目标规范：CycloneDX **1.7**；随包 Schema 固定在官方 tag **1.7.2**（2026-09-17）。
- 校验：**离线本地**校验，无需网络；Schema 文件随 wheel/sdist 分发。
- 扩展语义：证据强度、事实状态、复核状态、证据类型、限制、相对源码位置等标准没有的字段，
  全部保留在 `cryptaloom:` 命名空间的 `properties` 中；不读该命名空间的工具会忽略它们。
- 隐私：导出只含相对路径，不含项目绝对根路径、源码原文或密钥材料。

## CLI 导出

```powershell
# 先注册项目并扫描（已有项目可跳过）
cryptaloom project add C:\path\to\repo --name demo
cryptaloom scan run prj_xxxxxxxxxxxxxxxxxxxxxxxx

# 导出 CBOM 到文件（stdout 打印摘要与 warning 列表）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom --output demo.cbom.json

# 直接输出 BOM JSON 到 stdout（摘要走 stderr，便于管道）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom | Out-File -Encoding utf8 demo.cbom.json

# 限制导出命中数（与 JSON/SARIF 同一上限语义）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom --limit 5000 --output demo.cbom.json
```

导出摘要示例（stderr 或 `--output` 时的 stdout）：

```text
CBOM 1.7 (schema tag 1.7.2, validated): 12 cryptographic assets, 3 library components, completeness=complete, 4 warnings
  warning [security_level_not_derived] x1: classicalSecurityLevel / nistQuantumSecurityLevel 已省略……
```

`validated` 表示该文件已通过随包官方 Schema 校验。校验失败时 CLI 以非零退出码结束并打印
失败路径与原因（Schema 版本、导出器版本一并给出）。

## API 导出

```powershell
# 下载 BOM 文件（与 CLI 同一 adapter）
Invoke-WebRequest "http://127.0.0.1:8765/api/scans/scn_xxx/report?format=cbom" -OutFile demo.cbom.json

# 取导出信封：BOM + warnings + summary + schema 来源（Web UI 用）
Invoke-RestMethod "http://127.0.0.1:8765/api/scans/scn_xxx/cbom"
```

信封响应形状：

```json
{
  "bom": { "bomFormat": "CycloneDX", "specVersion": "1.7", "...": "..." },
  "warnings": [{ "code": "security_level_not_derived", "message": "...", "count": 1 }],
  "summary": {
    "spec_version": "1.7",
    "exporter_version": "1.2.0",
    "components_total": 16,
    "cryptographic_assets": 12,
    "library_components": 3,
    "dependencies": 2,
    "completeness": "complete",
    "warnings_total": 4,
    "warning_codes": ["..."],
    "reserved_asset_types_not_emitted": ["certificate", "protocol", "related-crypto-material"]
  },
  "schema": {
    "spec_version": "1.7",
    "schema_tag": "1.7.2",
    "source": "https://github.com/CycloneDX/specification/tree/1.7.2/schema",
    "sha256": { "bom-1.7.schema.json": "...", "cryptography-defs.schema.json": "..." }
  }
}
```

## Web UI 导出

扫描记录页 → 某次扫描「详情」→「CBOM 导出」按钮展开面板：

- **下载 CBOM 文件**：与 CLI 同一 adapter 的 `report?format=cbom` 下载链接。
- **导出摘要**：规范版本（CycloneDX 1.7）、官方 Schema tag（1.7.2，已本地校验）、导出器版本、
  密码资产数 / 库组件数 / 依赖数、完整性（完整 / 不完整 / 未知）、warning 条数。
- **warning 列表**：逐条显示 code、次数与说明（如安全级别未推导、曲线未命中官方枚举）。
- 面板所有数字来自 `GET /api/scans/{id}/cbom` 信封，UI 不硬编码统计；导出失败显示错误而非占位数字。

公开示例：[`examples/cbom-demo/`](../../examples/README.md#example-cbom)（真实扫描导出的最小 CBOM，
`python scripts/export_cbom_demo.py` 可再生）。

## 完整性与范围

- `compositions[0].aggregate`：`complete`（completed 且未截断）/ `incomplete`（partial 或截断）/
  `unknown`（failed/cancelled/非终态）。详细扫描范围与统计在根组件 `cryptaloom:scope` /
  `cryptaloom:coverage_statistics` properties。
- candidate / unknown 资产照常导出并带 `cryptaloom:finding_status` 等标识，不隐藏不降级。
- 同一算法不同用途是不同组件，不合并；同一库多版本保留多个组件。
- certificate / protocol / related-crypto-material 三类 assetType 的映射规则已定义但 v1.2 不产出
  （扫描报告不含证书实体、协议端点与密钥材料），summary 会显式列出。

## 本地校验（Python）

```powershell
python -c "import json; from cryptaloom.cbom import validate_cbom; validate_cbom(json.load(open('demo.cbom.json', encoding='utf-8'))); print('OK: CycloneDX 1.7 (tag 1.7.2)')"
```

## 已知表达边界

见 [映射文档 §10 信息损失清单](#cbom-mapping)：安全级别/运行环境/认证级别
无原生数据（省略不猜测）；证据边不进 `dependencies`；PQC/Guomi verdict 无对应标准字段，
需要时消费内部 JSON 报告。

---

<a id="cbom-mapping"></a>

## 架构字段映射（CycloneDX 1.7 / ECMA-424）

| 项目 | 内容 |
|---|---|
| 状态 | v1.2.1 映射契约；v1.2.2 adapter 按本表实现 |
| 目标规范 | CycloneDX **1.7**（ECMA-424 2nd edition，2025-12；Schema 补丁 tag **1.7.2**，2026-09-17） |
| 决策记录 | [ADR-0018](../decisions.md#adr-0018) |
| 事实源 | `ReportService.build()` payload（`cryptaloom.report/v1`），与 JSON/HTML/SARIF/Web 同源 |
| 核验日期 | 2026-11-23（官方来源见 ADR-0018 参考） |

**总原则**：内部 JSON 是唯一事实源，CBOM 是只读派生输出。标准原生字段只填有证据支撑的值；
标准没有的语义走 `properties`（命名空间 `cryptaloom:`，值一律 string，复杂值 JSON 编码）；
映射不出的字段**省略并产生 warning**，绝不猜测。导出只含相对路径，不含 `root_path`、源码原文、
密钥材料或敏感参数值。

---

### 1. BOM 信封

| CycloneDX 字段 | 来源 | 说明 |
|---|---|---|
| `bomFormat` | 常量 `"CycloneDX"` | 必填 |
| `specVersion` | 常量 `"1.7"` | 必填；默认版本由 ADR-0018 固定 |
| `serialNumber` | `urn:uuid:` + UUIDv5(`project_id` + `scan_id`) | 稳定派生，重导出不变 |
| `version` | 常量 `1` | BOM 修订号；同一扫描的导出视为第 1 版 |
| `metadata.timestamp` | payload `generated_at` | 唯一非确定字段；测试用固定 clock |
| `metadata.tools.components` | `[{type: "application", name: "CryptaLoom", version: generator.version}]` | 1.7 用 components 表达工具 |
| `metadata.component` | 项目根组件（§2） | 被扫描项目 |
| `metadata.properties` | `cryptaloom:scan_id`、`cryptaloom:report_schema`、`cryptaloom:scanner_version`、`cryptaloom:rule_pack_versions`(JSON)、`cryptaloom:asset_scope`、`cryptaloom:asset_snapshot`、`cryptaloom:export_warnings`(JSON 数组) | 导出元数据与 warning 自描述 |

### 2. 组件（components）

#### 2.1 项目根组件

| 字段 | 来源 |
|---|---|
| `type` | `"application"` |
| `bom-ref` | `project_id` |
| `name` | `project.name` |
| `properties` | `cryptaloom:scope`(JSON，`coverage.scope`，仅相对路径)、`cryptaloom:coverage_statistics`(JSON，`coverage.statistics`)、`cryptaloom:findings_breakdown`(JSON)、`cryptaloom:truncation`(JSON) |

`root_path` **不导出**（隐私边界）。扫描范围与统计无原生字段，经 properties 保留；
完整性结论用原生 `compositions`（§5）。

#### 2.2 库/包组件（图节点 kind=package / library）

| 字段 | 来源 |
|---|---|
| `type` | `"library"` |
| `bom-ref` | 图节点 ID（`nod_…`） |
| `name` | 节点 key 中的包名/库名 |
| `version` | package 节点的版本（可空则省略） |
| `purl` | 生态已知时生成（如 `pkg:pypi/cryptography@44.0.0`）；未知省略 |
| `properties` | `cryptaloom:node_kind`、`cryptaloom:ecosystem`(package)、`cryptaloom:dependency_kind`(若可判定) |

同一库多版本 → 多个组件（bom-ref 不同），不合并。重复资产/节点按稳定 ID 天然去重。

#### 2.3 密码资产组件（asset_inventory.items）

每个去重资产 → 一个 `type: "cryptographic-asset"` 组件，`bom-ref = asset_id`。
**资产 ≠ 算法名**：同一算法不同用途/操作是不同组件，绝不合并（与内部模型一致）。

| 字段 | 来源 |
|---|---|
| `name` | `"{algorithm_id} ({usage_type})"`，人类可读 |
| `cryptoProperties.assetType` | `"algorithm"`（v1.2 唯一产出的 assetType，见 §6） |
| `cryptoProperties.algorithmProperties` | §3 映射表 |
| `properties` | §4 证据与四维状态 |

### 3. algorithmProperties 映射

| 标准字段 | 内部来源 | 映射规则 / 损失处理 |
|---|---|---|
| `primitive` | `usage_type` + 算法族 | 固定表：digital_signature/signature_verification→`signature`；public_key_encryption/decryption→`pke`；key_exchange→`key-agree`；key_encapsulation→`kem`；key_generation→`other`（标准无 keygen primitive）；symmetric_encryption/decryption→`block-cipher` 或 `stream-cipher`（按算法族，未知→`other`）；message_digest→`hash`；mac→`mac`；aead→`ae`；kdf→`kdf`；random→`drbg`；certificate/protocol/unknown→`unknown` |
| `algorithmFamily` | `algorithm_id` | **仅当命中官方 94 族枚举**才填（aes→AES、sha256/sha384/sha512→SHA-2、sha3*→SHA-3、sm2→SM2、sm3→SM3、sm4→SM4、sm9→SM9、zuc→ZUC、ecdh→ECDH、ecdsa→ECDSA、hkdf→HKDF、hmac→HMAC、pbkdf2→PBKDF2、ml-kem→ML-KEM、ml-dsa→ML-DSA、slh-dsa→SLH-DSA…）。`ec`/`rsa` 按可用证据细分：签名用途或 `digest`→ECDSA/RSASSA-PKCS1、`padding=pss`→RSASSA-PSS、`padding=oaep`→RSAES-OAEP、`mode`+`padding=pkcs1v15`→RSAES-PKCS1；仅有加密用途、但 padding 缺失（旧扫描可能丢参数）时不默认 PKCS#1，裸 EC/RSA keygen/KeyFactory 无法唯一确定时同样省略，并标 `cryptaloom:algorithm_family_status=ambiguous` |
| `parameterSetIdentifier` | `parameters` | 仅当可无歧义构造时填（如 AES + key_size + mode → `AES-128-GCM`）；否则省略 |
| `curve` | `parameters.curve` | 自由 string，原样保留内部曲线名 |
| `ellipticCurve` | `parameters.curve` | **仅当命中官方 246 曲线枚举**（P-256→`nist/P-256`、P-384→`nist/P-384`、P-521→`nist/P-521`、SM2 曲线→`oscaa/SM2`、secp256k1→`secg/secp256k1`…）；未命中→省略 + warning |
| `mode` | `parameters.mode` | 仅指分组模式；归一化小写命中 cbc/ecb/ccm/gcm/cfb/ofb/ctr；其它已知模式→`other` + 原值留 properties；未知→`unknown`。Java `Cipher.init` 的 `ENCRYPT_MODE`/`DECRYPT_MODE` 是**方向**，不得写入 `mode`；`parameters.direction`（或旧数据 `mode=encrypt/decrypt`）只导出为 `cryptaloom:direction` |
| `padding` | `parameters.padding` | pkcs5/pkcs7/pkcs1v15/oaep/raw；其它→`other`；缺失→省略 |
| `cryptoFunctions` | `operation`（统一操作轴） | sign→`["sign"]`、verify→`["verify"]`、encrypt→`["encrypt"]`、decrypt→`["decrypt"]`、hash→`["digest"]`、mac→`["tag"]`、kdf→`["keyderive"]`、key_generation→`["keygen"]`、key_exchange→`["other"]`（无对应函数枚举）；key_encapsulation→`["other"]`（当前不可细分）；random→`["generate"]`；configuration→`["other"]`；certificate/protocol/unknown→`["unknown"]` |
| `classicalSecurityLevel` | — | **省略**：注册表不答「够不够安全」，无数据来源；warning 说明 |
| `nistQuantumSecurityLevel` | — | **省略**：同上（PQC 评估 verdict 不是 NIST 级别，不得冒充） |
| `executionEnvironment` | — | **省略**：静态分析无法证明运行环境 |
| `implementationPlatform` | — | **省略**：同上 |
| `certificationLevel` | — | **省略**：无认证数据 |

### 4. 证据与四维状态（properties，命名空间 cryptaloom:）

标准 `component.evidence` 仅用于身份/许可证证据，**不用于**密码检测证据；因此全部走 properties：

| property name | 值 | 来源 |
|---|---|---|
| `cryptaloom:asset_id` | string | `asset_id` |
| `cryptaloom:algorithm_id` | string | 内部算法 ID（未命中官方族时的唯一算法标识） |
| `cryptaloom:algorithm_family_status` | `ambiguous` | 仅当算法族已知（`ec`/`rsa`）但证据不足以唯一细分时出现；省略 `algorithmFamily`，不计入 `unmapped_algorithm_family` warning |
| `cryptaloom:usage_type` | string | `usage_type` |
| `cryptaloom:operation` | string | `operation` |
| `cryptaloom:confidence_level` | string | C0–C4（证据强度，非风险） |
| `cryptaloom:finding_status` | string | candidate/confirmed_static/configured/runtime_observed/test_validated/unknown/suppressed |
| `cryptaloom:review_status` | string | unreviewed/accepted/rejected/needs_review |
| `cryptaloom:evidence_types` | JSON 数组 | 代表观察的 `evidence_types` |
| `cryptaloom:finding_count` | string(int) | 证据数 |
| `cryptaloom:unknown_fields` | JSON 数组 | 需复核字段 |
| `cryptaloom:limitations` | JSON 数组 | 该资产不能证明什么 |
| `cryptaloom:is_current` | string(bool) | 当前/历史 |
| `cryptaloom:first_seen_scan_id` / `cryptaloom:last_seen_scan_id` | string | 生命周期 |
| `cryptaloom:source_location:<n>` | `相对路径:line_start-line_end` | `source_locations`（仅相对路径） |
| `cryptaloom:excerpt_digest` | string | 代表观察 `sha256:<hex>`（不存原文） |
| `cryptaloom:parameters` | JSON 对象 | 规范化参数（key_size/mode/curve/iterations…；敏感值已被内部模型排除） |
| `cryptaloom:direction` | `encrypt`/`decrypt` | Java `Cipher.init`/`SM2Engine.init` 可证明的方向；旧数据中的 `mode=encrypt/decrypt` 兼容导出，不进入标准 `mode` |

candidate/unknown 资产**照常导出**并带完整状态标识，不降级也不隐藏；
`finding_status=suppressed` 的资产导出时带标识（消费方自行决定过滤）。

### 5. 依赖与完整性

#### dependencies（仅供应链语义边）

| 图边 relation | 导出 | 说明 |
|---|---|---|
| `depends_on`（project→package） | ✅ `dependencies[].dependsOn` | 清单声明；不证明已安装/调用 |
| `provides_library`（package→library） | ✅ | 包名与登记库同名；版本未验证 |
| `link_hint` | ❌ + warning 计数 | 未验证链接目标，非供应链事实 |
| `calls_api` / `uses_library` / `implements_algorithm` / `contains` | ❌ | 证据边，非依赖；算法信息已内联在资产组件，不另建算法组件 |

#### compositions（扫描完整性，原生字段）

| 扫描状态 | aggregate |
|---|---|
| completed 且 scope/findings/graph 均未截断 | `complete` |
| partial，或任一截断 | `incomplete` |
| failed / cancelled / queued / running | `unknown` |

`assemblies` 指向项目根组件 ref。详细截断计数在 §2.1 properties，不冒充原生语义。

### 6. 保留但 v1.2 不产出的 assetType

| assetType | 映射规则（已定义） | v1.2 不产出原因 |
|---|---|---|
| `certificate` | SM2Certificate → `certificateProperties`：subjectName/issuerName、notValidBefore/After、signatureAlgorithmRef（指向签名算法组件）、certificateFormat=`X.509`、fingerprint（SHA-256，内部 DER 摘要）、certificateState | 证书实体仅 CLI 只读，不在扫描报告 payload；接入需独立数据通道，超出 v1.2 |
| `protocol` | ProtocolEndpoint → `protocolProperties`：type（tls/ssh/…）、version、cipherSuites（name+algorithms ref）、relatedCryptographicAssets | 端点未授权不得探测；v0.5 图不产出 protocol 节点 |
| `related-crypto-material` | 密钥/IV/nonce → `relatedCryptoMaterialProperties`：type、size、algorithmRef、securedBy、state | 模型设计上不存敏感原文与密钥材料；无数据来源 |

这三类在导出 summary 中显式说明「保留未产出」，不是静默丢失。
`usage_type=certificate/protocol` 的**资产**仍是 algorithm 组件（它们是证书/协议相关 API 调用，
不是证书/协议对象本身）。

### 7. Warning 目录（adapter 产出，CLI/API/Web 展示）

| code | 触发 |
|---|---|
| `unmapped_algorithm_family` | algorithm_id 未命中官方族枚举，且**不是** `ec`/`rsa` 这种已知但无法唯一细分的通用密钥族 |
| `unmapped_curve` | curve 未命中官方曲线枚举 |
| `unknown_mode` | mode 参数存在但无法归一化（`encrypt`/`decrypt` 方向不触发） |
| `security_level_not_derived` | 省略 classical/nistQuantumSecurityLevel（每 BOM 一条汇总） |
| `execution_context_not_derived` | 省略 executionEnvironment/implementationPlatform/certificationLevel（汇总） |
| `evidence_edges_not_exported` | link_hint/calls_api 等证据边未进 dependencies（计数） |
| `reserved_asset_types_not_emitted` | certificate/protocol/related-crypto-material 保留未产出（汇总） |
| `legacy_scan_missing_counters` | 旧扫描缺 v1.1.7/审计修复计数键，properties 中为 null |
| `findings_truncated` | 报告导出上限截断 findings |

`ec`/`rsa` 的通用密钥族（keygen、KeyFactory、无 padding/digest 的裸配置）如果无法唯一映射到 ECDSA/ECDH 或 RSAES/RSASSA，**不计入 `unmapped_algorithm_family` warning**：组件会带 `cryptaloom:algorithm_family_status=ambiguous`，CLI/API 导出摘要另报 `ambiguous_algorithm_families`。这是有意省略，不是未知映射缺口；真正未登记的算法 ID 仍产生 warning。

### 8. 稳定排序与确定性

- components 按 `bom-ref` 升序；dependencies 按 `ref` 升序、`dependsOn` 升序；properties 按 name 升序。
- `serialNumber` UUIDv5 稳定；`metadata.timestamp` 为唯一非确定字段（测试固定 clock）。
- JSON 序列化 `ensure_ascii=False`、固定键序；同一 payload 重导出字节一致（除 timestamp）。

### 9. 本地 Schema 校验（v1.2.3 实现契约）

- 随包 `src/cryptaloom/cbom/schema/bom-1.7.schema.json` + `cryptography-defs.schema.json`
  （tag 1.7.2，记录 SHA-256）；draft-07；`referencing.Registry` 注册相对 `$ref`，离线可用。
- 校验失败输出：失败路径（JSON Pointer）、原因、Schema 版本、导出器版本。
- `jsonschema>=4.23,<5` 为运行时依赖（ADR-0018）。

### 10. 信息损失清单（诚实披露）

1. 四维证据语义在 properties 中保留，但**不读 `cryptaloom:` 命名空间的消费方会忽略**——标准表达边界。
2. 安全级别/运行环境/认证级别无原生数据，省略（不猜测）。
3. 证据边（calls_api 等）不进 dependencies；图拓扑不在 CBOM 中完整重建。
4. 证书/协议/密钥材料对象 v1.2 不产出（§6）。
5. PQC/Guomi 评估 verdict 不映射为 CBOM 字段（无对应标准语义）；如需消费，走内部 JSON。
6. 旧扫描缺失计数键以 null 表达「未记录」，不是 0。
7. 裸 EC/RSA 密钥族的 `algorithmFamily` 不猜测；以 `cryptaloom:algorithm_family_status=ambiguous` 和导出摘要计数披露。
