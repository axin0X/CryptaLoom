# 评估与迁移

扫描之后有四步：PQC 评估、国密评估、双目标迁移计划、迁移验证。四步都只读消费已有事实，输出候选、缺口与前置条件，不生成替换指令。

## 1. 共同约束

- **输入是扫描结果**：评估层不改写 finding、不重跑规则；两套评估可以并列，但不合并成一个 verdict。
- **用途驱动**：按 `algorithm_id + UsageType` 选规则。同一算法的签名、加密、密钥交换、证书用途分开匹配。
- **候选不是指令**：每条候选都带 `requires_manual_decision=true`，给出标准参数集和影响面，由人决定选哪个、何时换。
- **unknown 是一等答案**：缺少协议、数据保密期限、性能约束、密钥来源时写 unknown，不从名字推测。
- **固定非结论语义**：所有输出声明「不构成合规认证」「不宣称传统算法已被攻破」「不表示迁移完成」。

<a id="assessment-pqc"></a>

## 2. PQC 评估

**输入。** 去重资产、每个资产的算法与用途，以及可选的上下文（数据保密期限、迁移窗口、协议、性能/尺寸约束）。

**输出。** 每条资产的 `migration_status`（固定 `not_started`）、候选算法、缺口、前置条件，以及 `current_compromise_asserted=false`。

**规则。**
- 只做候选映射：RSA/ECDSA 签名 → ML-DSA / SLH-DSA，RSA/ECDH 密钥建立 → ML-KEM；哈希与对称算法不给替换候选。
- 类别不变量在加载时校验：签名规则不能映射到 KEM，哈希/对称不能映射到签名。
- HNDL（先存后解）只用于密钥建立与传输，不用于签名、哈希或对称。
- 参数集不自动选择；性能/尺寸约束只生成「待验证」检查，不声称实测通过。

**不做。** 不判断当前算法是否已被攻破，不估算迁移成本，不生成代码改动。

<a id="assessment-guomi"></a>

## 3. Guomi 评估

**输入。** 同上，另可带 SM2 证书（DER/PEM）与 TLCP 配置（OpenSSL 风格）。

**输出。** 每条资产的国密候选、SM2 角色（签名 / 公钥加密 / 密钥交换 / 证书）、缺口与影响面；固定 `compliance_claimed=false`、`status=evaluated`。

**规则。**
- SM2 按用途拆角色；SM4/ZUC 的模式、填充、认证、IV 缺失时记 unknown。
- 每条候选说明接口、证书、协议、密钥管理、数据格式五类影响。
- 证书只做结构解析：指纹、字段、SM2 曲线、KU/CA、SAN 与 issuer/subject 名称链；**不验证**签名、信任锚、吊销、主机名或证书策略。
- TLCP 只读静态配置，判断协议版本、密码套件与证书引用，不做握手。
- 外部工具（GmSSL / Tongsuo / OpenSSL）只在显式请求时探测，记录版本与能力；缺失或读不出算法列表时记 `missing`/`error`，不执行命令。

**不做。** 不输出合规结论、不给评分、不判断是否「满足密评要求」。

<a id="assessment-migration"></a>

## 4. 双目标迁移计划

**输入。** 已完成的 PQC 与 Guomi 评估（可同时或只带一套），以及 profile（`pqc` / `guomi` / `pqc+guomi`）。

**输出。** 每个资产的 7 维差异（算法、用途、接口、证书、协议、部署、前置条件）、冲突、共同前置、unknown、混合方案，以及不可变的计划快照与任务 DAG。

**规则。**
- `DualAssetAssessment` 原样嵌入两套评估，比较层只新增 `AssetComparison`，不改写 verdict。
- 混合方案来自 curated 规则包，输出只有 `review_required`；模型里没有 `is_safe` / `may_enable`，`automatic_activation` 与 `safe_to_enable` 固定 `false`。
- 计划是静态 DAG 加人工决策清单，不是执行器。任务按拓扑序排列，每个任务带 `TaskTrace`（资产、评估、规则 ID 与版本）。
- 计划快照不可变；接受/拒绝按 `(project_id, plan_version, task_id)` 单独持久化，记录理由与负责人。
- 计划状态不含「迁移完成」。接受任务只表示计划层同意，执行与验证在下一阶段。
- 证据阻塞可被显式解除：`protocol_proof` 可引用同一项目、计划版本与任务下 `status=passed` 的 `protocol_handshake` 运行；`unknown_fact` / `conflict` 只能提交人工声明（说明 ≥ 10 字，附负责人）。解除按 `(project_id, plan_version, task_id, blocker_id)` 持久化并可撤销；解除只说明「有依据」，不代表迁移完成。
- 任务状态为 `done` 时仍受未解除证据与未满足依赖约束：任一存在即回落为 `blocked`。计划状态在未解除证据清空后按决策进度推进，不会因 `done` 跳过证据。
- 批量决策一次写入同一条决定（显式任务列表、单事务）；用于数百条任务量级的评审收敛，每条仍单独保留决策记录，可被后续单条决策覆盖。

<a id="assessment-validation"></a>

## 5. 迁移验证

**输入。** 不可变计划、派生出的验证任务，以及可选的 after scan 与外部工具。

**输出。** 每个任务的执行状态（`not_started` / `running` / `passed` / `failed` / `blocked` / `not_applicable`）与证据状态；迁移前后扫描差异（`migrated` / `remaining` / `uncovered` / `new` / `removed`）。

**规则。**
- 任务从计划派生，不另建可随意编辑的清单；计划任务 ID 与 `validation_task_id` 都能定位同一任务。
- 执行状态与证据状态分开：证据要同时满足「测试通过 + after scan 完整 + 目标资产已迁移」，缺一项不算完成。
- 功能测试模板固定输入与覆盖声明；运行记录保存输入摘要、环境、脱敏命令、退出码与输出 digest。模板不承诺覆盖所有路径。
- 外部命令用固定 argv、`shell=False`、超时与临时目录；临时路径与口令在入库前替换。
- 协议握手即使成功，证据最高只到 `partial`；单次握手不能证明迁移完成。
- 迁移侧只订阅 `protocol_handshake` 且 `status=passed` 的运行，用于自动解除 `protocol_proof` 阻塞；其他测试类型即使通过也不自动解除，需人工声明。回写钩子异常不影响验证运行落库。
- after scan 不完整或路径被截断时，消失的资产不得归为 `migrated`。

<a id="assessment-evidence"></a>

## 6. 国密标准目录与证据映射

Guomi 评估的可选补充：判断项目里**有哪些技术证据**指向 GB/T 39786-2021 的控制项，不判断是否合规。

- `packs/standards.yaml` 收录 22 条可追溯标准（编号、标题、类型、状态、替代关系、官方来源），只有元数据，不含全文。
- `packs/mapping.yaml` 定义第三、四级技术子集的 12 个控制项。
- 报告状态四种：`evidence_observed`（至少一条直接证据）、`no_evidence_in_scope`、`manual_review`、`not_assessable`。
- 每条证据标注角色：`direct` / `supporting` / `ambiguous` / `traditional`；已拒绝的误报不计入。
- 输出固定 `compliance_claimed=false`，没有评分或通过/失败字段。目录与映射版本记入 `report_id`，可回溯。

## 7. 命令

```powershell
.\.venv\Scripts\cryptaloom.exe assess pqc prj_xxx
.\.venv\Scripts\cryptaloom.exe assess guomi prj_xxx --certificate cert.pem --tlcp-config tlcp.cnf
.\.venv\Scripts\cryptaloom.exe assess guomi-evidence prj_xxx --level 3
.\.venv\Scripts\cryptaloom.exe plan create prj_xxx --profile pqc+guomi
.\.venv\Scripts\cryptaloom.exe validate run prj_xxx --plan-version 1
```

完整参数与退出码见 [CLI 指南](user-guide/cli.md)，页面操作见 [Web UI 指南](user-guide/web-ui.md)。
