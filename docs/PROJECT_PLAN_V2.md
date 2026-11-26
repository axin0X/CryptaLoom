# CryptaLoom 继续开发任务书（PROJECT_PLAN_V2）

**任务书版本：** 2.4（个人开发 / AI Agent 执行版）<br>
**修订日期：** 2026-11-26<br>
**当前代码基线：** CryptaLoom v1.2.0 + 2026-11-24 检测校准 + 2026-11-25 v1.4 Java 支持 + 2026-11-26 v1.5 开发者体验（v1.3 暂缓；v1.4 与 v1.5 已完成）<br>
**产品定位：** 开发者优先的开源密码资产分析平台  
**主要开发环境：** Windows 10/11 x64，AI Agent 使用 PowerShell 原生开发  
**目标运行平台：** Windows 10/11 x64、Linux x64（优先 Ubuntu LTS）  
**技术栈：** Python 3.14 + FastAPI + React + TypeScript + Vite + Tree-sitter + SQLite；Node.js 26 LTS（构建）  
**适用对象：** 项目所有者本人及其本地 AI Agent

> **2026-11-22 运行时基线更新（ADR-0017）：** Python 最低版本为 **3.14**（支持矩阵为 3.14；托管 CI 暂停），Node 为 **26 LTS**，Electron 为 **45.5.0**（v1.5.4 起；此前后为 45.4.1）；Windows 7/8/8.1 与老 glibc 发行版不再支持。下文 §2.1/§2.2 中出现的“Electron 22”“Python 3.11+”属于 v1.0/v1.1 历史基线；当前实现与支持范围以本文顶部、`docs/compatibility.md` 和 ADR-0017 为准。

> **2026-11-26 阶段状态：** v1.2.0 开发线已完成 CBOM 与质量加固，并完成四项检测校准（9 个真实项目 1,183 → 1,207，confirmed +14、C1 +10、0 删除）；v1.4.1–v1.4.8 Java 支持、v1.5.1–v1.5.5 开发者体验均已完成。由于托管 GitHub Actions 额度耗尽，**v1.3.1–v1.3.4 仍暂时跳过**；v1.5 不改变 `__version__` 与打包版本（仍为 `1.2.0`），不创建 tag/Release。不要执行、提交或触发任何 v1.3/v1.4/v1.5 workflow，除非项目所有者明确恢复并给出额度。

---

# 0. 给 AI Agent 的执行说明（先读）

你正在维护一个已经完成 v1.0 的项目，不是在空仓库里从头开发。请把本文件作为 v1.0 之后的当前开发路线。原始 P0—v1.0 任务书和项目说明用于理解已有架构与历史决策，不能要求用户重新执行已经完成的阶段。

## 0.1 最重要的五条规则

1. **先看现有代码，再决定改什么。** 如果功能已经实现且测试有效，就复用，不要为了符合任务描述而重写。
2. **一次只做用户指定的一个小版本。** 完成当前小版本、运行测试、简要汇报后停止，等待用户安排下一步。
3. **优先做真实功能，不堆管理流程。** 不要为每个小版本创建大量审计表、审批表、状态机或形式化报告。只交付完成任务所必需的代码、测试和必要文档。
4. **不能破坏已有能力。** 不得擅自删除旧功能、改变核心数据语义、覆盖用户修改或丢失本地数据。
5. **不夸大扫描结论。** 静态发现不等于运行时使用；依赖存在不等于算法已调用；算法存在不等于漏洞；国密算法出现不等于通过密评。

## 0.2 每次任务的固定工作方式

收到一个小版本任务后，按以下顺序执行：

1. 阅读本文件中对应小版本的目标、范围和验收标准。
2. 检查仓库、相关代码、现有测试和 Git 工作区状态。
3. 用几句话说明准备修改哪些模块，然后直接开始实现；遇到非关键细节不要反复询问。
4. 尽量在现有架构内做最小改动，不进行与当前目标无关的重构。
5. 增加或更新测试，运行相关测试；条件允许时运行完整测试。
6. 更新必要的 README、用户文档或开发说明，不要求每一步都生成单独的长篇报告。
7. 汇报完成内容、修改文件、测试结果、未解决问题，然后停止。

如果发现目标功能已经存在，不要重复开发；验证其行为和测试覆盖后，可以把该小版本的工作收敛为补测、修 bug 或文档完善。

## 0.3 Windows 原生开发要求

- 默认在 Windows 10/11 原生环境中使用 PowerShell 执行命令。
- 不得假设 Bash、WSL2、Docker、Git Bash 或 Linux 命令已安装；它们不是项目开发的必需前提。
- Python 虚拟环境可直接通过 `\.venv\Scripts\python.exe` 调用，不要求先执行激活脚本。
- 本地开发、启动、测试和打包说明必须提供 PowerShell 命令；Linux 用户说明也要保留。
- 代码使用跨平台路径 API；外部命令使用参数数组并默认 `shell=False`。
- Windows 是主要开发平台，但产品不能写成 Windows 专属；Linux 兼容性通过现有 GitHub Actions 或可用 Linux 环境验证。
- 如果 Linux CI 需要推送远端才能运行，不得擅自 push；先完成本地检查，并告诉用户需要由其触发远端 CI。

## 0.4 个人开发模式：不要引入不必要的企业流程

本项目由一个开发者和本地 AI Agent 共同开发。以下不是默认要求：

- 不需要多人审批或第二名审核者；
- 不需要每个版本都走正式 `READY_FOR_REVIEW/ACCEPTED` 状态机；
- 不需要每个小版本都创建 ADR、审计报告、Manifest 和会议记录；
- 不需要多租户、组织权限、复杂工单和 SaaS 管理后台；
- 不需要 Agent 自动联系用户、发 GitHub Issue、建仓库或发布版本；
- 不需要为尚无真实需求的企业场景提前增加 HSM/KMS 和运行时监控。

只在确实需要时记录简短技术决策。遇到不可逆操作或可能破坏兼容性的改动，先向用户说明影响并等待确认。

## 0.5 安全保护与授权边界

未经用户明确要求，不得：

- 执行 `git reset --hard`、`git clean -fd`、强制覆盖 checkout/restore 等可能丢弃用户改动的操作；
- 删除或覆盖用户数据库、备份、报告、benchmark 数据、fixture、`.env` 或其他本地文件；
- 擅自 commit、push、创建/删除 tag、发布 Release、修改 Git remote 或 GitHub 仓库设置；
- 上传源代码、依赖清单、扫描结果或日志到外部服务；
- 对未授权主机执行网络探测；
- 执行被扫描项目的脚本、构建、安装钩子或目标代码。

常规代码实现、测试补充、局部重构和小型依赖调整可自主完成。若需要改变核心资产模型、数据库 Schema、主要技术栈、外部 API 语义或用户数据目录，先说明影响和回滚办法，再等待用户确认。

## 0.6 项目核心技术原则

- 一个统一的密码发现引擎，多条独立迁移分析路径。
- 密码资产以“算法 + 用途 + 操作 + 上下文”为核心，不以算法名称作为唯一身份。
- 证据、置信度、发现状态和人工复核状态分开保存。
- `unknown`、`candidate`、`needs_review` 是正常结果，不得为提高命中数量而猜测。
- PQC 与 Guomi 共用资产模型，但保持独立规则和独立评估结论。
- JSON 内部结果是单一事实源；HTML、SARIF、CBOM 等均由同一结果派生。
- 新规则必须有正例、负例和边界测试。
- 默认本地运行，不上传源码，不执行目标代码。

---

# 第一部分：项目方向与现有 v1.0 基线

## 1. 项目定位

### 1.1 正式名称

**CryptaLoom**  
**英文定位：** Open-Source Cryptographic Asset Intelligence Platform  
**中文定位：** 开发者优先的开源密码资产分析平台  
**标语：** Discover. Understand. Migrate.

CryptaLoom 是唯一正式名称；仓库名、Python 包、CLI、数据库、数据目录与环境变量均使用同一名称。

### 1.2 一句话目标

让软件开发者知道自己的系统使用了什么密码算法、这些算法在哪里以及承担什么用途、依赖哪些密码库和协议，并帮助开发者生成标准化密码资产清单、规划 PQC/国密迁移和持续检查代码变化。

### 1.3 首要用户

1. **软件开发者和开源维护者：** 本地扫描代码、了解密码 API、导出 CBOM、在 GitHub 工作流中检查新增密码资产。
2. **密码工程师和应用安全工程师：** 追踪算法用途、密码库归属、依赖关系、证据和迁移建议。

暂时不以企业管理者、正式密评人员或 HSM/KMS 管理员作为首要用户。

### 1.4 产品核心能力

1. 密码学语义识别：理解算法用途、操作、参数和上下文。
2. 密码资产依赖图：追踪业务模块、API、密码库、依赖和协议。
3. 多标准迁移分析：分别评估 PQC 和国密适配，比较差异但不混合 verdict。
4. 迁移验证：保留迁移前后扫描、功能测试、互操作测试和验证证据。
5. 标准化输出与开发集成：CBOM、SARIF、JSON、HTML 和 GitHub 工作流。

### 1.5 暂时不做

- 自动修改用户业务代码、自动替换证书或密钥；
- 自动宣称系统符合国密标准或通过密评；
- 不透明的 0—100“安全分数”；
- 多租户 SaaS、企业权限系统和复杂资产工单平台；
- 未经授权的网络扫描；
- 为追求功能数量而一次性支持所有语言和密码库。

## 2. v1.0 已有基础（开发前必须核对）

以下来自 v1.0 项目说明（历史资料），属于项目自述。Agent 必须在 v1.1.1 中核对仓库和测试，不得把说明文件里的数字直接当作已独立验证的事实。

### 2.1 已报告实现

| 模块 | v1.0 项目说明所述能力 |
|---|---|
| CLI/API/Web | CLI、本地 FastAPI、10 页 React + TypeScript Web UI |
| 桌面封装 | Electron 22 薄壳（v1.2 起升级到 45.x；v1.5.4 起为 45.5.0） |
| 源码分析 | Python AST、C/C++ Tree-sitter（v1.4 增加 Java Tree-sitter） |
| 规则体系 | 10 个规则包、138 条规则、257 个受检符号（v1.0 时点；v1.1.7 为 143 条 / 262 符号；v1.2 质量加固后 253 条 / 365 符号；2026-11-24 扩展后 28 包 / 373 条 / 522 符号；v1.4 后 **30 包 / 443 条 / 590 符号**，当前数字以 `docs/rules-coverage.md` 为准） |
| 语义分析 | 用途、操作、参数、局部绑定、unknown |
| 资产图 | 跨扫描去重、依赖图、增量更新 |
| 密码评估 | 独立 PQC 和 Guomi 评估、双目标比较 |
| 迁移计划 | 任务 DAG、不可变计划、人工决定 |
| 迁移验证 | 验证模板、OpenSSL/GmSSL/Tongsuo/liboqs 适配、前后扫描差异 |
| 报告 | JSON、HTML、SARIF 2.1.0 |
| 分发 | wheel、Windows/Linux 安装脚本、GitHub composite Action |

### 2.2 已报告的主要缺口

- Java 源码已支持 AST/JCA/JCE 与 Provider 规则；Go/JavaScript/TypeScript/Rust 尚无完整语义解析；
- 没有 CycloneDX CBOM 导出（v1.2.1–v1.2.4 已补齐，见 [`reports/v1.2-summary.md`](reports/history.md#report-v1.2-summary)）；
- 没有运行时、网络、二进制、容器、HSM/KMS 证据；
- 国密标准条目与技术证据映射尚未实现；
- 缺少多项目和外部用户采用数据；
- Electron 22 已停止维护的问题已由 v1.2.0 解决（升级到 45.x）；v1.5.4 进一步对齐到 **45.5.0**（ADR-0022）。桌面壳的本地运行与本地打包已于 2026-11-24 恢复（ADR-0019），托管 CI/Release 打包发布仍暂停，签名策略与托管恢复仍需后续决定。

### 2.3 重要数据的解释

项目说明提到：9 个真实密码/TLS 仓库共扫描 9,562 个文件，其中 7,510 个解析成功、2,052 个失败；得到 10,695 条线索，其中 3,413 条 confirmed、7,282 条 candidate。另有 600 文件的性能基线，单 worker 4.086 秒 / 94.5 MB，自动 worker 6.911 秒 / 384.5 MB。

这些数据只能作为待复现基线：

- candidate 不等于误报；
- confirmed 数量不等于 precision；
- 解析成功率不等于 detection recall；
- 项目说明中的一次性能测量不等于所有机器上的性能承诺。

---

# 第二部分：技术架构与开发约束

## 3. 技术栈

除非当前仓库存在明确问题，否则沿用现有技术栈，不要为追求“更先进”而重写：

| 层次 | 技术 | 用途 |
|---|---|---|
| 后端与扫描引擎 | Python 3.14 | 扫描、规则、语义、资产和迁移逻辑 |
| API | FastAPI | 本地 API |
| 数据模型 | Pydantic | 结构化契约 |
| 数据库 | SQLite | 本地项目和扫描数据 |
| 前端 | React + TypeScript + Vite | Web UI |
| 代码解析 | Tree-sitter + Python AST | 多语言源码解析 |
| 图可视化 | 复用当前项目已采用的图组件；若需新增，优先在 React Flow / Cytoscape.js 中择一 | 资产依赖图 |
| 测试 | pytest、前端测试工具、Playwright | 单元/集成/E2E |
| CI | GitHub Actions | Windows/Linux 验证 |

被扫描项目支持多种语言，不代表 CryptaLoom 自身需要用这些语言开发。v1.x 不要无必要引入 Rust、Go、Java 等第二套后端实现。

## 4. 模块边界

继续沿用现有模块职责：

- `core`：领域模型、枚举、数据契约；
- `discovery` / `detection`：文件发现、解析、规则匹配；
- `semantic`：算法用途、操作、参数和上下文；
- `inventory` / `graph`：资产去重和依赖关系；
- `policies/pqc`：后量子迁移评估；
- `policies/guomi`：国密适配评估；
- `migration`：双目标比较与迁移计划；
- `validation`：迁移验证和扫描差异；
- `storage`：数据库读写；
- `services`：业务编排；
- `api` / `cli`：薄入口；
- `apps/web`：React 前端。

新增语言、CBOM、规则和证据适配器应接入现有模型，不能建立第二套资产数据源。

## 5. 兼容与命名原则

- 新 UI、README、CLI help 和新报告统一使用 CryptaLoom。
- 仓库名、Python 包名 `cryptaloom`、CLI 命令、数据库文件 `cryptaloom.sqlite3`、数据目录与 `CRYPTALOOM_*` 环境变量使用同一名称，不保留旧名称别名。
- 不要为了统一名称而更改 asset ID、fingerprint、rule_id、数据库字段或历史报告内容。
- 默认保留现有数据目录和 SQLite 文件位置。不要自动移动或删除已有数据库。
- 本地代码目录、Git remote、GitHub 仓库名、Release、Tag 和包仓库名称的变更需用户明确要求。
- Electron appId/安装目录已按 CryptaLoom 命名；涉及安装标识的破坏性变更先审计，并等待用户确认。

---

# 第三部分：后续开发路线总览

开发顺序以“先让结果可信，再让结果可交换，再让工具融入开发流程，再扩大语言覆盖”为原则。

| 阶段 | 目标 | 子版本 | 状态 |
|---|---|---|---|
| v1.1 | 现有扫描质量、品牌和稳定性 | v1.1.1—v1.1.7 | ✅ 已完成；v1.1.0 为最新 Release |
| v1.2 | CBOM 标准化输出 | v1.2.1—v1.2.4 | ✅ 开发线完成；v1.2.0 未发布 |
| v1.3 | GitHub Action 与 PR 工作流 | v1.3.1—v1.3.4 | ⏸️ 暂时跳过（CI 额度耗尽） |
| v1.4 | Java/JCA/JCE 密码生态 | v1.4.1—v1.4.8 | ✅ 2026-11-25 完成（Java 68 条规则；JAR 为独立 CLI 能力；真实 Java 语料 +248 findings） |
| v1.5 | 开发者体验和开源贡献 | v1.5.1—v1.5.5 | ✅ 2026-11-26 完成（不发布 Release） |
| v1.6 | 国密技术证据映射 | v1.6.1—v1.6.3 | ⬜ 未开始 |
| v1.7 | Go、JavaScript、TypeScript 扩展 | v1.7.1—v1.7.3 | ⬜ 未开始 |
| v1.8 | 可选网络/二进制/运行时证据实验 | v1.8.1—v1.8.3 | ⬜ 未开始 |
| v2.0 | 有真实需求后再考虑企业能力 | 按需立项，不是当前承诺 | ⬜ 未立项 |

**个人开发原则：** 外部用户试用是有价值的，但不是每个版本的阻塞条件。没有真实用户反馈时，明确记录“尚未验证”，继续完成可独立验证的技术工作即可。

---

# 第四部分：逐步开发任务

# v1.1 — 品牌迁移、检测可信度与基础质量

## v1.1.1 — v1.0 基线审计（只读）

**目标：** 搞清楚当前仓库真正完成了什么、哪些测试可复现、哪些缺口最值得优先修复。

**工作内容：**

1. 检查 Git 分支、HEAD、工作区未提交改动和仓库目录；保护用户已有修改。
2. 对照本文件第二部分，检查 CLI/API/Web、扫描器、规则、语义、资产图、PQC、Guomi、迁移、验证、报告、安装和 GitHub Action 的实际代码入口。
3. 查看现有测试，运行 Windows 本地可执行的测试；记录通过、失败、跳过和未运行情况。
4. 检查 Python/Node 版本、依赖锁定、SQLite schema、规则包版本以及 Windows/Linux CI 配置。
5. 检查 Electron 当前版本是否仍受支持；只给出处置建议，不在本阶段升级。
6. 区分代码已实现、测试已验证、文档声称和当前无法验证四类事实。

**不做：** 不修改产品代码、不升级依赖、不更名、不重构、不发布。

**验收：** 有一份简明基线报告，明确当前 commit、工作区状态、核心测试结果、主要风险和推荐下一步；不得把无法运行的测试写成通过。

**给 Agent 的指令：**

```text
现在只执行 v1.1.1：对现有 CryptaLoom v1.0 仓库做只读基线检查。当前开发环境是 Windows 原生 PowerShell。先检查 Git 状态和未提交改动，保护用户文件；核对项目说明中的功能是否在代码和测试中真实存在；运行本机可执行的测试并记录结果；检查依赖、数据库 schema、规则版本、Windows/Linux CI、GitHub Action 和 Electron 版本。不要修改产品代码、不要升级依赖、不要更名、不要发布。生成一份简洁的 docs/reports/v1.1.1-baseline.md，区分代码证实、测试证实、文档自述和无法验证。完成后汇报并停止，不要开始 v1.1.2。
```

## v1.1.2 — CryptaLoom 品牌统一（已完成）

**目标：** 将仓库、Python 包、CLI、报告、安装脚本与桌面显示统一为 CryptaLoom 品牌，同时保持扫描语义与数据含义不变。

**工作内容：**

1. 依据 v1.1.1 检查 README、Web UI、CLI help、API metadata、报告标题、安装说明、桌面显示名称和示例中的品牌触点。
2. 统一使用 CryptaLoom，英文定位为 `Open-Source Cryptographic Asset Intelligence Platform`，标语为 `Discover. Understand. Migrate.`。
3. CLI 入口统一为 `cryptaloom`（console script 与 `python -m cryptaloom`）。
4. 环境变量统一使用 `CRYPTALOOM_*` 前缀。
5. Python import 路径、数据库文件、用户数据目录、asset ID、fingerprint、rule_id 与 JSON 语义随品牌统一为 `cryptaloom`；不改变扫描结论与数据含义。
6. Electron 显示名称、appId 与安装目录统一为 CryptaLoom。
7. 仓库名、Git remote 与 GitHub 仓库名统一为 CryptaLoom。
8. 更新 README 和必要的品牌说明。

**不做：** 不重写架构、不改变扫描语义、不删除用户历史数据、不发布新版本。

**验收：** 品牌统一；CLI/配置/数据库继续工作；现有测试通过。

**给 Agent 的指令：**

```text
现在只执行 v1.1.2：将仓库、Python 包、CLI、报告、安装与桌面显示统一为 CryptaLoom。先检查实际存在的名称触点，再统一命名。Python import 路径、数据库文件、数据目录、asset ID、fingerprint、rule_id 与 JSON 语义使用同一 CryptaLoom 拼写，但不改变扫描结论与数据含义。仓库名、remote、Electron appId 与安装目录一并统一。不要增加其他功能。完成相关测试并汇报修改文件，随后停止，不要开始 v1.1.3。
```

## v1.1.3 — 建立密码 API 人工标注基准集

**目标：** 为扫描检测和语义质量建立可重复的测试依据，避免只根据命中数量判断效果。

**工作内容：**

1. 为 Python、C、C++ 建立正例、负例和边界例；样本可来自自建最小项目和许可证允许使用的公开代码。
2. 真值标注记录调用点、API、算法、用途、操作、库归属和标注理由；固定样本版本或 commit。
3. 至少区分 development 和 heldout 两套数据；日常调规则只使用 development，heldout 用于阶段验收，若根据 heldout 修改规则，应更新/重新划分测试集并记录。
4. 统计以“规范化 API 调用点”为基础单位；不要混用文件数、Finding 数和去重资产数。
5. 单人开发时允许单人标注，但必须标记 `single_review`；不要假设存在第二名审核者。
6. 保留样本许可信息；不允许把不具备再分发权限的完整源代码复制进仓库。

**指标定义：**

- `parse_coverage = parsed_eligible_supported_files / eligible_supported_files`。
- `confirmed_precision = TP_confirmed / (TP_confirmed + FP_confirmed)`。
- `confirmed_recall = TP_confirmed / (TP_confirmed + TP_candidate + FN)`，candidate 表示已发现但未确认，不计入 confirmed TP。
- `candidate_inclusive_recall = (TP_confirmed + TP_candidate) / (TP_confirmed + TP_candidate + FN)`。
- `candidate_rate = candidate_predictions / all_predictions`。
- `semantic_accuracy`：在已匹配且用途可确定的调用点中，用途分类正确的比例。
- `library_attribution_accuracy`：在库归属可确定的调用点中，库归属判断正确的比例。
- `unknown_rate`：confirmed assets 中用途 unknown 的比例，同时按原因细分。

所有指标应展示原始分子、分母和样本范围。candidate 不自动当作 FP；解析率不等于检测 recall；分母为 0 时显示 N/A。

**交付：** benchmark 样本、标注格式、指标计算脚本、第一份基线结果。脚本提供 PowerShell 入口。

**给 Agent 的指令：**

```text
现在只执行 v1.1.3：为 Python/C/C++ 建立密码 API 人工标注 benchmark。以规范化 API 调用点为统计单位，建立正例、负例、边界例及 development/heldout 分区。真值不能由当前规则输出自动生成；记录来源 commit、许可证、位置、算法、用途、操作、库归属和标注理由。单人标注可接受，但标记 single_review。按任务书定义计算 parse coverage、confirmed precision/recall、candidate-inclusive recall、candidate rate、semantic accuracy、library attribution accuracy 和 unknown rate，并展示原始分子分母。不得将 candidate 直接算为 FP，也不得把解析率当作检测 recall。提供可重复的 PowerShell 基准命令。完成后停止，不要开始 v1.1.4。
```

## v1.1.4 — C/C++ 解析覆盖与库归属改进

**目标：** 根据 benchmark 中的真实失败样本改进解析器，不为追求命中数而扩大不可靠匹配。

**工作内容：**

1. 将解析失败按预处理、宏、模板、编译器扩展、头文件和语法版本分类。
2. 优先修复高频且影响密码资产识别的失败模式。
3. 检查 C/C++ 规则继承、头文件来源和第三方库归属逻辑。
4. 改进库归属时区分“符号匹配”与“库归属被证明”。
5. 对宏别名、函数指针、跨文件声明、动态分派等无法确认的情况保留 candidate/unknown。
6. 每项修复增加最小正例、负例和回归样本。

**验收：** 重新运行 benchmark，报告 parse coverage、precision、recall 和库归属变化；任何指标回退必须给出具体样本和原因；不能通过宽泛正则或降低确认门槛虚增召回。

**给 Agent 的指令：**

```text
现在只执行 v1.1.4：根据 v1.1.3 benchmark 改进 C/C++ 解析和库归属。先分类真实失败样本，再修复高价值问题。不要使用宽泛正则、猜测头文件归属或放宽 AST 匹配。每个修复必须有最小正例、负例和回归测试。重新计算 parse coverage、confirmed precision/recall、candidate-inclusive recall 和库归属准确度，说明指标变化。完成后停止，不要开始 v1.1.5。
```

## v1.1.5 — 密码学语义分类质量提升

**目标：** 减少算法用途混淆，使扫描结果能够回答“这个算法在这里做什么”。

**重点场景：**

- RSA 签名与 RSA 公钥加密；
- ECDSA 签名与 ECDH 密钥交换；
- SM2 签名、公钥加密、密钥交换和证书用途；
- SM3 摘要与 HMAC-SM3；
- SM4 算法、工作模式、填充与认证；
- KEM 封装/解封装与普通密钥协商；
- 算法配置对象与真正执行 sign/encrypt/decrypt 的操作。

**工作内容：**

1. 审核现有语义规则和算法用途映射。
2. 对高频混淆场景补充标注样本和反例。
3. 检查 import alias、局部遮蔽、同名自定义函数和动态算法字符串。
4. 优先复用现有语义模型；只有现有字段无法表达时才增加字段。
5. 对无法证明的用途保留 unknown，并记录 unknown_reason。
6. 输出按用途类别拆分的混淆矩阵和 semantic accuracy。

**验收：** 语义准确度单独统计；不根据变量名、注释或孤立字符串猜测用途；原有 asset ID 和 JSON 语义保持兼容。

**给 Agent 的指令：**

```text
现在只执行 v1.1.5：提升现有 Python/C/C++ 密码语义分类质量。重点检查 RSA 签名/加密、ECDSA/ECDH、SM2 多用途、SM3/HMAC-SM3、SM4 模式和 KEM 场景。优先复用当前模型；动态值和上下文不足时保留 unknown。使用 benchmark 输出用途混淆矩阵、semantic accuracy 和 unknown rate；每个修复都增加反例。完成后停止，不要开始 v1.1.6。
```

## v1.1.6 — 扫描性能、内存与大项目稳定性

**目标：** 基于真实测量优化，不以盲目增加 worker 数量作为优化手段。

**工作内容：**

1. 尝试复现 v1.0 项目说明中的 600 文件性能基线；若无法复现，记录机器、版本和数据集差异。
2. 分别测量 walker、parser、rule engine、asset dedup、graph 和 report 的耗时/内存。
3. 比较单 worker、固定 worker 和自动 worker。
4. 检查自动 worker 的内存放大、进程启动和序列化开销。
5. 检查增量扫描缓存是否会造成漏报或陈旧结果。
6. 为大文件、深目录、海量小文件和解析异常设置合理资源限制。

**验收：** 同机、同数据集、同规则版本比较；扫描范围、Finding、Evidence 和报告语义不能因性能优化而改变；输出前后数据。

**给 Agent 的指令：**

```text
现在只执行 v1.1.6：测量并优化扫描性能和内存。先复现或解释 v1.0 基线，再 profile walker、parser、规则匹配、资产去重、图构建和报告生成。重点分析自动 worker 比单 worker 更慢且更耗内存的原因。优化不得减少扫描文件、命中、证据或报告字段。完成后提供同机同数据集的前后数据，并停止，不要开始 v1.1.7。
```

## v1.1.7 — 扫描覆盖报告与规则质量回归

**目标：** 让用户清楚知道扫描器检查了什么、跳过了什么、哪些结论仍不确定。

**工作内容：**

1. 统计 eligible、scanned、parsed、failed、excluded、unsupported、truncated 文件数。
2. candidate、unknown、confirmed、parse failure 分开展示。
3. 将扫描范围、语言支持状态和限制统一输出到 JSON/HTML/SARIF 与 Web UI。
4. 新规则必须有正例、负例和边界例；修改现有规则必须运行回归集。
5. 显示规则覆盖和 benchmark 覆盖状态。
6. 明确“未发现”不代表“不存在”。

**验收：** 用户能够理解扫描范围和盲区；不支持语言和解析失败不会被当成扫描成功；所有输出的统计来自同一结果源。

**给 Agent 的指令：**

```text
现在只执行 v1.1.7：完善扫描覆盖报告和规则质量回归。统一 JSON/HTML/SARIF/Web UI 中 eligible、scanned、parsed、failed、excluded、unsupported、truncated 等统计；candidate、unknown 和 parse failure 必须分开。新增/修改规则必须有正例、负例、边界例并运行 benchmark 回归。完成 v1.1 汇总后停止，不要开始 v1.2。
```

---

# v1.2 — CBOM 标准化输出

**目标：** 让 CryptaLoom 的密码资产能够被其他软件供应链和安全工具消费。内部 JSON 仍是事实源，CBOM 是标准化派生输出。

## v1.2.1 — CBOM 规范和字段映射

**工作内容：**

1. 核验 CycloneDX CBOM 的正式规范、当前可用版本、JSON Schema 和 ECMA-424 对应关系；使用官方文档或正式发布材料。
2. 将内部资产、算法、库、证书、协议、证据和依赖关系映射到规范字段。
3. 标明标准原生字段、可用扩展、无法表达的内部信息和可能的信息损失。
4. 研究如何保留 evidence、confidence、finding_status、source location 和扫描范围。
5. 确定默认 CBOM 版本并记录规范来源和核验日期。

**不做：** 不自创标准字段，不在本阶段实现完整导出器。

**验收：** 有明确字段映射表；目标 Schema 来源和版本清楚；无法映射的信息有处理方式。

**给 Agent 的指令：**

```text
现在只执行 v1.2.1：研究 CycloneDX CBOM 正式规范和字段映射。核验正式版本、JSON Schema 和 ECMA-424 关系，将当前 CryptaLoom 数据模型映射到标准字段，明确扩展字段和无法表达的信息。不要自行发明标准字段，不要开始写完整导出器。输出简洁映射说明和技术决策记录后停止，不要开始 v1.2.2。
```

## v1.2.2 — CBOM 映射适配器

**工作内容：**

1. 新建只读 CBOM adapter，不污染内部资产模型。
2. 将算法、用途、参数、组件、库、证书和协议映射到 CBOM。
3. 对 unknown、candidate 和不同证据类型保留清楚标识；无法表达时产生导出 warning。
4. 处理同一算法多用途、相同库多版本和重复资产。
5. 对导出结果保持稳定排序，避免无意义 diff。

**验收：** 不修改内部 JSON；多用途不被错误合并；无法映射字段不静默丢失。

**给 Agent 的指令：**

```text
现在只执行 v1.2.2：按 v1.2.1 映射说明实现 CBOM adapter。adapter 只读内部资产模型，不修改数据库或内部 JSON。保留可保留的用途、证据、置信度和限制；无法映射的信息输出 warning。增加多用途、unknown、candidate、重复资产和多版本依赖测试。完成后停止，不要开始 v1.2.3。
```

## v1.2.3 — CBOM CLI/API 导出与 Schema 校验

**工作内容：**

1. 增加 CLI 导出命令，例如 `report --format cbom`。
2. 增加 API 导出接口（沿用现有 API 风格）。
3. 使用随程序提供或固定版本的正式 JSON Schema 进行本地校验。
4. 提供清晰的 Schema 版本、导出器版本和失败原因。
5. 支持空项目、扫描不完整项目和部分资产无法映射的情况。

**验收：** 导出结果通过目标 Schema；CLI/API 使用同一 adapter；无网络时仍可本地校验。

**给 Agent 的指令：**

```text
现在只执行 v1.2.3：实现 CBOM CLI/API 导出和本地 Schema 校验。使用 v1.2.1 确认的正式 Schema 版本，CLI/API 必须调用同一个 adapter。测试正常、空项目、candidate、unknown、多用途和 Schema 失败场景。提供 PowerShell 命令示例。完成后停止，不要开始 v1.2.4。
```

## v1.2.4 — CBOM 展示与互操作测试

**工作内容：**

1. Web UI 增加 CBOM 导出入口和导出摘要。
2. 显示导出版本、资产数量、未映射项和 warning。
3. 准备最小公开 demo fixture。
4. 用官方 Schema 或一个独立工具验证导出文件。
5. 补齐 CBOM 使用说明和字段映射说明。

**验收：** UI 说明导出范围；实际 CBOM 可通过 Schema；普通 SBOM 不被误称为 CBOM。

**给 Agent 的指令：**

```text
现在只执行 v1.2.4：完成 CBOM Web UI、用户文档和互操作验证。使用真实扫描数据和公开 fixture，不使用硬编码统计。验证实际导出文件通过目标正式 Schema，并检查证据扩展是否保留。完成 v1.2 汇总后停止，不要开始 v1.3。
```

---

# v1.3 — GitHub 开发工作流与 PR 集成

> **状态（2026-11-24）：暂缓，跳过 v1.3.1—v1.3.4。** 原因：托管 GitHub Actions 额度耗尽。本节所有子版本均**不执行、不提交、不触发 workflow**；现有 `action.yml` 与 `docs/user-guide/github-action.md` 只描述已有的 v1.1.0 Action 能力。不得声称 SARIF 自动上传、PR 基线比较、密码资产差异或 v1.3 端到端示例已实现。恢复需项目所有者明确指令，并先解决 Actions 额度。

**目标：** 让开发者可以在 GitHub Actions 和 Pull Request 中持续检查密码资产变化。此功能是可选集成，本地 CLI/Web 不得依赖 GitHub。

## v1.3.1 — 现有 GitHub Action 检查

- 检查 Action 输入、输出、默认值、失败行为和依赖版本。
- 检查最小权限、fork PR、secrets、第三方 Action 固定版本和日志脱敏。
- 默认不上传源码，只上传用户明确选择的报告。
- 修复当前范围内明确存在的问题。

**验收：** 权限最小化，默认行为清楚，fork PR 不会获得不必要的写权限或 secrets。

**Agent 指令：**

```text
现在只执行 v1.3.1：检查现有 GitHub Action 的安全性和可维护性。重点检查 permissions、fork PR、secrets、第三方 Action 版本固定、日志和 artifact 内容。只修复当前范围内的明确问题，不新增复杂功能。完成后停止，不要开始 v1.3.2。
```

## v1.3.2 — 可选 SARIF 上传

- 增加由用户显式启用的 SARIF 上传配置。
- 使用最小所需权限。
- 上传前检查 SARIF 结构。
- 静态密码资产发现不得伪装成漏洞告警。
- 将扫描失败、SARIF 错误和上传失败分别报告。

**验收：** 默认不上传；显式启用才请求相应权限；无密钥、源码和敏感绝对路径泄露。

**Agent 指令：**

```text
现在只执行 v1.3.2：增加可选 SARIF 上传能力。默认关闭；显式启用后才使用最小所需权限。上传前校验 SARIF；静态密码资产发现不能伪装成漏洞。提供权限不足、fork PR 和上传失败测试。完成后停止，不要开始 v1.3.3。
```

## v1.3.3 — PR 基线比较和资产差异

- 比较 base branch 与 PR 扫描结果。
- 展示新增、消失、用途变化、参数变化、置信度变化和规则版本差异。
- 尽量复用现有 asset fingerprint；如需改变 fingerprint，先验证兼容性。
- 默认不把 candidate/unknown 作为 CI 失败条件。
- 全量扫描作为安全默认；只有证明不丢失跨文件上下文后才考虑增量扫描。

**验收：** 代码移动/行号变化不产生大量重复资产；规则版本变化会提示比较限制；CI gate 由用户配置。

**Agent 指令：**

```text
现在只执行 v1.3.3：实现 PR 基线比较和密码资产差异。复用现有资产 fingerprint，测试代码移动、参数变化、用途变化和规则版本变化。默认全量扫描；candidate/unknown 不应默认导致 CI 失败。输出新增、移除、变化资产的清晰摘要。完成后停止，不要开始 v1.3.4。
```

## v1.3.4 — GitHub 使用文档和端到端示例

- 提供最小 workflow 示例、PowerShell 本地对照命令和权限说明。
- 让用户能获取 JSON/HTML/SARIF/CBOM（已完成后）artifact。
- 用户可选择是否上传报告。
- 如需真实 GitHub 仓库试验，必须由用户指定仓库；Agent 不得自行创建、推送或修改设置。

**验收：** 文档可复制；本地和 Action 结果能解释；外部仓库试验没有用户授权时标记未执行，不阻塞本版本。

**Agent 指令：**

```text
现在只执行 v1.3.4：完善 GitHub Action 使用文档和端到端示例。提供 PowerShell 本地扫描与 workflow 对照，说明权限、artifact 和失败排查。不得自行创建仓库、push、开 Issue 或修改仓库设置。没有授权的远端试验不执行。完成 v1.3 汇总后停止，不要开始 v1.4。
```

---

# v1.4 — Java 密码生态支持

> **状态（2026-11-25）：已完成（Windows 本地验证）。** v1.4.1—v1.4.8 已按顺序执行并通过本地验证；Java 源码走统一扫描/API/报告链，JAR 通过独立 `cryptaloom jar inspect` 只读检查，不进入 walker。Linux 与托管 CI 未重跑（GitHub Actions 仍暂停），因此不宣称 Windows/Linux CI 均已通过。最新汇总见 [`reports/v1.4-summary.md`](reports/history.md#report-v1.4-summary)。**未开始 v1.5（当时状态）。**
>
> **后续（2026-11-26）：** v1.5.1–v1.5.5 已完成，见 [`reports/v1.5-summary.md`](reports/history.md#report-v1.5-summary)；托管 CI、tag 与 Release 仍未执行。

**目标：** 在现有统一扫描和语义模型中增加 Java，不建立独立的关键词扫描器。Java JAR 分析归本阶段，后续原生二进制分析不得重复实现 JAR 功能。

## v1.4.1 — Java AST 解析

- 复用现有 parser adapter 和 Finding/Evidence 契约。
- 支持 package/import、类/方法、对象创建、方法调用、局部变量和常量字符串。
- 记录 source location、解析失败和 unsupported syntax。
- 不执行 Maven、Gradle、构建脚本或 Java 项目代码。

**验收：** Java Finding 与现有统一模型兼容；不影响 Python/C/C++；Windows/Linux 测试通过。

**Agent 指令：**

```text
现在只执行 v1.4.1：增加 Java AST 解析基础。复用现有 parser adapter 和 Finding/Evidence 模型，支持 package/import、类/方法、对象创建、方法调用和局部变量。不得执行 Maven/Gradle 或目标 Java 代码。增加常见语法、解析失败和路径测试。此版本不做密码 API 规则。完成后停止，不要开始 v1.4.2。
```

## v1.4.2 — JCA/JCE 核心 API 语义规则

优先覆盖：

- `Signature`：签名/验签；
- `Cipher`：加密/解密及 transformation；
- `MessageDigest`：摘要；
- `Mac`：MAC；
- `KeyAgreement`：密钥协商；
- `KeyPairGenerator`、`KeyFactory`、`SecretKeyFactory`；
- `SecureRandom`：随机数。

必须区分 API 创建/配置与真正执行操作。动态算法字符串和无法解析的参数保留 unknown。

**验收：** 每条规则有正例/负例/边界例；不能把 `getInstance()` 直接说成运行时操作已经执行。

**Agent 指令：**

```text
现在只执行 v1.4.2：增加 JCA/JCE 核心密码 API 语义规则。优先实现 Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory 和 SecureRandom。区分对象创建、配置和真正的 sign/verify/encrypt/decrypt/doFinal 操作；动态字符串保留 unknown。每条规则增加正例、负例和边界例，并关联 JDK API 文档。完成后停止，不要开始 v1.4.3。
```

## v1.4.3 — Provider 与 Bouncy Castle 生态

- 分析 JCA Provider 指定方式和可解析的 Provider 名称。
- 增加 Bouncy Castle 标准 Provider 规则。
- 对 Bouncy Castle 国密相关 Provider/算法按实际支持的 API 增加规则。
- 不因依赖 Bouncy Castle 就断言代码已经使用其中某个算法。
- 动态 Provider 和自定义 Provider 不能确认时标记 unknown。

**验收：** Provider 来源和算法调用分开建模；依赖存在不等于算法使用；规则有测试。

**Agent 指令：**

```text
现在只执行 v1.4.3：增加 Java Provider 与 Bouncy Castle 规则。区分 Provider 注册/存在、Provider 被指定、具体算法 API 调用和运行时实际使用。不要仅凭 Maven 依赖就创建 confirmed 密码资产。覆盖动态 Provider、别名和自定义 Provider 的 unknown 场景。完成后停止，不要开始 v1.4.4。
```

## v1.4.4 — Maven/Gradle 依赖分析

- 静态解析 `pom.xml`、Gradle 声明文件、Maven/Gradle lock 或依赖报告（若格式可读）。
- 区分直接依赖、传递依赖、scope/configuration 和版本约束。
- 不执行 Maven/Gradle、不下载依赖、不运行插件。
- 依赖边不能自动升级成 API 调用边或算法使用边。

**验收：** 能识别多模块项目和常见依赖版本；动态版本/条件依赖无法确定时保留 unknown。

**Agent 指令：**

```text
现在只执行 v1.4.4：实现 Maven/Gradle 静态依赖分析。只解析配置和可读锁文件，不执行构建、不下载依赖、不运行插件。区分直接/传递依赖及依赖 scope；依赖存在不等于算法已使用。增加多模块、版本范围、缺失和无效配置测试。完成后停止，不要开始 v1.4.5。
```

## v1.4.5 — JAR 静态元数据和字节码发现

- 安全读取 JAR，不加载、不执行 JAR。
- 读取 Manifest、包名、版本和可读元数据。
- 如需字节码分析，先选用维护良好的解析工具并说明 Windows 兼容性。
- 只报告能够稳定定位的常见 JCA/JCE 调用；动态分派和复杂反射保留限制。
- 处理 Zip Slip、Zip Bomb、超大 entry、重复 entry 和资源上限。
- 不读取或导出私钥、密钥库密码或密钥材料。

**验收：** 字节码发现使用独立 evidence type；不执行 JAR；资源限制和恶意 JAR 负例通过。

**Agent 指令：**

```text
现在只执行 v1.4.5：增加受控 JAR 静态元数据/字节码分析。不得加载或执行 JAR，不读取私钥和密钥库密码。先确认使用的字节码解析工具在 Windows/Linux 可用；处理 Zip Slip、Zip Bomb 和资源耗尽。字节码证据与源码 AST 证据分开。完成安全负例和 Java fixture 后停止，不要开始 v1.4.6。
```

## v1.4.6 — Java 基准与端到端验收

- 为 Java 单独建立 benchmark。
- 评测 parse coverage、API detection precision/recall、semantic accuracy、Provider attribution 和 unknown rate。
- Java 指标独立展示，不混入 Python/C/C++ 的平均数。
- 更新语言支持矩阵和文档。

**验收：** Java 测试、Windows/Linux CI、CLI/Web/报告流程完整；不夸大未支持语法和库的覆盖。

**Agent 指令：**

```text
现在只执行 v1.4.6：完成 Java benchmark 和端到端验收。分别报告 parse coverage、detection precision/recall、semantic accuracy、Provider attribution 和 unknown rate。不要与其他语言指标合并掩盖差异。更新 Java 支持矩阵和示例。完成 v1.4 汇总后停止，不要开始 v1.5。
```

---

# v1.5 — 开发者体验与开源贡献

## v1.5.1 — 首次使用体验（First 5 Minutes）

- 从干净 Windows 和 Ubuntu 环境验证安装、doctor、添加项目、扫描和打开报告。
- README 首屏说明项目用途、快速开始、支持语言和限制。
- `doctor` 清楚报告 Python、数据库、规则包和可选工具状态。
- PowerShell 命令放在前面，Linux 命令同时提供。
- 错误提示尽量包含解决方法。

**验收：** 不依赖开发者机器的全局包或未声明环境变量；新用户能按文档完成第一次扫描。

**Agent 指令：**

```text
现在只执行 v1.5.1：改善 CryptaLoom 首次使用体验。以干净 Windows 和 Ubuntu 环境走查安装、doctor、项目添加、扫描和查看报告。更新 README Quick Start、PowerShell/Linux 命令和错误提示。不要增加后台管理等新功能。完成后停止，不要开始 v1.5.2。
```

## v1.5.2 — 官方 Demo 项目

- 建立独立 demo 或 `examples/demo-project`。
- 覆盖 RSA、ECDH、ECDSA、AES、SM2、SM3、SM4、ML-KEM、ML-DSA 的典型调用（以当前规则确实支持的 API 为准）。
- 同时包含注释/字符串/同名自定义函数/依赖未调用等负例。
- 展示 unknown、candidate 和不同用途。
- 不包含真实密钥或敏感信息，所有数据明确标记为 demo。

**验收：** 用户能复现示例结果；结果与当前规则一致；Windows/Linux 输出语义一致。

**Agent 指令：**

```text
现在只执行 v1.5.2：建立 CryptaLoom 官方 Demo。覆盖当前真正支持的传统密码、国密和 PQC API 正例，并加入注释/字符串/自定义同名函数/依赖未调用等负例。不要为演示效果增加未经实现的结果。提供一条可复制的 PowerShell 扫描命令和预期输出；所有示例数据不得包含真实秘密。完成后停止，不要开始 v1.5.3。
```

## v1.5.3 — 规则开发者体验

- 提供规则模板、字段说明、正负例模板和本地验证命令。
- 增加规则校验 CLI（如现有功能已具备则补充文档和测试）。
- 说明规则版本、兼容性和弃用方式。
- 提供简明 CONTRIBUTING 和 Issue/PR 模板。

**验收：** 外部贡献者能根据文档编写一条最小规则；缺失必要测试的规则无法通过验证。

**Agent 指令：**

```text
现在只执行 v1.5.3：改善密码规则开发者体验。提供规则模板、Schema 说明、正负例测试模板、本地验证命令和简明贡献指南。外部规则必须通过与内置规则相同的校验。不要建设复杂插件市场或账号系统。完成后停止，不要开始 v1.5.4。
```

## v1.5.4 — Electron 桌面壳处理

- 检查 Electron  当前维护状态和项目使用情况。
- 比较继续 CLI + Web、升级 Electron、移除桌面壳三种方案。
- CryptaLoom 核心功能必须不依赖 Electron。
- 如果保留 Electron，使用实施时仍受支持的版本，检查 sandbox、CSP、IPC、导航和本地进程管理。
- 安装签名、桌面分发按实际需要处理，不阻塞 CLI/Web 核心产品。

**验收：** 有明确选择和原因；EOL 运行时不继续作为未经评估的正式发布基础；核心 CLI/Web 正常独立运行。

**Agent 指令：**

```text
现在只执行 v1.5.4：评估并处理 Electron 桌面壳。核对当前使用版本的维护状态，比较保留 CLI+Web、升级 Electron、移除桌面壳。不要为了桌面外壳影响核心扫描功能。若升级，检查 sandbox/CSP/IPC/导航/进程管理；若移除，确保 CLI+Web 使用体验完整。先给出简短方案，再完成用户已能安全决定的范围；涉及安装标识和用户数据目录的破坏性变更先询问。完成后停止，不要开始 v1.5.5。
```

## v1.5.5 — 可选用户试用与反馈整理

这一步用于验证真实可用性，但不是后续技术开发的硬性阻塞项。

- 准备一页试用说明和反馈模板。
- 可以由用户自行邀请开发者试用，Agent 不得自动联系他人。
- 区分安装问题、检测问题、语义问题、报告问题和功能建议。
- 没有真实参与者时记录“尚无外部反馈”，不虚构数据。

**验收：** 试用材料准确描述现有能力；有真实反馈就整理，没有就如实标记，不阻塞后续版本。

**Agent 指令：**

```text
现在只执行 v1.5.5：准备 CryptaLoom 的可选试用说明和反馈模板。不要自动联系外部人员、发 Issue 或上传代码。没有真实参与者时明确写“尚无外部反馈”，不要生成模拟用户数据。完成模板和内部自测后停止，不要开始 v1.6。
```

---

# v1.6 — 国密技术证据映射（辅助自查，不是密评）

## v1.6.1 — 标准目录和版本信息

- 核验项目使用的 GB/T 39786、GM/T 0115、GM/T 0116 等标准的正式编号、版本、状态和适用范围。
- 记录来源和核验日期；只保存合法可用的元数据和必要引用。
- 不复制未授权标准全文。

**验收：** 标准版本和来源可追溯；未知或无法核验的内容不凭记忆填写。

**Agent 指令：**

```text
现在只执行 v1.6.1：整理 CryptaLoom 涉及的国密标准目录。核验标准编号、版本、状态、日期和适用范围，记录可信来源和核验日期。不得复制未授权标准全文，不做合规评分或结论。完成后停止，不要开始 v1.6.2。
```

## v1.6.2 — 控制项与技术证据映射

- 建立轻量 Control/Evidence Mapping 模型。
- 只映射能由代码、依赖、证书或配置证据支持的技术类条目。
- 每条映射记录标准来源、版本、资产、证据类型、适用前提和限制。
- 状态使用 `evidence_found`、`evidence_missing`、`not_assessable`、`needs_manual_review`。
- 未发现证据不等于系统未实施。

**验收：** 映射可追溯；不可评估项明确显示；不生成正式密评 verdict 或不透明分数。

**Agent 指令：**

```text
现在只执行 v1.6.2：实现国密要求与技术证据映射。只映射 CryptaLoom 能通过源码、依赖、证书或配置支持的技术项。每项关联标准版本、资产、证据和限制。使用 evidence_found/evidence_missing/not_assessable/needs_manual_review；不得生成正式密评结论或不透明量化评分。完成后停止，不要开始 v1.6.3。
```

## v1.6.3 — 国密技术自查报告

- 生成独立 Guomi Evidence Report。
- 分开展示已发现证据、未发现证据、不可评估项和人工复核项。
- 每项显示标准版本、扫描范围和来源。
- 明确声明“辅助技术自查材料，不构成商用密码应用安全性评估结论”。

**验收：** 报告可追溯，不把未覆盖项显示为通过，不夸大产品能力。

**Agent 指令：**

```text
现在只执行 v1.6.3：完成国密技术证据自查报告。展示 evidence_found/evidence_missing/not_assessable/needs_manual_review，并关联标准版本、资产和证据来源。报告明确声明不构成正式密评结论。不要增加评分。完成后停止，不要开始 v1.7。
```

---

# v1.7 — 按需求扩展语言生态

新增语言必须沿用统一资产、证据和语义模型，并先建立 benchmark；不为语言数量牺牲质量。若真实用户需求尚不明确，可延后某个语言，不必为了完成路线图而强行支持。

## v1.7.1 — Go 密码生态

- 解析 Go 源码和 `go.mod`/`go.sum`。
- 重点识别标准库 `crypto/*`、`crypto/tls`、x509、cipher、signature 等实际 API。
- 区分依赖、import、调用和运行时执行。
- 不执行 `go build`、`go generate` 或目标代码。
- 建立独立 Go benchmark。

**Agent 指令：**

```text
现在只执行 v1.7.1：增加 Go 密码 API 语义分析。先建立 Go AST/parser 接入，再按官方 API 文档实现标准库密码 API 规则，解析 go.mod/go.sum 但不执行构建或目标代码。所有结果进入统一资产模型，并有独立 benchmark。完成后停止，不要开始 v1.7.2。
```

## v1.7.2 — JavaScript/TypeScript 密码生态

- 解析 Node.js `crypto` 与浏览器 Web Crypto API。
- 区分 Node 与浏览器运行环境。
- 解析 npm/pnpm/yarn 依赖锁文件。
- 处理动态算法参数、动态 import 和封装函数；无法证明时 unknown。
- 建立独立 benchmark。

**Agent 指令：**

```text
现在只执行 v1.7.2：增加 JavaScript/TypeScript 密码语义分析。区分 Node crypto 和浏览器 Web Crypto，解析 npm/pnpm/yarn 锁文件，区分依赖存在和真实 API 调用。动态参数和无法判断环境时保留 unknown。增加独立 benchmark 和正负例测试。完成后停止，不要开始 v1.7.3。
```

## v1.7.3 — 多语言能力矩阵

- 汇总 Python/C/C++/Java/Go/JS/TS 的 parser、API、库、算法和用途覆盖。
- 各语言独立显示指标。
- 检查相同密码语义在不同语言中的资产表示是否一致。
- 报告 unsupported 和 partial support。

**Agent 指令：**

```text
现在只执行 v1.7.3：整理多语言支持矩阵并做跨语言一致性测试。分别展示各语言 parse coverage、检测和语义指标，不用一个总分掩盖薄弱语言。确认所有语言仍使用统一资产/证据模型。完成后停止，不要开始 v1.8。
```

---

# v1.8 — 可选高级证据适配器（按需求启动）

本阶段不是主线必做功能。只有本地静态分析、CBOM、GitHub 集成和核心语言支持稳定后，再根据真实需求选择。

## v1.8.1 — 授权式 TLS/TLCP 端点观察

- 用户必须明确提供目标主机/端口并确认有权测试。
- 记录本次测试的客户端版本、时间、证书、协议版本和协商套件。
- 限制速率、超时和目标范围。
- 一次握手只证明本次测试条件，不能代表所有客户端或生产路径。
- 不提供隐蔽扫描或批量互联网探测。

## v1.8.2 — 原生二进制、动态库和容器静态发现

- 范围是原生可执行文件、动态库和容器文件系统；不重复实现 Java JAR 分析。
- 所有输入视为不可信文件，必须限制大小、深度和解析资源。
- 发现算法符号不等于运行时使用。
- 不执行二进制、容器 entrypoint 或安装脚本。

## v1.8.3 — 运行时证据实验

- 作为独立可选实验，不进入默认扫描路径。
- 不注入或追踪未授权进程。
- 明确权限、隐私、性能和平台限制。
- 未观察到某算法不等于该算法不存在。

---

# v2.0 — 未来扩展（有真实需求再做）

以下不是当前个人开发任务：

- 多项目/团队资产管理；
- 资产 Owner、业务重要性和整改工单；
- PostgreSQL 服务端部署、多租户和组织权限；
- HSM/KMS 连接器；
- 大规模企业资产聚合和复杂审计后台。

只有在真实用户明确需要时，再单独规划这些功能。

---

# 第五部分：竞品与开源项目研究原则

竞品研究只在 CBOM、Java、GitHub 集成或产品定位等关键决策时进行，不要求每个小版本都重新调研。

研究对象可按类别选择：

1. 密码资产发现/密码敏捷性工具；
2. PQC 技术与迁移工具；
3. 国密密码库和适配工具；
4. 通用静态分析工具；
5. SBOM/CBOM 生态。

竞品结论优先使用官方文档、官方仓库、发布说明和可复现试用。无法核验的信息写 unknown，不推断其没有某功能。不要把 CryptaLoom 宣传成“第一个”“最准”“全覆盖”或“行业领先”，除非有充分可验证证据。

CryptaLoom 的主要差异化方向：

- 本地优先、Windows/Linux 可运行；
- 开发者能理解的源码级密码语义和证据；
- 代码、API、密码库和依赖之间的关系追踪；
- 标准化 CBOM 输出；
- PQC 与国密两条独立迁移分析路径；
- 可扩展且带正负例测试的规则体系；
- 本地 CLI 与 GitHub 开发流程集成。

---

# 第六部分：测试与完成标准

## 6.1 每次改动至少做什么测试

根据改动范围选择必要测试，不要求每个小改动都机械地跑所有测试，但不能跳过直接相关的测试：

- 修改扫描规则：正例、负例、边界例和规则回归；
- 修改解析器：解析 fixture、失败样本和原语言回归；
- 修改数据模型/数据库：旧数据库升级和备份恢复测试；
- 修改 CLI/API：命令/API 集成测试；
- 修改 Web UI：相关前端测试，关键流程用 Playwright 验证；
- 修改报告导出：Schema/格式校验和真实样本导出；
- 修改跨平台代码：Windows 本地测试，Linux CI 可用时一并检查。

## 6.2 结果汇报格式

每个小版本结束时，Agent 在对话中按以下格式简短汇报即可，不必额外制作冗长管理文档：

```text
版本：vX.Y.Z

1. 完成内容
- 本次实现/修复了什么。

2. 修改文件
- 列出主要文件。

3. 测试结果
- 实际运行的命令。
- 通过/失败/跳过数量。
- 未运行的测试及原因。

4. 运行验证
- 给出可复制的 PowerShell 命令和实际结果。

5. 遗留问题
- 只列当前确实存在的问题。

6. 下一步建议
- 简要说明建议做什么，但不要自行开始。
```

## 6.3 小版本完成条件

当前小版本的功能实现、相关测试和必要文档均完成，且没有未解释的测试失败时，Agent 才能报告“本小版本已完成”。如果仍有问题，明确说明“部分完成”或“被阻塞”，不要隐藏失败。

Agent 不需要设置复杂审批状态。完成汇报后停止，由用户决定是否继续下一个小版本。

---

# 第七部分：首次交给 Agent 的指令

将本文件保存为仓库中的 `docs/PROJECT_PLAN_V2.md`。`docs/archive/PROJECT_PLAN_V1.md` 保留为历史资料，不要覆盖删除。

**首次只执行 v1.1.1。** 直接复制以下内容发送给 Agent：

```text
请先完整阅读 docs/PROJECT_PLAN_V2.md 和现有项目说明。

现在只执行 v1.1.1：对当前 CryptaLoom v1.0 代码仓库进行只读基线审计。当前开发环境是 Windows 原生 PowerShell。

先检查 Git 状态、当前分支、HEAD 和未提交改动，保护用户现有文件。核对项目说明中列出的 CLI/API/Web、扫描器、规则、语义分析、资产图、PQC、Guomi、迁移计划、验证、报告、安装和 GitHub Action 是否在实际代码与测试中存在。运行本机可执行的测试，并记录通过、失败、跳过和未运行情况。检查 Python/Node 版本、依赖锁文件、SQLite schema、规则包版本、Windows/Linux CI 和 Electron 版本。

本阶段只读：不要修改产品代码，不要升级依赖，不要更名，不要重构，不要删除文件，不要 commit/push，不要发布。

生成一份简洁的 docs/reports/v1.1.1-baseline.md，区分代码证实、测试证实、项目说明自述和无法验证。最后按以下内容汇报：核心发现、主要风险、实际测试结果、建议的修复优先级。

完成后停止，等待我检查；不要开始 v1.1.2。
```

---

# 最终产品原则

**CryptaLoom 不只是告诉开发者“发现了什么算法”，而是帮助开发者理解：它在哪里、用于什么、依赖什么、证据有多可靠、如何导出和持续检查，以及应该如何规划 PQC 或国密迁移。**

开发优先级始终是：**可信检测 > 标准化输出 > 开发工作流集成 > 语言生态扩展 > 可选高级证据。**
