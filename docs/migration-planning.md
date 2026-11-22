# 双目标迁移决策与计划编排（v0.8；v1.1.7 未变）

本文件说明 CryptaLoom v0.8 的 PQC + Guomi 双目标决策层：它把两套**已经完成、互不改写**的独立评估并列呈现，在两者之上生成差异、共同前置、冲突、混合方案评审要求和人工决策 DAG；它不合并 verdict，不自动选算法或参数集，不修改代码、配置、证书或密钥。

## 1. 目标与非目标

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

## 2. 分层与数据流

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

## 3. 双目标评估契约

| 类型 | 作用 |
|---|---|
| `DualAssetAssessment` | 单资产双目标结果；嵌入完整 `CryptoAsset`、可选 `PQCAssessment`/`GuomiAssessment` 和 `AssetComparison` |
| `DualProjectAssessment` | 项目级不可分页结果；携带两套规则包身份、上下文范围、结论/冲突计数、`compliance_claimed=false` |
| `DualProjectAssessmentPage` | API 分页响应；`total`/`returned`/`limit`/`offset` 自洽，只分页 `items` |
| `TargetOption` | 一侧的原始 verdict、exposure、候选摘要和 unknown；Guomi 候选额外保留 `role`，PQC 候选带 `role` 会被拒绝 |
| `AssetComparison` | 两侧并列结果 + 7 维差异 + 共享前置 + 冲突 + 未知 + 混合方案 |

`compliance_claimed` 在所有双目标响应中固定为 `false`；`pqc_context_scope`/`guomi_context_scope` 分别取 `default`/`provided`/`not_selected`，不因另一侧填写上下文而改变。

## 4. 比较结果

### 4.1 `outcome`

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

### 4.2 七个差异维度

`candidate`、`interface`、`certificate`、`protocol`、`key_management`、`data_format`、`deployment` 全部必须出现且唯一。每项同时含 `pqc_summary`、`guomi_summary`、`shared` 与 `difference`：

- PQC 的候选影响文本按关键词归入五个影响维度，原文不改写；部署维度直接取 PQC 上下文的协议、保密年限、迁移周期、性能与尺寸约束。
- Guomi 的接口/证书/协议/密钥管理/数据格式直接取候选的 `impacts`；部署维度取 Guomi 上下文的协议、运行时、密钥管理和数据格式约束。
- 一侧无声明时写“无 PQC/Guomi 候选”，不推断等价；结构化说明缺失时写“规则未提供结构化说明，需人工补齐”。

### 4.3 共享前置与冲突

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

## 5. 混合方案规则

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

## 6. 任务 DAG

### 6.1 任务来源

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

### 6.2 DAG 不变量

- 任务 ID 唯一；`depends_on` 只能引用本计划任务，不能自依赖。
- `TaskDependencyEdge` 与全部 `depends_on` 完全一致，不能多也不能少。
- `topological_order` 覆盖全部任务且每项恰好一次；任何依赖必须排在被依赖任务之后。
- 未截断的影响图必须包含全部任务节点；`ImpactGraph` 的边端点必须存在。
- 计划 ID 由 `(project_id, plan_version)` 稳定生成；任务版本必须等于计划版本，任务资产必须属于评估资产集合。

### 6.3 不可变快照与 digest

`MigrationPlan.input_digest` 覆盖除 `input_digest`、`generated_at`、`status`、`decisions` 外的完整快照，使用排序键、紧凑分隔符的 JSON 计算 `sha256:`。读取时 `MigrationService.view()` 重新计算并比对，不匹配抛 `StorageError`。

同一 `(project_id, plan_version)`：

- 输入完全一致：返回原计划与同一 digest，不重复写库；
- 输入不同：拒绝并要求新计划版本（HTTP 409 / CLI 冲突）；
- 新版本不会改写旧版本快照；重新扫描也不会回写历史计划。

## 7. 人工决定与状态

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

## 8. 报告与影响范围图

`MigrationReportService` 输出 `cryptaloom.migration-report/v1`：

- `plan`：计划 ID、项目、版本、profile、`plan_status`、生成时间、`input_digest`、迁移规则包、上下文范围；
- `rule_packs`：PQC/Guomi 规则包 ID 与版本；
- `summary`：资产、任务、冲突、unknown、混合方案、影响组件、决定计数；
- `route`：拓扑任务 + 决定 + 有效状态 + 未满足依赖 + 被拒祖先 + 生效阻塞；
- `assessment` / `comparisons`：完整双目标评估与逐资产比较；
- `impact_graph`：节点 `asset`/`component`/`library`/`protocol`/`source`/`task`，边 `affects`/`has_task`；
- `controls`：`automatic_code_change=false`、`automatic_config_change=false`、`automatic_mixed_scheme_activation=false`、`validation_loop_implemented=false`。

影响图最多 2,000 节点 / 4,000 边，超出标记 `truncated=true` 并附限制；HTML 最多渲染 1,200 任务和 250 资产比较，超出明确提示改用 JSON。影响关系来自已发现的 component/library/protocol/source 线索，不证明运行时调用。

## 9. 持久化

SQLite schema 升至 **v7**，新增：

| 表 | 关键列 |
|---|---|
| `migration_plans` | `project_id`、`plan_version`、`plan_id`、`profile`、`input_digest`、`generated_at`、`summary`、`snapshot`；`(project_id, plan_version)` 唯一 |
| `migration_plan_decisions` | `project_id`、`plan_version`、`plan_id`、`task_id`、`decision_id`、`decision`、`reason`、`owner`、`status`、`decided_at`、`updated_at`；主键 `(project_id, plan_version, task_id)`，外键级联计划 |

`MigrationPlanRepository` 提供 `add`/`get`/`find`/`list_for_project`/`decisions`/`decision`/`upsert_decision`；`delete_all_data()` 先清理两张新表。计划快照与决定分开保存，因此重新读取时能把历史计划与最新人工决定合并展示，而不改写快照。

## 10. 入口

### 10.1 API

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

### 10.2 CLI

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

### 10.3 Web

`#/migration` 页面提供项目/Profile/两套上下文/计划版本表单、双目标比较摘要与逐资产详情（两列独立 verdict、7 维差异、共同前置、冲突、unknown、混合方案限制）、计划摘要、任务表、人工决策表单、JSON/HTML 报告下载和 SVG 影响范围图。影响图最多渲染 120 节点，超出显示截断提示。

## 11. 验收映射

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

测试与全量验证数据见 [`reports/v1.0-acceptance-report.md`](reports/v1.0-acceptance-report.md)。

## 12. 边界

- 双目标结果不是“两套方案都安全”，也不是“必须同时迁移”。
- 混合方案评审任务只说明需要哪些证据与协议适配，不提供实现、配置或参数集。
- 人工接受只表示计划层同意进入下一步，不表示代码已改、证书已换、协议已上线或验证已通过。
- 计划比较基于扫描发现与用户上下文；未发现的资产、未提供的协议事实不会被推理补齐。
- 影响图是静态线索图，不是运行时调用图或爆炸半径证明。
