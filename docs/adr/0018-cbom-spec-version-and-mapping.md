# ADR-0018：CBOM 目标规范版本与只读映射策略

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-23 |
| 决策者 | CryptaLoom 维护者（诸斯涵） |
| 相关阶段 | v1.2（v1.2.1—v1.2.4） |
| 影响范围 | 新增 `cryptaloom.cbom` 只读适配器、CLI/API 导出、Web 展示、运行时依赖 `jsonschema`、随包 Schema 文件 |

## 背景

v1.2 的目标是让 CryptaLoom 的密码资产能被其他供应链/安全工具消费（PROJECT_PLAN_V2 §v1.2）。
内部 JSON（`cryptaloom.report/v1`）仍是唯一事实源，CBOM 是标准化**派生**输出。约束：

1. 不得自创标准字段；无法表达的信息必须显式 warning，不得静默丢失。
2. 适配器只读，不修改数据库与内部 JSON。
3. 离线可校验：Schema 随包固定版本，不依赖网络。
4. 隐私边界：`Project.root_path` 是唯一允许存绝对路径的字段，**不得**进入导出文件；
   证据只存摘要与相对路径，导出同样不得包含源码原文或密钥材料。
5. 四维独立（confidence / finding_status / review_status / evidence_type）不得被压成一个分。

规范核验（2026-11-23，官方来源）：

- CycloneDX **1.7** 于 2025-10-21 发布，是 1.x 系列最终版；当前最新 Schema 补丁 release 为
  **1.7.2**（2026-09-17，CycloneDX/specification GitHub release，非 prerelease）。
- **ECMA-424 第 2 版（2025-12）** 即 CycloneDX v1.7（第 1 版 2024-06 对应 v1.6）；
  ISO/IEC DIS 27055 正在走流程。CBOM 能力自 1.6 引入，1.7 延续并扩展。
- CycloneDX 2.0 于 2026-08-05 公告，预计 2026 秋发布、12 月 Ecma 批准；核验日尚未正式发布，
  主流工具（cyclonedx-npm 等）默认仍为 1.7。
- 1.7 JSON Schema 为 **draft-07**，`algorithmFamily` / `ellipticCurve` 通过相对 `$ref` 引用
  子 Schema `cryptography-defs.schema.json`（94 个算法族、246 条曲线，含 SM2/SM3/SM4/SM9/ZUC
  与 `oscaa/SM2` 曲线）。本地校验必须同时携带两个文件并注册相对引用。

## 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A：目标 1.7，随包 1.7.2 Schema，只读 adapter 消费内部报告 payload | 正式 Ecma 标准、工具生态默认版本、CBOM 字段齐全、离线校验、不污染内部模型 | 需新增运行时依赖 jsonschema；1.7 之后 2.0 发布时需再评估 | 无差异（纯 Python + JSON） |
| B：目标 1.6 | 更早的 CBOM 版本、部分旧工具只认 1.6 | 非当前正式版；1.7 向后兼容 1.6 消费方，选 1.6 无收益 | 无差异 |
| C：等 2.0 发布再做 | 一步到位 | 核验日未发布、无正式 Schema、阻塞 v1.2；2.0 批准在 2026-12 | 无差异 |
| D：adapter 直接读 SQLite 重建资产 | 少一层 | 与报告口径分叉，违反「四格式同一事实源」；重复实现聚合/复核逻辑 | 无差异 |

## 决策

选 **A**，并固定以下契约：

1. **默认 `specVersion: "1.7"`**；Schema 文件取自 CycloneDX/specification **tag 1.7.2**，
   随包置于 `src/cryptaloom/cbom/schema/`（`bom-1.7.schema.json` + `cryptography-defs.schema.json`），
   记录来源 URL、tag 与 SHA-256。不选 B/C/D 的理由见上表。
2. **adapter 输入是 `ReportService.build()` 的 payload**（与 JSON/HTML/SARIF/Web 同一事实源），
   输出 `(bom_dict, warnings)`；不写库、不改内部 JSON。CLI 与 API 共用同一 adapter。
3. **扩展一律走 `properties`，命名空间 `cryptaloom:`**（name/value 均为 string，复杂值 JSON 编码）。
   不发明标准字段；标准没有的语义（confidence、finding_status、review_status、evidence_types、
   limitations、unknown_fields、内部 algorithm_id、相对源码位置、摘要）全部进 properties。
4. **映射不出的标准字段一律省略 + warning**，不填猜测值：
   `classicalSecurityLevel`/`nistQuantumSecurityLevel`（注册表只答「是什么」不答「够不够安全」）、
   `executionEnvironment`/`implementationPlatform`/`certificationLevel`（静态分析无法证明）。
   `algorithmFamily`/`ellipticCurve` 仅在命中官方枚举时填写，否则省略并把内部值留在 properties。
5. **扫描完整性用原生 `compositions`**：completed 且未截断 → `complete`；partial/截断 → `incomplete`；
   failed/cancelled/非终态 → `unknown`。详细 scope/统计进 properties，不冒充原生字段。
6. **证书/协议/密钥材料**：`assetType` 的 `certificate`/`protocol`/`related-crypto-material`
   映射规则在映射文档中定义，但 v1.2 **不产出**这三类组件——扫描报告 payload 不含证书实体
   （SM2Certificate 仅 CLI 只读）、协议端点与密钥材料（模型设计上不存敏感原文）。
   这是显式范围边界，不是静默丢失；导出 summary 会说明。
7. **隐私**：导出只含相对路径；`root_path`、源码原文、参数敏感值一律不出现在 CBOM。
8. **稳定排序**：components/dependencies/properties 按 ref/name 排序；`serialNumber` 用
   UUIDv5(project_id, scan_id) 稳定派生；`metadata.timestamp` 取报告生成时间（唯一非确定字段，
   测试用固定 clock）。
9. **jsonschema 升为运行时依赖**（`>=4.23,<5`，原仅在 dev）：本地校验是产品功能而非开发工具。
   用 `referencing.Registry` 注册两个 Schema 的相对引用，draft-07 校验器。

## 后果

### 正面

- 导出物可被 Dependency-Track 等消费方按正式标准读取；Ecma 标准背书。
- 内部模型零污染；四维证据语义经 properties 完整保留，消费方可选择性忽略。
- 离线校验 + 固定 Schema tag，CI 与用户环境结果一致。

### 负面 / 代价

- 新增运行时依赖 jsonschema（及其 referencing/attrs 闭包），wheel 体积略增。
- properties 扩展是「可保留但非标准语义」：不读 `cryptaloom:` 命名空间的工具会忽略证据维度，
  这是标准本身的表达边界，文档必须写明。
- 2.0 发布后需新 ADR 评估升级（1.x 已冻结，短期无破坏风险）。

### 需要后续处理

- [x] 映射文档 `docs/architecture/cbom-mapping.md`（v1.2.1）
- [ ] v1.2.2 adapter + 测试；v1.2.3 CLI/API + 随包 Schema + 本地校验；v1.2.4 Web/文档/互操作
- [ ] CHANGELOG、README、data-model、release-process（Schema 文件进 wheel/sdist 的打包断言）

## 验证方式

- v1.2.3：导出文件用随包官方 Schema 本地校验通过（含空项目/candidate/unknown/多用途）；
  故意构造非法 BOM 必须校验失败并给出原因。
- v1.2.4：真实扫描 fixture 导出通过校验；证据扩展逐项保留；CI distribution job 断言
  Schema 文件存在于 wheel 与 sdist。
- 托管 CI 全矩阵（Windows/Linux）通过。

## 参考

- PROJECT_PLAN_V2.md §v1.2（v1.2.1—v1.2.4）
- CycloneDX Specification Overview：https://cyclonedx.org/specification/overview/
- ECMA-424 2nd edition（2025-12）：https://ecma-international.org/publications-and-standards/standards/ecma-424/
- CycloneDX/specification releases（1.7.2，2026-09-17）：https://github.com/CycloneDX/specification/releases
- Schema：https://github.com/CycloneDX/specification/blob/1.7.2/schema/bom-1.7.schema.json
  与 `cryptography-defs.schema.json`（同 tag）
- Authoritative Guide to CBOM（Second Edition）：https://cyclonedx.org/capabilities/cbom/
- 核验日期：2026-11-23（Asia/Shanghai）
