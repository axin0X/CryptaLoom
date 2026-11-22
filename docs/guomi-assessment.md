# Guomi 国密适配评估（v0.7；v1.1.7 未变）

本文件说明 CryptaLoom v0.7 的独立 Guomi 工程评估：它复用 v0.5 的密码资产模型，但不复用 PQC 迁移结论，也不把静态发现解释为国密合规认证。

> **v0.8 双目标说明**：`pqc+guomi` 评估与迁移计划只在编排层并列引用本文件的 `GuomiAssessment`，不会改写其 verdict、候选或限制，也不会把 PQC 与 Guomi 候选合并成新的安全结论。混合方案评审、任务 DAG 与人工决定见 [`migration-planning.md`](./migration-planning.md)。

## 1. 目标与非目标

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

## 2. 独立 profile

| 项目 | 值 |
|---|---|
| profile | `guomi` |
| 规则包 | `cryptaloom.guomi.policy` |
| 规则包版本 | `1.0.0` |
| 最低引擎版本 | `0.7.0` |
| 输出状态 | `evaluated` |
| 合规声明 | 固定 `compliance_claimed=false` |

Guomi 与 PQC 共用 `CryptoAsset`、扫描结果和报告资产快照，但使用不同规则包、不同候选与不同输出契约。资产列表/详情可以同时携带 `pqc_assessment` 与 `guomi_assessment`；两个字段互不覆盖。

## 3. 算法登记

规则包登记 8 个算法/协议族。它们是**候选或复核对象**，不是“资产已经使用”的证据。

| algorithm_id | 名称 | 用途 | 参数集（仅登记，不自动选择） | 主要来源 |
|---|---|---|---|---|
| `sm2` | SM2 | 签名/验签、公钥加密/解密、密钥交换、证书 | `sm2p256v1` | GB/T 32918.1/2/4-2016 |
| `sm9` | SM9 | 签名/验签、加密/解密、密钥交换、KEM | `SM9-GM/T-0044-2025` | GM/T 0044.1–4-2025 |
| `sm3` | SM3 | 摘要、KDF 摘要组件 | `SM3-256` | GB/T 32905-2016 |
| `sm3-hmac` | HMAC-SM3 | MAC | `HMAC-SM3` | GB/T 32905-2016（HMAC 构造另行评审） |
| `sm4` | SM4 | 对称加密/解密、AEAD | `SM4-128` | GB/T 32907-2016 |
| `zuc` | ZUC-128 | 机密性、完整性/MAC | `ZUC-128` | GM/T 0001.1–3-2012 |
| `zuc256` | ZUC-256 | 机密性、完整性/MAC | `ZUC-256` | GM/T 0001.4-2024 |
| `tlcp` | TLCP | 传输层协议 | `TLCP-1.1` | GB/T 38636-2020、GM/T 0015-2023 |

每个条目都包含 `registry_version`、`rationale`、`preconditions`、五类 `impacts`、`tradeoffs`、`references` 和正/负/边界测试引用。加载器会拒绝缺少这些内容的规则包。

## 4. 用途分流

### 4.1 SM2 用途

| 资产用途 | 规则示例 | `sm2_role` | 说明 |
|---|---|---|---|
| `digital_signature` / `signature_verification` | `guomi.signature.rsa`、`guomi.signature.ec` | `signature` | 只能评审 SM2/SM9 签名，不能复用加密流程 |
| `public_key_encryption` / `public_key_decryption` | `guomi.key_establishment.rsa` | `public_key_encryption` | 评审 SM2 公钥加密或 SM9 标识加密 |
| `key_exchange` | `guomi.key_establishment.ecdh`、`guomi.key_establishment.rsa` | `key_exchange` | 评审 SM2/SM9 密钥交换；不等同签名 |
| `certificate` | `guomi.certificate.x509`、SM2 标准规则 | `certificate` | 证书结构、链和用途需单独核验 |

同一算法 `rsa` 在签名、公钥加密和密钥交换用途下会得到不同规则、不同候选和不同 `sm2_role`。这由引擎测试和真实扫描集成测试锁定。

### 4.2 其他用途

- 传统摘要/KDF 摘要 → `sm3`；传统 HMAC → `sm3-hmac`，裸 SM3 不替代 MAC。
- AES/DES/3DES → `sm4`；RC4/ChaCha20 等流密码 → `zuc` / `zuc256`。
- X.509 证书 → `sm2` 证书候选；TLS 协议上下文 → `tlcp`。
- 熵源等 `not_applicable` API → `not_applicable`，但仍需独立评审随机性。
- 已标识的 SM2/SM3/SM4/SM9/ZUC/TLCP → `already_guomi`，只做复核，不生成替换候选。

## 5. 上下文与未知项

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

## 6. SM2 证书基础解析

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

## 7. TLCP 静态配置检查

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

## 8. 外部工具探测与降级

实现位置：`src/cryptaloom/adapters/guomi_tools.py`。

- 仅在用户显式传入 `--probe-tools` 时探测本机 `gmssl`、`tongsuo`、`openssl`。
- 只执行 `<tool> --version`，超时 5 秒，`shell=False`，不下载、不安装、不联网、不执行密码运算。
- 状态：`available`（解析到版本）、`version_unknown`（存在但版本不可解析，或无法执行）、`absent`（未找到；显式路径不存在时也归入此状态，不回退到同名 PATH 查找）。
- 能力标记仅由工具名称/版本元数据推断：GmSSL 含 SM2/SM3/SM4/SM9/ZUC/TLCP/X.509/SM4-AEAD/SM9-KEM；Tongsuo 与 OpenSSL 为更保守子集。
- 缺失或版本未知时，评估降级为规则、证书和 TLCP 静态证据，并保留 `TOOL_LIMITATION`。

能力标记不是第三方认证，也不代表逐项 API 已可用。

## 9. 输出契约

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

## 10. 入口

| 入口 | 行为 |
|---|---|
| `cryptaloom assess guomi PROJECT_ID` | 文本摘要或 `--json`；支持 `--protocol`、`--target-runtime`、`--key-constraint`、`--data-format`、`--certificate`、`--tlcp-config`、`--probe-tools` |
| `POST /api/projects/{project_id}/assessments/guomi` | 可选上下文对象；`limit`/`offset` 分页；不存在项目 404，非法字段 422 |
| `GET /api/assets` / `GET /api/assets/{asset_id}` | 每项含默认上下文 Guomi 评估 |
| JSON/HTML 报告 | 项目级 Guomi 摘要 + 逐资产 `guomi_assessment` + 详情中的候选/五类影响/未知/复核/限制 |
| Web `#/guomi` | 项目选择、上下文表单、结论分布、SM2 用途、候选与五类影响、未知/复核、来源 |

证书、TLCP 和工具探测证据目前通过 CLI 显式提供，不进入项目级 API 响应；这避免把本地文件路径或工具探测结果无意暴露给 Web 客户端。

## 11. 测试与可复现性

| 层次 | 覆盖 |
|---|---|
| 规则/引擎 | 135 个用例：23 条规则正/负/边界、8 个算法登记、SM2 四用途 role、五类 impact、SM4/ZUC/SM9 unknown、上下文审计绑定、与 PQC 独立 |
| 复杂样例 | 10 个用例：528 个算法/用途路由矩阵、5,000 个混合资产、209 张证书层级、120 section TLCP、分页契约 |
| 证书 | 32 个用例：结构、KU/CA、完整链、leaf-only、重复 subject、坏 PEM、尾随 DER、ID、时区、v1 RSA、坏时间、长字段、多字节 OID、2,000 次确定性变异 |
| TLCP/工具 | 16 个用例：OpenSSL/nginx 语法、Windows 盘符/引号路径、findings、无 TLCP、证书/私钥配对、显式路径探测 |
| 集成 | 6 个用例：真实扫描 API 分页、资产列表/详情、CLI JSON/文本、坏证书与 TLCP 配置降级、HTML 报告 |
| 前端 | Guomi 页面真实请求、候选/影响展示、失败不渲染假数据；资产抽屉默认上下文 |

所有规则引用的测试路径都在规则包中可核查。测试不依赖本机安装 OpenSSL/GmSSL。

## 12. 明确限制

- 静态分析不能证明代码在运行时执行，也不能证明所有路径已覆盖。
- Guomi 候选不是替换指令，参数集登记不代表选型。
- 证书名称链不是信任链；TLCP 静态配置不是握手结果。
- 多文件证书只各自建链，不做跨文件链接；拼接 DER bundle 不支持，完整层级请使用同一 PEM bundle。
- API 的 `limit` 只减少分页序列化，项目评估仍需遍历全部资产以保留完整计数；10 万级资产需要另行设计流式/预聚合。
- `not_applicable` 是“已判定无具体算法”的哨兵；当前用于协议/证书上下文规则，资产生成器不应把普通未知资产随意标成该哨兵。
- 工具版本探测不是能力测试，也不是供应链认证。
- 任何输出都不构成国密合规认证、密码产品认证或协议安全证明。
