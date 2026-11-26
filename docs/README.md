# CryptaLoom 文档索引

> **当前阶段（2026-11-27）：** `v1.2.0` 开发线 + 检测校准 + 本地 API/工作台收口 + **v1.4 Java 支持** + **v1.5 开发者体验**，尚未发布。最新 Release 为 `v1.1.0`，`v1.2.0` 未发布；`v1.3.1–v1.3.4` 因托管 CI 额度耗尽**暂时跳过**；v1.4.1–v1.4.8 与 v1.5.1–v1.5.5 已完成。开发进度以 [开发指南](development/README.md) 为单一事实源。

文档按**读者意图**分层，不需要通读。先在下表找到你的场景，再点进去；每篇文档只回答一类问题，跨文档的事实以“单一事实源”为准（见 §8）。

## 1. 我想把工具用起来

| 文档 | 回答什么 |
|---|---|
| [首次五分钟](user-guide/install.md#first-five) | 干净环境安装、`doctor`、官方 Demo、扫描自己的项目、常见错误 |
| [安装、升级与卸载](user-guide/install.md) | wheel / 安装脚本 / 桌面端，平台与前置条件 |
| [CLI 使用指南](user-guide/cli.md) | `scan`、`assess`、`report`、`rules`、`serve` 全命令与示例 |
| [网页界面](user-guide/web-ui.md) | 十个页面的用途、全局项目上下文、筛选、备份与导出 |
| [CBOM 导出](user-guide/cbom.md) | CycloneDX 1.7 字段、只读映射与校验 |
| [GitHub Action](user-guide/github-action.md) | 在 CI 中调用、SARIF 上传与权限 |
| [官方 Demo](../examples/README.md#example-demo) | 5 文件 / 27 findings 的可复现基线、负例与 PQC 边界 |
| [可选试用与反馈](trial/README.md) | 30–45 分钟试用脚本、反馈分类与隐私边界；当前“尚无外部反馈” |
| [根 README](../README.md) | 项目定位、功能一览、首次五分钟体验 |

## 2. 我想知道它能说什么、不能说什么

| 文档 | 回答什么 |
|---|---|
| [检测边界与结论规范](detection-boundaries.md) | **结论宪法**：C0–C4、证据类型、禁止推理、用语规范、覆盖披露；附录 A 为语义词表、参数目录与互斥矩阵 |
| [安全、隐私与能力边界](security-boundaries.md) | 数据留在本机、不联网、不执行目标代码、Electron 安全默认值 |
| [兼容性与升级矩阵](compatibility.md) | Python / Node / 浏览器 / 数据库 schema / 升级路径 |

先读 detection-boundaries 的 §1–§9；实现细节和已知误报漏报在 §10–§14 与附录 A。

## 3. 我想理解实现

| 文档 | 回答什么 |
|---|---|
| [架构总览](architecture/overview.md) | 分层、模块边界、数据流、目录结构 |
| [数据模型](architecture/overview.md#data-model) | SQLite v8 表、Finding/Asset/Graph 不变量、状态机 |
| [CBOM 字段映射](user-guide/cbom.md#cbom-mapping) | CycloneDX 1.7 / ECMA-424 第 2 版的只读映射 |
| [技术决策记录](decisions.md) | 22 条不可轻易回退的技术决策（语言基线、SQLite、匹配契约、桌面壳、本地 API 守卫、Java 字节码解析等），另有模板 |

## 4. 我想改规则

| 文档 | 回答什么 |
|---|---|
| [规则开发快速开始](rules-authoring.md#quickstart) | 10 分钟复制最小包、写三类夹具、运行 `rules validate`、版本/弃用与提交清单 |
| [最小规则包模板](../rules/_examples/minimal-python-pack/README.md) | 一条可验证的 Python 规则 + 正/负/边界例，外部包可直接复制 |
| [规则开发指南](rules-authoring.md) | 规则结构、字段与质量门、夹具要求、本地校验、版本与发布、外部规则包（插件） |
| [规则覆盖清单](rules-coverage.md) | 全部内置规则的包归属、符号数、夹具矩阵与逐条状态（当前计数见正文） |

规则计数与包版本**只以 rules-coverage 为准**；新增或修改规则走 rules-authoring §5 的提交清单。

## 5. 我想做评估与迁移

| 文档 | 回答什么 |
|---|---|
| [PQC 迁移评估](assessments.md#assessment-pqc) | 用途驱动的 PQC 候选、优先级与只读策略边界 |
| [Guomi 国密适配评估](assessments.md#assessment-guomi) | SM2/SM3/SM4/SM9、证书与 TLCP 静态检查、`compliance_claimed=false` |
| [双目标迁移计划](assessments.md#assessment-migration) | 目标比较、混合方案、任务 DAG 与人工决定 |
| [迁移验证闭环](assessments.md#assessment-validation) | 验证任务派生、外部工具探测、六态与证据规则 |

顺序是 assess → plan → validate；四篇各自是独立引擎契约，不互相替代。

## 6. 我想参与开发

| 文档 | 回答什么 |
|---|---|
| [开发指南](development/README.md) | 当前进度、运行时基线、仓库结构、本地门禁、质量证据、发布状态 |
| [开发环境](development/README.md#env) | Windows / Linux 工具链、脚本、路径、常见问题 |
| [测试指南](../tests/README.md) | 测试分层、夹具约定、CLI/浏览器/Electron E2E 与运行方式 |
| [发布、交付与桌面壳](release-process.md) | 发布闸门、版本与标签、wheel/安装脚本/Electron 产物、回滚（v1.2.0 未发布，打包发布暂停） |
| [CONTRIBUTING](../CONTRIBUTING.md) | 分支、提交、评审、测试与安全要求 |
| [SECURITY](../SECURITY.md) | 漏洞私下报告渠道与披露边界 |
| [PROJECT_PLAN_V2](PROJECT_PLAN_V2.md) | v1.2 收口后的任务书与验收口径；v1.3 暂缓、v1.4 与 v1.5 已完成 |

## 7. 历史与证据

| 文档 | 说明 |
|---|---|
| [报告索引](reports/README.md) | 按“当前基线 / 里程碑 / 试点矩阵 / 性能”分组，标明每份报告的时点与性质 |
| [历史报告全文](reports/history.md) | 23 份历史报告按版本与专题顺序全文保留；每节有 `#report-<文件名>` 锚点，时点数字不回填 |
| [历史归档全文](archive/history.md) | PRD（2026-11）、PROJECT_PLAN_V1 与 v0.5 依赖分析的全文归档；锚点为 `#archive-prd`、`#archive-plan-v1`、`#archive-dependency` |
| [CHANGELOG](../CHANGELOG.md) | 面向用户的版本变更记录 |

历史报告与归档文档**不再更新**；新增结论写进当前文档或新报告，并在 reports/README 登记。历史全文合并后，旧文件名不再单独存在，仓库内入口统一指向锚点。

## 8. 文档维护规则

**单一事实源**：

| 事实 | 唯一来源 |
|---|---|
| 规则数量、包版本、符号数 | [rules-coverage.md](rules-coverage.md) |
| 运行时与平台基线 | [compatibility.md](compatibility.md) |
| 当前发布状态与桌面壳口径 | [release-process.md](release-process.md) + [ADR-0019](decisions.md#adr-0019) + [ADR-0022](decisions.md#adr-0022) |
| 本地 API 请求守卫、备份与桌面生命周期 | [security-boundaries.md](security-boundaries.md) + [ADR-0020](decisions.md#adr-0020) |
| 开发进度与质量证据 | [development/README.md](development/README.md) |
| 技术决策与历史理由 | [decisions.md](decisions.md) |
| 历史报告的性质与时点 | [reports/README.md](reports/README.md) |

**2026-11-24 合并/归档记录**（旧链接请按下表跳转）：

| 原文档 | 现位置 | 处理 |
|---|---|---|
| `architecture/distribution.md` | [release-process.md](release-process.md) | 交付形态、安装脚本与 Electron 壳并入发布文档，避免“发布流程”和“分发架构”各维护一份 |
| `reports/crypto-oss-summary-2026-11-22.md` | [crypto-oss-remediation-2026-11-22.md](reports/history.md#report-crypto-oss-remediation-2026-11-22) §0 | 一页汇总并入修复复扫报告；修复前 69.4% 基线仍留在 [matrix 报告](reports/history.md#report-crypto-oss-matrix-2026-11-22) |
| `PROJECT_PLAN_V1.md`（docs 根） | [archive/PROJECT_PLAN_V1.md](archive/history.md#archive-plan-v1) | 历史任务书移入归档，当前计划只读 PROJECT_PLAN_V2 |

**2026-11-26 一次整合记录**（不删除文件，统一入口并去掉重复清单；旧链接仍有效）：

| 范围 | 现入口 | 处理 |
|---|---|---|
| 根 `README.md` 快速体验 | [首次五分钟](user-guide/install.md#first-five)、[CLI 指南](user-guide/cli.md) | 收敛为“源码安装 + Demo + 最小命令”，完整安装/命令/报告步骤不再在根 README 复制 |
| `CONTRIBUTING.md` 规则要求 | [CONTRIBUTING](../CONTRIBUTING.md) §3.3 | §3.3 与 §3.6 的两套规则清单合并；§3.6 只保留规则包/插件特有流程 |
| 测试与覆盖率数字 | [v1.5 汇总](reports/history.md#report-v1.5-summary)、[开发指南](development/README.md) | compatibility / development / environment / release-process / rules-coverage 只保留必要本页证据，其余改为链接；历史报告不回填 |
| 发布与桌面状态 | [发布流程](release-process.md)、[ADR-0019](decisions.md#adr-0019)、[ADR-0022](decisions.md#adr-0022) | install / CLI / Web / compatibility 的状态段合并为一句当前结论 + 链接，避免各页各写一套版本线 |
| 损坏的 Markdown 表格 | 各原文件 | 修复开发进度表、CLI 规划/验证表、环境脚本表、ADR-0014 影响范围与历史审计报告中的未转义竖线，统一为可渲染表格 |

**2026-11-26 二次整合记录**（测试、规则与 Web 组件目录内的重复入口合并删除；已在此登记，历史报告/ADR 不删）：

| 原文档 | 现位置 | 处理 |
|---|---|---|
| `tests/e2e/README.md`、`tests/fixtures/README.md`、`tests/integration/README.md` | [测试指南](../tests/README.md) | 三层测试说明合并为一份：分层、夹具、集成重点、CLI/浏览器/Electron E2E 与平台约定集中维护，不再各写一套测试数量 |
| `rules/README.md` | [规则覆盖清单](rules-coverage.md)、[规则开发指南](rules-authoring.md) | 删除重复的 30 包文件清单与已漂移的 421/568 计数；包归属、版本与符号数统一以 rules-coverage 为准 |
| `apps/web/README.md` | [开发指南](development/README.md) §3.1 | Web 工作台的技术栈、命令、目录结构与实现约束并入开发指南，页面使用说明仍指向 [网页界面](user-guide/web-ui.md) |

二次整合后复核：`python scripts/check_docs_links.py` 检查 **89 个文档 / 456 条相对链接 / 0 broken / 0 anchor warning**。文档数较一次整合的 93 减少 4：三份测试 README 合并为一份 tests/README，rules/README 的重复包清单并入 rules-coverage，apps/web/README 的 Web 工作台说明并入开发指南 §3.1；链接数由 441 增至 456，主要是测试指南新增的分层/夹具链接、Web 工作台的页面入口与合并记录。

**2026-11-27 深度整合记录**（89 → 32 个跟踪 Markdown；ADR、历史报告与归档**全文保留**，旧文件名改为锚点，不删史实）：

| 原文档 | 现位置 | 处理 |
|---|---|---|
| `docs/adr/`（README + 模板 + 22 条 ADR，24 文件） | [技术决策记录](decisions.md) | 22 条决策按 `ADR-0001`–`ADR-0022` 合并；每节保留 `#adr-XXXX` 锚点，模板移至文末 `#adr-template`；删除独立 ADR 文件 |
| `docs/reports/` 下 23 份报告 | [历史报告全文](reports/history.md) | 按 v1.0→v1.5→专题顺序合并；每节保留 `#report-<原文件名>` 锚点；[报告索引](reports/README.md) 保留为阅读入口 |
| `docs/archive/` 3 文件 | [历史归档全文](archive/history.md) | PRD、PROJECT_PLAN_V1、依赖分析合并；保留 `#archive-prd`、`#archive-plan-v1`、`#archive-dependency` 锚点 |
| `development/environment.md` | [开发指南](development/README.md#env) §9 | 环境搭建、路径、排错并入开发指南；正式支持口径仍以 compatibility 为准 |
| `rules-quickstart.md` | [规则开发指南](rules-authoring.md#quickstart) | 快速开始作为独立章节；字段、质量门与发布流程不重复 |
| `trial/feedback-template.md` | [试用说明](trial/README.md#feedback) | 反馈模板并入试用入口；隐私边界与分类保持一处 |
| `user-guide/first-five-minutes.md` | [安装、升级与卸载](user-guide/install.md#first-five) | 首次五分钟作为安装文档的快速路径；完整安装/平台矩阵仍独立 |
| `architecture/data-model.md` | [架构总览](architecture/overview.md#data-model) | SQLite v8 表、Finding/Asset/Graph 不变量并入架构总览 |
| `architecture/cbom-mapping.md` | [CBOM 导出](user-guide/cbom.md#cbom-mapping) | CycloneDX 1.7 / ECMA-424 字段映射并入用户侧 CBOM 指南 |
| `pqc-assessment.md`、`guomi-assessment.md`、`migration-planning.md`、`validation.md` | [PQC、Guomi、迁移与验证](assessments.md) | 四套独立引擎合并为一份评估文档；保留 `#assessment-pqc`、`#assessment-guomi`、`#assessment-migration`、`#assessment-validation`；不互相替代 |
| `examples/demo-project/README.md`、`examples/cbom-demo/README.md` | [示例项目](../examples/README.md) | 两个 demo 的说明合并；源码、脚本与 JSON 产物仍在原目录 |

深度整合后复核：`python scripts/check_docs_links.py --anchors` 检查 **32 个文档 / 408 条相对链接 / 0 broken / 0 anchor warning**；自定义表格检查 `table_issues=0`。`docs/` 由 77 降至 21；根目录 6 份治理文件保持不变，其他目录 5 份（tests、examples、rules 模板、benchmarks、PR 模板）。

后续内容审计（同日）：修正 5 处 `#report-history` 断锚、示例说明中因文件上移而失真的 `src/` 路径、ADR 新增流程/模板指代与索引状态；`check_docs_links.py --anchors` 现能识别显式 `<a id>` 锚点。

**准入规则**：

1. 新内容先判断能否作为现有文档的一节；只有回答“一整类新问题”时才新建文件，并同时在本索引登记。
2. 一份文档只承担一个职责；跨职责的内容用链接指向单一事实源，不复制数字。
3. 被取代的**当前文档**优先并入职责相同的主文档；只有时点性材料才进入 `archive/`。历史报告/ADR 合并时保留全文、原数字与锚点，不静默删除史实；旧路径在本表登记。
4. 提交前在仓库根运行 `python scripts/check_docs_links.py --anchors`，校验相对链接与锚点；表格改动再跑一次列数检查。
