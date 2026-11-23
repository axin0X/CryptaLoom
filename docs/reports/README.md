# 报告索引

`docs/reports/` 保存 v1.0 以后按阶段完成的验收、审计与性能记录。**当前状态的权威入口是 [`v1.2-summary.md`](v1.2-summary.md)**（v1.2.1–v1.2.4 CBOM 标准化输出收口）；[`v1.1-summary.md`](v1.1-summary.md) 是 v1.1.1–v1.1.7 里程碑收口（v1.1.0 Release）；v1.1.1 基线审计仍是 v1.0 代码与功能的只读复核基线。在此之上，OSS 修复复扫报告是试点数据的来源，v1.0 验收报告是 v1.0 时点验收记录。早期阶段（P0–v0.9）的验收与审计记录已按仓库重建要求移除，只在 v1.0 验收报告中保留必要的结论引用。

| 报告 | 时点 | 性质 |
|---|---|---|
| [`v1.2-quality-hardening-2026-11-23.md`](v1.2-quality-hardening-2026-11-23.md) | 2026-11-23 | **当前质量基线**：v1.2 质量加固（+87 规则、绑定失效/内联接收者/宏展开/指针追踪、扫描上限 20000）；benchmark 前后对比、jwcrypto/PyJWT/python-ecdsa 与 9 仓库 C/C++ 矩阵实测、证据索引 |
| [`v1.2-summary.md`](v1.2-summary.md) | 2026-11-23 | v1.2.1–v1.2.4 汇总（CycloneDX 1.7 CBOM 只读导出：规范核验/映射契约、适配器、CLI/API 离线校验、Web 面板与互操作）；含全量验证数字与信息损失声明 |
| [`v1.1.7-audit-remediation.md`](v1.1.7-audit-remediation.md) | 2026-11-23 | v1.1.7 审计修复收口：sdist Web 资源、截断分解、benchmark 四格式、供应链与发布治理（commit `9f04b6e`，托管 CI 12/12） |
| [`cpp-oss-regression-baseline.md`](cpp-oss-regression-baseline.md) | 2026-11-23 | 托管 C++ 回归基线：首次 Poco 1.15.4 回归 run 45046799574 实测数字归档 |
| [`v1.1-summary.md`](v1.1-summary.md) | 2026-11-22 | v1.1.0 Release / v1.1.1–v1.1.7 汇总（品牌、benchmark、C 规则缺口、语义质量、性能、覆盖报告）；含指标演进、性能前后、质量门与已知限制 |
| [`v1.1.7-coverage-report.md`](v1.1.7-coverage-report.md) | 2026-11-22 | 覆盖统计四格式同源（JSON/HTML/SARIF/Web UI）；unsupported/parse failure 独立计数，candidate/unknown/confirmed 分开；“未发现≠不存在”；含 benchmark 收口复跑 `v1.1.7-after.json` |
| [`v1.1.6-scan-performance.md`](v1.1.6-scan-performance.md) | 2026-11-22 | 性能：600 文件同机基线复现与根因；auto 按字节选 worker + 批处理，7.54 s/373.3 MB → 4.63 s/91.8 MB，结果零变化 |
| [`v1.1.5-semantic-quality.md`](v1.1.5-semantic-quality.md) | 2026-11-22 | 语义：keyed BLAKE2→MAC、secrets 库归属拆分、EC keygen；dev/heldout 可评站点 semantic/library 均 100% |
| [`v1.1.4-c-parse-attribution.md`](v1.1.4-c-parse-attribution.md) | 2026-11-22 | C/C++：补 wolfSSL RNG 与 libsodium sealed box 两条规则；heldout 指标变化与剩余边界 |
| [`v1.1.3-detection-benchmark-baseline.md`](v1.1.3-detection-benchmark-baseline.md) | 2026-11-22 | 基准：22 合成样本 / 223 调用点的首份基线；真值来自 API 语义知识、单人复核、candidate 不计误报 |
| [`v1.1.1-baseline-audit.md`](v1.1.1-baseline-audit.md) + [`v1.1.1-baseline-manifest.json`](v1.1.1-baseline-manifest.json) | 2026-11-22 | **v1.0 基线**：只读审计（HEAD `12ad31f`→`3e2510f`）。复核 16 项能力、入口、1,926 测试/86.47% 覆盖、14/14 CI、Action 权限、Electron EOL、依赖锁与发行物；问题分级 critical 1 / high 4 / medium 7 / low 3；状态 `READY_FOR_REVIEW`。§17 记录审计后授权的处置：桌面包发布暂停、CI 版本硬断言取消（C-01/H-03 已由 v1.1.0 发布解决；H-02/H-04 仍开放） |
| [`v1.0-acceptance-report.md`](v1.0-acceptance-report.md) | 2026-11-22 | **v1.0 时点验收**：八项实施内容与验收标准、SARIF/Action、备份恢复、Electron、安装/卸载、兼容、性能、OSS 试点、CI 与未达标项；文末已补 v7 矩阵数据。v1.0 本身无 tag；当前发布状态见 v1.1.0 Release |
| [`crypto-oss-remediation-2026-11-22.md`](crypto-oss-remediation-2026-11-22.md) | 2026-11-22 | OSS 试点数据来源：修复复扫；库归属正向证据门、条件编译恢复解析、Mbed TLS/libsodium/wolfSSL 规则包；78.54% 扫描 / 78.19% 探针、3,413 confirmed（数据一致性与可重跑性见 v1.1.1 审计 §13） |
| [`crypto-oss-summary-2026-11-22.md`](crypto-oss-summary-2026-11-22.md) | 2026-11-22 | OSS 试点数据来源：上述修复的一页汇总、总表、剩余边界与能/不能声明 |
| [`crypto-oss-matrix-2026-11-22.md`](crypto-oss-matrix-2026-11-22.md) | 2026-11-22 | 基线快照：修复前 9 仓库矩阵；69.4% 扫描 / 68.9% 探针、6,315 findings、106 条跨库 confirmed 降级；最终数据见 remediation 报告 |
| [`large-multilang-cpp-pilot.md`](large-multilang-cpp-pilot.md) | 2026-11-22 | 试点证据：合成 1,100 文件多语言项目 + Poco 1.15.4 真实 C++ 压力测试与解析修复；合成 900/900 解析、3,200 命中；Poco 解析成功从 1,952/7,628 提升到 7,198/7,628（94.4%），剩余 430 失败（本轮未重跑，见 v1.1.1 审计 §15） |
| [`performance-baseline-v1.0.md`](performance-baseline-v1.0.md) | 2026-11-22 | 性能快照：600 文件/1,200 命中、自动与单 worker 时间/峰值内存、图与报告字节 |
| [`jwcrypto-pilot.md`](jwcrypto-pilot.md) | 2026-11-22 | 试点快照：`latchset/jwcrypto 1.6.1` 真实 OSS 静态扫描、PQC/Guomi 分布与证据；45 条命中不是 45 个漏洞；规则计数为扫描时 80 条，当前规则库 253 条（质量加固后同 commit 复扫 101 条，见 quality-hardening 报告） |

新增报告时同步更新本索引，并在开头写清时点、HEAD、范围与“历史/当前”性质。
