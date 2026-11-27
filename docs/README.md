# CryptaLoom 文档索引

文档按读者意图分层，不需要通读。先在下表找到你的场景再点进去；每篇文档只回答一类问题，跨文档的事实以「单一事实源」为准（§8）。当前进度与已发布状态见[开发指南](development/README.md)。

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
| [可选试用与反馈](trial/README.md) | 30–45 分钟试用脚本、反馈分类与隐私边界 |
| [根 README](../README.md) | 项目定位、功能一览、快速开始 |

## 2. 我想知道它能说什么、不能说什么

| 文档 | 回答什么 |
|---|---|
| [检测边界与结论规范](detection-boundaries.md) | C0–C4、证据类型、禁止推理、用语规范、覆盖披露；附录 A 为语义词表、参数目录与互斥矩阵 |
| [安全、隐私与能力边界](security-boundaries.md) | 数据留在本机、不联网、不执行目标代码、Electron 安全默认值 |
| [兼容性与升级矩阵](compatibility.md) | Python / Node / 浏览器 / 数据库 schema / 升级路径 |

先读 detection-boundaries 的 §1–§9；实现细节和已知误报漏报在 §10–§14 与附录 A。

## 3. 我想理解实现

| 文档 | 回答什么 |
|---|---|
| [架构总览](architecture/overview.md) | 分层、模块边界、数据流、目录结构 |
| [数据模型](architecture/overview.md#data-model) | SQLite v8 表、Finding/Asset/Graph 不变量、状态机 |
| [CBOM 字段映射](user-guide/cbom.md#cbom-mapping) | CycloneDX 1.7 / ECMA-424 第 2 版的只读映射 |
| [技术决策记录](decisions.md) | 22 条不易回退的技术决策（语言基线、SQLite、匹配契约、桌面壳、本地 API 守卫、Java 字节码解析等）与模板 |

## 4. 我想改规则

| 文档 | 回答什么 |
|---|---|
| [规则开发快速开始](rules-authoring.md#quickstart) | 复制最小包、写三类夹具、运行 `rules validate`、提交清单 |
| [最小规则包模板](../rules/_examples/minimal-python-pack/README.md) | 一条可验证的 Python 规则加正/负/边界例，外部包可直接复制 |
| [规则开发指南](rules-authoring.md) | 规则结构、字段与质量门、夹具要求、本地校验、版本与发布、外部规则包 |
| [规则覆盖清单](rules-coverage.md) | 全部内置规则的包归属、符号数、夹具矩阵与逐条状态 |

规则计数与包版本只以 rules-coverage 为准；新增或修改规则走 rules-authoring §5 的提交清单。

## 5. 我想做评估与迁移

| 文档 | 回答什么 |
|---|---|
| [PQC 迁移评估](assessments.md#assessment-pqc) | 用途驱动的 PQC 候选、优先级与只读策略边界 |
| [Guomi 国密适配评估](assessments.md#assessment-guomi) | SM2/SM3/SM4/SM9、证书与 TLCP 静态检查、标准目录与技术证据映射 |
| [双目标迁移计划](assessments.md#assessment-migration) | 目标比较、混合方案、任务 DAG 与人工决定 |
| [迁移验证闭环](assessments.md#assessment-validation) | 验证任务派生、外部工具探测、六态与证据规则 |

顺序是 assess → plan → validate；四篇是各自独立的引擎契约。

## 6. 我想参与开发

| 文档 | 回答什么 |
|---|---|
| [开发指南](development/README.md) | 当前进度、运行时基线、仓库结构、本地门禁、质量证据 |
| [开发环境](development/README.md#env) | Windows / Linux 工具链、脚本、常见问题 |
| [开发路线图](PROJECT_PLAN_V2.md) | 各版本的目标、范围与验收标准 |
| [测试指南](../tests/README.md) | 测试分层、夹具约定、CLI/浏览器/Electron E2E |
| [发布、交付与桌面壳](release-process.md) | 发布闸门、版本与标签、wheel/安装脚本/Electron 产物、回滚 |
| [CONTRIBUTING](../CONTRIBUTING.md) | 分支、提交、评审、测试与安全要求 |
| [SECURITY](../SECURITY.md) | 漏洞私下报告渠道与披露边界 |

## 7. 历史与证据

| 文档 | 说明 |
|---|---|
| [报告索引](reports/README.md) | 按「当前基线 / 里程碑 / 试点矩阵 / 性能」分组，标明每份报告的时点与性质 |
| [历史报告全文](reports/history.md) | 23 份历史报告全文；每节有 `#report-<文件名>` 锚点，时点数字不回填 |
| [历史归档全文](archive/history.md) | PRD（2026-11）、PROJECT_PLAN_V1 与 v0.5 依赖分析；锚点 `#archive-prd`、`#archive-plan-v1`、`#archive-dependency` |
| [CHANGELOG](../CHANGELOG.md) | 面向用户的版本变更记录 |

历史报告与归档不再更新；新增结论写进当前文档或新报告，并在 reports/README 登记。

## 8. 文档维护规则

**单一事实源**：

| 事实 | 唯一来源 |
|---|---|
| 规则数量、包版本、符号数 | [rules-coverage.md](rules-coverage.md) |
| 运行时与平台基线 | [compatibility.md](compatibility.md) |
| 当前发布状态与桌面壳口径 | [release-process.md](release-process.md) + [ADR-0019](decisions.md#adr-0019) + [ADR-0022](decisions.md#adr-0022) |
| 本地 API 请求守卫、备份与桌面生命周期 | [security-boundaries.md](security-boundaries.md) + [ADR-0020](decisions.md#adr-0020) |
| 开发进度与质量证据 | [development/README.md](development/README.md) |
| 各版本的范围与验收标准 | [PROJECT_PLAN_V2.md](PROJECT_PLAN_V2.md) |
| 技术决策与历史理由 | [decisions.md](decisions.md) |
| 历史报告的性质与时点 | [reports/README.md](reports/README.md) |

**准入规则**：

1. 新内容先判断能否作为现有文档的一节；只有回答「一整类新问题」时才新建文件，并同时在本索引登记。
2. 一份文档只承担一个职责；跨职责的内容用链接指向单一事实源，不复制数字。
3. 被取代的当前文档并入职责相同的主文档；只有时点性材料才进入 `archive/`。合并历史报告和 ADR 时保留全文、原数字与锚点，旧路径在 §9 登记。
4. 提交前在仓库根运行 `python scripts/check_docs_links.py --anchors` 校验相对链接与锚点；改了表格再跑一次列数检查。

<a id="doc-moves"></a>

## 9. 已合并文档对照

旧链接或旧引用按下表找现位置。

| 原文档 | 现位置 |
|---|---|
| `docs/adr/`（README、模板与 22 条 ADR） | [decisions.md](decisions.md)，每节保留 `#adr-XXXX` 锚点，模板在文末 `#adr-template` |
| `docs/reports/` 下 23 份报告 | [reports/history.md](reports/history.md)，每节 `#report-<原文件名>`；[报告索引](reports/README.md) 保留 |
| `docs/archive/` 3 份文件 | [archive/history.md](archive/history.md) |
| `PROJECT_PLAN_V1.md`（docs 根） | [archive/history.md](archive/history.md#archive-plan-v1) |
| `architecture/distribution.md` | [release-process.md](release-process.md) |
| `architecture/data-model.md` | [架构总览](architecture/overview.md#data-model) |
| `architecture/cbom-mapping.md` | [CBOM 导出](user-guide/cbom.md#cbom-mapping) |
| `pqc-assessment.md`、`guomi-assessment.md`、`migration-planning.md`、`validation.md` | [assessments.md](assessments.md)，保留 `#assessment-*` 锚点 |
| `development/environment.md` | [开发指南](development/README.md#env) |
| `rules-quickstart.md` | [规则开发指南](rules-authoring.md#quickstart) |
| `trial/feedback-template.md` | [试用说明](trial/README.md#feedback) |
| `user-guide/first-five-minutes.md` | [安装文档](user-guide/install.md#first-five) |
| `examples/demo-project/README.md`、`examples/cbom-demo/README.md` | [examples/README.md](../examples/README.md) |
| `tests/e2e/README.md`、`tests/fixtures/README.md`、`tests/integration/README.md` | [tests/README.md](../tests/README.md) |
| `rules/README.md` | [规则覆盖清单](rules-coverage.md)、[规则开发指南](rules-authoring.md) |
| `apps/web/README.md` | [开发指南](development/README.md) §3.1 |
| `reports/crypto-oss-summary-2026-11-22.md` | [crypto-oss-remediation-2026-11-22](reports/history.md#report-crypto-oss-remediation-2026-11-22) §0 |
