# 开发指南

面向贡献者与维护者的开发总览：当前进度、运行时基线、验证门禁、质量证据、发布与桌面壳状态。面向用户的**功能展示与快速体验**见根目录 [README](../../README.md)。

---

## 1. 当前进度

当前阶段是 **v1.2.0 开发线 + 2026-11-24 检测校准 + v1.4 Java 支持 + v1.5 开发者体验**，已完成 v1.5.1–v1.5.5。最新已发布 Release 仍为 **v1.1.0**；`v1.2.0` 尚未发布，是否创建 tag/Release 由项目所有者明确指令决定。`v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**：未实现、未提交、未触发任何 workflow。v1.5 不改变 `__version__` 与打包版本（仍为 `1.2.0`），不创建 tag/Release。

| 阶段 | 主题 | 状态 |
|---|---|---|
| P0–v0.5 | 底座、检测、语义、图、资产与报告 | ✅ |
| v0.6 | 独立 PQC 评估 | ✅ |
| v0.7 | Guomi、SM2 证书、TLCP 静态证据 | ✅ |
| v0.8 | 双目标比较、任务 DAG、人工决定 | ✅ |
| v0.9 | 验证任务、工具适配、扫描差异 | ✅ |
| v1.0 | 稳定版、打包、Electron 壳、Action、文档与试点 | ✅ 1.0.0 发行基线 |
| v1.1 | 人工标注 benchmark、C/语义质量、自动并行性能、统一覆盖报告 | ✅ v1.1.0 Release（v1.1.7 收口） |
| v1.2.0 | 运行时基线升级（Python 3.14 / Node 26 / Electron 45.5.0） | ✅ 开发线 |
| v1.2.1–v1.2.4 | CycloneDX 1.7 CBOM 只读导出（CLI/API/Web + 离线 Schema 校验） | ✅ 开发线 |
| v1.2 质量加固 | +87 条 Python 规则、绑定/宏/指针语义、真实项目复扫 | ✅ 2026-11-23 |
| 桌面壳本地能力 | Electron 45.5.0 本地运行与本地打包恢复（托管发布暂停） | ✅ 2026-11-24 |
| v1.2 后检测校准 | C++/Python 接收者与类型模型四项修正 | ✅ 2026-11-24（9 项目 1,183 → 1,207） |
| 本地 API/工作台收口 | Host/Origin 守卫、备份、项目上下文、主题首帧、桌面 IPC | ✅ 2026-11-25（本地全量验证） |
| v1.3 | GitHub Action 与 PR 工作流 | ⏸️ 跳过（CI 额度耗尽；v1.3.1–v1.3.4 未执行） |
| v1.4 | Java/JCA/JCE 密码生态 | ✅ 2026-11-25 完成（v1.4.1–v1.4.8；JAR 为独立 CLI 能力；真实 Java 语料 +248 findings） |
| v1.5 | 首次体验、官方 Demo、规则开发者体验、Electron 复核、试用模板 | ✅ 2026-11-26 完成（v1.5.1–v1.5.5；不发布 Release） |

关键里程碑报告：

- [v1.5 开发者体验汇总](../reports/v1.5-summary.md)（首次五分钟、官方 Demo、`rules validate`、Electron 45.5.0 复核、试用模板；含 Windows/Linux 最终验证）
- [v1.4 Java 支持汇总](../reports/v1.4-summary.md)（Java AST/JCA/BC、Maven/Gradle、JAR、benchmark 与边界）
- [v1.2 汇总](../reports/v1.2-summary.md)（运行时基线 + CBOM）
- [v1.2 质量加固汇总](../reports/v1.2-quality-hardening-2026-11-23.md)（规则与语义前后对比，v1.2 质量基线）
- [算法对照与接收者/类型校准](../reports/algorithm-benchmark-2026-11-24.md)（当前检测能力；第二轮 9 个项目 1,183 → 1,207）
- [v1.1 汇总](../reports/v1.1-summary.md)、[v1.1.7 覆盖报告](../reports/v1.1.7-coverage-report.md)
- [v1.0 验收报告](../reports/v1.0-acceptance-report.md)
- 全部报告见 [reports 索引](../reports/README.md)

## 2. 运行时基线（v1.2.0）

当前基线是 **Python 3.14**、**Node.js 26 LTS**（仅源码/Web/桌面构建需要）、**Electron 45.5.0**（可选桌面壳）、**SQLite schema v8**；支持 Windows 10/11 x64 与 Ubuntu 22.04+/Debian 12+。

完整的支持/不支持组合见 [兼容矩阵](../compatibility.md)，工具链安装与排错见 [开发环境](environment.md)，决策记录见 [ADR-0017](../adr/0017-runtime-baseline-2026-11.md)。本文只保留开发进度与质量证据，不复制运行时矩阵。

## 3. 仓库结构

```text
src/cryptaloom/        # core/storage/discovery/rules/detection/semantic/inventory/
                        # policies/migration/validation/adapters/api/cli/services/cbom
apps/web/               # React + TypeScript + Vite 本地 UI（10 页）
apps/desktop/           # Electron 45.5.0 薄壳（main.js / preload.js）
packaging/              # Windows/Linux per-user 安装与卸载脚本
scripts/                # 打包、Action helper、benchmark、校验和、发布说明
tests/                  # unit / integration / e2e / cross_platform / fixtures
docs/                   # 架构、用户指南、ADR、开发、验收、性能与试点
action.yml              # GitHub composite Action
```

### 3.1 Web 工作台（`apps/web`）

技术栈：React 19 + TypeScript（strict、`noUncheckedIndexedAccess`、`exactOptionalPropertyTypes`）、Vite、Vitest + Testing Library、Playwright、ESLint flat config + Prettier。所有数据来自本地 API，没有 mock 数据、示例数据或占位图表；历史报告、资产详情、PQC/Guomi 评估、扫描覆盖统计与关系图都能追溯到具体扫描或规则版本。页面用途与操作见 [网页界面使用指南](../user-guide/web-ui.md)。

常用命令（完整环境搭建见 [开发环境](environment.md)）：

```powershell
npm ci                 # 仓库根
npm run dev            # API 8765 + Vite 5173，/api 代理到真实服务
npm run lint
npm run format:check
npm run typecheck
npm run test           # Vitest
npm run build          # tsc --noEmit && vite build -> apps/web/dist
npm run test:e2e:install
npm run test:e2e       # Playwright；Electron 用例默认跳过
```

主要结构：

```text
apps/web/src/
├── App.tsx                  # Provider 外壳 + hash 路由 + 顶栏/侧栏/项目上下文
├── project-scope.tsx        # 全局项目选择与持久化
├── api.ts                   # 类型化 fetch 客户端
├── desktop.ts               # Electron preload 桥类型与访问器
├── hooks/                   # useAsync、useDialogFocus
├── pages/                   # Dashboard、Projects、ScanHistory、Settings、Assets、
│                            # Pqc、Guomi、Migration、Validation、Graph
├── components/              # AssetDrawer、ScanConfigFields、StageNotice、StatusBadge、StateBlock
└── test/setup.ts
```

实现约束（后续版本继续适用）：

1. 禁止硬编码统计；任何数字必须来自真实 API 查询，并显示统计范围。
2. 必须实现空状态、加载状态、错误状态与部分扫描状态。
3. 不得引入示例数据与真实数据混入的视图；fixture 项目必须有 `is_fixture` 标记与 `[FIXTURE]` 提示。
4. 图表必须可解释（数值 + 来源），不允许只给“风险分数”。
5. 本地服务默认绑定 `127.0.0.1`，远程访问需显式配置并提示风险。
6. 不引用任何外部资源（CDN、字体、图标服务）——页面必须离线可用。
7. 浏览器首屏只取 400 节点/800 边，聚焦后取邻域；API 上限 2,000/5,000，报告/图服务仍可能有 4,000/8,000 上限；超过 4,000 节点的浏览器压力尚未验证，不能宣称无限规模可用。
8. 资产页没有“筛选后 CSV”；导出按钮生成的是所选扫描/项目的全量 JSON/HTML 报告。
9. PQC/Guomi 页面只展示引擎返回的候选与未知项，不自动选择参数集、不生成迁移完成状态，也不把证据强度转换成风险等级。
10. 1320×880 是桌面默认窗口；资产表按 986px 最小宽度保证不横向滚动，改变列结构时必须保留该 E2E 断言。
11. 所有弹窗/抽屉必须支持 Escape 关闭与焦点恢复；新增交互控件必须有可访问名称。

`public/theme-bootstrap.js` 在 React 挂载前读取 `localStorage['cryptaloom.theme']` 或系统偏好并写入 `data-theme`，避免刷新时浅色闪帧；`index.html` 同时带 `<meta name="cryptaloom-ui" content="1">`，供桌面壳校验页面身份。

分层约束：`cli` 与 `api` 都不得绕过 `services` 直接读写数据库；`services` 是唯一能力实现。架构细节见 [架构总览](../architecture/overview.md) 与 [发布、交付与桌面壳](../release-process.md)。

## 4. 本地开发与验证

首次搭建、脚本开关、执行策略与故障排查统一见 [开发环境](environment.md)。常用入口：

```powershell
.\scripts\bootstrap.ps1
.\scripts\check.ps1
```

```bash
bash scripts/bootstrap.sh
bash scripts/check.sh
```

验证门禁（`scripts/check.ps1` / `check.sh`）：

- Python：`ruff check` / `ruff format --check`（287 files）、`mypy`（90 个源文件）、`pytest`（Windows **4,505 passed / 2 skipped**，覆盖率 **85.86%**；Linux 源码 **4,502 passed / 5 skipped**、覆盖率 **85.84%**；门槛 85）；
- Web：eslint、prettier、tsc、Vitest（**38 passed / 7 files**）、`vite build`；
- 浏览器：Playwright（15 条；真实 API + Vite + SQLite fixture，含 1320、设置、项目增删/配置、主题首帧与抽屉焦点）；Linux 复跑 Web E2E **15 passed / 1 skipped**（Electron spec 因 Windows 平台断言跳过）；
- 桌面：`node --check main.js/preload.js`；Windows 真实 Electron E2E **1 passed**；Linux 在 Xvfb 下补充启动/设置页/退出冒烟（不是仓库内自动化 spec）；
- 分发：wheel/sdist 往返、CBOM Schema 随包断言、CLI 冒烟。

构建与发布产物见 [发布、交付与桌面壳](../release-process.md)；`npm run dist:win|dist:linux` 的桌面安装包只写入 `release-desktop/`，不进入 Release。

> **托管 CI 现状：** 远端 CI 因账户额度耗尽暂停运行；本地门禁与全量测试仍是合并前的唯一依据。恢复托管 CI 需项目所有者明确指令。

## 5. 质量证据

- **标注语料 benchmark**（[v1.2-quality-after.json](../reports/benchmarks/v1.2-quality-after.json)）：
  - dev：confirmed 110/118 = 0.9322，candidate-inclusive 117/118 = 0.9915，precision 1.0，FP 0；
  - heldout：confirmed 55/60 = 0.9167，candidate-inclusive 60/60 = 1.0，precision 1.0，missed 0；
  - 质量基线对比：dev 102/118 → 110/118，heldout 42/60 → 55/60。
- **真实 Python 项目**（[python-oss 快照](../reports/pilots/python-oss-20261123/summary.json)）：jwcrypto 同 commit 45 → 101 条全 confirmed；PyJWT 28；python-ecdsa 32。
- **算法对照消融**（[algorithm-benchmark-2026-11-24.md](../reports/algorithm-benchmark-2026-11-24.md)）：分阶段累计 Botan 423 → 608、Crypto++ 35 → 45、7 个 Python 项目 533 → 554；其中第二轮四项在 9 个项目上 **1,183 → 1,207（+24）**：confirmed **734 → 748（+14）**、candidate **449 → 459（+10）**，0 删除；21/24 在生产源码、3/24 在 pyOpenSSL 测试，5/9 项目零变化。**机制可移植不等于覆盖通用。**
- **C/C++ 9 仓库矩阵**（[crypto-oss 快照](../reports/pilots/crypto-oss-20261123/summary.json)）：analyzed 9562 / parsed 7510（78.54%），findings 11691（confirmed 3755），宏/指针加固零 FP 增量。
- **Java 独立 benchmark**（[java-latest.json](../reports/benchmarks/java-latest.json)）：development detection/confirmed/precision 22/22、semantic 15/15、library 22/22、provider 3/3，heldout 14/14、10/10、14/14、1/1，avoidable unknown 均为 0；仅合成单人标注、每分区 1 文件，不外推为 Java 生态总体准确率。详见 [v1.4 汇总](../reports/v1.4-summary.md)。
- **规则覆盖**：规则数量、包版本、符号数与夹具状态以 [rules-coverage.md](../rules-coverage.md) 为唯一来源，不在本文复制计数。
- **性能**：[v1.0 性能基线](../reports/performance-baseline-v1.0.md)、[v1.1.6 性能治理](../reports/v1.1.6-scan-performance.md)。

## 6. 发布与桌面壳

- **Release 内容**：`cryptaloom-<version>` wheel、sdist、`install-scripts.zip`、`SHA256SUMS`；流程与交付形态见 [发布、交付与桌面壳](../release-process.md)。
- **桌面壳**：Electron 45.5.0 薄壳可本地运行与本地打包（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)）；托管 CI 与 Release 的桌面打包发布**仍暂停**，Release 不含桌面安装包，安装包 unsigned。
- **不提交新 Release**：除非项目所有者明确指令；现有 v1.1.0 Release 保持不变。`v1.3.1–v1.3.4` 已跳过，不创建 1.3.x tag；v1.4 与 v1.5 已完成，不创建 1.5.x tag/Release。

## 7. 开发文档索引

| 文档 | 用途 |
|---|---|
| [文档总索引](../README.md) | 全部文档的角色入口与单一事实源 |
| [开发环境](environment.md) | 工具链、路径、常见问题 |
| [测试指南](../../tests/README.md) | 测试分层、夹具、E2E 与运行约定 |
| [架构总览](../architecture/overview.md) / [发布、交付与桌面壳](../release-process.md) | 分层、模块边界、分发链路 |
| [ADR](../adr/README.md) | 不可轻易回退的技术决策 |
| [规则开发指南](../rules-authoring.md) | 规则 Schema、质量门、版本与回滚、外部规则包 |
| [检测边界与语义](../detection-boundaries.md) | C0–C4、误报漏报、证据强度、语义词表与参数目录 |
| [PQC](../pqc-assessment.md) / [Guomi](../guomi-assessment.md) / [迁移计划](../migration-planning.md) / [验证](../validation.md) | 各引擎契约与限制 |
| [安全边界](../security-boundaries.md) | 能做什么、不能做什么、本地 API 守卫、Electron 安全默认值 |
| [CONTRIBUTING](../../CONTRIBUTING.md) | 分支、提交、评审与测试要求 |

## 8. 贡献

先读 [CONTRIBUTING.md](../../CONTRIBUTING.md)。安全漏洞按 [SECURITY.md](../../SECURITY.md) 私下报告；不要在 Issue/PR 中粘贴真实密钥或完整源码。
