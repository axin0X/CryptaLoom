# ADR-0011：双目标比较与迁移计划作为独立编排层

| 项目 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-21 |
| 阶段 | v0.8 |
| 相关 | ADR-0009（独立 PQC 策略引擎）、ADR-0010（独立 Guomi 评估） |

## 背景

v0.6 与 v0.7 已分别建立独立 PQC、Guomi 策略引擎。两者共享 `CryptoAsset`，但 verdict 词表、候选、规则包和限制都不同。v0.8 需要同一资产同时回答两个目标、比较差异、形成依赖 DAG，并记录人工决定。

直接合并两套 verdict（例如引入统一 `risk_score`）会丢失各自语义，也容易把“两个候选同时存在”误读为混合方案安全。把计划逻辑塞进任一策略引擎则会让 PQC 依赖 Guomi 或反之，破坏独立演进。

## 决策

1. 新增独立 `migration` 包，只读消费已完成的 `PQCAssessment` 与 `GuomiAssessment`，不重新执行规则、不改写 verdict。
2. `DualAssetAssessment` 原样嵌入两套评估；`pqc+guomi` 不是第三套 verdict，比较层只新增 `AssetComparison`。
3. 比较固定输出 7 个差异维度，冲突、共享前置、unknown 与混合方案都显式建模。
4. 混合方案来自 curated `cryptaloom.migration.dual_target` 规则包；输出只有 `review_required`，模型不提供 `is_safe`/`may_enable`，`automatic_activation` 与 `safe_to_enable` 固定 `false`。
5. 计划是静态 DAG 与人工决策清单，不是执行器；`MigrationPlan` 快照不可变，决定按 `(project_id, plan_version, task_id)` 单独持久化。
6. 每个任务必须通过 `TaskTrace` 回溯资产、assessment、rule id/version 和规则包；共享任务至少两条 trace。
7. 计划状态不包含“迁移完成”；接受任务只表示计划层同意，执行与验证留给 v0.9。

## 后果

- PQC/Guomi 引擎保持独立，任一规则包升级不会被迫修改另一侧；双目标层可独立测试。
- 比较结果可能比“统一评分”更啰嗦，但每条差异都能回到两侧规则，不会产生无法追溯的新结论。
- 混合方案需要人工补齐组合器、协议 profile、身份绑定、失败关闭与互操作证据；系统不会自动启用。
- SQLite 增加两张表；计划与决定分离使历史快照可审计，同时决定可更新。
- 后续若引入第三个目标，比较层需要重新设计多维关系，而不是简单增加一列。

## 备选方案

- **统一 verdict 词表**：拒绝。会丢失 PQC/Guomi 各自语义，并制造合并后的安全暗示。
- **在 `services/pqc` 内生成计划**：拒绝。破坏独立 profile，Guomi 或缺席或成为 PQC 的附属。
- **只输出比较、不落库计划**：拒绝。无法满足人工决定、计划版本与可审计要求。
- **自动把混合方案标为安全**：拒绝。标准只定义原语与迁移原则，不证明任意组合器安全。
