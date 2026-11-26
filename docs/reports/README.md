# 报告索引

`docs/reports/` 是**历史证据库**，不是操作手册。按下面的分组找需要的时点记录，不需要从头读。2026-11-27 起，23 份报告全文合并到 [history.md](history.md)，本页只保留索引；下表链接文字保留原文件名以便对照，点击后跳到对应锚点。

**阅读顺序建议**：当前基线（§1）→ 里程碑汇总（§2）→ 需要细节时再看试点矩阵（§3）与性能（§4）。

## 1. 当前基线

| 报告 | 时点 | 说明 |
|---|---|---|
| [`v1.5-summary.md`](history.md#report-v1.5-summary) | 2026-11-26 | **v1.5 开发者体验收口**：首次五分钟、官方 Demo 27 findings 基线、`rules validate`、Electron 45.5.0 复核与试用模板；Windows 4,505 passed / 2 skipped，Linux 源码 4,502 passed / 5 skipped / 85.84%；无外部反馈、无 tag/Release |
| [`java-real-corpus-2026-11-25.md`](history.md#report-java-real-corpus-2026-11-25) | 2026-11-25 | **真实 Java 密码项目语料实测**：5 个固定版本项目、3,645 文件；872 → 1,120 findings（+248），0 删除、0 candidate；含常量/类型解析消融（真实语料 0 增量）、40 条抽样核验与 CBOM `algorithmFamily` 优化（warning 608 → 589、`unmapped_algorithm_family` 19 → 0、ambiguous 13） |
| [`v1.4-summary.md`](history.md#report-v1.4-summary) | 2026-11-25 | **v1.4 Java 支持收口**：Java AST、68 条 JCA/BC 规则、Maven/Gradle 依赖、受控 JAR 字节码、独立 benchmark 与端到端；4,489 passed / 9 skipped（Windows；symlink 权限相关跳过）；明确 JAR 未接入 walker/API 等边界 |
| [`v1.2-quality-hardening-2026-11-23.md`](history.md#report-v1.2-quality-hardening-2026-11-23) | 2026-11-23 | **11-24 扩展前的检测质量基线**：+87 规则、绑定失效/内联接收者/宏展开/指针追踪、扫描上限 20000；benchmark 前后对比、jwcrypto/PyJWT/python-ecdsa 与 9 仓库 C/C++ 矩阵实测。后续 C++ 接收者/`auto` 与 Python 接收者链复核见下一行 |
| [`algorithm-benchmark-2026-11-24.md`](history.md#report-algorithm-benchmark-2026-11-24) | 2026-11-24 | **当前算法对照、消融与通用性复核**：CryptoGuard/CogniCrypt/CryptoPyt/CBOMkit 机制对照；Botan 423 → 608、Crypto++ 35 → 45、7 个 Python 项目 533 → 554；其中第二轮四项在 9 个项目上 **1,183 → 1,207（+24；confirmed 734 → 748，candidate 449 → 459）**，0 删除；明确“机制可移植、覆盖不通用”的边界 |
| [`v1.2-summary.md`](history.md#report-v1.2-summary) | 2026-11-23 | **当前 CBOM 基线**：v1.2.1–v1.2.4 汇总（CycloneDX 1.7 只读导出、适配器、CLI/API 离线校验、Web 面板与互操作） |

规则计数、包版本与夹具状态不在这些报告里维护，以 [`../rules-coverage.md`](../rules-coverage.md) 为准。

## 2. 里程碑汇总（按版本倒序）

| 报告 | 时点 | 说明 |
|---|---|---|
| [`v1.1.7-audit-remediation.md`](history.md#report-v1.1.7-audit-remediation) | 2026-11-23 | v1.1.7 审计修复收口：sdist Web 资源、截断分解、benchmark 四格式、供应链与发布治理 |
| [`v1.1-summary.md`](history.md#report-v1.1-summary) | 2026-11-22 | v1.1.0 Release / v1.1.1–v1.1.7 汇总：指标演进、性能前后、质量门与已知限制 |
| [`v1.1.1-baseline-audit.md`](history.md#report-v1.1.1-baseline-audit) + [`v1.1.1-baseline-manifest.json`](v1.1.1-baseline-manifest.json) | 2026-11-22 | v1.0 代码与功能的只读复核基线（16 项能力、1,926 测试/86.47%、问题分级）；§17 记录审计后处置 |
| [`v1.0-acceptance-report.md`](history.md#report-v1.0-acceptance-report) | 2026-11-22 | v1.0 时点验收：八项实施内容、SARIF/Action、备份恢复、Electron、安装/卸载、兼容、性能、OSS 试点与未达标项 |

**分阶段细节**（v1.1.3–v1.1.7，按时间）：

- [`v1.1.3-detection-benchmark-baseline.md`](history.md#report-v1.1.3-detection-benchmark-baseline)：22 合成样本 / 223 调用点的首份 benchmark 基线。
- [`v1.1.4-c-parse-attribution.md`](history.md#report-v1.1.4-c-parse-attribution)：C/C++ 补 wolfSSL RNG 与 libsodium sealed box 两条规则。
- [`v1.1.5-semantic-quality.md`](history.md#report-v1.1.5-semantic-quality)：keyed BLAKE2→MAC、secrets 库归属拆分、EC keygen。
- [`v1.1.6-scan-performance.md`](history.md#report-v1.1.6-scan-performance)：600 文件性能基线与批处理/worker 优化。
- [`v1.1.7-coverage-report.md`](history.md#report-v1.1.7-coverage-report)：覆盖统计四格式同源，unsupported/parse failure 独立计数。
- [`v1.1.7-completion-audit.md`](history.md#report-v1.1.7-completion-audit)：开发要求完成度与当前缺陷审计。

## 3. 试点、矩阵与外部证据

| 报告 | 时点 | 说明 |
|---|---|---|
| [`real-library-rule-feedback-2026-11-24.md`](history.md#report-real-library-rule-feedback-2026-11-24) | 2026-11-24 | **当前真实库反馈**：pyOpenSSL/paramiko/PyNaCl 扫描；libsodium 口令哈希拆分与 alg 常量提取、PyNaCl 5 条规则；benchmark 与全量测试回归 |
| [`crypto-oss-matrix-2026-11-22.md`](history.md#report-crypto-oss-matrix-2026-11-22) | 2026-11-22 | 修复前 9 仓库矩阵基线：69.4% 扫描 / 68.9% 探针、6,315 findings；保留用于对照 |
| [`crypto-oss-remediation-2026-11-22.md`](history.md#report-crypto-oss-remediation-2026-11-22) | 2026-11-22 | **修复复扫（含原一页汇总）**：库归属证据门、条件编译恢复、三个独立 C 规则包；78.54% 扫描、3,413 confirmed，含能/不能声明边界 |
| [`large-multilang-cpp-pilot.md`](history.md#report-large-multilang-cpp-pilot) | 2026-11-22 | 合成 1,100 文件多语言项目 + Poco 1.15.4 压力测试与解析修复 |
| [`cpp-oss-regression-baseline.md`](history.md#report-cpp-oss-regression-baseline) | 2026-11-23 | 托管 C++ 回归基线：Poco 1.15.4 首次回归 run 实测数字 |
| [`jwcrypto-pilot.md`](history.md#report-jwcrypto-pilot) | 2026-11-22 | latchset/jwcrypto 1.6.1 真实 OSS 扫描、PQC/Guomi 分布与证据 |

试点报告只证明“在这些仓库、这个版本上的观测”，不外推为整体准确率。

## 4. 性能基线

| 报告 | 时点 | 说明 |
|---|---|---|
| [`performance-baseline-v1.0.md`](history.md#report-performance-baseline-v1.0) | 2026-11-22 | 600 文件/1,200 命中：自动与单 worker 时间、峰值内存、图与报告字节 |

## 维护约定

1. 新增报告直接在 [history.md](history.md) 末尾追加一节，使用 `#report-<slug>` 锚点；开头写清时点、HEAD、范围与“历史/当前”性质，并同时更新本索引。
2. 历史报告保留原文与原始数字，不回填最新计数；当前数字只写在 rules-coverage 与 development/README。
3. 同一事件只保留一份报告；后续修复在 history.md 追加新一节，并链接前一版，不覆盖旧节。
4. 2026-11-24：原 `crypto-oss-summary-2026-11-22.md` 已并入 [`crypto-oss-remediation-2026-11-22.md`](history.md#report-crypto-oss-remediation-2026-11-22) §0；`crypto-oss-matrix-2026-11-22.md` 保留为修复前基线。
