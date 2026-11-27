# CryptaLoom 开发路线图

修订于 2026-11-27。本文是 v1.0 之后的开发路线：方向、工作原则、各版本的范围与验收标准。P0–v1.0 的原始任务书已归档（[PROJECT_PLAN_V1](archive/history.md#archive-plan-v1)），不再更新。

- **产品定位：** 开发者优先的开源密码资产分析平台
- **主要开发环境：** Windows 10/11 x64 + PowerShell；Linux x64（Ubuntu LTS）为第二验证平台
- **技术栈：** Python 3.14 + FastAPI + Tree-sitter + SQLite；React + TypeScript + Vite；Node.js 26 LTS 仅用于构建 Web/桌面壳
- **运行时基线：** 见 [兼容矩阵](compatibility.md) 与 [ADR-0017](decisions.md#adr-0017)（Python 3.14、Node 26、Electron 45.5.0；不再支持 Windows 7/8/8.1 与老 glibc 发行版）

---

## 1. 方向

### 1.1 名称与定位

**CryptaLoom** — Open-Source Cryptographic Asset Intelligence Platform。标语：Discover. Understand. Migrate.

仓库名、Python 包、CLI、数据库、数据目录与环境变量都用同一个名字。

### 1.2 目标

让开发者知道自己的系统用了什么密码算法、在哪里、承担什么用途、依赖哪些密码库和协议，并据此生成标准化的密码资产清单、规划 PQC/国密迁移、持续检查代码变化。

### 1.3 首要用户

1. 软件开发者和开源维护者：本地扫描、了解密码 API、导出 CBOM、在 GitHub 工作流里检查新增的密码资产。
2. 密码工程师和应用安全工程师：追踪算法用途、密码库归属、依赖关系、证据和迁移建议。

企业管理者、正式密评人员、HSM/KMS 管理员不是当前的目标用户。

### 1.4 核心能力

1. 密码学语义识别：算法用途、操作、参数和上下文。
2. 密码资产依赖图：业务模块、API、密码库、依赖和协议之间的关系。
3. 多标准迁移分析：PQC 与国密分别评估、可以比较但不混用结论。
4. 迁移验证：前后扫描、功能测试、互操作测试与验证证据。
5. 标准化输出与开发集成：CBOM、SARIF、JSON、HTML、GitHub 工作流。

### 1.5 不做的事

- 自动修改业务代码、替换证书或密钥；
- 宣称系统符合国密标准或通过密评；
- 不透明的 0–100「安全分数」；
- 多租户 SaaS、企业权限系统、资产工单平台；
- 未授权的网络扫描；
- 为了功能数量一次性支持所有语言和密码库。

---

## 2. 工作原则

1. **先读现有代码再决定改什么。** 功能已实现且测试有效就复用，不为了贴合任务描述重写。
2. **一次只做一个小版本**，在现有架构内做最小改动，不顺手重构。
3. **不破坏已有能力。** 不删除旧功能、不改核心数据语义、不动用户数据目录和数据库位置。
4. **不夸大结论。** 静态发现不等于运行时使用；依赖存在不等于算法已调用；算法存在不等于漏洞；出现国密算法不等于通过密评。`unknown`、`candidate`、`needs_review` 是正常结果。
5. **单一事实源。** 内部 JSON 结果是唯一事实源，HTML/SARIF/CBOM 都由它派生；新增语言和证据适配器接入现有模型，不另建资产数据源。
6. **新规则必须有正例、负例和边界例。**
7. **本地优先。** 默认不上传源码、不执行目标代码。
8. **按个人项目的规模做事。** 不需要多人审批、每版本 ADR、审计表和状态机；只在确有需要时写简短的技术决策。遇到不可逆或影响兼容性的改动，先说明影响和回滚办法再动手。
9. **证据、置信度、发现状态和人工复核状态分开保存。** PQC 与 Guomi 共用资产模型，但规则和评估结论相互独立。

---

## 3. 技术栈与模块边界

沿用现有技术栈，不为「更先进」而重写。被扫描项目支持多种语言，不代表 CryptaLoom 自身要用这些语言开发；v1.x 不引入第二套后端实现。

| 层次 | 技术 | 用途 |
|---|---|---|
| 后端与扫描引擎 | Python 3.14 | 扫描、规则、语义、资产和迁移逻辑 |
| API | FastAPI | 本地 API |
| 数据模型 | Pydantic | 结构化契约 |
| 数据库 | SQLite | 本地项目和扫描数据 |
| 前端 | React + TypeScript + Vite | Web UI |
| 代码解析 | Tree-sitter + Python AST | 多语言源码解析 |
| 测试 | pytest、Vitest、Playwright | 单元/集成/E2E |
| CI | GitHub Actions | Windows/Linux 验证（当前未启用，见 §7.3） |

模块职责：

- `core`：领域模型、枚举、数据契约；
- `discovery` / `detection`：文件发现、解析、规则匹配；
- `semantic`：算法用途、操作、参数和上下文；
- `inventory` / `graph`：资产去重和依赖关系；
- `policies/pqc`、`policies/guomi`：后量子与国密适配评估；
- `guomi_evidence`：国密标准目录与技术证据映射；
- `cbom`：CycloneDX CBOM 只读导出；
- `migration`：双目标比较与迁移计划；
- `validation`：迁移验证和扫描差异；
- `storage`：数据库读写；`services`：业务编排；`api` / `cli`：薄入口；
- `apps/web`：React 前端；`apps/desktop`：Electron 薄壳。

命名与兼容：不为统一名称去改 asset ID、fingerprint、rule_id、数据库字段或历史报告；默认保留现有数据目录和 SQLite 文件位置。

---

## 4. 路线总览

顺序是：先让结果可信，再让结果可交换，再融入开发流程，最后扩大语言覆盖。

| 阶段 | 目标 | 子版本 | 状态 |
|---|---|---|---|
| v1.1 | 扫描质量、品牌和稳定性 | v1.1.1–v1.1.7 | 已完成；v1.1.0 为最新 Release |
| v1.2 | 运行时基线与 CBOM 标准化输出 | v1.2.1–v1.2.4 | 已完成；v1.2.0 未发布 |
| v1.3 | GitHub Action 与 PR 工作流 | v1.3.1–v1.3.4 | 暂缓 |
| v1.4 | Java/JCA/JCE 密码生态 | v1.4.1–v1.4.8 | 已完成（2026-11-25） |
| v1.5 | 开发者体验和开源贡献 | v1.5.1–v1.5.5 | 已完成（2026-11-26） |
| v1.6 | 国密技术证据映射 | v1.6.1–v1.6.3 | v1.6.1–v1.6.2 已完成（2026-11-27）；v1.6.3 进行中 |
| v1.7 | Go、JavaScript、TypeScript | v1.7.1–v1.7.3 | 未开始 |
| v1.8 | 可选的网络/二进制/运行时证据 | v1.8.1–v1.8.3 | 未开始，按需启动 |
| v2.0 | 企业能力 | 按需立项 | 未立项 |

外部用户试用有价值，但不是每个版本的阻塞条件；没有真实反馈时如实记录，继续做可独立验证的工作。

---

## 5. 已完成阶段

各版本的详细变更见 [CHANGELOG](../CHANGELOG.md)，时点证据见 [报告索引](reports/README.md)。

### v1.1 — 品牌迁移、检测可信度与基础质量（2026-11-22）

| 子版本 | 范围 | 结果 |
|---|---|---|
| v1.1.1 | v1.0 基线只读审计 | 16 项能力复核、问题分级，见[基线审计](reports/history.md#report-v1.1.1-baseline-audit) |
| v1.1.2 | CryptaLoom 品牌统一 | 仓库、包、CLI、报告、安装脚本、桌面名称统一；扫描语义与数据含义不变 |
| v1.1.3 | 人工标注 benchmark | 22 个合成样本 / 223 个调用点，development/heldout 划分，单人标注标记 `single_review` |
| v1.1.4 | C/C++ 解析与库归属 | 9 仓库解析率 69.4% → 78.54%；库归属证据门从 OpenSSL 推广到全部已登记 C 库 |
| v1.1.5 | 语义分类质量 | keyed BLAKE2 归为 MAC、`secrets` 库归属拆分、EC 私钥生成识别 |
| v1.1.6 | 扫描性能 | 600 文件 auto 7.54 s / 373 MB → 4.63 s / 91.8 MB，扫描结果不变 |
| v1.1.7 | 统一覆盖报告 | candidate/unknown/confirmed/parse failure 分开展示，四格式同源；审计修复 sdist 缺 Web 资源、截断分解、供应链 |

benchmark 指标定义（后续版本沿用）：`parse_coverage`、`confirmed_precision`、`confirmed_recall`、`candidate_inclusive_recall`、`candidate_rate`、`semantic_accuracy`、`library_attribution_accuracy`、`unknown_rate`。所有指标展示原始分子、分母和样本范围；candidate 不当作 FP，解析率不等于检测 recall，分母为 0 时显示 N/A。

### v1.2 — 运行时基线与 CBOM（2026-11-22 至 11-24）

| 子版本 | 范围 | 结果 |
|---|---|---|
| 基线 | Python 3.14 / Node 26 / Electron 45.x | [ADR-0017](decisions.md#adr-0017)；移除 Windows 7/8/8.1 与老 glibc 支持 |
| v1.2.1 | CBOM 规范与字段映射 | CycloneDX 1.7（ECMA-424 第 2 版），Schema tag 1.7.2，[ADR-0018](decisions.md#adr-0018) |
| v1.2.2 | 只读映射适配器 | 多用途不合并，unknown/candidate 保留标识，稳定排序 |
| v1.2.3 | CLI/API 导出与离线校验 | `report --format cbom`、`GET /api/scans/{id}/cbom`，随包官方 Schema |
| v1.2.4 | 展示与互操作 | Web CBOM 面板、公开 demo fixture、Schema 校验集成测试 |
| 质量加固 | Python/C/C++ 规则与语义 | +87 条 Python 规则、绑定失效/内联接收者/宏展开/指针追踪；扫描上限 5000 → 20000；Botan/Crypto++/Nettle/libgcrypt/BearSSL/NSS 等 C/C++ 包与 Python 扩展包 |

汇总见 [v1.2 汇总](reports/history.md#report-v1.2-summary) 与 [质量加固报告](reports/history.md#report-v1.2-quality-hardening-2026-11-23)。

### v1.4 — Java 密码生态（2026-11-25）

| 子版本 | 范围 | 结果 |
|---|---|---|
| v1.4.1 | Java AST | `tree-sitter-java` 解析；类型解析覆盖 import、局部变量、参数、字段、工厂返回、`var` |
| v1.4.2 | JCA/JCE 规则 | Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyGenerator、KeyStore、SSLContext 等；`getInstance` 只记配置 |
| v1.4.3 | Provider 与 Bouncy Castle | Provider 注册与算法调用分层；依赖存在不生成 confirmed 资产 |
| v1.4.4 | Maven/Gradle 依赖 | `pom.xml`、`build.gradle(.kts)`、lockfile；不执行构建、不下载依赖 |
| v1.4.5 | 受控 JAR 分析 | `cryptaloom jar inspect` 只读 Manifest/`pom.properties`/字节码，[ADR-0021](decisions.md#adr-0021) |
| v1.4.6 | Java benchmark 与端到端 | 指标独立展示，不并入其他语言 |
| v1.4.7–v1.4.8 | 规则扩充与真实语料 | JCA 33 → 47、Provider/BC 13 → 21；5 个真实项目 872 → 1,120 findings，0 删除 |

汇总见 [v1.4 汇总](reports/history.md#report-v1.4-summary) 与 [真实语料实测](reports/history.md#report-java-real-corpus-2026-11-25)。

### v1.5 — 开发者体验（2026-11-26）

| 子版本 | 范围 | 结果 |
|---|---|---|
| v1.5.1 | 首次五分钟 | [安装与快速开始](user-guide/install.md#first-five)、`doctor` 增加可选工具提示 |
| v1.5.2 | 官方 Demo | [`examples/demo-project`](../examples/README.md#example-demo)：5 文件 / 27 findings，含负例 |
| v1.5.3 | 规则开发者体验 | `cryptaloom rules validate`、[最小规则包模板](../rules/_examples/minimal-python-pack/README.md)、[快速开始](rules-authoring.md#quickstart) |
| v1.5.4 | Electron 处理 | 升级到 45.5.0，复核 sandbox/CSP/IPC，[ADR-0022](decisions.md#adr-0022) |
| v1.5.5 | 试用与反馈 | [试用说明](trial/README.md)；尚无外部反馈 |

汇总见 [v1.5 汇总](reports/history.md#report-v1.5-summary)。

### v1.6.1–v1.6.2 — 国密标准目录与技术证据映射（2026-11-27）

| 子版本 | 范围 | 结果 |
|---|---|---|
| v1.6.1 | 标准目录 | `cryptaloom.guomi_evidence` 包，`packs/standards.yaml` 收录 22 条可追溯标准；Guomi 规则包引用同步修正（SM2 引用 1–5、SM9 引用 1–5、TLCP 只引用 GB/T 38636-2020） |
| v1.6.2 | 控制项与证据映射 | `packs/mapping.yaml` 定义 12 个控制项（GB/T 39786-2021 第三/四级技术子集）；`assess guomi-evidence` CLI 与 API；每条证据带 `evidence_role`；已拒绝/已抑制的资产不进入证据范围 |

说明见 [评估文档的国密证据一节](assessments.md#assessment-guomi)。

### 路线之外的加固

这些工作不在原计划的版本号内，但已合入主线：

- 2026-11-24 检测校准：C++ `auto` 推断、同作用域接收者类型绑定、`using` 导入声明；Python fluent 接收者链与参数注解绑定。9 个真实项目 1,183 → 1,207 findings，0 删除，见[算法对照与消融](reports/history.md#report-algorithm-benchmark-2026-11-24)。
- 2026-11-25 本地 API 与工作台：Host/Origin 请求守卫、SQLite 备份端点、运行中项目删除保护、全局项目上下文、主题首帧、桌面 IPC，[ADR-0020](decisions.md#adr-0020)。
- Electron 桌面壳恢复本地运行与本地打包（2026-11-24），[ADR-0019](decisions.md#adr-0019)。

---

## 6. 进行中与后续版本

### v1.6.3 — 国密技术自查报告

状态：进行中。CLI/API 的报告输出与「不构成密评结论」声明已有，Web 展示与里程碑报告未做。

范围：

- 报告分开展示 `evidence_observed`、`no_evidence_in_scope`、`manual_review`、`not_assessable` 四类结果。
- 每项显示标准版本、扫描范围和来源。
- 明确声明这是辅助技术自查材料，不构成商用密码应用安全性评估结论。

验收：报告可追溯；未覆盖项不显示为通过；没有评分。

### v1.6.2 状态名说明

实现采用的状态名与早期草案不同，以实现为准：

| 状态 | 含义 |
|---|---|
| `evidence_observed` | 范围内至少有一条 `evidence_role=direct` 的证据 |
| `no_evidence_in_scope` | 当前扫描范围内没有找到相关证据，不代表系统未实施 |
| `manual_review` | 有支持性、歧义或传统算法证据，需要人工判断用途 |
| `not_assessable` | 证据类型（证书、TLCP 配置）未提供，工具无法判断 |

不用 `evidence_missing`，是因为它容易被读成「系统缺少该控制」；固定 `compliance_claimed=false`，不输出分数或通过/失败。

### v1.3 — GitHub 开发工作流与 PR 集成（暂缓）

目标：开发者可以在 GitHub Actions 和 Pull Request 中持续检查密码资产变化。这是可选集成，本地 CLI/Web 不依赖 GitHub。

暂缓原因：GitHub Actions 额度。现有 `action.yml` 与 [GitHub Action 指南](user-guide/github-action.md) 只描述 v1.1.0 的 composite Action；SARIF 自动上传、PR 基线比较、密码资产差异均未实现。

v1.3.1 — 现有 Action 检查：输入/输出/默认值、最小权限、fork PR、secrets、第三方 Action 版本固定、日志脱敏。验收：fork PR 不会获得不必要的写权限或 secrets。

v1.3.2 — 可选 SARIF 上传：用户显式启用才上传，使用最小权限；静态密码资产发现不得伪装成漏洞告警。验收：默认不上传；无密钥、源码和敏感绝对路径泄露。

v1.3.3 — PR 基线比较和资产差异：比较 base 与 PR 的扫描结果，展示新增、消失、用途/参数/置信度变化；复用现有 asset fingerprint；candidate/unknown 默认不作为 CI 失败条件。验收：代码移动不产生大量重复资产；规则版本变化会提示比较限制。

v1.3.4 — 使用文档和端到端示例：最小 workflow、PowerShell 本地对照命令、权限说明。

### v1.7 — 按需求扩展语言

新增语言必须沿用统一资产、证据和语义模型，并先建立 benchmark。真实需求不明确时可以延后某个语言。

v1.7.1 — Go：源码与 `go.mod`/`go.sum`；标准库 `crypto/*`、`crypto/tls`、x509、cipher；区分依赖、import、调用；不执行 `go build`/`go generate`；独立 benchmark。

v1.7.2 — JavaScript/TypeScript：Node `crypto` 与浏览器 Web Crypto；npm/pnpm/yarn 锁文件；动态算法参数、动态 import 无法证明时 unknown；独立 benchmark。

v1.7.3 — 多语言能力矩阵：各语言独立显示指标，不用总分掩盖薄弱语言；报告 unsupported 与 partial support。

### v1.8 — 可选高级证据适配器（按需启动）

主线稳定后，再根据真实需求选择。

v1.8.1 — 授权式 TLS/TLCP 端点观察：用户明确提供目标并确认有权测试；限制速率、超时和范围；一次握手只证明本次测试条件；不提供隐蔽扫描或批量探测。

v1.8.2 — 原生二进制、动态库和容器静态发现：输入视为不可信文件，限制大小、深度和解析资源；不重复实现 JAR 分析；发现符号不等于运行时使用。

v1.8.3 — 运行时证据实验：独立可选，不进入默认扫描路径；不注入或追踪未授权进程。

### v2.0 — 企业能力（未立项）

多项目/团队资产管理、资产 Owner 与工单、PostgreSQL 服务端与多租户、HSM/KMS 连接器、企业资产聚合。有真实需求时再单独规划。

---

## 7. 测试与完成标准

### 7.1 按改动范围选择测试

- 扫描规则：正例、负例、边界例和规则回归；
- 解析器：解析 fixture、失败样本和原语言回归；
- 数据模型/数据库：旧库升级和备份恢复；
- CLI/API：命令与 API 集成测试；
- Web UI：相关前端测试，关键流程用 Playwright；
- 报告导出：Schema/格式校验和真实样本导出；
- 跨平台代码：Windows 本地测试，Linux 环境可用时一并检查。

不要求每个小改动都跑全量，但不能跳过直接相关的测试。

### 7.2 小版本的完成条件

功能实现、相关测试和必要文档都完成，且没有未解释的测试失败，才算完成。仍有问题时写明「部分完成」或「被阻塞」。每个版本结束时记录：完成内容、主要修改文件、实际运行的测试命令与结果、未运行的测试及原因、遗留问题。

### 7.3 CI

GitHub Actions 当前未启用（账户额度）。合并前的依据是本地 `scripts/check.ps1` / `check.sh`、全量 pytest，以及可用 Linux 环境上的复跑。恢复 CI 前不要声称「CI 已通过」。tag 与 Release 只在维护者决定发布时创建。

---

## 8. 竞品研究

只在 CBOM、Java、GitHub 集成或产品定位这类关键决策时做竞品研究。结论优先使用官方文档、官方仓库和可复现试用；无法核验的写 unknown。不把 CryptaLoom 宣传成「第一个」「最准」「全覆盖」，除非有可验证的证据。

差异化方向：本地优先、Windows/Linux 可运行；开发者能读懂的源码级语义和证据；代码、API、密码库和依赖之间的关系追踪；标准化 CBOM；PQC 与国密两条独立路径；带正负例测试的可扩展规则体系；CLI 与 GitHub 开发流程集成。

---

开发优先级始终是：**可信检测 > 标准化输出 > 开发工作流集成 > 语言生态扩展 > 可选高级证据。**
