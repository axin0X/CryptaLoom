# 架构决策记录（ADR）

记录**不可轻易回退**的技术决策：为什么这样选、放弃了什么、后续要补什么。日常实现细节不写 ADR，写进代码注释或对应文档。

| 编号 | 标题 | 状态 | 摘要 |
|---|---|---|---|
| [0000](./0000-adr-template.md) | 模板 | — | 新建 ADR 时复制 |
| [0001](./0001-language-and-toolchain-baseline.md) | 语言与工具链基线 | Superseded in part by ADR-0017 | Python 3.14 / TypeScript；Pydantic v2；FastAPI、SQLite、Tree-sitter 按阶段引入 |
| [0002](./0002-single-distribution-src-layout.md) | 单一发行包 + src 布局 | Accepted | 一个 distribution、一个版本号，子包对应逻辑层 |
| [0003](./0003-dependency-locking-and-ci-matrix.md) | 依赖锁定与 CI 矩阵 | Superseded in part by ADR-0017 | pip 全量锁定 + npm lockfile；Windows/Linux × Python 3.14 |
| [0004](./0004-sqlite-persistence.md) | SQLite 本地持久化 | Accepted | 短连接 + WAL；迁移用 Python 描述；schema 超前时拒绝启动 |
| [0005](./0005-local-api-and-loopback.md) | 本地回环 API 与同构 CLI | Accepted | CLI 与 Web UI 共用 service 层；默认绑 127.0.0.1，公开绑定必须告警 |
| [0006](./0006-rule-matching-contract.md) | 规则匹配契约 | Accepted | 符号级精确匹配；`MatchKind` 按语言区分；结论强度由证据决定，不由规则声明 |
| [0007](./0007-semantic-evidence-and-c3.md) | 语义判定与受限 C3 数据流 | Accepted | 按 `rule_id` 精确求值；C3 只由同一作用域内可证明的局部绑定解锁；三轴分离 |
| [0008](./0008-crypto-asset-graph.md) | 项目级资产图关系与证据边 | Accepted | 稳定节点/边 ID；声明、链接线索与已确认调用不互相升级 |
| [0009](./0009-independent-pqc-policy-engine.md) | 独立 PQC 策略层 | Accepted | 用途驱动、类别不变量、固定未迁移状态、上下文缺失保留 unknown |
| [0010](./0010-independent-guomi-assessment.md) | 独立 Guomi 评估与静态证据边界 | Accepted | 用途细分、非合规语义、证书/TLCP 静态证据、工具探测显式触发 |
| [0011](./0011-dual-target-migration-orchestration.md) | 双目标比较与迁移计划作为独立编排层 | Accepted | 只读复用两套评估；7 维比较；DAG 与人工决定分开；混合方案不可自动启用 |
| [0012](./0012-validation-evidence-boundary.md) | 验证结果与迁移证据分层 | Accepted | 任务从计划派生；执行态与证据态分离；工具/环境/用例范围显式；握手仅 partial |
| [0013](./0013-electron-desktop-shell.md) | Electron 22 薄壳替代 Tauri | Superseded in part by ADR-0015/0017/0022 | 不内置 Python；查找已装 CLI；沙箱/隔离/导航锁；v1.2.0 升级到 Electron 45.4.1，v1.5.4 起为 45.5.0 |
| [0014](./0014-distribution-and-embedded-ui.md) | wheel 内嵌 Web 与 per-user 安装 | Accepted | 先构建 Web 再打 wheel；CLI 与桌面安装目录分离；卸载默认保留数据；unsigned + SHA256 |
| [0015](./0015-electron-runtime-eol-disposition.md) | Electron 运行时 EOL 的处置 | Accepted（部分被 ADR-0019 调整） | 已实施：升级到受支持 Electron 45.x（现 45.5.0）、暂停新桌面包发布、取消 CI 版本硬断言；2026-11-24 由 ADR-0019 恢复本地运行/打包，托管发布仍暂停 |
| [0016](./0016-v1-release-provenance.md) | v1.0 发布溯源 | Proposed | 当前无 tag/无 Release/Release workflow 未运行；二选一：补建发布点（显式标注“重建”）或声明为未发布内部基线 |
| [0017](./0017-runtime-baseline-2026-11.md) | 2026-11 运行时基线 | Accepted（Electron 基线由 ADR-0022 更新） | Python 3.14、Node 26 LTS、Electron 45.5.0；移除 Windows 7/8/8.1 与老 glibc；托管桌面发布暂停，本地运行/打包由 ADR-0019 恢复 |
| [0018](./0018-cbom-spec-version-and-mapping.md) | CBOM 目标规范版本与只读映射 | Accepted | 内部 JSON 仍是唯一事实源；CBOM 固定 CycloneDX 1.7 / ECMA-424 第 2 版，只读派生、不写回、不推断 |
| [0019](./0019-desktop-shell-local-restored.md) | 恢复 Electron 桌面壳本地运行与本地打包 | Accepted | 本地可运行、可打包演示；托管 CI/Release 打包发布维持暂停，不提交新 Release；安装包 unsigned |
| [0020](./0020-local-api-guard-and-desktop-lifecycle.md) | 本地 API 请求守卫、备份与桌面生命周期 | Accepted | Host/Origin 守卫阻止跨站写与 DNS rebinding；健康检查带服务标识；备份先于清理；运行中项目拒绝删除；桌面目录选择/退出走受限 IPC |
| [0021](./0021-java-bytecode-parser.md) | Java 字节码解析依赖与无 JVM JAR 读取 | Accepted | 纯 Python `javainspect==1.1.0`；不启动 JVM/`javap`；`zipfile` 预检与资源上限；`BYTECODE_CALL` 独立证据、C1 candidate |
| [0022](./0022-electron-support-review-v1.5.md) | v1.5 Electron 支持复核与 45.5.0 升级 | Accepted | 保留 CLI+Web+可选薄壳；Electron 45.5.0（支持至 2027-04-27）；sandbox/CSP/IPC/导航/进程复核通过；安装标识与数据目录不变 |

## 何时需要新 ADR

- 更换核心语言、框架、数据库或解析器；
- 引入新的分发形态（容器、桌面壳、插件市场）；
- 破坏性修改数据模型或数据库 schema；
- 变更隐私/安全默认值（例如默认绑定地址、遥测开关）；
- 变更规则来源策略或合规表述边界。

## 流程

1. 复制 `0000-adr-template.md` 为 `NNNN-<slug>.md`（编号递增，不复用）；
2. 状态先写 `Proposed`，在 PR 中讨论；
3. 接受后改 `Accepted`，并同步更新受影响的文档与代码；
4. 若被取代，在原文件顶部标注 `Superseded by ADR-XXXX`，**不删除**；
5. 在 `CHANGELOG.md` 记录影响到用户的决策。
