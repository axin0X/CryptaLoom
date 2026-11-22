# 迁移验证闭环（v0.9；v1.1.7 未变）

本文件说明 CryptaLoom v0.9 的验证层：它把 v0.8 迁移计划中的任务派生为**可执行验证任务**，调用本机已探测到的外部工具或内置适配器，保存环境、命令、退出码、输出摘要和固定输入版本，并用迁移前后扫描差异约束证据状态。验证是**有范围、有环境、可复现**的测试记录，不是全系统安全证明。

## 1. 目标与非目标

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

## 2. 分层与数据流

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

## 3. 验证任务派生

`ValidationService` 读取项目当前迁移计划，按 `PlanTask` 派生验证任务：

| 计划任务类型 | 验证目标 |
|---|---|
| `candidate_review` 等带明确候选的任务 | 按资产用途选择功能模板；目标族与参数集取计划候选 |
| `protocol_proof` | `tls-handshake-v1`；仅在显式授权目标时可执行 |
| 无候选、无对应模板或目标不适用 | `not-applicable-v1`，记录原因 |
| 人工拒绝/不适用的计划任务 | 仍保留派生记录，证据不因点击改变 |

同一计划版本的任务集合稳定可复现；重新运行只新增运行记录，不改写历史运行。任务 ID 同时支持计划任务 ID 和派生的 `validation_task_id`，API/Web 使用后者。

## 4. 功能测试模板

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

## 5. 外部工具探测与适配器

### 5.1 探测

`ToolDetector` 对 OpenSSL、GmSSL、Tongsuo、liboqs 分别记录：

- `status`：`available` / `missing` / `error`；
- 可执行路径与版本；
- 签名算法、KEM 算法、可支持的验证类型；
- 探测命令（argv、退出码、输出摘要与 digest）；
- 缺失/失败/能力不可读的原因。

发现顺序：显式覆盖（`CRYPTALOOM_OPENSSL` 等环境变量或调用参数）→ `PATH` → 平台常见安装位置。Windows 上 OpenSSL 还会检查 Git for Windows 的 `usr/bin/openssl.exe` 等路径。仅找到文件不算可用：版本命令必须成功，算法列表或 help 必须可读。

### 5.2 适配器

| adapter_id | 执行方式 | 覆盖 |
|---|---|---|
| `openssl` | 固定 `genpkey`/`pkey`/`pkeyutl`/`dgst`/`s_client` argv | 签名、加密、KEM、TLS 握手 |
| `tongsuo` | 与 OpenSSL 共用命令适配器，独立探测 | 同 OpenSSL，按实际能力裁剪 |
| `gmssl` | `sm2keygen`/`sm2sign`/`sm2verify`/`sm2encrypt`/`sm2decrypt` | SM2 签名、SM2 加密 |
| `liboqs` | 进程内 `oqs.KeyEncapsulation` | ML-KEM 封装/解封装 |

所有外部命令使用 `shell=False`、固定参数、超时、独立临时目录；继承的 `OPENSSL_CONF`/`OPENSSL_MODULES`/`GMSSL_CONF` 会被移除。临时路径在持久化 argv 中替换为 `<tmp>`，GmSSL 密码替换为 `<redacted>`；stdout/stderr 只保留有界摘要，完整输出只计算 digest。

显式 `--adapter` 指向不可用工具时返回配置错误；`auto` 下没有可用工具时记录 `not_applicable` 运行，不执行命令，并写明缺失原因。

### 5.3 网络握手

`NetworkTarget` 只能由调用方显式构造，`authorization` 固定为 `True`。CLI 仅在传入 `--authorize-network HOST:PORT` 时创建目标，支持 `[IPv6]:port`；API 请求必须同时提供 `network_authorized=true`、host 与 port。未授权时：

- 不构造网络目标；
- 不执行任何探测或连接；
- 握手任务记录 `not_applicable` 与限制。

执行后也只记录本次授权目标的握手结果，不扫描其他端口，不证明目标强制 PQC、国密或混合 profile。

## 6. 迁移前后扫描差异

`ScanComparisonEngine` 读取两次扫描的资产投影与 analysed paths，输出：

| 类别 | 含义 |
|---|---|
| `migrated` | 同一路径上存在不同算法资产的配对，目标算法属于计划目标族；用 `ScanMigrationPair` 保留 source/target |
| `remaining` | 源算法资产仍在迁移后范围中 |
| `uncovered` | 源资产所在路径未被迁移后扫描覆盖，或 after scan 非 `completed`/路径被截断 |
| `new` | 迁移后出现的、不在 before 资产中的资产 |
| `removed` | 迁移前存在、迁移后范围内未观察到的资产；不等于删除证明 |

`coverage_complete` 仅在 after scan 为 `completed` 且 scope 未截断时为真。路径截断或扫描不完整时，消失的源资产只归 `uncovered`，不能声称已迁移。比较只处理已持久化扫描，不触发新扫描。

## 7. 六态与证据规则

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

## 8. 持久化与 API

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

## 9. CLI 与 Web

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

## 10. 可复现性与已知限制

- 记录环境包括 Python、平台、主机名摘要、工具版本与探测输出；同一用例换环境必须重新记录，不能沿用旧结论。
- 固定输入与模板版本可复跑；外部工具构建差异、算法参数集缺失或系统配置不同会导致不同的真实结果，失败必须保留。
- 当前静态扫描规则不自然产生 ML-DSA/ML-KEM 目标资产；真实迁移证据要求项目在迁移后扫描中确实出现目标算法资产。没有真实 after scan 时证据只能 `partial`。
- GmSSL/Tongsuo/liboqs 适配器按各自 CLI/API 编写，但本机未安装这些工具，未做真实端到端验证；对应路径只能在安装后的环境执行并重新记录。
- SLH-DSA 映射到 `SLH-DSA-SHAKE-128s`，是否被具体 OpenSSL 构建支持由探测列表决定，不能假定。
- 任何“测试通过”只适用于记录的环境、工具版本、参数集和模板用例；不是全系统安全结论，也不替代协议安全证明、合规认证或运行时观测。
