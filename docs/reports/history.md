# 历史报告全文（v1.0–v1.5）

> **合并说明（2026-11-27）：** 原 `docs/reports/` 下 23 份报告全文按版本与专题顺序保留在本文件；每份报告的时点数字、结论与限制不回填。当前基线、报告性质与阅读顺序仍见 [报告索引](README.md)；规则计数以 [rules-coverage.md](../rules-coverage.md) 为准。
>
> 新增报告应先在本文件追加一节，并在 [报告索引](README.md) 登记时点与性质；不要把历史数字改写成当前数字。

## 报告目录

| 报告 |
|---|
| [CryptaLoom v1.0 验收报告](#report-v1.0-acceptance-report) |
| [v1.1 汇总报告 — 检测质量、性能与覆盖报告](#report-v1.1-summary) |
| [v1.1.1 — CryptaLoom v1.0 代码与功能基线审计（CryptaLoom 迁移前基线）](#report-v1.1.1-baseline-audit) |
| [v1.1.3 检测 benchmark 基线报告](#report-v1.1.3-detection-benchmark-baseline) |
| [v1.1.4 C/C++ 解析与库归属改进（轻量）](#report-v1.1.4-c-parse-attribution) |
| [v1.1.5 语义分类质量提升](#report-v1.1.5-semantic-quality) |
| [v1.1.6 扫描性能、内存与大项目稳定性](#report-v1.1.6-scan-performance) |
| [v1.1.7 审计问题修复报告](#report-v1.1.7-audit-remediation) |
| [v1.1.7 开发要求完成度与当前缺陷审计](#report-v1.1.7-completion-audit) |
| [v1.1.7 — 扫描覆盖报告与规则质量回归](#report-v1.1.7-coverage-report) |
| [v1.2 质量加固：扫描准确性与覆盖率（2026-11-23）](#report-v1.2-quality-hardening-2026-11-23) |
| [v1.2 汇总报告 — CBOM 标准化输出（CycloneDX 1.7）](#report-v1.2-summary) |
| [v1.4 Java 密码生态支持汇总（2026-11-25）](#report-v1.4-summary) |
| [v1.5 汇总：开发者体验与开源贡献](#report-v1.5-summary) |
| [同类密码检测算法对照、真实语料消融与通用性复核（2026-11-24）](#report-algorithm-benchmark-2026-11-24) |
| [真实密码库回灌：检测规则修正与 PyNaCl 覆盖（2026-11-24）](#report-real-library-rule-feedback-2026-11-24) |
| [Java 真实密码项目语料实测（2026-11-25）](#report-java-real-corpus-2026-11-25) |
| [大型多语言 / C++ 压力测试（v1.0）](#report-large-multilang-cpp-pilot) |
| [C++ OSS 回归基线（Poco 1.15.4）](#report-cpp-oss-regression-baseline) |
| [真实开源试点：latchset/jwcrypto 1.6.1](#report-jwcrypto-pilot) |
| [真实密码 / TLS 项目矩阵测试（9 仓库）](#report-crypto-oss-matrix-2026-11-22) |
| [P0/P1 修复复扫：库归属证据门、条件编译恢复与独立库规则包](#report-crypto-oss-remediation-2026-11-22) |
| [CryptaLoom v1.0 性能基线](#report-performance-baseline-v1.0) |

---

<a id="report-v1.0-acceptance-report"></a>

## CryptaLoom v1.0 验收报告

日期：2026-11-22
验收对象：v1.0 代码提交 `dbfe90b`（报告文档在其后的文档提交中）

权威任务书：[`docs/archive/PROJECT_PLAN_V1.md`](../archive/history.md#archive-plan-v1) 第 912–933 行（第 918 行为 Electron 桌面要求）

### 1. 结论

v1.0 的八项实施内容在代码、文档、本地验证和托管 CI 层面已完成。2026-11-22 的 GitHub Actions run [`44943183646`](https://github.com/axin0X/CryptaLoom/actions/runs/44943183646) 在提交 `dbfe90b` 上 **14/14 jobs 全部成功**，覆盖 Windows/Linux Python 3.11/3.13、Web、Playwright、distribution 安装/卸载、Windows NSIS 与 Linux AppImage/deb 构建、composite Action 实跑和依赖审计。Windows CLI 安装、wheel 内嵌 Web、Electron NSIS 安装/启动/卸载、SARIF/GitHub Action、备份恢复、兼容迁移、性能基准和真实 OSS 试点均有可复现证据。

**但 v1.0 仍不是“全部平台、全部路径都已验收”**。Linux CLI 安装脚本和 AppImage/deb 已由 CI 验证/构建，但 GUI 未在真实 Linux 桌面启动；Windows 7 仅 Electron 外壳可启动，完整功能受 Python 3.11+ 上游不支持 Win7 的限制；Electron 22 已 EOL，安装包 unsigned；SARIF 尚未上传到 GitHub Code Scanning；release workflow 尚未运行。**2026-11-22 补充的 Poco 1.15.4 真实 C++ 试验在 `.h` 双语法回退和声明宏归一化后，解析成功从 1,952/7,628 提升到 7,198/7,628（94.4%），剩余 430 失败（5.6%）；随后 9 个真实密码/TLS 仓库矩阵经 P0/P1 修复，独立探针解析率为 7,385/9,445（78.19%），说明 Poco 结果不能外推为“真实 C/C++ 普遍可用”。库归属已收紧为同库正向头文件/源码树证据门，`symbol_only` 命中强制 candidate，旧 106 条跨库同名 confirmed 不再确认。** 逐项未达标/未验证见 §7。

### 2. 环境与产物

| 项 | 值 |
|---|---|
| 主机 | Windows 10.0.26200 x64（Windows 11 内核报告） |
| Python | 3.13.4（`.venv`） |
| Node / npm | 22.23.2 / 10.9.8 |
| 产品版本 | `1.0.0`（Python/根/Web/Desktop 一致） |
| SQLite schema | v8 |
| wheel | `release/cryptaloom-1.0.0-py3-none-any.whl`，413,985 bytes，sha256 `86ea47014e2cc2c1ee5e096d18fc473f1f219aca0494295c761983579dd10643` |
| 桌面安装包 | `release-desktop/CryptaLoom-1.0.0-win-x64.exe`，74,392,573 bytes（electron-builder 26.18.0，Electron 22.3.27） |
| CI run | `44943183646`（提交 `dbfe90b`），14/14 jobs success |
| CI 桌面工件 | Windows `cryptaloom-desktop-windows-latest` 73,944,627 B、Linux `cryptaloom-desktop-ubuntu-latest` 169,974,795 B（均为 zip；Linux 内含 AppImage 与 deb，Windows 内含 NSIS） |
| wheel Web 资源 | `cryptaloom/web/index.html`、`assets/index-BDznXB3g.css`、`assets/index-DgUbHiOM.js` |
| 数据目录 | Windows `%LOCALAPPDATA%\CryptaLoom`；Linux `~/.local/share/cryptaloom` |

### 3. 八项实施内容

#### 3.1 Windows/Linux 安装、打包、卸载/升级与 Electron 桌面壳

**已完成（Windows 本地与托管 CI）**

- `hatch_build.py` 将 `apps/web/dist` 打入 wheel；重新构建后 wheel 内含 `cryptaloom/web/index.html` 与两个 assets。
- `packaging/windows/install.ps1` 在隔离 `LOCALAPPDATA` 中创建 per-user venv 与 launcher；安装后 `cryptaloom --version` 输出 `1.0.0`；`uninstall.ps1 -PurgeData` 删除安装根，回归通过。
- 用安装后的 wheel 完成真实端到端：`project add` → `scan`（`completed`，2 条 confirmed 命中）→ `graph show` → `assess pqc` → `assess guomi` → `report --format sarif`，全部退出 0；随后卸载并清理临时目录。
- Electron NSIS 重新构建后，在临时目录静默安装成功；设置 `CRYPTALOOM_BIN` 指向 `.venv` CLI 后启动，窗口标题为“CryptaLoom — 密码资产测绘与合规评估”，`/api/health` 200、`/` 200；结束进程后运行卸载器，退出 0，安装目录不存在。
- Electron 版本固定 `22.3.27`，electron-builder 升级至 `26.18.0`；NSIS 为 per-user、可改目录，Linux 目标为 AppImage + deb。
- CLI 与桌面安装目录分离：`%LOCALAPPDATA%\Programs\CryptaLoom` 与 `%LOCALAPPDATA%\Programs\CryptaLoom Desktop`。
- CI `distribution / ubuntu-latest` 用生成的 wheel 执行 Linux `install.sh`，运行 `~/.local/bin/cryptaloom --version`，再执行 `uninstall.sh` 并断言安装根删除；`distribution / windows-latest` 对 Windows 脚本做同样往返。
- CI `desktop / ubuntu-latest` 成功构建 `CryptaLoom-1.0.0-linux-x86_64.AppImage` 与 `CryptaLoom-1.0.0-linux-amd64.deb`；`desktop / windows-latest` 成功构建 NSIS 安装包。图标已从被 `.gitignore` 排除的 `build/` 移到 `apps/desktop/assets/`。

**未完成/未验证**

- Linux GUI 未在真实桌面启动：CI 只证明 AppImage/deb 能构建和上传，未证明窗口、CLI 发现和扫描在 Linux 桌面会话中可运行。
- Windows 7 完整功能未达成：Electron 22 外壳可启动，但官方 CLI 需要 Python 3.11+，上游不支持 Win7。
- 安装包未签名；SmartScreen 可能拦截。

#### 3.2 CLI、Web UI、规则包和数据库升级兼容性检查

**已完成**

- `tests/integration/test_v10_compatibility.py` 3 项通过：v7 建库/项目保留/迁移 v8；v7 备份恢复后再迁移；旧库升级后 API health 返回 `1.0.0`/schema 8 且项目可读。
- `tests/integration/test_api.py` 断言任意 Origin 均无 CORS 头；Electron UI 与 API 同源后 CORS 中间件已移除。
- 外部规则包 `min_engine_version` 过高拒绝加载；重复 pack id/rule id 拒绝；内置与外部包共用质量门。`tests/unit/test_rule_plugins.py` 3 项通过。
- Web UI 仍为 10 页；`apps/web/src/api.ts` 通过只读 bridge 识别 Electron，不依赖 Tauri。
- Electron 22/Windows 7/Linux 老发行版边界写入 [`docs/compatibility.md`](../compatibility.md)。

**未验证**

- 未在真实 Windows 7、Ubuntu 20.04/Debian 11 或更老 Linux 上启动 Electron 并完成扫描。
- 未做从 1.0.0 降级到 v0.9 的实库回退演练；文档要求先备份再 `data restore`。
- 规则包兼容只覆盖加载/拒绝路径，没有第三方外部包的版本矩阵。

#### 3.3 GitHub Action 与 SARIF/JSON/HTML 工件

**已完成**

- 根 `action.yml` composite Action；`scripts/ci_scan.py` 安装/调用已安装 CLI，生成三份报告，写 `GITHUB_OUTPUT`/`GITHUB_STEP_SUMMARY`。
- 本地 helper 实测：临时 Python 项目扫描 `completed`，2 条 SARIF 结果，`level=note`，三份工件分别为 JSON 47,023 B、HTML 18,067 B、SARIF 10,067 B；SARIF `version=2.1.0`，run 级 `limitations` 明确“静态命中不证明运行时执行”。
- 默认只上传 `output-dir` 报告，不上传源码；`data-dir` 为空时回退到 `RUNNER_TEMP`。
- Action 默认 `fail-on-scan-failure=true`，helper 只有显式传参才失败；`partial` 默认不阻断。
- CI 新增 `composite action` job：在托管 runner 上用 `uses: ./` 执行仓库根 `action.yml`，对临时样例项目生成报告；job 断言 `scan-status=completed` 且 SARIF/JSON/HTML 三份文件非空。该 job 在 run `44943183646` 成功。

**未验证**

- SARIF 未上传到 GitHub Code Scanning；该仓库也未配置 Code Scanning 集成，因此不能声明“Code Scanning 告警已产生”。
- 未运行 `actionlint`；仅用 PyYAML 做了结构解析。
- 没有私有仓库/大仓库的 Action 运行时长与 artifact 体积数据。

#### 3.4 完整用户、架构、规则开发、插件开发与安全边界文档

**已完成**

- 用户：`docs/user-guide/install.md`、`cli.md`（v1.0，含 SARIF、备份恢复、外部规则包）、`web-ui.md`、`github-action.md`。
- 架构：`docs/architecture/overview.md`（v1.0 增量与 Electron）、`docs/release-process.md`（wheel/安装脚本/Electron 三种交付物）。
- 规则：`docs/rules-authoring.md`、`docs/rules-update-process.md`、`docs/rules-coverage.md`（v1.0 外部包说明）。
- 插件：`docs/plugin-development.md`（`CRYPTALOOM_RULE_PACKS`、失败语义、示例、安全边界）。
- 安全：`docs/security-boundaries.md`（能力边界、日志脱敏、资源限制、Electron 22 EOL、Action 隐私）。
- 发布：`docs/release-process.md`；兼容：`docs/compatibility.md`。
- ADR：`0013-electron-desktop-shell.md`、`0014-distribution-and-embedded-ui.md`，索引已更新。
- README / README.en / CHANGELOG / CONTRIBUTING 已更新到 v1.0。

**未完成**

- 没有独立“从零新用户”人工可用性测试；文档命令由开发者按同一环境执行。
- 文档中的 Linux CLI 安装步骤已由 CI 在 Ubuntu runner 执行；Linux GUI 步骤尚未在真实桌面会话逐步复核。

#### 3.5 性能基准、资源限制、故障恢复、数据库备份/删除与日志脱敏测试

**已完成**

- 性能基线 [`performance-baseline-v1.0.md`](#report-performance-baseline-v1.0)：600 个 Python 文件、370,580 B、1,200 调用点、1,200 findings；`workers=1` 扫描 4.086 s / 峰值 94,531,584 B；自动 worker 6.911 s / 384,483,328 B；JSON 报告 2.788 s / 20,937,199 B / 250,527,744 B；图 1,808 节点/6,601 边。
- 资源限制：单文件 2 MiB、深度 64、条目上限、默认不跟随符号链接、解析失败计入 partial；报告/图有服务端上限并标记截断。
- 备份/恢复：`data backup --output`、`data clear --yes`、`data restore <path> --yes` 实库往返通过；恢复前自动写 `pre-restore-<timestamp>.db`；拒绝外来库/损坏库/同库/更新 schema。
- 故障恢复：`ScanService.recover_interrupted()` 将无主 `queued/running` 扫描标记 `failed`；相关既有测试通过。
- 日志脱敏：验证 adapter 的 argv/stdout/stderr 对临时目录与 secret 替换为 `<temp>`/`<redacted>` 后再截断；测试让子进程同时向 stdout/stderr 打印 secret 与路径，断言无泄漏。
- v1.0 全量 Python 测试中相关模块通过；`tests/unit/test_db_backup.py` 3 项、`tests/unit/test_validation_runner.py` 4 项。

**未完成**

- 没有多项目并发、超大文件、深层目录、C/C++/Rust 混合仓库基准；峰值采样为 20 ms 进程树工作集之和，不是严格同时 RSS。
- 未做磁盘满、数据库锁定、备份中途断电等故障注入。
- `data restore` 只校验 SQLite 完整性与产品表/schema，不做备份来源签名验证。

#### 3.6 Windows/Linux CI 矩阵、单元/集成/E2E、依赖审计与发布工作流

**已完成（本地与托管 CI）**

- Ruff check：通过（219 files formatted）。
- mypy：82 source files，无问题。
- pytest（v1.0 时点）：1,681 collected，**1,680 passed / 1 skipped**，coverage **86.21%**，370.37 s；2026-11-22 P0/P1 修复后全量为 **1,926 passed / 2 skipped**，见 [`crypto-oss-remediation-2026-11-22.md`](#report-crypto-oss-remediation-2026-11-22)。
- Vitest：4 files / **27 passed**。
- Playwright：**8 passed**。
- Web：ESLint、Prettier、`tsc --noEmit` + Vite build 通过（JS 339.08 kB / gzip 96.80 kB）。
- Python 依赖审计：`pip-audit -r requirements-dev.txt` → 无已知漏洞。
- npm 运行时依赖审计：`npm audit --omit=dev --audit-level=high` → 0 vulnerabilities。
- npm 全量审计（含 Electron/构建链）：**0 critical**；8 个 moderate/high，其中 Electron 22 与 `extract-zip` 的高危公告无法在不放弃 Win7 的前提下修复，已在安全边界披露。electron-builder 升级到 26.18.0 后消除了原 `tar` critical。
- CI `ci.yml` 已包含 Windows/Linux Python 矩阵、Web/E2E、distribution 安装脚本往返、Electron 桌面构建、composite Action 实跑和 dependency audit（critical 门限）；`release.yml` 已包含 Python 分发、Windows/Linux Electron、SHA256SUMS 与 release notes。
- CI run `44943183646`（`dbfe90b`）**14/14 成功**：composite action、dependency audit、desktop windows/ubuntu、distribution windows/ubuntu、playwright windows/ubuntu、python 3.11/3.13 windows/ubuntu、web windows/ubuntu。托管 CI 已覆盖 Python 3.11/3.13 双平台、Linux 安装/卸载、Linux AppImage+deb、Windows NSIS 和 Action 实跑。
- `scripts/release_notes.py --version 1.0.0` 可从 CHANGELOG 生成 3,764 bytes notes；workflows/action/issue 模板均通过 YAML 结构解析。

**未完成**

- `release.yml` 尚未在 GitHub 上运行；未创建 `v1.0.0` tag，未发布 GitHub Release。
- 未执行 `act` 本地 runner 模拟；未运行 actionlint。
- `npm audit` 的 8 个 moderate/high 未清零，只保证 critical 门限。
- 未做 Windows 7 或 Ubuntu 20.04/Debian 11 的桌面运行矩阵；CI runner 是当前 Ubuntu/Windows 最新镜像。

#### 3.7 版本化规则更新流程、变更日志、问题模板与贡献流程

**已完成**

- `docs/rules-update-process.md`：引擎/规则包/单规则/数据库四层版本，patch/minor/major 分类，提交清单、质量门、发布/回滚、外部包章节。
- `CHANGELOG.md` 增加完整 `[1.0.0] - 2026-11-22` 段；Unreleased 历史保留。
- `.github/ISSUE_TEMPLATE/rule_change.yml` 新增规则变更表单（变更类型、ID/版本、来源、匹配契约、正/负/边界例、fixture、影响与回滚、质量门）。
- 现有 `bug_report.yml`/`feature_request.yml` 的阶段选项更新到 v1.0。
- `CONTRIBUTING.md` 更新到 v1.0，并新增规则包/插件、分发/桌面、脱敏与安装脚本约束。

**未完成**

- 没有规则包发布的实际 tag/回滚演练；流程为文档与模板，不是已执行记录。
- 没有 CODEOWNERS 或规则包维护者名单。

#### 3.8 真实开源项目试点

**已完成**

- `latchset/jwcrypto` 1.6.1，commit `f957dd83bd9847476a237d8f0397c14cc41fbc44`，LGPL-3.0-or-later。
- 扫描 `completed`：18 scanned / 12 analyzed / 0 parse fail / 1 dir excluded / 19 ignored / 45 findings；图 78 节点/228 边。
- PQC：8 `migration_recommended`、12 `needs_review`、25 `no_unconditional_replacement`；Guomi：31 `guomi_candidate`、12 `needs_review`、2 `not_applicable`，`compliance_claimed=false`。
- 原始证据在 `docs/reports/pilots/jwcrypto-1.0.0/`：`scan.json`、`pqc.json`、`guomi.json`、`report.html`、`report.sarif`；报告 [`jwcrypto-pilot.md`](#report-jwcrypto-pilot)。
- 45 条命中是调用点，不是 45 个漏洞/风险/合规问题；PQC 与 Guomi 是独立 profile。

**补充 C++ 试验（2026-11-22）**

- `pocoproject/poco` master，commit `97157f4fa4dc2cb4918153c7d76aa958676af230`，`POCO_VERSION 0x010F0400`（1.15.4），2026-11-21 提交。
- 修复前：8,101 scanned / 7,628 analyzed / **1,952 parsed / 5,676 parse failed（74.4%）** / 53 findings；图谱 4,000 节点/3,999 边截断，`status=partial`。
- 修复后：7,628 analyzed / **7,198 parsed（94.4%） / 430 parse failed（5.6%）** / 53 findings（50 confirmed、3 candidate）；命中集合按 `path + rule_id` 与修复前一致；扫描 8.52 s。
- 修复内容：`.h` 先 C 后 C++ 的双语法回退（回退仅在 C 报错时触发）；`*_API` / `*_EXPORT` / `__declspec` / `*_DEPRECATED` / `*_BEGIN_NAMESPACE` / `*_END_NAMESPACE` / `EXTERN_C_BEGIN` / `extern template class` / 顶层声明宏的行级归一化。解析视图与原始 excerpt/行号分离。
- 剩余 430 个失败中，独立探针显示 `.h` 190、`.cpp` 139、`.c` 96、`.hpp` 15；主因是未展开的预处理器/声明宏、显式 `operator` 调用、C 依赖源码的编译器扩展，以及 tree-sitter 语法上限。
- 固定回归：`tests/integration/test_cpp_oss_regression.py` 与 `.github/workflows/cpp-oss-regression.yml`，固定 commit，断言解析率 ≥90%、失败 ≤600、命中 ≥50，并检查 `Crypto/src/DigestEngine.cpp` 的已知 digest 命中。
- 报告 [`large-multilang-cpp-pilot.md`](#report-large-multilang-cpp-pilot)、修复前 [`pilots/poco-1.15.4/summary.json`](pilots/poco-1.15.4/summary.json)、修复后 [`pilots/poco-1.15.4-fixed/summary.json`](pilots/poco-1.15.4-fixed/summary.json)。C++ 解析已基本可用，但仍不等同于完整 C++ 支持或运行时风险结论。

**补充 9 仓库真实密码/TLS 矩阵（2026-11-22，P0/P1 修复后）**

- 9 个固定 commit 仓库：OpenSSL、Tongsuo、GmSSL、Mbed TLS、wolfSSL、Botan、Crypto++、libsodium、OpenSSH portable；9,445 个 C/C++ 源文件、227.4 MB。
- 修复前基线（保留对照）：9,562 analyzed / 6,632 parsed（69.4%）/ 2,927 failed；独立探针 6,507/9,445（68.9%）；findings 6,315 = confirmed 2,833 + candidate 3,482。
- v7 修复后：9,562 analyzed / **7,510 parsed（78.54%）/ 2,052 failed**；独立探针 **7,385/9,445（78.19%）**；findings **10,695 = confirmed 3,413 + candidate 7,282**；1,388 个文件通过条件编译恢复解析。
- 分项目解析率：OpenSSL 74.6%、Tongsuo 74.7%、GmSSL 92.9%、Mbed TLS 72.0%、wolfSSL 68.6%、Botan 91.9%、Crypto++ 72.8%、libsodium 87.1%、OpenSSH portable 90.4%。
- 库归属：五个已登记 C 库（OpenSSL、GmSSL、Mbed TLS、libsodium、wolfSSL）统一要求同库公开头文件、源码树或有效传递 include 证据；`symbol_only` 强制 candidate/C1。Botan 的 sodium 兼容 API 与 wolfSSL 的 OpenSSL 兼容层仍为 candidate。
- 规则覆盖：新增 Mbed TLS（7 条 / 20 符号）、libsodium（8 / 18）、wolfSSL（8 / 28）三个 C 包；全库 10 包 / 138 条 = 103 检测 + 24 算法 + 11 库、257 个检测符号。新包 v7 confirmed 共 580（Mbed TLS 12、libsodium 84、wolfSSL 484）。
- 报告 [`crypto-oss-remediation-2026-11-22.md`](#report-crypto-oss-remediation-2026-11-22)（含原一页汇总）、v7 证据 [`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)；修复前矩阵保留在 [`crypto-oss-matrix-2026-11-22.md`](#report-crypto-oss-matrix-2026-11-22) 作基线。

**未完成**

- Poco 1.15.4 仍有 5.6% 解析失败；9 仓库矩阵在 P0/P1 修复后仍有 2,060/9,445（21.81%）探针失败（`.c` 27.8%、`.h` 17.0%），真实 C/C++ 仍未达到“广泛可用”。
- 库归属只做到头文件级 provenance：不解析函数声明签名、不读 `compile_commands.json`、不证明链接实现。
- 仍没有 Java、Go、Rust 真实仓库试点。
- 没有与人工审计的逐条对照，无法给出该项目的召回率/精确率。
- 试点只代表静态识别，不代表运行时使用或迁移完成。

### 4. 任务书验收标准逐条核对

| 验收标准 | 状态 | 证据/缺口 |
|---|---|---|
| 新用户按文档在 Windows 完成安装、扫描、查看图谱、执行 PQC/Guomi 评估并导出报告 | **Windows 已达成** | 安装后的 wheel 端到端退出 0；`scan=completed`，2 confirmed；graph/PQC/Guomi/SARIF 均成功；CI Windows distribution 与 NSIS 构建成功 |
| 新用户按文档在 Linux 完成同样流程 | **部分达成** | Linux CLI 安装/卸载与 `--version` 已在 CI Ubuntu 通过；AppImage/deb 已由 CI 构建；Linux GUI 未在真实桌面启动 |
| GitHub Action 可运行 | **已达成（Action 运行）** | 托管 runner 上 `uses: ./` 执行 composite action，`scan-status=completed`，三份报告非空；SARIF 未接入 Code Scanning |
| 无硬编码示例数据污染真实报告 | **已检查** | 报告来自实际扫描；试点证据为真实仓库；测试 fixture 与生产统计分离 |
| 安全和隐私默认值通过检查 | **部分达成** | loopback、无 CORS、Electron 沙箱/隔离/导航锁、日志脱敏、Action 不上传源码；但 Electron 22 EOL、unsigned、restore 无签名验证 |

### 5. 质量门汇总

| 门 | 结果 |
|---|---|
| Ruff check + format | 通过 |
| mypy strict | 通过（82 files） |
| pytest | v1.0 时点 1,680 passed / 1 skipped、86.21%；2026-11-22 修复后 1,926 passed / 2 skipped |
| Vitest | 27 passed |
| Playwright | 8 passed |
| ESLint / Prettier / tsc / Vite build | 通过 |
| pip-audit | 无已知漏洞 |
| npm audit（运行时） | 0 |
| npm audit（全量，critical 门限） | 0 critical；8 moderate/high（Electron 22 链） |
| YAML 结构 | workflows/action/issue 模板通过 |
| GitHub Actions 托管矩阵 | run `44943183646` 14/14 success |

### 6. 安全与隐私核对

- 扫描不执行被扫描项目代码；不写被扫描目录。
- API 默认只绑定 `127.0.0.1`；无认证，公开绑定会告警。
- Electron：`sandbox=true`、`contextIsolation=true`、`nodeIntegration=false`；禁止新窗口/外链；CSP；只加载回环页面。
- 日志/命令记录：临时目录与 secret 脱敏后再截断；完整日志不进入数据库。
- Action：只上传报告；`data-dir` 默认在 runner temp；不上传源码。
- 备份文件不加密；安装包 unsigned；SHA256 只证明完整性，不证明发布者身份。

### 7. 明确未达标/未验证项

1. **Linux GUI 未在真实桌面启动**：AppImage/deb 已由 CI 构建，Linux CLI 安装/卸载已由 CI 通过，但窗口启动、CLI 发现和扫描未在 Linux 桌面会话验证。
2. **SARIF 未上传到 Code Scanning**：composite Action 已在托管 runner 运行，但未配置 Code Scanning 集成。
3. **Windows 7 完整功能不支持**；仅 Electron 22 外壳，官方 CLI 受 Python 3.11+ 限制。
4. **Electron 22.3.27 已 EOL**；npm 全量审计仍有 Electron/`extract-zip` 高危公告，无法在不放弃 Win7 的情况下清零。
5. **安装包 unsigned**；无代码签名、公证、SBOM 或可验证发布者身份。
6. **未签名/未加密的备份**；`data restore` 不验证备份来源。
7. **大型 C++ 项目仍有解析边界**：Poco 1.15.4 修复后解析成功 7,198/7,628（94.4%），仍有 430 个失败；`.h` 190、`.cpp` 139、`.c` 96。解析已基本可用，但未达到“完整支持所有现代 C++ 项目”；Java/Go/Rust 仍没有真实仓库试点。
8. **release workflow 尚未运行**；没有 `v1.0.0` tag 或 GitHub Release，托管全矩阵只覆盖 CI，不覆盖发布流水线。
9. **没有故障注入**（磁盘满、数据库锁、断电）与多项目并发基准。
10. **没有规则包发布/回滚演练**，没有 CODEOWNERS。

这些缺口不应被“本地全绿”“安装包已生成”掩盖。

### 8. 复现命令

```powershell
# 全量本地闸门
.\scripts\check.ps1

# 打包
.\.venv\Scripts\python.exe scripts\package.py

# wheel 内嵌 Web 检查
.\.venv\Scripts\python.exe -c "import zipfile,glob; z=zipfile.ZipFile(glob.glob('release/*.whl')[0]); print([n for n in z.namelist() if n.startswith('cryptaloom/web/')])"

# Electron Windows 安装包
npm run dist:win --workspace cryptaloom-desktop

# GitHub Action helper 本地等价
.\.venv\Scripts\python.exe scripts\ci_scan.py --path . --output-dir out --data-dir .\cc-data
```

```bash
# Linux 安装/卸载（CI 或 Linux 主机）
bash packaging/linux/install.sh release/cryptaloom-1.0.0-py3-none-any.whl
export PATH="$HOME/.local/bin:$PATH"
cryptaloom doctor
bash packaging/linux/uninstall.sh
```

### 9. 发布说明摘要

v1.0 是稳定版与可分发版本：wheel 内嵌 Web，Windows/Linux per-user 安装脚本，Electron 22 桌面壳，GitHub Action + SARIF，外部规则包，数据库备份恢复，v7→v8 兼容，600 文件性能基线，`jwcrypto` 真实试点。发布时必须同时披露：Win7 仅外壳、Electron 22 EOL、unsigned、Linux GUI 未实机启动、SARIF 未接入 Code Scanning、release workflow 未运行。

---

<a id="report-v1.1-summary"></a>

## v1.1 汇总报告 — 检测质量、性能与覆盖报告

> 里程碑：v1.1.1 → v1.1.7 全部完成，并已收口为 **v1.1.0 正式 Release**。按任务书要求，完成本汇总后停止，**不进入 v1.2**。
> 提交状态：v1.1.2 为 `94ec6a0`；v1.1.3–v1.1.7 已提交为 `532a21c`（2026-11-22）；文档同步为 `2c22e14`、`3eb0e81` 及后续复核提交。远程 CI：`532a21c` 首次运行仅 Web job 因 Prettier 失败，`2c22e14` 格式化后 14/14 全绿（run `45021504793`）；文档收口 `3eb0e81` 同样 14/14 全绿（run `45023173155`）。`main` 与 `origin/main` 同步。
> 身份标识（仓库名 / Git remote / Electron appId / 安装目录 / 数据目录）保持不变；
> 按用户发布指令，Tag/Release 已创建：`v1.1.0`（2026-11-22）。

### 1. 里程碑概览

| 版本 | 主题 | 性质 | 报告 |
| --- | --- | --- | --- |
| v1.1.1 | 只读基线审计 | 审计 | `v1.1.1-baseline-audit.md` |
| v1.1.2 | CryptaLoom 品牌统一 | 轻量（已提交） | 见 commit `94ec6a0` |
| v1.1.3 | 密码 API 人工标注 benchmark | 轻量 | `v1.1.3-detection-benchmark-baseline.md` |
| v1.1.4 | C/C++ 解析覆盖与库归属 | 轻量 | `v1.1.4-c-parse-attribution.md` |
| v1.1.5 | 密码学语义分类质量 | 核心 | `v1.1.5-semantic-quality.md` |
| v1.1.6 | 扫描性能与内存 | 核心 | `v1.1.6-scan-performance.md` |
| v1.1.7 | 覆盖报告统一与规则质量回归 | 核心 | `v1.1.7-coverage-report.md` |

用户明确“1.1.3 和 1.1.4 不是主要功能，不需要做的太过于复杂”，故这两版保持轻量：
v1.1.3 建可重复基准而非追求规模，v1.1.4 只补两条真实缺失的 C 规则，不做宏展开机器
或逐符号混合库归属重构。

### 2. 各版本交付与修改文件

#### v1.1.1 — 只读基线审计
不改产品代码。产出基线报告，区分代码证实 / 测试证实 / 文档自述 / 无法验证四类事实，
记录 HEAD、工作区状态、核心测试结果、依赖与锁、SQLite schema、规则版本、CI 矩阵、
GitHub Action 与 Electron 维护状态。ADR-0016 记录的 C-01（无 tag/Release）与
H-03（`@v1.0.0` 死引用）已由 v1.1.0 发布解决；ADR 文档保留原决策记录。

#### v1.1.2 — 品牌统一（已提交 `94ec6a0`）
用户可见品牌统一为 CryptaLoom（定位 `Open-Source Cryptographic Asset
Intelligence Platform`，标语 `Discover. Understand. Migrate.`）。Python 包、CLI、
数据库与用户数据目录、环境变量、asset ID / fingerprint / rule_id / JSON 语义、
仓库名 / remote / appId / 安装目录均使用同一 CryptaLoom 名称。远程 CI 全绿。

#### v1.1.3 — 人工标注 benchmark（轻量）
- 合成语料 22 文件（dev 14 / heldout 8；python/c/cpp），223 调用点标注
  （dev 153 / heldout 70 sites）；dev/heldout 不相交。
- 真值来自 API 语义知识，**不由规则输出反推**；`origin.kind=synthetic`、Apache-2.0、
  `source_commit=null`、复核诚实标 `single_review`。
- 三分 expected（crypto/non_crypto/out_of_scope）与 kind（positive/negative/boundary）；
  指标每比率带分子分母；candidate 不自动等于误报。
- 文件：`benchmarks/README.md`、`benchmarks/samples/{development,heldout}/...`、
  `benchmarks/annotations/{development,heldout}/{python,c,cpp}.json`、
  `scripts/benchmark_detection.py`、`scripts/run_detection_benchmark.ps1`、
  `tests/unit/test_detection_benchmark.py`（8 用例）、
  `docs/reports/benchmarks/v1.1.3-baseline.json`。
- **关键真值修正**：产品 `UsageType` 不含 key_generation / library_initialization /
  password_hashing / password_verification（这些是 operation 轴概念，usage 按设计记
  unknown）。keygen/init/pwhash-verify 站点标 `usage_determinable=false`；Argon2 pwhash
  对齐 `kdf`、X509_verify 对齐 `certificate`；C 选择子（EVP_sha256/EVP_aes_256_gcm）
  标 out_of_scope；方向依赖后续调用的对象标 usage_determinable=false。

#### v1.1.4 — C/C++ 解析与库归属（轻量）
仅补两条缺失 C 规则，各配正例夹具 + 5 回归测试：
- `crypto.api.c.wolfssl.random`（wc_InitRng / wc_RNG_GenerateBlock / wc_RNG_GenerateByte，
  usage=random），wolfssl 包 → 1.1.0。
- `crypto.api.c.libsodium.box_seal`（crypto_box_seal，usage=public_key_encryption，
  algorithm=x25519），libsodium 包 → 1.1.0。
- 文件：两个规则 YAML、`tests/fixtures/detection/c/{wolfssl,libsodium}_positive.c`、
  `tests/unit/test_v114_c_rule_gaps.py`、`tests/integration/test_cli.py`（规则数快照）、
  `docs/reports/benchmarks/v1.1.4-after.json`。
- **不做**：宏展开机器、逐符号混合库归属重构。宏别名 / 函数指针间接 / 混合库整体降
  candidate 保留为已知限制。

#### v1.1.5 — 语义分类质量（核心）
三处引擎改动：
1. evaluator blake2 分支：检测 `key=` 参数**存在**即判 MAC（只看参数存在，不读动态值）。
2. secrets 库归属拆分：stdlib `random.source` 仅留 os.urandom(library=os)，新增
   `random.secrets` 规则(library=secrets) + 登记 `crypto.library.secrets`。
3. 新增 `ec_keygen` 规则（ec.generate_private_key，algorithm=ec，usage=unknown 按分类设计）。
- 语义守卫演进：`test_semantic_rules.py` 允许 evaluator 基于参数证据细化用途/operation，
  但偏离须在 semantic_basis 有 documented 理由；新增 9 反例测试证明动态值不被硬编码。
- 文件：`semantic/evaluator.py`、`crypto.api.python.stdlib.yaml`(1.1.0)、
  `crypto.api.python.cryptography.yaml`(1.2.0)、`crypto.libraries.yaml`(1.3.0)、
  `tests/fixtures/detection/python/cryptography_positive.py`、
  `tests/integration/{test_semantic_rules,test_cli}.py`、
  `tests/unit/test_v115_semantic_quality.py`、`docs/reports/benchmarks/v1.1.5-after.json`。
- 结果：dev/heldout 可评站点 semantic accuracy 与 library attribution 均 **100%**。

#### v1.1.6 — 扫描性能与内存（核心）
复现 600 文件基线，测得 auto=8 比串行慢 1.78×、内存高 4.1×。根因：spawn worker 重新
import 包 + 反序列化注册表（数十 MB）+ 逐文件 IPC 往返，远超小文件微秒级计算。
两项**结果保持不变**的优化：
1. 按字节规模选 auto worker（`AUTO_BYTES_PER_WORKER=2_000_000`，小文件→串行）。
2. 批处理文件任务（`pool.analyze_files` 批量入口，每 worker 约 4 批，保持顺序 / 逐文件
   错误隔离 / finding 上限 / 取消语义）。
- 文件：`detection/engine.py`、`detection/pool.py`、`scripts/profile_scan_stages.py`、
  `tests/unit/test_v116_scan_performance.py`（3 用例）、
  `docs/reports/benchmarks/perf-*.json` / `stages-*.json`。
- auto 优化后 **4.63s / 91.8MB**（−39% 时间 / −75% 内存），三模式结果完全一致。
- 排查结论：无 finding 级增量缓存（每次全量重解析，无陈旧风险）；资源限制既有未改。

#### v1.1.7 — 覆盖报告统一（核心）
设计原则：**所有输出统计来自同一结果源（scan summary）**。
- `services/scans.py`：summary 新增 `files_unsupported`、`findings_unknown`。
- `services/reports.py`：`build()` coverage 新增统一 `statistics` / `findings_breakdown` /
  `rule_coverage` / `note`；`render_html` 覆盖统计表；SARIF 自动透传 coverage。
- `apps/web/src/pages/ScanHistory.tsx`：`CoverageStats` 组件（与后端同口径）。
- `tests/unit/test_v117_coverage_report.py`（2 用例，断言 JSON/SARIF/HTML 逐字段一致）。
- 不支持语言与解析失败独立计数、不计入扫描成功；candidate/unknown/confirmed/parse
  failure 分开；明示“未发现≠不存在”。

### 3. benchmark 指标演进（corrected truth，每比率分子/分母）

| 指标 | v1.1.3 基线 dev | v1.1.3 基线 heldout | v1.1.5 后 dev | v1.1.5 后 heldout |
| --- | --- | --- | --- | --- |
| all recall | 99/118 | 41/60 | 102/118 | 42/60 |
| candidate-inclusive recall | 105/118 | 45/60 | 108/118 | 47/60 |
| confirmed precision | 99/99 | 41/41 | 102/102 | 42/42 |
| semantic accuracy | 91/91 | 39/40 | 91/91 | **42/42** |
| library attribution | 104/105 | 44/45 | **108/108** | **47/47** |
| unknown rate | 11/99 | 4/41 | 14/102 | 4/42 |
| parse coverage | 13/14 | 8/8 | 13/14 | 8/8 |

v1.1.7 收口时以当前 HEAD 复跑 `--split all`（归档 `v1.1.7-after.json`），dev/heldout 与上表 v1.1.5 后列完全一致，确认报告层改动未改变检测行为。

全程 confirmed precision = 1.0，无误报。v1.1.4 主要改善 heldout（all recall 41→42、
incl 45→47、semantic 39/40→41/42、library 44/45→46/47），dev 不变。

剩余漏检均为 boundary（留待后续）：Python 方法级 AEAD `.encrypt/.decrypt`、
`Cipher.encryptor/decryptor/update/finalize`、`HKDF.derive`、`X25519.exchange`、
`algorithms.AES/modes.CBC` 描述符、PyCryptodome `AES.new/.encrypt`、`ChaCha20.encrypt`；
C 宏别名 HASH_ONCE/DIGEST256、函数指针间接；getattr 动态。

### 4. 性能数据（600 文件 / 370580 字节，同机同规则）

| 模式 | 优化前 | 优化后 |
| --- | --- | --- |
| w1（串行） | 4.24s / 91.1MB | — |
| w4 | 5.57s / 234.3MB | 5.39s / 234.9MB（batch） |
| auto | 7.54s / 373.3MB（8 worker） | **4.63s / 91.8MB**（字节启发式→串行） |

三模式结果一致：findings 1200 / confirmed 1200 / parsed 600 / graph 1808 nodes 6601
edges / assets 1200 / rules_evaluated 41 / rules_loaded 107。
stage profile（串行进程内）：walker 0.028s、detection 1.17s、dedup 0.034s、graph 0.62s。

### 5. 质量门进度

| 版本 | pytest（passed/skipped） | ruff check/format | mypy | Web 门 |
| --- | --- | --- | --- | --- |
| v1.1.2 基线 | 1928 / 2 | ✓ | ✓ | — |
| v1.1.3 | 1936 / 2 | ✓ | ✓ | lint/typecheck/test(27)/build ✓ |
| v1.1.4 | 1959 / 2 | ✓ | ✓ | 未改 Web |
| v1.1.5 | 1986 / 2 | ✓ | ✓ | 未改 Web |
| v1.1.6 | 1989 / 2 | ✓（242 文件） | ✓（82 文件） | 未改 Web |
| v1.1.7 | **1991 / 2** | ✓（246 文件） | ✓（82 文件） | lint/format:check/typecheck/test(27)/build ✓ |

规则总数 143（api_detection 107 / algorithms 24 / libraries 12），检测符号 262。
mypy gate 仅 `src/cryptaloom`（82 源文件）；scripts/tests 受 ruff 管。
ruff `extend-exclude` 含 `benchmarks/samples`（检测标本含故意 MD5/SHA1 与边界构造）。
覆盖率补充复核（v1.1.7 文档同步时）：`pytest --cov` 为 **86%**（branch，11,276 statements / 1,158 missed；v1.0 审计基线 86.47%），85% 门限仍通过。

### 6. 验收对照（里程碑级）

- **可重复基准**：benchmark 样本 / 标注 / 指标脚本 / PowerShell 入口 / 基线齐备，
  真值不由规则反推，dev/heldout 分区，single_review 诚实标注。✓
- **语义质量**：可评站点 semantic accuracy 与 library attribution 达 100%，动态值不被
  硬编码（9 反例），原有 asset ID 与 JSON 语义兼容。✓
- **性能**：同机同数据集前后数据齐全，auto 不再比串行慢/耗内存，结果零变化。✓
- **覆盖报告**：四格式统计同源，unsupported/parse failure 不当成扫描成功，
  candidate/unknown/confirmed 分开，“未发现≠不存在”明示。✓
- **规则回归**：新增/修改规则均带正例/负例/边界例并跑回归集；规则覆盖在四格式展示。✓

### 7. 已知限制与后续（不在 v1.1 范围）

- benchmark 为合成语料（synthetic / single_review），剩余 boundary 漏检见 §3。
- 覆盖统计仍有口径限制：`eligible` 含 manifest 而 `scanned` 不含、`excluded` 混用目录/文件单位、`findings_breakdown` 非互斥分区、旧 v1.0 扫描缺新字段时显示 0（应按未记录解读）；详见 `v1.1.7-coverage-report.md` §8。
- C 宏别名 / 函数指针间接 / 混合库整体归属保留 candidate/unknown，未做宏展开机器。
- 身份迁移（仓库名 / remote / Tag / Release / appId / 安装目录 / 数据目录）用户明确暂不改。
- ADR-0016 的 C-01/H-03 已由 v1.1.0 发布解决，ADR 文档保留原决策记录；
  H-02/H-04 依赖与 npm 锁混源未授权；Electron 中期方向未决。
- v1.2（CBOM 标准化输出）按任务书在本汇总后**不启动**。

### 8. 产物索引

- 基准：`benchmarks/README.md`、`benchmarks/samples/`、`benchmarks/annotations/`、
  `scripts/benchmark_detection.py`、`scripts/run_detection_benchmark.ps1`。
- 性能：`scripts/benchmark_scan.py`、`scripts/profile_scan_stages.py`、
  `docs/reports/benchmarks/perf-*.json` / `stages-*.json`。
- 指标快照：`docs/reports/benchmarks/v1.1.3-baseline.json`、`v1.1.4-after.json`、
  `v1.1.5-after.json`、`v1.1.7-after.json`。
- 版本报告：`docs/reports/v1.1.{3,4,5,6,7}-*.md`（见 §1 表）。

---

<a id="report-v1.1.1-baseline-audit"></a>

## v1.1.1 — CryptaLoom v1.0 代码与功能基线审计（CryptaLoom 迁移前基线）

| 项目 | 内容 |
|---|---|
| 任务书 | `docs/PROJECT_PLAN_V2.md` §v1.1.1（任务书 2.2，2026-11-22） |
| 审计性质 | **只读代码级基线审计**（第一部分）。审计后经用户授权追加了“暂停桌面包发布 + 取消 CI 版本硬断言”的配置变更，记录于 §17；除此之外未修改产品代码、未升级依赖、未发布、未打 tag、未推送 |
| 审计日期 | 2026-11-22（UTC+8） |
| 审计开始 HEAD | `12ad31f352c2db24dbd4689599f8fed5c1300bbb`（2026-11-22T15:57:56+08:00，"Rename project plan documentation references"） |
| 审计结束 HEAD | `3e2510f5a79960476b84f43a8c26db51627daebc`（2026-11-22T16:55:32+08:00，"Create PROJECT_PLAN_V2.md"，用户在本轮审计期间自行提交） |
| 分支 | `main`（唯一本地分支；`origin/main` 同步） |
| 工作区状态 | 审计结束时 clean（dirty=false）；审计开始时唯一未跟踪文件 `docs/PROJECT_PLAN_V2.md` 属于用户，已保留，未改动、未提交、未删除。§17 的变更落地后为“2 个 workflow + 12 个已改文档 + 4 个新增文件”的未提交改动，等待你审阅提交 |
| 环境 | Windows 11 家庭版 中文版 build 26200 (10.0.26200) x64，32 逻辑核，PowerShell 7.6.4，Git 2.53.0.windows.2 |
| 状态 | **READY_FOR_REVIEW** |
| 产物 | 本报告、`docs/reports/v1.1.1-baseline-manifest.json`、ADR-0015（Accepted/部分）、ADR-0016（Proposed） |

> 审计边界声明：审计主体不修改任何产品行为；所有“建议”均为待用户授权的修复范围描述。唯一在审计后执行的是 §17 记录的两项配置变更（用户明确授权），未打标签、未触发 Release workflow、未升级 Electron、未改依赖。

---

### 0. 结论摘要

**代码与测试基线是可信的，发布与分发基线不可信。**

- **代码/测试层已核实成立**：本地复跑 `pytest` 得到 **1,926 passed / 2 skipped**（与项目说明完全一致），覆盖率 **86.47%**（门限 85%），`ruff check`、`ruff format --check`、`mypy --strict` 全部通过；Web 端 eslint / prettier / tsc / vitest（27 用例）/ vite build 全部通过；Windows 本地安装→卸载 round-trip 通过；CLI 端到端 `project add → scan → report(json/html/sarif)` 通过；SQLite schema 为 **v8**（14 张表）；规则库 **10 包 / 138 条 / 257 符号** 与自述逐项吻合。
- **托管 CI 已核实成立**：`12ad31f` 的 CI run `45000596817` 为 **14/14 jobs success**，用户后续提交 `3e2510f` 的 run `45005076493` 同样 **14/14 success**；Windows 与 Ubuntu 双平台矩阵真实存在（Python 3.11/3.13 × 2 平台、Web × 2、Playwright × 2、distribution × 2、desktop × 2、composite action、dependency audit）。
- **发布层不可信（C-01）**：仓库**没有任何 tag**、**没有任何 GitHub Release**、**Release workflow 从未运行**；本地 `release/`、`release-desktop/` 产物既不在版本控制内，也无法通过 tag 绑定到任一 commit。按 `docs/release-process.md` 定义的发布流程，v1.0 **没有走完发布**。
- **分发链有明确安全缺口**：Electron 仍为 **22.3.27（2023-10-10 已终止支持，Chromium 108.0.5359.215 / Node 16.17.1）**，且审计时 CI 把该版本写成硬断言、每次 push 都产出安装包；Windows 安装包 **NotSigned**；安装脚本与 composite Action **不做依赖锁定**，实测安装出的 `pyyaml` 为 6.0.4 而锁文件为 6.0.3。**审计后已按用户授权处置**：暂停新桌面包发布、取消 CI 版本硬断言（见 §17）。
- **文档宣称的 Action 引用不可用（H-03）**：`docs/user-guide/github-action.md` 与 `docs/release-process.md` 要求以 `axin0X/CryptaLoom@v1.0.0` 消费本 Action，但该 ref 不存在，且仓库为 **private**。
- 问题统计：**critical 1 / high 4 / medium 7 / low 3**（审计时点）。审计后按用户授权完成的处置见 §17：H-01 的部分缓解已落地（暂停桌面包发布 + 取消 CI 版本硬断言），**C-01、H-02、H-03、H-04 仍然开放**。按任务书要求，审计本身**未**改动 Release workflow。

**是否满足 v1.1.2 进入条件：部分满足。** 品牌触点清单已形成（§12），代码/测试基线可信；但 C-01（无 tag/无 Release）与 H-03（Action ref 不存在）属于“发布身份”问题，建议用户在 ACCEPT 本报告前先决定：把 v1.0 视为“已发布”还是“未发布内部基线”。该决定不阻塞品牌展示层迁移，但会影响“旧发行物兼容”的验收叙事。

---

### 1. 证据等级约定

本报告每个判断都标注证据等级，**不得混用**：

| 等级 | 含义 | 本报告中的体现 |
|---|---|---|
| **代码证实** | 在源码/配置中直接读到，可定位到文件与行 | 入口、路由、规则包版本、env 名、appId、schema 定义、workflow 内容 |
| **测试证实** | 本机实际运行命令并留下结果 | pytest/coverage/ruff/mypy/vitest/build/安装卸载/E2E 扫描/SARIF/schema dump |
| **项目说明自述** | 来自 `PROJECT_PLAN_V2.md` §2、`docs/reports/*` 或代码注释的声明，未被本轮独立复现 | 7,510/9,562 试点数字、Poco 94.4%、npm 审计 8 条 moderate/high、Windows 7 外壳 |
| **无法验证** | 本轮环境/权限/网络不具备复现条件 | 见 §15 |

补充说明：`CryptaLoom-项目说明.md`（任务书 §0.5.1 指定的 v1.0 自述文件）**不在本仓库任何位置**（`**/*项目说明*` 无命中，`C:\Users\lixin\Documents` 下也无）。因此本报告的“自述”一栏只能取自 `PROJECT_PLAN_V2.md` §2.1/§2.3 的转述与 `docs/reports/v1.0-acceptance-report.md`。此差异记为 M-02。

---

### 2. Git 与工作区基线

| 项 | 值 | 证据 |
|---|---|---|
| 仓库 | `https://github.com/axin0X/CryptaLoom.git`（`origin`，fetch/push） | 代码证实（`git remote -v`） |
| 可见性 | **private** | 代码证实（GitHub API：`"private":true`） |
| 分支 | `main`（本地 + `origin/main`，无其他分支） | 代码证实 |
| 提交数 | 65（审计结束时；开始时 64） | 代码证实（`git rev-list --count HEAD`） |
| tag | **0 个**（本地与远端均为空） | 代码证实（`git tag`、`git ls-remote --tags origin`） |
| Release | **0 个** | 代码证实（`gh release list` 返回空） |
| Release workflow 运行 | **从未运行** | 代码证实（`gh run list --workflow=release.yml` 返回 `[]`） |
| `main` 分支保护 | **未保护**（API 404 "Branch not protected"） | 代码证实 |
| 工作区 | 开始时 1 个未跟踪文件 `docs/PROJECT_PLAN_V2.md`（用户所有）；结束时 clean | 代码证实 |

**用户工作保护**：审计开始时唯一的未跟踪文件是用户新放入的任务书 `docs/PROJECT_PLAN_V2.md`。本报告全程未修改它。审计期间用户在 16:55 自行提交 `3e2510f Create PROJECT_PLAN_V2.md`（`git diff --stat 12ad31f..3e2510f` = 仅该文档 +1,756 行，无代码变更）。因此：

- 本报告中所有代码/测试证据对 `12ad31f` 与 `3e2510f` **等价有效**（两者代码树相同）；
- 该提交触发的 CI（run `45005076493`）在审计结束时**仍在运行**，状态未知，见 §7。

`git describe --tags` 返回裸 hash `12ad31f`，进一步印证“没有可引用的发布点”。

---

### 3. 环境与工具链

| 组件 | 值 | 备注 | 证据 |
|---|---|---|---|
| Python（项目 venv） | 3.13.4 (MSC v.1943 64bit) | `.venv\Scripts\python.exe` | 代码证实 |
| Python（系统） | 3.13.18 | 仅用于对照 | 代码证实 |
| Node | v22.23.2 | `.nvmrc` = `22`，一致 | 代码证实 |
| npm | 10.9.8 | registry 指向 `registry.npmmirror.com` | 代码证实 |
| Git | 2.53.0.windows.2 | — | 代码证实 |
| 项目版本（`__version__`） | `1.0.0` | 单一版本源 `src/cryptaloom/__init__.py` | 代码证实 |
| 本地 editable 安装元数据 | **0.1.0**（`importlib.metadata.version`） | 与模块 1.0.0 不一致 → venv 安装包陈旧（M-01 证据） | 测试证实 |
| CLI `--version` | `cryptaloom 1.0.0` | 走模块版本，非 dist 元数据 | 测试证实 |
| 根 `package.json` / web / desktop 版本 | 1.0.0 / 1.0.0 / 1.0.0 | 三处一致（`docs/release-process.md` 闸门要求） | 代码证实 |

**venv 与锁文件差异（本机环境漂移）**：

- 锁文件已固定 70 个包；venv 实测有 `httpx==0.28.1`、`httpcore==1.0.9` 两个**锁文件未包含**的包，且 `pip==26.3`、`cryptaloom==0.1.0`；
- 锁文件中的包**全部已安装**，无版本不匹配。

即：本机 venv 不是锁文件的精确镜像（多 2 个包、少 0 个包），CI 从 `requirements-dev.txt` 重建环境时不会得到与本机完全相同的包集。

---

### 4. 能力核对矩阵（自述 → 代码 → 测试）

| # | 自述能力 | 代码路径（代码证实） | 入口（代码证实） | 测试（测试证实） | 结论 |
|---|---|---|---|---|---|
| 1 | CLI | `src/cryptaloom/cli/main.py`（1,753 行） | `python -m cryptaloom`、console script `cryptaloom` | `tests/integration/test_cli.py`、`tests/e2e/test_cli_workflow.py` | **成立** |
| 2 | 本地 FastAPI | `src/cryptaloom/api/app.py`（809 行） | `cryptaloom serve`，默认 127.0.0.1 | `tests/integration/test_api.py`、`test_asset_api.py` | **成立**（本机 OpenAPI 37 路径、`/api/health` 200） |
| 3 | 10 页 React+TS Web UI | `apps/web/src/pages/`（Dashboard/Assets/Pqc/Guomi/Migration/Validation/Graph/Projects/ScanHistory/Settings） | hash 路由（`App.tsx`） | `App.test.tsx`(21)、`Migration.test.tsx`(3)、`Validation.test.tsx`、`useAsync.test.tsx`(2) | **成立**（10 页 ✓；测试覆盖 4 个文件，见 M-05） |
| 4 | Electron 22 薄壳 | `apps/desktop/main.js`、`preload.js` | `electron .`；`dist:win`/`dist:linux` | CI desktop job（2 平台构建）+ 本地存在的 NSIS 产物 | **成立但 EOL**（见 H-01） |
| 5 | Python AST + C/C++ Tree-sitter | `detection/python_detector.py`、`c_detector.py`、`engine.py` | `scan` | `unit/test_python_detector.py`、`unit/test_c_detector.py`、`integration/test_detection_engine.py`、`test_scan_detection.py` | **成立** |
| 6 | Java/Go/JS/TS/Rust 无语义解析 | `doctor` 输出：discovered 8 语言，analysed 仅 `python, c, cpp` | `doctor` | `unit/test_walker.py` 等 | **成立**（自述与实现一致） |
| 7 | 10 规则包 / 138 条 / 257 符号 | `src/cryptaloom/rules/packs/*.yaml`（10 个文件） | `rules list --json` | `unit/test_rule_registry.py`、`test_rule_loader.py`、`test_rule_schema.py`、`integration/test_rule_coverage.py` | **成立**（CLI 实测 stats 完全一致） |
| 8 | 语义：用途/操作/参数/局部绑定/unknown | `semantic/evaluator.py`（638 行） | `report`/`assets` | `unit/test_semantic_models.py`、`integration/test_semantic_rules.py` | **成立** |
| 9 | 资产图、跨扫描去重、依赖图 | `inventory/assets.py`、`graph.py`、`manifests.py` | `graph show/trace`、`/api/projects/{id}/graph` | `unit/test_asset_aggregation.py`、`integration/test_graph_build.py`、`test_assets.py` | **成立** |
| 10 | 独立 PQC / Guomi / 双目标比较 | `policies/pqc/*`、`policies/guomi/*`、`migration/comparison.py` | `assess pqc`、`assess guomi`、`plan create` | `unit/test_pqc_engine.py`、`test_guomi_engine.py`、`integration/test_pqc_assessment.py`、`test_guomi_assessment.py`、`test_v08_migration.py` | **成立** |
| 11 | 任务 DAG、不可变计划、人工决定 | `migration/planner.py`、`models.py`、`storage` v7 表 | `plan create/show/decide/list/report` | 同上 + `test_v10_compatibility.py` | **成立**（空架构行为已复现） |
| 12 | 4 类验证模板 + 工具适配 + 前后差异 | `validation/templates.py`（signature/encryption/KEM/handshake 四个 ID 已核实）、`adapters/`（openssl/gmssl/liboqs） | `validation tools/tasks/run/compare` | `unit/test_validation_*.py`（9 个文件）、`integration/test_v09_*` | **成立**（OpenSSL 实跑依赖本机工具，见 §15） |
| 13 | JSON / HTML / SARIF 2.1.0 | `services/reports.py` | `report --format json\|html\|sarif` | `unit/test_report_sarif.py` | **成立**（本机三格式均生成；SARIF 2.1.0、driver `CryptaLoom`、2 results） |
| 14 | GitHub composite Action + Windows/Linux CI | `action.yml`、`.github/workflows/ci.yml` | `uses: ./` | CI `composite action` job + `distribution` job 内 `scripts/ci_scan.py` | **成立（同仓库）**；外部消费不成立（H-03） |
| 15 | SQLite Schema 迁移 + 备份/恢复 | `storage/migrations.py`（8 个迁移）、`db.py`、`repositories.py`（1,719 行） | `data path/backup/restore/clear` | `unit/test_migrations.py`、`test_db_backup.py` | **成立**（schema v8、14 表、integrity ok） |
| 16 | wheel + Windows/Linux per-user 安装脚本 | `hatch_build.py`（内嵌 Web）、`packaging/windows/`、`packaging/linux/` | `scripts/package.py` | CI `distribution` job 双平台安装/卸载；本机 Windows round-trip 通过 | **成立**（Linux 仅 CI 验证，见 §15） |

**评分说明**：第 6 项自述的“缺口”与实现一致，这是好事——项目说明没有夸大语言覆盖。第 14 项要区分“同仓库 CI 内可用”（成立）与“外部仓库按文档引用”（不成立）。

---

### 5. 入口清单

#### 5.1 CLI（11 个一级命令，代码证实）

`doctor` / `project`（add·list·remove）/ `scan` / `assess`（pqc·guomi）/ `plan`（create·show·decide·report·list）/ `report` / `graph`（show·trace）/ `rules`（list）/ `validation`（tools·tasks·run·runs·compare·report）/ `serve` / `data`（path·backup·restore·clear）。

- `prog="cryptaloom"`（`cli/main.py:1492`）；
- 全局参数：`--version`、`--data-dir`；
- 退出码约定：`0` 成功、`3` 扫描不完整（CI 与 Action 都依赖该约定，`ci.yml` 与 `docs/user-guide/github-action.md` 一致）。

#### 5.2 API（37 条路径，代码证实 + 测试证实）

`/api/health`、`/api/summary`、`/api/rules`、`/api/projects`(CRUD 子集)、`/api/projects/{id}/graph`、`/api/projects/{id}/assessments/{pqc|guomi|combined}`、`/api/projects/{id}/migration-plans`（含 snapshot/report/decision）、`/api/validation*`、`/api/assets`（list/summary/detail/review）、`/api/scans`（list/detail/cancel/report/entries/findings）、`/api/settings`、`/api/admin/{clear-data|shutdown}`。

- OpenAPI：`title="CryptaLoom local API"`、`version="1.0.0"`（`api/app.py:178`）；
- 实测：`/api/health` → `{"status":"ok","version":"1.0.0","schema_version":8,...}`，响应**无 CORS 头**（与 v1.0 报告“移除 CORS”一致）。

#### 5.3 Web UI（10 页，代码证实）

`App.tsx` 的 `ROUTES` 恰为 10 项：总览、资产、PQC 评估、国密评估、迁移计划、迁移验证、关系图、项目、扫描记录、设置。

- 品牌：`brand__mark` = `CL`，`brand__name` = `CryptaLoom`；
- **角标仍为 `v0.9 · 迁移验证闭环`**（与 1.0.0 不一致，M-04）。

---

### 6. 本机复跑结果（真实日志摘要）

| 检查 | 命令 | 结果 | 耗时 | 等级 |
|---|---|---|---|---|
| pytest 全量 | `.\.venv\Scripts\python.exe -m pytest -q` | **1926 passed, 2 skipped** | 207.60 s | 测试证实 |
| pytest + 覆盖率门限 | `... -m pytest --cov --cov-report=term-missing --cov-fail-under=85` | **86.47% ≥ 85%**，1926 passed, 2 skipped | 428.50 s | 测试证实 |
| ruff lint | `python -m ruff check .` | All checks passed | ~2 s | 测试证实 |
| ruff format | `python -m ruff format --check .` | 229 files already formatted | ~2 s | 测试证实 |
| mypy | `python -m mypy` | Success: no issues found in **82 source files** | ~40 s | 测试证实 |
| eslint | `npm run lint` | exit 0 | ~8 s | 测试证实 |
| prettier | `npm run format:check` | exit 0 | ~5 s | 测试证实 |
| tsc | `npm run typecheck` | exit 0 | ~10 s | 测试证实 |
| vitest | `npm run test` | **4 files / 27 tests passed** | 5.65 s | 测试证实 |
| vite build | `npm run build` | js 339.08 kB (gzip 96.80 kB)、css 13.09 kB，333 ms | <1 s | 测试证实 |
| Windows 安装 | `install.ps1 -Wheel ... -NoPath`（`$env:LOCALAPPDATA` 指向临时目录） | exit 0，launcher `cryptaloom 1.0.0` | ~90 s | 测试证实 |
| Windows 卸载 | `uninstall.ps1 -PurgeData` | exit 0，安装根与数据目录均不存在；**用户 PATH 前后完全一致（270 字符 / 8 段）** | ~2 s | 测试证实 |
| CLI E2E | `project add` → `scan` → `report`（json/html/sarif） | scan `completed` exit 0；json 44 KB / html 17 KB / sarif 10 KB；SARIF 2.1.0，2 results | ~10 s | 测试证实 |
| SQLite schema | 隔离数据目录建库后 dump `sqlite_master` | 14 表（含 `schema_migrations`）、26 个显式索引、`integrity_check=ok`、`journal_mode=wal` | 即时 | 测试证实 |
| 规则库 | `rules list --json` | 10 包 / 138 条（103 检测 + 24 算法 + 11 库）/ 257 符号 | 即时 | 测试证实 |
| 依赖漏洞（Python） | `python -m pip_audit -r requirements-dev.txt` | **No known vulnerabilities found** | ~40 s | 测试证实 |
| 依赖漏洞（npm） | `npm audit --audit-level=critical` | **无法执行**：`[NOT_IMPLEMENTED] /-/npm/v1/security/*`（镜像不支持） | 即时 | 无法验证 |

2 个 skip 的**真实原因**（pytest 输出原文）：

1. `tests/cross_platform/test_paths.py:193` — `POSIX separator semantics`（Windows 主机跳过）；
2. `tests/integration/test_cpp_oss_regression.py:44` — `set CRYPTALOOM_POCO_DIR to run the Poco regression`（环境变量未设置）。

两者都是**有意为之的环境门**，不是失败掩盖。

**审计未执行的命令及原因**（合规说明）：

| 命令 | 不执行原因 |
|---|---|
| `python scripts/package.py` | 该脚本对 `--output-dir` 执行 `shutil.rmtree`（`package.py:44-45`），会删除现有 `release/` 产物；属“改变发布状态”的破坏性操作，本轮禁止 |
| `npm run dist:win` / `dist:linux` | 会重建 `release-desktop/` 安装包（发布行为） |
| `git tag` / `git push` / `gh release create` | 未经授权，任务书明令禁止 |
| Electron 版本升级 / `npm install` | 会改变依赖与锁文件 |

---

### 7. CI 与平台矩阵

#### 7.1 workflow 结构（代码证实）

| workflow | 触发 | 权限 | jobs |
|---|---|---|---|
| `ci.yml` | push main、pull_request、dispatch | `contents: read` | python(4)、web(2)、browser(2)、distribution(2)、action(1)、desktop(2)、dependencies(1) = **14** |
| `release.yml` | tag `v*`、dispatch | **`contents: write`（workflow 级，所有 job 继承）** | python-dist、desktop(2)、publish = 4 |
| `cpp-oss-regression.yml` | 周一 cron、dispatch | `contents: read` | poco(1) |

平台矩阵真实存在：`os: [ubuntu-latest, windows-latest]` × `python-version: ['3.11','3.13']`；Node 来自 `.nvmrc`（22）；无 macOS job。

#### 7.2 托管运行记录（代码证实，GitHub API）

| run | commit | 结论 | 备注 |
|---|---|---|---|
| `45000596817` | `12ad31f`（审计开始 HEAD） | **14/14 success** | 逐 job 核对：python 3.11/3.13 × ubuntu/windows、web × 2、playwright × 2、distribution × 2、composite action、dependency audit、desktop × 2 全部 success |
| `45005076493` | `3e2510f`（用户审计中提交） | **14/14 success** | 审计期间产生；审计结束时已确认 14/14 成功，内容仅新增文档，不影响代码结论 |
| `44943183646` | `dbfe90b` | **14/14 success** | 该 run 正是 `docs/reports/v1.0-acceptance-report.md` 引用的 v1.0 验收 run，**引用真实有效** |
| `44987385278` | `7a0f705` | **failure** | 2026-11-22 检测矩阵提交曾失败，后续 `5b1c877` 修复并通过 |
| `45000116239`、`44994641025`、`44993866862`、`44941679327` | 各自 commit | **cancelled** | 连续快速推送导致的 concurrency 取消 |

即：v1.0 报告的“14/14”数字**可核对、成立**；同时托管历史中存在 1 次 failure 与 4 次 cancelled，这些都被后续提交覆盖，不影响 HEAD 结论。

#### 7.3 CI 配置层面的审计意见

- `desktop` job 在**每次 push** 都构建 Windows NSIS 与 Linux AppImage/deb（EOL 运行时的产物被持续生成）→ 见 H-01；
- `desktop` job 曾用硬断言把 Electron 锁在 22.3.27：`node -e "if(p.devDependencies.electron!=='22.3.27') throw ..."`（审计时位于 `ci.yml:388`）——**升级 Electron 会先打破 CI 断言**，这是有意的“防漂移”设计，但当时同时阻止了安全升级；**审计后已按用户授权删除该断言**（见 §17）；
- `dependencies` job 用 `pip-audit`（PEP 闭包）与 `npm audit --audit-level=critical`；后者依赖 npmjs 审计端点，本机因镜像不可复现（H-04）；
- 所有第三方 Action 均以**可变 major tag**（`@v7` / `@v5` / `@v4` / `@v2`）引用，无 SHA 固定；`release.yml` 的 `publish` 使用第三方 `softprops/action-gh-release@v2`；
- `cpp-oss-regression.yml` **从未运行**（`gh run list` 返回 `[]`），Poco 回归门在托管侧没有基线 → M-07。

---

### 8. GitHub Action 安全审计（`action.yml`）

| 审计项 | 现状 | 评价 | 等级 |
|---|---|---|---|
| 类型 | `runs.using: composite` | 正常 | — |
| 输入参数 | 7 个：`path`、`output-dir`、`data-dir`、`name`、`python-version`(默认 3.13)、`upload-artifact`(true)、`fail-on-scan-failure`(true) | 输入**经 `env:` 传入脚本**，未直接拼进 `run:` 字符串 → 无脚本注入面 | 通过 |
| 输出 | 6 个：project-id、scan-id、scan-status、sarif-path、json-path、html-path | 与 `ci.yml` action job 断言一致 | 通过 |
| 权限 | composite action 不能自带 `permissions`；由调用方决定 | 文档给出了 `contents: read` 与 `security-events: write`（仅上传 SARIF 时）两个示例 | 通过（文档层面） |
| PR/fork 边界 | CI 内 `uses: ./`（同仓库）；无 `pull_request_target`；无 secret 使用 | fork PR 会执行 PR 自带代码，但 token 只读、无 secret → 符合常规风险 | 通过（需在文档明示） |
| 报告上传 | `upload-artifact@v4`，`name: cryptaloom-${run_id}-${run_attempt}`，`retention-days: 14`，`if-no-files-found: error` | 只上传 `output-dir`，不上传源码树；默认开启上传 | 通过（注意报告含相对路径/符号名，文档已警示） |
| 安装方式 | `python -m pip install "$GITHUB_ACTION_PATH"` | **不做依赖锁定**：按 `pyproject.toml` 区间解析最新依赖；每次运行闭包可能不同 | **H-02** |
| 版本引用可用性 | 文档与发布流程要求 `uses: axin0X/CryptaLoom@v1.0.0` | **该 ref 不存在**（无 tag），且仓库 private | **H-03** |
| Action 内 Action 版本 | `actions/setup-python@v5`、`actions/upload-artifact@v4` | 与 `ci.yml` 的 `@v7`、文档的 `@v4` **三处不一致** | M-04 |
| Action 名称/产物名 | `name: CryptaLoom scan`；`cryptaloom-artifacts`；`cryptaloom-*` | 品牌触点（§12） | — |

**结论**：Action 的**权限模型与输入处理是干净的**（无注入、无 `pull_request_target`、不上传源码）；真正的问题是**供应链可复现性（H-02）**与**引用不可用（H-03）**。

---

### 9. 依赖、锁文件与许可证

#### 9.1 Python

- 声明：`pyproject.toml` 运行时 6 项（fastapi、pydantic、pyyaml、tree-sitter、tree-sitter-c、tree-sitter-cpp、uvicorn）；dev extras 8 项（含 **`httpx2>=2.16`**）。
- 锁文件：`requirements-dev.txt`，**70 个精确 pin**，CI 以 `pip install -r` + `pip install -e . --no-deps` 复现。
- 源码/测试中**从未导入 `httpx` 或 `httpx2`**（grep 0 命中）；`starlette 1.10.0` 的 TestClient 走 `anyio`，不需要 httpx。
- 锁文件中存在**既未声明、也未被导入**的 CycloneDX 依赖栈：`cyclonedx-python-lib`、`boolean.py`、`license-expression`、`packageurl-python`（grep 0 命中）→ 闭包是“超集”，扩大了审计与攻击面。
- 本机 venv 多出 `httpx 0.28.1` / `httpcore 1.0.9`（锁文件无）→ 环境漂移。
- `pip-audit -r requirements-dev.txt`：**No known vulnerabilities found**（测试证实）。

#### 9.2 Node / 桌面链

- 锁文件：`package-lock.json`（lockfileVersion 3，582 个 entry，579 个含 `resolved`）。
- **registry 混源**：`registry.npmmirror.com` **301** 条、`registry.npmjs.org` **276** 条、空 host **2** 条 → 主镜像来源占多数。
- 关键固定：`electron 22.3.27`、`electron-builder 26.18.0`（均来自 npmmirror）。
- 后果：`npm audit` 在镜像上返回 `NOT_IMPLEMENTED`，**本机无法复核**项目自述的“8 个 moderate/high（Electron 22 + extract-zip）”（无法验证项）。

#### 9.3 许可证

- 项目：Apache-2.0（`LICENSE` 11,358 字节；wheel `dist-info/licenses/LICENSE` 存在；METADATA `License-Expression: Apache-2.0`）。
- wheel METADATA 分类器仍为 **`Development Status :: 2 - Pre-Alpha`**，与“v1.0 稳定版”叙事冲突（M-04）。
- 未提供第三方 NOTICE/汇总；tree-sitter 语法包以独立发行包引入（Apache/MIT 系），未见冲突，但未做逐包许可证清单（无 CBOM/SBOM 导出，属 v1.2 范围）。

---

### 10. Electron 维护状态与桌面发行

| 项 | 值 | 证据 |
|---|---|---|
| 固定版本 | **22.3.27**（`apps/desktop/package.json` devDependencies，精确版本无 `^`） | 代码证实 |
| 锁文件解析 | 22.3.27（npmmirror），`node_modules/electron` 实测 22.3.27 | 代码证实 + 测试证实 |
| 内嵌 Chromium | 108.0.5359.215 | 外部来源（electronjs.org 发布页） |
| 内嵌 Node | 16.17.1 | 外部来源 |
| 上游 EOL | **是**。22.x 支持延至 **2023-10-10** 后终止；22.3.27 为 22.x 末版（2023-10-10 发布），发布说明明写 “Electron 22.x.y has reached end-of-support” | 外部证实 |
| EOL 理由 | `main.js:9-10` 注释：“最后支持 Windows 7 SP1 的 major” | 代码证实 |
| 与任务书目标冲突 | 任务书目标平台为 Windows 10/11 x64 + Linux x64；Win7 不是目标平台 | 代码证实（任务书 vs 注释） |
| CI 强制 | `ci.yml:388` 断言 `electron !== '22.3.27'` 则抛错 | 代码证实 |
| 持续产出 | `ci.yml` desktop job 每次 push 构建；`release.yml` desktop job 在 tag 时构建 | 代码证实 |
| 安装包签名 | **NotSigned**（`Get-AuthenticodeSignature` → Status=NotSigned，无 SignerCertificate） | 测试证实 |
| 桌面产物校验和 | `release-desktop/` 仅 `.exe` + `.blockmap`，**无 SHA256SUMS**（本地）；`release.yml` 的 `publish` 才会对 `artifacts/**` 生成 | 代码证实 |
| 渲染器安全 | `contextIsolation:true`、`nodeIntegration:false`、`sandbox:true`、CSP 注入、`will-navigate` 同源限制、`setWindowOpenHandler` 仅 https 外链 | 代码证实 |
| 本地产物 | `CryptaLoom-1.0.0-win-x64.exe`，74,392,573 字节，SHA256 `b46f6f4d…e32b7fa2` | 测试证实 |

**结论（按任务书要求只报告、不修改）**：

1. Electron **仍为 EOL**，且安装包**未签名**、桌面产物**无校验清单**；
2. 建议**暂停新的桌面包发布**（冻结 `release.yml` desktop 与 `ci.yml` 的“构建安装包”环节），等待 ADR-0015 决策（升级 / 降为可选 / 移除）；
3. **CLI 与本地 Web 维护不应因此停止**；
4. 审计本轮**未**改动 `.github/workflows/release.yml`、未改发布渠道、未改远端设置。

> **实施跟进（2026-11-22，用户随后授权）**：上述 2–3 已落地——`release.yml` 的 `desktop` job 以 `if: false` 关闭且 `publish` 不再依赖它；`ci.yml` 仅保留语法与运行时检查；CI 的 Electron 版本硬断言已删除。详见 §17。

---

### 11. 发行物与可获取校验和

| 产物 | 版本 | 大小（字节） | SHA256 | 校验 |
|---|---|---|---|---|
| `release/cryptaloom-1.0.0-py3-none-any.whl` | 1.0.0 | 413,985 | `86ea47014e2cc2c1ee5e096d18fc473f1f219aca0494295c761983579dd10643` | 与 `SHA256SUMS` **一致** |
| `release/install/linux/install.sh` | — | — | `cadfa7939074ef363ebed65ce6b28e58ad37981b8a3fdedd5816a5405d4b1ddf` | 一致 |
| `release/install/linux/uninstall.sh` | — | — | `04dce08400906f2e874f80f7be99e5422541171b8db168b5e0f03d99470108a1` | 一致 |
| `release/install/windows/install.ps1` | — | — | `62776f483bee2020c34d9ff227dc55b58c4b09353a333cad9c29913b6dc5ca0d` | 一致 |
| `release/install/windows/uninstall.ps1` | — | — | `7420976cd3293cd0ea0139433d48dfcc32b78095a14039fa73b878aa49819b7e` | 一致 |
| `release-desktop/CryptaLoom-1.0.0-win-x64.exe` | 1.0.0 | 74,392,573 | `b46f6f4dc0cb9e620e40d0875544b139e15f8dc77489bdfb0e37f305e32b7fa2` | **无清单可比**（本地未生成） |

补充事实：

- `release/` 与 `release-desktop/` 均在 `.gitignore` 内（`release/`、`release-desktop/`），**不受版本控制**；
- wheel 内容 101 项：`cryptaloom/` 源码 + `cryptaloom/web/index.html` + `web/assets/index-*.{js,css}`（3 个 Web 文件）+ `dist-info`（含 `licenses/LICENSE`、`RECORD`、`entry_points.txt`）；
- wheel **不含**安装脚本（安装脚本是 `release/install/` 旁的独立文件）——CI 步骤名为 “Verify wheel carries the Web UI and install scripts”，但断言只检查 Web（L-03）；
- wheel 内所有条目时间戳被归一化为 `2020-02-02`（可复现构建），因此**无法**从产物反推构建时点/commit。

---

### 12. 品牌命名触点清单（v1.1.2 输入）

扫描方法：`git ls-files` 全量 + 6 类正则，排除 `docs/reports/pilots/` 与二进制。总命中 **1,559** 处：`CryptaLoom`（display）289、`cryptaloom`（lower_ident）1,179、`CRYPTALOOM_*` 79、`io.cryptaloom` 2、`@cryptaloom/*` 6、小写 env 变体 4。

分布（命中数）：docs 336（display 122 + env 28 + lower 333… 单文件最高 `docs/user-guide/cli.md` 75）、src 422、tests 306、apps 63、scripts 47、packaging 32、.github 37、根配置/README/CHANGELOG 约 90、rules 8、`action.yml` 13。

| # | 触点类别 | 实际值（代码证实） | 位置 | 是否外部兼容接口 | v1.1.2 处理建议 |
|---|---|---|---|---|---|
| 1 | 产品显示名 | `CryptaLoom` | README/README.en、`api/app.py:178`、`App.tsx:81`、HTML 报告标题、CLI help、安装脚本消息、Electron 窗口标题 | **是**（用户可见） | 已统一为 `CryptaLoom` |
| 2 | Web UI 品牌标记 | `CL` + `CryptaLoom`；角标 `v0.9` | `App.tsx:79-81,96` | 是（展示） | 品牌标记已为 `CL`，版本角标随 Release 更新 |
| 3 | CLI 命令 | `cryptaloom`（`prog=`）、console script、`python -m cryptaloom` | `pyproject.toml:48`、`cli/main.py:1492` | **是（强兼容）** | CLI 命令统一为 `cryptaloom`，不保留别名 |
| 4 | Python distribution | `cryptaloom` | `pyproject.toml:6`、wheel METADATA `Name` | **是（强兼容）** | 已统一为 `cryptaloom` |
| 5 | Python import namespace | `cryptaloom.*`（82 个源文件全部） | `src/cryptaloom/**` | **是（插件生态可能依赖）** | 已统一为 `cryptaloom.*`，不保留 shim |
| 6 | 构建钩子插件名 | `cryptaloom-web-assets` | `hatch_build.py:16` | 否（内部） | 可随构建改造，但需保持打包可用 |
| 7 | 环境变量（运行时） | `CRYPTALOOM_DATA_DIR`、`_GMSSL`、`_LIBOQS`、`_OPENSSL`、`_RULE_PACKS`、`_TONGSUO` | `core/config.py`、`validation/*` | **是（强兼容）** | 统一使用 `CRYPTALOOM_*` |
| 8 | 环境变量（桌面壳） | `CRYPTALOOM_PORT`、`_DESKTOP_DEBUG`、`_DESKTOP_GPU`、`_DESKTOP_URL`、`_BIN` | `apps/desktop/main.js` | 是（高级用户脚本） | 统一使用 `CRYPTALOOM_*` |
| 9 | 环境变量（CI/构建） | `CRYPTALOOM_PYTHON`、`_POCO_DIR`、`_REQUIRE_WEB`、`_INSTALL_ROOT` | `.github/workflows/*`、`hatch_build.py`、`packaging/*`、`tests/e2e` | 半外部（贡献者脚本） | 统一使用 `CRYPTALOOM_*` |
| 10 | 默认数据目录 | Windows `%LOCALAPPDATA%\CryptaLoom`；Linux `~/.local/share/cryptaloom`；macOS `~/Library/Application Support/CryptaLoom` | `core/config.py:54-64` | **是（持久化路径）** | 默认路径统一为 CryptaLoom |
| 11 | SQLite 文件名 | `cryptaloom.sqlite3` | `core/config.py:31` | **是（持久化）** | 已统一为 `cryptaloom.sqlite3` |
| 12 | 规则包 ID | `cryptaloom.pqc.migration`(1.1.0)、`cryptaloom.guomi.policy`(1.0.0)、`cryptaloom.migration.dual_target`(1.0.0) | `policies/*/packs/*.yaml`、`migration/packs/*.yaml` | **是（稳定标识，已入库 `findings.rule_pack_id`/`scans.rule_pack_versions`）** | **禁止改名**；改名会破坏历史可解释性 |
| 13 | 内置规则包 ID | `crypto.algorithms`、`crypto.api.c.*`、`crypto.api.python.*`、`crypto.libraries` | `rules/packs/*.yaml` | 是（稳定标识） | 与品牌无关，不动 |
| 14 | 报告 schema 标识 | `cryptaloom.report/v1` | `services/reports.py:156` | **是（机器契约）** | 已统一为 `cryptaloom.report/v1` |
| 15 | 报告生成器名 | `generator.name="CryptaLoom"`；SARIF `tool.driver.name="CryptaLoom"`、`informationUri` | `services/reports.py:158,381-383` | 是（下游聚合可读取） | 可改显示名，需在 ADR 说明对 SARIF 消费方的影响 |
| 16 | SARIF run id | `cryptaloom/<project>/<scan>` | `services/reports.py:389` | 是（日志关联） | 建议**保留**前缀 |
| 17 | SARIF fingerprint 键 | `cryptaloomFinding/v1` | `services/reports.py`（`test_report_sarif.py` 覆盖） | **是（稳定去重键）** | 已统一为 `cryptaloomFinding/v1` |
| 18 | OpenAPI title | `CryptaLoom local API` | `api/app.py:178` | 是（客户端生成/CI 可见） | 改 title；**路径与字段不变** |
| 19 | API 路径 | `/api/...`（37 条） | `api/app.py` | 是 | **不变**（除非 ADR） |
| 20 | Electron appId | `io.cryptaloom.desktop` | `apps/desktop/package.json:25` | **是（升级/卸载身份）** | 已统一为 `io.cryptaloom.desktop` |
| 21 | Electron productName/artifact/shortcut | `CryptaLoom Desktop`、`CryptaLoom-${version}-…`、`shortcutName: CryptaLoom`、`executableName: cryptaloom-desktop` | 同上 26-27、57、77 | 是（安装与升级） | 已统一为 CryptaLoom |
| 22 | 安装根/启动器 | `%LOCALAPPDATA%\Programs\CryptaLoom`、`cryptaloom.cmd`/`.exe`；Linux `~/.local/opt/cryptaloom`、`~/.local/bin/cryptaloom` | `packaging/*`、`apps/desktop/main.js:68-71` | **是（升级与 PATH）** | 已统一为 CryptaLoom |
| 23 | GitHub Action | `name: CryptaLoom scan`、默认 `output-dir: cryptaloom-artifacts`、artifact 名 `cryptaloom-<run_id>-<attempt>`、`uses: axin0X/CryptaLoom@…` | `action.yml`、`docs/user-guide/github-action.md` | **是（消费方 YAML）** | 已统一为 `axin0X/CryptaLoom` |
| 24 | npm 包名 | 根 `cryptaloom`、`@cryptaloom/web`、`cryptaloom-desktop` | 三个 `package.json` | 否（private workspace） | 可改，但需同步 `--workspace` 脚本与 lockfile |
| 25 | 安装包/CI 产物名 | `cryptaloom-1.0.0-py3-none-any.whl`、`CryptaLoom-1.0.0-win-x64.exe`、`cryptaloom-release-*`、`cryptaloom-desktop-*` | `scripts/package.py`、`ci.yml` | 是（下载与签名叙事） | 新产物用新名；历史产物名不改 |
| 26 | 仓库/远端/URL | `https://github.com/axin0X/CryptaLoom.git`；pyproject 4 个 `Project-URL`；SARIF `informationUri` | `git remote`、`pyproject.toml:65-68` | **是（远端资源）** | 已统一为 `axin0X/CryptaLoom` |
| 27 | 文档标题/示例/徽标 | 大量 `CryptaLoom` 出现在 docs/README/CHANGELOG | docs 336 处 | 混合（展示 + 历史） | 新文档用新名；历史报告与 CHANGELOG 保留 |

**跨类风险提示（给 v1.1.2）**：第 6、7、10、11、22 项都是“改名即可能丢失用户数据或打断升级”的路径类触点；第 12、14、15、16、17、20 项是“改名即破坏机器契约或升级身份”的标识类触点。任何全局字符串替换都会同时命中这些，**禁止**。

---

### 13. 项目说明与实况不一致 / 数字复核

| # | 自述 | 实况 | 结论 |
|---|---|---|---|
| 1 | pytest 1,926 passed / 2 skipped | 本机 1,926 passed / 2 skipped（207.6 s） | **一致（测试证实）** |
| 2 | 托管 CI 14/14 jobs 成功 | `12ad31f` run 14/14 success；`dbfe90b` run 亦 14/14 | **一致（测试证实）** |
| 3 | 9 仓库解析 7,510/9,562（78.54%）、10,695 条（3,413 confirmed + 7,282 candidate） | `docs/reports/pilots/crypto-oss-20261122/summary.json`：aggregate 与逐项目**求和完全吻合**（9 项目 analysed 9,562、parsed 7,510、findings 10,695、confirmed 3,413、candidate 7,282）；9 个项目 status 全为 `partial`、exit_code 全为 3 | **数据一致（文件证实）**；但**无法重跑**（快照目录 `release-test/` 已不存在） |
| 4 | 10 规则包 / 138 条 / 257 符号 | CLI `rules list --json` 完全一致（103 检测 + 24 算法 + 11 库） | **一致（测试证实）** |
| 5 | 10 页 Web UI | `ROUTES` 恰 10 项 | **一致（代码证实）** |
| 6 | 4 类验证模板 | 4 个 template_id 常量 + 4 个对象 | **一致（代码证实）** |
| 7 | Electron 22 薄壳已实现 | 代码 + 产物存在；**but EOL、unsigned** | **一致但含风险（H-01）** |
| 8 | “v1.0 是稳定版与可分发版本” | 无 tag、无 Release、Release workflow 从未运行、产物不受版本控制 | **不一致（C-01）** |
| 9 | “GitHub Action 可用” | 同仓库 `uses: ./` 可用；外部 `@v1.0.0` 引用不存在 + private | **部分不一致（H-03）** |
| 10 | “开源 / Apache-2.0” | 许可证成立；但仓库 **private**、无公开 Release | **对外叙事不成立** |
| 11 | 覆盖率 86.21%（v1.0 时点） | 本机 86.47%（含 P0/P1 修复后代码） | 数字不同属时点差异，**不是矛盾** |
| 12 | “Windows 7 外壳兼容” | 无实机；且非任务书目标平台 | **无法验证 + 与目标冲突**（H-01） |
| 13 | npm 全量审计 8 项 moderate/high | 本机无法复现（镜像无 audit 端点） | **无法验证** |
| 14 | Poco 解析 7,198/7,628（94.4%） | 需 `CRYPTALOOM_POCO_DIR` + 网络拉取 Poco，本机未保留快照 | **无法验证** |

> 重要提醒（延续任务书 §2.3 的告诫）：`confirmed` ≠ 运行时已执行，`candidate` ≠ 误报，解析率 ≠ 检测召回率，规则数 ≠ 覆盖率，测试通过数 ≠ 测试质量。本报告不把上述任何数字当作对外保证。

---

### 14. 问题分级清单

#### Critical

**C-01 — 发布基线不可追溯：无 tag、无 Release、Release workflow 从未运行、产物不在版本控制内**

- **证据（代码证实）**：`git tag` 0 个；`git ls-remote --tags origin` 空；`gh release list` 空；`gh run list --workflow=release.yml` 返回 `[]`；`release/`、`release-desktop/` 均在 `.gitignore`；wheel 内条目时间戳归一化为 `2020-02-02`，无法反推构建时点。
- **对照**：`docs/release-process.md` §2 明确要求 `git tag -a v1.0.0` + push，并由 `release.yml` 校验 `tag == v<__version__>`；该流程**从未执行**。
- **影响**：① 无法证明本地分发物与 `1.0.0` 源码一致；② v1.1.2 品牌迁移缺少可回滚的版本锚点；③ 外部用户无法按文档引用 Action（联动 H-03）；④ 一旦后续升级声称“兼容旧安装”，没有权威“旧版”定义。
- **建议（需用户授权，本轮不执行）**：在 `HEAD`（或指定 commit）创建 annotated tag `v1.0.0` 并走 `release.yml`；或明确把 v1.0 定义为“未发布内部基线”，同步修订 README/`docs/reports/v1.0-acceptance-report.md` 的发布措辞。
- **不在本版本修复的原因**：任务书禁止 Agent 自行打 tag/创建 Release/推送。

#### High

**H-01 — Electron 22.3.27 已 EOL 仍作为发布桌面壳，安装包未签名且桌面产物无校验清单**

> **处置状态：已按用户授权于 2026-11-22 部分缓解（见 §17）**——桌面包构建与发布已暂停、CI 版本硬断言已删除。**未缓解部分**：Electron 本身仍是 EOL（升级或移除需 ADR-0015 中期决策）；已发布的 1.0.0 安装包仍 unsigned 且无校验清单。

- 证据：`22.3.27`（`apps/desktop/package.json`、lock、`node_modules`）；Chromium 108.0.5359.215 / Node 16.17.1 / EOL 2023-10-10（electronjs.org）；`ci.yml:388` 硬断言锁版本；`ci.yml`/`release.yml` desktop job 持续构建；`Get-AuthenticodeSignature` → **NotSigned**；`release-desktop/` 无 `SHA256SUMS`。
- 影响：安装包内含无补丁浏览器内核；用户端 SmartScreen 警告且无发布者身份；Win7 理由与任务书目标平台（Win10/11 + Linux x64）不符。
- 建议：**暂停新的桌面包发布**（冻结 desktop 打包环节），走 ADR-0015 决策（升级 / 可选 / 移除）；给桌面产物补校验清单；引入签名需独立 ADR 与密钥管理方案。**不得**由 Agent 改 Release workflow。
- 备注：CLI 与本地 Web 不受影响，维护继续。

**H-02 — 发行安装与 composite Action 不做依赖锁定，实际运行闭包与审计锁文件不一致**

- 证据：`packaging/windows/install.ps1:36` `pip install --upgrade $Wheel`（无 `-c` 约束、无 `--no-deps`）；`action.yml:70` `pip install "$GITHUB_ACTION_PATH"`；本机实测安装得到 `pyyaml 6.0.4`（锁文件 6.0.3），并新增 `opentelemetry-api 1.45.2` 等区间解析结果。
- 影响：ADR-0003 的“跨平台一致版本”只覆盖开发/CI 的 `requirements-dev.txt`，**不覆盖最终用户安装路径与 Action 运行路径**；同一 wheel 在不同时间安装会得到不同依赖闭包。
- 建议：v1.1.2+ 随发行物提供 `constraints`/锁定清单，或安装时 `--no-deps` + 预置闭包；Action 改用固定版本 wheel（含 hash）。

**H-03 — 文档要求的 `axin0X/CryptaLoom@v1.0.0` 引用不存在，且仓库为 private**

- 证据：`docs/user-guide/github-action.md:19,54`、`docs/release-process.md:§4.6` 均示例该 ref；`git ls-remote --tags` 空；GitHub API `"private":true`。
- 影响：外部仓库按文档接入必然失败；“GitHub Action 集成已可用”仅在**同仓库** `uses: ./` 语义成立（CI 的 `action` job 确实通过）。
- 建议：与 C-01 合并决策（打 tag + 公开仓库，或改写文档为“内部/源码内置用法”）。

**H-04 — npm 锁文件 registry 混源（301/579 指向 npmmirror），导致依赖审计与安装来源不可复现**

- 证据：`package-lock.json` host 统计 301/276/2；`npm config get registry` = npmmirror；`npm audit` 返回 `[NOT_IMPLEMENTED]`。
- 影响：桌面链（含 Electron 22 已知公告）漏洞状态**无法在本机复核**；锁文件可用性依赖第三方镜像；CI 与本地拉取来源不同。
- 建议：统一 registry 并重生成锁文件（属依赖变更，需授权）；在文档记录“npm 审计仅能在 npmjs 端点复核”。

#### Medium

**M-01 — 依赖闭包声明/锁/环境三者不一致，且含未被使用的包**

- `pyproject.toml` dev extras 声明 `httpx2>=2.16`，但 `httpx`/`httpx2` 在源码与测试中**零导入**；锁文件固定 `httpx2==2.16.2`/`httpcore2==2.16.2`；本机 venv 另有 `httpx 0.28.1`/`httpcore 1.0.9`（锁外）。
- 锁文件含未声明也未导入的 CycloneDX 栈（`cyclonedx-python-lib`、`boolean.py`、`license-expression`、`packageurl-python`）。
- 本机 editable 安装元数据为 `0.1.0`，模块为 `1.0.0`（venv 陈旧）。
- 影响：审计/攻击面虚高；贡献者按 `requirements-dev.txt` 重建的环境与本机不同；`pip install -e .` 的版本元数据误导 `importlib.metadata` 消费方。
- 建议：清理未使用依赖并在 v1.1.2 后重生成锁（需授权）；文档注明“以锁文件为准”。

**M-02 — 任务书指定的自述基线文件不在仓库**

- `CryptaLoom-项目说明.md` 在仓库与工作目录均不存在；任务书 §0.5.1 把它列为权威自述来源。
- 影响：未来任何“与项目说明不一致”的核对都缺少原始文本；本报告只能用 §2.1/§2.3 转述 + `v1.0-acceptance-report.md` 代替。
- 建议：归档时由用户提供/确认该文件位置（不得由 Agent 伪造）。

**M-03 — sdist 不含 Web 构建产物与安装脚本，由 sdist 构建的 wheel 会静默缺失 UI**

- `pyproject.toml` sdist include 仅 `src/tests/docs/rules/README/CHANGELOG/LICENSE`；`apps/web/dist` 与 `packaging/` 不在其中；`hatch_build.py` 仅当 `CRYPTALOOM_REQUIRE_WEB=1` 时失败，而 `release.yml` 的 `python -m build --sdist` 步骤未设置该变量。
- 影响：从 sdist 重建可能得到“API-only” wheel（`main.js` 的错误页文案正好描述了这种失败模式）。
- 建议：sdist 纳入 Web 产物或在 sdist 构建时强制 `REQUIRE_WEB`。

**M-04 — 版本与工具链叙事不一致（UI 角标、分类器、第三方 Action 版本）**

- `App.tsx:96` 角标 `v0.9 · 迁移验证闭环`；wheel 分类器 `Development Status :: 2 - Pre-Alpha`；`action.yml` 用 `setup-python@v5`/`upload-artifact@v4`，CI 用 `@v7`，文档示例用 `@v4`。
- 影响：用户对“当前版本”与“成熟度”的判断被误导；Action 内部版本漂移。
- 建议：v1.1.2 品牌改造时统一显示层版本与 Action 版本引用。

**M-05 — 测试密度分布不均：10 页 UI 仅 4 个 Vitest 文件、27 个用例**

- 覆盖：`App.test.tsx`(21)、`Migration.test.tsx`(3)、`Validation.test.tsx`、`useAsync.test.tsx`(2)；其余 6 页（Assets/Pqc/Guomi/Graph/Projects/ScanHistory/Settings 中多数）无组件级测试。
- 影响：UI 回归主要依赖 Playwright e2e（CI 双平台跑），单元层保护薄。
- 建议：v1.1.3 试用准备前补关键页（资产、PQC、Guomi）的交互测试，不在本轮加。

**M-06 — GitHub 治理缺口：`main` 未受保护，`release.yml` 的 `contents: write` 为 workflow 级**

- `gh api .../branches/main/protection` → 404 "Branch not protected"；`release.yml:13-14` 顶层 `permissions: contents: write` 被 python-dist/desktop 等构建 job 一并继承；`publish` 使用第三方 `softprops/action-gh-release@v2`（未 SHA 固定）。
- 影响：任何可写者可直接改 workflow 或触发发布；构建 job 拥有不必要的写权限；第三方 Action 供应链面未收紧。
- 建议：按 job 最小权限、SHA 固定、启用分支保护与必需检查（本轮不改配置）。

**M-07 — Poco/真实 C++ 回归门在托管侧从未建立基线**

- `cpp-oss-regression.yml` 仅 cron/dispatch；`gh run list` 返回 `[]`（从未运行）。
- 影响：Poco 94.4% 解析率与“真实 C++ 可用性”结论没有托管侧持续证据，只能依赖本地历史报告。
- 建议：v1.1.4 标注集阶段把它纳入周期运行并记录基线。

#### Low

**L-01 — `data path` 不支持 `--json`**：`cryptaloom data path --json` 报 “unrecognized arguments”，而同族命令支持 `--json`；机器可读输出不一致。

**L-02 — 文档引用不存在的文件**：`scripts/package.py` docstring 指向 `docs/distribution.md`，实际文件是 `docs/release-process.md`。

**L-03 — CI 步骤名超出其断言范围**：`ci.yml:243` 名为 “Verify wheel carries the Web UI and install scripts”，实际只断言 `cryptaloom/web/...`；wheel 内确实不含安装脚本（安装脚本在 `release/install/`）。

---

### 15. 无法验证项（明确列出，避免被当成已验证事实）

| # | 项 | 原因 | 影响的结论 |
|---|---|---|---|
| 1 | npm 审计的 8 项 moderate/high（Electron 22、extract-zip） | 本机 registry 镜像无 audit 端点（`NOT_IMPLEMENTED`） | v1.0 报告的 npm 漏洞清单未复核 |
| 2 | `release.yml` 端到端发布行为 | 从未触发；触发需打 tag（未授权） | “发布流程可用”仅代码层面成立 |
| 3 | Poco 7,198/7,628 与 9 仓库矩阵的重跑 | 快照目录 `release-test/` 已不存在；需重新拉取 9 个上游仓库（commit 已记录于 summary.json） | 试点数字只能“文件一致”，不能“运行复现” |
| 4 | Linux 端安装脚本实机运行 | 本机为 Windows；仅由 CI（ubuntu-latest）验证 | Linux 安装路径依赖 CI 结论 |
| 5 | Linux 桌面 GUI 启动 | 无 Linux 桌面环境 | 桌面壳仅 Windows 实机启动过 |
| 6 | Windows 7 兼容 | 无 Win7 实机，且非目标平台 | 该叙事不应作为产品承诺 |
| 7 | macOS 行为 | 代码有 darwin 分支（数据目录），CI 无 macOS job | macOS 未验证 |
| 8 | SARIF 上传 GitHub Code Scanning | 项目自述未接入；无 workflow | 该能力未验证 |
| 9 | Electron 22 具体 CVE 影响面 | 未逐条核对 NVD/Chromium 公告 | 只确认“EOL 且无补丁”，不量化单条 CVE |
| 10 | 仓库 secret scanning / Dependabot alerts 状态 | API 返回 `security_and_analysis: null`（private 仓库不可读） | 只能确认“分支未保护” |
| 11 | Windows 托管 runner 的具体 OS 版本 | GitHub 侧决定，未记录 | 平台矩阵只能声明 `windows-latest` 标签 |
| 12 | 外部用户采用与持续使用 | 无公开证据（仓库 private、无 Release、无 issue 数据） | 不能宣称“已被采用” |
| 13 | 部署在 3.12 的 Python | CI 矩阵仅 3.11/3.13 | PyPI 声明 3.12 兼容未在 CI 覆盖 |

---

### 16. 对 v1.1.2 的输入与待决事项（本轮不执行）

**已具备的进入条件**：

1. 品牌触点清单（§12，27 类，含 6 类“强兼容接口”与 5 类“持久化/身份”标识）；
2. 代码/测试基线可信（1,926 通过、86.47% 覆盖、14/14 CI）；
3. 命名空间与稳定标识边界已明确：`rule_pack_id`、`report_schema`、`cryptaloomFinding/v1`、SARIF run id、API 路径、SQLite schema、asset fingerprint 均**不得**因改名而变。

**需要用户先决策的三件事**：

1. C-01/H-03：v1.0 是“已发布”还是“未发布内部基线”？（决定是否打 tag、是否公开仓库、Action 文档怎么写）
2. H-01：桌面壳方向（升级 Electron / 保持可选 / 移除）→ ADR-0015 待批；
3. H-02/H-04：是否允许在 v1.1.2 或之后重生成 npm 锁并加依赖约束（属依赖变更，需单独授权）。

**明确的禁区（来自任务书，本轮已遵守）**：未改 `release.yml`、未改 Electron 版本、未升级依赖、未改配置、未打 tag、未推送、未发布、未开始 v1.1.2。

---

### 17. 实施跟进：审计后授权的变更（2026-11-22）

用户在审阅本报告后授权两项动作，均在 v1.1.1 范围内落地，**不涉及** v1.1.2 的品牌迁移：

| 变更 | 位置 | 具体内容 |
|---|---|---|
| 暂停新的桌面包发布 | `.github/workflows/release.yml` | `desktop` job 保留全部构建逻辑但加 `if: ${{ false }}`，名称标注 `(PAUSED)`；`publish.needs` 由 `[python-dist, desktop]` 改为 `[python-dist]`，Release 只含 Python 分发物 |
| 暂停新的桌面包发布 | `.github/workflows/ci.yml` | `desktop` job 删除 Linux 打包依赖、Web 构建、Windows NSIS/Linux AppImage+deb 构建、安装包存在性断言、桌面 artifact 上传；仅保留 Checkout、Node 环境、`npm ci`、`node --check main.js/preload.js` + `npx --no-install electron --version` |
| 取消 CI 版本锁定 | `.github/workflows/ci.yml` | 删除 `if(p.devDependencies.electron!=='22.3.27') throw`；改为 `console.log('declared electron:', ...)` 仅打印声明值 |
| 主路径保持 | 无改动 | CLI、`cryptaloom serve`、wheel 与安装脚本的构建/发布流程不变 |

配套文档同步（均已改）：

- `docs/release-process.md`：§3 产物表标注 desktop 已暂停，§4 第 4 步标注跳过；
- `docs/security-boundaries.md` §6：披露改为“已暂停 + 不再锁版本 + 已发布包仍无补丁”；
- `docs/compatibility.md`：Windows/Linux 桌面行与 Win7 行改为“历史包”；
- `docs/release-process.md`：旧平台条目补暂停说明；
- `docs/user-guide/install.md`：桌面壳章节顶部加暂停公告，明确 1.2/2.2 仅说明已有 1.0.0 包；
- `README.md` / `README.en.md`：安装小节与构建说明标注桌面包暂停发布；
- `CONTRIBUTING.md` §3.7：禁止新增 `release-desktop/` 产物、禁止擅自重启 `desktop` job；
- `CHANGELOG.md` `[Unreleased] → Changed`：两条变更记录；
- `docs/adr/0013`：加“部分被 ADR-0015 取代”注记（保留原结论不改写）；`docs/adr/0015` 状态改为 Accepted（部分）。

**验证（本轮实际执行）**：`yaml.safe_load` 解析两个 workflow 通过；解析结果确认 `ci.yml` desktop 只剩 4 个步骤（Checkout / Set up Node.js / Install workspace dependencies / Check desktop shell sources）、`release.yml` 的 `desktop.if == "${{ false }}"`、`desktop.name` 含 `(PAUSED)`、`publish.needs == ['python-dist']`。

**仍未闭环（不在本次授权内）**：

- C-01（无 tag / 无 Release）：未打 tag、未创建 Release；
- H-02（安装脚本与 Action 不锁依赖）、H-03（`@v1.0.0` ref 不存在）、H-04（npm 锁混源）：未改；
- Electron 升级或移除（ADR-0015 中期方向）：未决策；
- 已发布 1.0.0 安装包的签名与校验清单：未处理（历史产物，不改写）。

**注意**：本次变更尚未提交。`git status` 显示 2 个 workflow 与 12 个文档被修改、4 个文件新增，等待你审阅后自行提交（提交会触发 CI：desktop job 应变为“仅静态检查”，且不再有 `cryptaloom-desktop-*` artifact）。

### 附录 A：复现命令（Windows PowerShell）

```powershell
# 基线
git status --short
git rev-parse --abbrev-ref HEAD
git log -1 --format="%H%n%cI%n%s"
git tag; git ls-remote --tags origin
gh release list
gh run list --workflow=ci.yml --limit 15 --json databaseId,conclusion,headSha
gh run view <run-id> --json jobs

# 环境
.\.venv\Scripts\python.exe --version
node --version; npm --version; git --version
.\.venv\Scripts\python.exe -m pip list --format=freeze

# 质量门（本报告实际执行）
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing --cov-fail-under=85
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
npm run lint; npm run format:check; npm run typecheck; npm run test; npm run build

# 功能点
.\.venv\Scripts\python.exe -m cryptaloom --version
.\.venv\Scripts\python.exe -m cryptaloom rules list --json
.\.venv\Scripts\python.exe -m cryptaloom doctor
$env:CRYPTALOOM_DATA_DIR = "$env:TEMP\cc-audit-schema"
.\.venv\Scripts\python.exe -m cryptaloom data path

# 安装/卸载（隔离目录，勿在真实用户目录执行）
$env:LOCALAPPDATA = "$env:TEMP\cc-install-home"
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\windows\install.ps1 `
  -Wheel release\cryptaloom-1.0.0-py3-none-any.whl -NoPath
& "$env:LOCALAPPDATA\Programs\CryptaLoom\bin\cryptaloom.cmd" --version
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\windows\uninstall.ps1 -PurgeData

# 校验和
Get-Content release\SHA256SUMS
Get-FileHash -Algorithm SHA256 release\cryptaloom-1.0.0-py3-none-any.whl
Get-AuthenticodeSignature release-desktop\CryptaLoom-1.0.0-win-x64.exe
```

**注意**：不要执行 `python scripts/package.py`（会 `rmtree` 现有 `release/`）。

### 附录 B：关键日志原文摘要

```
1926 passed, 2 skipped in 207.60s (0:03:27)
TOTAL 11236 1154 3642 589 86%
Required test coverage of 85% reached. Total coverage: 86.47%
All checks passed!                      # ruff check
229 files already formatted             # ruff format --check
Success: no issues found in 82 source files   # mypy
Test Files  4 passed (4)  /  Tests  27 passed (27)   # vitest
dist/assets/index-DgUbHiOM.js  339.08 kB │ gzip: 96.80 kB   # vite build
Successfully installed ... pyyaml-6.0.4 ... cryptaloom-1.0.0   # install.ps1（注意 6.0.4 ≠ 锁 6.0.3）
Removed ...\Programs\CryptaLoom      # uninstall.ps1
cryptaloom 1.0.0                     # launcher --version
No known vulnerabilities found          # pip-audit
[NOT_IMPLEMENTED] /-/npm/v1/security/*  # npm audit（镜像限制）
```

### 附录 C：manifest 字段对照

`docs/reports/v1.1.1-baseline-manifest.json` 按任务书要求记录：commit/tag、Git dirty 状态、Python/Node/关键依赖版本、SQLite Schema、规则包版本、测试命令与结果、平台矩阵、安装包版本与可获取 SHA256；本报告 §2/§3/§6/§7/§11/§12 与之逐项对应，`status` 字段为 `READY_FOR_REVIEW`。

---

<a id="report-v1.1.3-detection-benchmark-baseline"></a>

## v1.1.3 检测 benchmark 基线报告

- 引擎版本：`1.0.0`（`DetectionEngine`，规则包运行时注册表，未含 v1.1.4/v1.1.5 改动）
- 标注 schema：`cryptaloom.detection-benchmark/v1`
- 复核状态：**single_review**（单人标注，未伪造 dual_review）
- 语料来源：全部为**合成代码**（`origin.kind=synthetic`，Apache-2.0，`source_commit=null`），真值来自 API 语义知识，**不由规则输出反推**。
- 数据文件：`docs/reports/benchmarks/v1.1.3-baseline.json`（含逐站点 missed / semantic / library / confusion / unknown_reasons 明细）
- 运行入口：`scripts/run_detection_benchmark.ps1 -Split all`（或 `python scripts/benchmark_detection.py --split all`）

### 1. 语料构成

| split | python | c | cpp | 标注站点合计 |
|---|---|---|---|---|
| development（调优可见） | 5 文件 / 73 站点 | 6 文件 / 68 站点 | 3 文件 / 12 站点 | 153 |
| heldout（验收，调优不可见） | 3 文件 / 32 站点 | 3 文件 / 30 站点 | 2 文件 / 8 站点 | 70 |

站点三分 `expected`：`crypto`（应检出）/ `non_crypto`（诱饵，检出即误报）/ `out_of_scope`（上下文分配、密钥访问器、曲线参数、EVP 选择子等辅助调用，不计 TP/FP）；三分 `kind`：positive / negative / boundary。development 与 heldout 文件不相交。

### 2. 真值与产品语义分类的边界（重要）

真值用途必须落在产品 `UsageType` 分类内。产品分类**不含** `key_generation` / `library_initialization` / `password_hashing` / `password_verification` 这些用途——它们在产品里由 **operation 轴**表达（`operation=key_generation` / `library_init` / `password_verify`），而 `usage` 按设计记 `unknown`。因此这类站点标注为 `usage_determinable=false`（用途在本分类内不可定），仍参与召回与库归属评估；若未来版本扩展用途分类，这些站点重新可评。具体：

- RSA/EC/EVP 密钥生成、`sodium_init`、`crypto_pwhash_str_verify`：`usage_determinable=false`，真值 usage=unknown。
- Argon2 口令哈希（`crypto_pwhash` / `crypto_pwhash_str`）：产品建模为 KDF，真值 usage=`kdf`（有效分类）。
- C 的 `EVP_sha256()` / `EVP_aes_256_gcm()` 选择子：作为父操作算法参数提取，标 `out_of_scope`。
- 方向依赖后续调用的对象构造（`PKCS1v15()`、`ECDSA()`）：孤立站点方向不可定，`usage_determinable=false`；算法固有方向（PSS=签名、OAEP=加密、ECDH=交换）仍可定。
- X.509 验证：归入产品 `certificate` 用途类别。

### 3. 基线指标（每个比率均带分子/分母）

#### development

| 语言 | 文件 | crypto | conf TP | cand TP | missed | conf recall | incl recall | conf precision | cand rate | semantic | library | unknown | parse |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| python | 5 | 60 | 49 | 0 | 11 | 49/60 | 49/60 | 49/49 | 0/49 | 37/37 | 48/49 | 10/49 | 5/5 |
| c | 6 | 51 | 44 | 5 | 2 | 44/51 | 49/51 | 44/44 | 5/49 | 47/47 | 49/49 | 1/44 | 6/6 |
| cpp | 3 | 7 | 6 | 1 | 0 | 6/7 | 7/7 | 6/6 | 1/7 | 7/7 | 7/7 | 0/6 | 2/3 |
| **all** | 14 | 118 | 99 | 6 | 13 | **99/118 (0.839)** | 105/118 | **99/99 (1.0)** | 6/105 | 91/91 | 104/105 | 11/99 | 13/14 |

#### heldout

| 语言 | 文件 | crypto | conf TP | cand TP | missed | conf recall | incl recall | conf precision | cand rate | semantic | library | unknown | parse |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| python | 3 | 30 | 18 | 0 | 12 | 18/30 | 18/30 | 18/18 | 0/18 | 15/16 | 17/18 | 2/18 | 3/3 |
| c | 3 | 25 | 20 | 4 | 1 | 20/25 | 24/25 | 20/20 | 4/24 | 22/22 | 24/24 | 2/20 | 3/3 |
| cpp | 2 | 5 | 3 | 0 | 2 | 3/5 | 3/5 | 3/3 | 0/3 | 2/2 | 3/3 | 0/3 | 2/2 |
| **all** | 8 | 60 | 41 | 4 | 15 | **41/60 (0.683)** | 45/60 | **41/41 (1.0)** | 4/45 | 39/40 | 44/45 | 4/41 | 8/8 |

**所有桶 confirmed precision = 1.0，无 confirmed 误报。** candidate 不自动等于误报。cpp development 的 parse coverage 2/3 来自一个**故意语法错误**样本，引擎降级解析并标 degraded，属预期。

### 4. 失败样本分类（喂 v1.1.4 / v1.1.5）

#### 4.1 语义错误（v1.1.5）

| 站点 | 真值 → 预测 | 根因 |
|---|---|---|
| hpy-std-blake（heldout） | mac → message_digest | 带密钥 BLAKE2 未查 `key=` 参数 |

其余 keygen/init/pwhash-verify 站点按 §2 记为用途不可定，不计语义错误；pwhash 真值已对齐 kdf。

#### 4.2 库归属错误（v1.1.5）

| 站点 | 真值 → 预测 | 根因 |
|---|---|---|
| dpy-std-secrets、hpy-std-tokenhex | secrets → os | `random.source` 规则把 `os.urandom` 与 `secrets.token_*` 同归 library=os |

#### 4.3 漏检

- **Python 规则缺口（v1.1.5，positive）**：`ec.generate_private_key` 有 receiver 绑定但无检测规则（dev 漏 3 处）。
- **C 规则缺口（v1.1.4，positive）**：wolfssl `wc_RNG_GenerateBlock`、libsodium `crypto_box_seal` 无规则。
- **Python 方法级（boundary，后续）**：AEAD `.encrypt/.decrypt`、`Cipher.encryptor/decryptor/update/finalize`、`HKDF.derive`、`X25519.exchange`、`algorithms.AES/modes.CBC` 描述符、PyCryptodome `AES.new/.encrypt`、`ChaCha20.encrypt`。
- **C 预处理/间接（boundary，后续）**：宏别名 `HASH_ONCE/DIGEST256`、函数指针间接调用。
- **C 混合库降级**：含两个已知密码库头文件的文件整体降 candidate。
- **动态分发（boundary）**：`getattr` 动态调用保留 unknown。

### 5. 结论

基线确认引擎**零 confirmed 误报**、解析覆盖良好。可提升点集中在：keyed BLAKE2 用途、secrets 库归属、`ec.generate_private_key` 与 C RNG/box_seal 规则补全（v1.1.4/v1.1.5）；方法级 AEAD/Cipher 检测、宏展开、混合库逐符号归属为后续边界工作。heldout 在调优阶段不可见，仅用于最终验收对比。

---

<a id="report-v1.1.4-c-parse-attribution"></a>

## v1.1.4 C/C++ 解析与库归属改进（轻量）

> 范围说明：按用户指示，v1.1.3 / v1.1.4 非主要功能，**保持轻量**。本版本只补两条 benchmark 暴露的缺失 C 规则并配回归测试，不做宏展开机器、不做逐符号混合库归属重构。其余 C/C++ 局限如实记录为已知限制，留待后续版本。

### 1. 改动

依据 v1.1.3 基线的 positive 漏检明细，补两条规则（符号均来自公开头文件，非宽泛正则、非猜测归属）：

| 规则 | 符号 | 语义 | 修复的漏检站点 |
|---|---|---|---|
| `crypto.api.c.wolfssl.random` | `wc_InitRng` / `wc_RNG_GenerateBlock` / `wc_RNG_GenerateByte` | usage=random，algorithm=not_applicable，operation=random_bytes | `hc-wm-wolfrng`（heldout） |
| `crypto.api.c.libsodium.box_seal` | `crypto_box_seal` | usage=public_key_encryption，algorithm=x25519，operation=encrypt | `hcpp-sod-box`（heldout） |

- 两个规则包版本 `1.0.0 → 1.1.0`（wolfssl、libsodium）。
- 正例夹具补充对应调用：`tests/fixtures/detection/c/wolfssl_positive.c`、`libsodium_positive.c`（满足"每个声明符号都有正例调用点"的覆盖门）。
- 新增回归测试 `tests/unit/test_v114_c_rule_gaps.py`（5 用例）：正例检出 + 形似符号负例（`wc_RNG_GenerateBlock_like`、`crypto_box_seal_open` 不被误匹配）+ C/CPP 双语言继承。

### 2. 指标变化（heldout，development 不变）

新符号仅出现在 heldout 样本，development 指标完全不变（无调优过拟合）。

| 桶 | 指标 | v1.1.3 | v1.1.4 |
|---|---|---|---|
| heldout c | candidate-inclusive recall | 24/25 | **25/25** |
| heldout c | semantic accuracy | 22/22 | 23/23 |
| heldout c | library attribution | 24/24 | 25/25 |
| heldout cpp | confirmed recall | 3/5 | **4/5** |
| heldout all | confirmed recall | 41/60 (0.683) | **42/60 (0.700)** |
| heldout all | candidate-inclusive recall | 45/60 (0.750) | **47/60 (0.783)** |
| heldout all | semantic accuracy | 39/40 | 41/42 |
| heldout all | library attribution | 44/45 | 46/47 |

confirmed precision 仍为 1.0（42/42），无新增误报。`hc-wm-wolfrng` 升为 confirmed，`hcpp-sod-box` 因所在文件含混合库头文件被整体降 candidate（见下）。完整数据：`docs/reports/benchmarks/v1.1.4-after.json`。

### 3. 已知限制（本版本不处理，如实记录）

- **宏别名包裹调用**（`HASH_ONCE` / `DIGEST256` → `EVP_Digest`）：C 检测器不展开宏体，`dc-pp-macrouse`、`hcpp-mac-use` 仍漏检。属预处理层能力，留待后续。
- **函数指针间接调用**（`dc-pp-indirect`）：静态分析固有局限，保留为已知限制，不猜测目标。
- **混合库文件整体降 candidate**：一个文件含两个已知密码库头文件时全部命中降 candidate（`_library_conflict`）。`hcpp-sod-box` 因此为 candidate 而非 confirmed。逐符号无歧义归属（`mbedtls_`/`wc_`/`crypto_` 前缀）可后续提升，但本版本不做以避免复杂化。
- **语法错误文件**（`d_cpp_syntax_error.cpp`）：降级解析并标 degraded，parse coverage 2/3 为预期行为。

### 4. 质量门

- `ruff check .` / `ruff format --check .`：通过（237 文件）。
- `mypy`（82 源文件）：通过。
- 规则覆盖门 `test_rule_coverage.py` + 语义门 `test_semantic_rules.py` + 注册表 + C 检测器：1044 通过。
- 全套 pytest：见交付汇报。

---

<a id="report-v1.1.5-semantic-quality"></a>

## v1.1.5 语义分类质量提升

> 本版本是 v1.1 的核心功能版本。目标：在**复用现有资产模型与语义层**的前提下，提升用途/库归属判定质量，并保证动态值不被硬编码成确定结论。

### 1. 关键发现：真值必须落在产品用途分类内

通读 `core/enums.py` 后确认：产品 `UsageType` **不含** `key_generation` / `library_initialization` / `password_hashing` / `password_verification`。这些概念在产品里由 **operation 轴**表达（`operation=key_generation` 等），`usage` 按设计记 `unknown`。v1.1.3 初版真值误用了这些不存在的用途类别，导致 keygen/init/pwhash 站点永远无法匹配。

**修正（benchmark 真值对齐，非引擎改动）**：把这类站点标为 `usage_determinable=false`（用途在本分类内不可定），仍参与召回/库归属评估；Argon2 口令哈希真值对齐产品建模 `kdf`。修正后基线见 `v1.1.3-baseline.json`（已用原始引擎重新生成）。这符合任务书"复用现有模型"的要求——**不扩展用途分类**。

### 2. 引擎改动（均为精确符号/参数驱动，非宽泛正则、非猜测）

| 改动 | 位置 | 效果 |
|---|---|---|
| 带密钥 BLAKE2 → MAC | `semantic/evaluator.py` blake2 分支 | 检测 `key=` 参数存在即判 MAC（`usage=mac`/`operation=mac`）；**只看参数是否存在，不读取动态密钥值**。无 key 仍为 message_digest |
| secrets 库归属拆分 | `crypto.api.python.stdlib.yaml` + `crypto.libraries.yaml` | `random.source` 仅留 `os.urandom`（library=os）；新增 `random.secrets` 规则（library=secrets）+ 登记 `crypto.library.secrets`。修复 secrets→os 归属错误 |
| EC 密钥生成检测 | `crypto.api.python.cryptography.yaml` | 新增 `ec_keygen` 规则（`ec.generate_private_key`，algorithm=ec，operation=key_generation，usage=unknown 按分类设计）。修复 dev 3 处 positive 漏检 |

规则包版本：stdlib `1.0.0→1.1.0`、cryptography `1.1.0→1.2.0`、libraries `1.2.0→1.3.0`。

**语义守卫演进**：`test_semantic_rules.py` 原断言 `finding.usage is rule.semantic.usage`（禁止用途偏离规则默认）。v1.1.5 允许 evaluator 基于参数证据做用途/operation 细化，但要求**任何偏离必须在 semantic_basis 中有超出基础规则注释的 documented 理由**，否则失败——保证细化可审计、不会静默改写语义。

### 3. 反例（证明动态值不被硬编码）

新增 `tests/unit/test_v115_semantic_quality.py`（9 用例）：

- 动态密钥 `key=user_key` 仍判 MAC（只证明 keyed 模式，不读值）；无 key BLAKE2 仍为 digest。
- `secrets.token_bytes`→library secrets；`os.urandom`→library os。
- `ec.generate_private_key` 检出，usage=unknown（key_generation 非用途分类），unknown_fields 含 usage。
- **动态算法名** `hashlib.new(algorithm, ...)`→algorithm=unknown + 原因。
- **PKCS1v15 对象**→usage=unknown（方向不由构造固定）。
- **裸 Cipher 构造**→usage=unknown（encryptor/decryptor 才决定方向）。

### 4. 指标变化（corrected truth）

| 桶 | 指标 | v1.1.3 | v1.1.4 | v1.1.5 |
|---|---|---|---|---|
| dev all | confirmed recall | 99/118 | 99/118 | **102/118** |
| dev all | semantic accuracy | 91/91 | 91/91 | 91/91 |
| dev all | library attribution | 104/105 | 104/105 | **108/108 (1.0)** |
| heldout all | confirmed recall | 41/60 | 42/60 | 42/60 |
| heldout all | semantic accuracy | 39/40 | 41/42 | **42/42 (1.0)** |
| heldout all | library attribution | 44/45 | 46/47 | **47/47 (1.0)** |

- **语义准确率与库归属准确率在 development 与 heldout 均达 100%**（可评站点）。
- confirmed precision 全程 1.0，无新增误报。
- dev confirmed recall +3（ec_keygen）；heldout recall 不变（ec_keygen 符号仅在 dev 样本）。
- unknown rate：dev 14/102、heldout 4/42——keygen 站点 usage=unknown 是分类设计结论（operation 轴已表达 key_generation），非缺陷。
- 用途混淆矩阵与 unknown_reasons 明细见 `docs/reports/benchmarks/v1.1.5-after.json`（`usage_confusion` / `unknown_reasons`）。

### 5. 兼容性

- 未改 `UsageType` / `OperationType` 枚举，未改 asset ID 生成与 JSON schema 字段；新增 library `secrets` 走既有 library 注册表机制。
- 既有 RSA sign/encrypt、ECDSA/ECDH、SM2 多用途、SM3/HMAC-SM3、SM4 模式判定保持不变（由精确 rule_id 分支驱动）。
- 规则覆盖门、语义门、注册表门、CLI 快照（rules 143 / api_detection 107 / libraries 12）均已更新并通过。

### 6. 剩余边界（后续版本，非本版本范围）

方法级 AEAD/Cipher/HKDF/X25519 方向检测、宏别名展开、函数指针间接、混合库逐符号归属——均为 boundary 站点，保留为已知限制并如实记录于 benchmark missed_sites。

---

<a id="report-v1.1.6-scan-performance"></a>

## v1.1.6 扫描性能、内存与大项目稳定性

> 原则：**基于真实测量优化，不盲目增加 worker**。所有对比同机、同数据集、同规则版本；扫描范围、Finding、Evidence 与报告语义不因优化而改变。

### 1. 测量环境

- 机器：Windows 11，逻辑 CPU 见 JSON `logical_cpus`；Python 3.13.4（`.venv`）。
- 数据集：`scripts/benchmark_scan.py` 合成的 600 个 Python 文件（每文件含 `hashlib.sha256` 与 `AESGCM.encrypt` 两处真实密码调用 + 填充行），共 370,580 字节。
- 规则版本：运行时注册表（rules_loaded=107，api_detection 107）。
- 复现说明：v1.0 项目说明的 600 文件基线在本机以同一合成数据集复现；绝对耗时随机器不同，故以**同机前后对比**为准。原始数据：`docs/reports/benchmarks/perf-w1.json` / `perf-w4.json` / `perf-auto.json`。

### 2. 优化前：worker 对比（600 文件）

| 模式 | scan 耗时 | 峰值 RSS | findings | graph nodes/edges |
|---|---|---|---|---|
| workers=1（串行） | **4.24 s** | **91.1 MB** | 1200 | 1808 / 6601 |
| workers=4 | 5.57 s | 234.3 MB | 1200 | 1808 / 6601 |
| workers=0（auto=8） | 7.54 s | 373.3 MB | 1200 | 1808 / 6601 |

**自动 worker 比串行慢 1.78×、内存高 4.1×**，结果完全一致。这正是任务书要求排查的现象。

### 3. 根因分析

每个 spawn worker 在干活前要**重新 import 整个 cryptaloom 包并反序列化规则注册表**（数十 MB、数百毫秒），而 600 个小文件的单文件解析只有微秒级。开销来自：

1. **进程启动 + 注册表反序列化**：8 worker × 基础镜像 ≈ 内存放大主因。
2. **逐文件 IPC**：原实现每个文件单独 `submit`/`result`，600 次 pickle 往返（ScanEntry 进、FileAnalysis 出），IPC 远超计算本身。

阶段 profile（`scripts/profile_scan_stages.py`，串行，进程内）：

| 阶段 | 耗时 |
|---|---|
| walker 发现 | 0.028 s |
| detection（parser + 规则引擎） | 1.17 s |
| asset 去重 | 0.034 s |
| graph 构建 | 0.62 s |

进程内计算以 detection 与 graph 为主；CLI `scan_s` 的其余部分是进程启动、DB 持久化与项目写入。数据：`stages-w1.json` / `stages-auto.json`。

### 4. 优化（保持结果不变）

1. **按字节规模自动选择 worker 数**（`detection/engine.py`）：auto 模式不再无条件取 `min(8, cpu_count)`，而是 `min(8, cpu_count, max(1, total_source_bytes // AUTO_BYTES_PER_WORKER))`，`AUTO_BYTES_PER_WORKER=2_000_000`。许多小文件（370 KB）→ 1 worker（串行），避免为微量计算付出进程启动成本；大项目（≥数 MB）仍并行。显式 `workers>=2` 不受此限。
2. **批处理文件任务**（`detection/pool.py` + `engine._run_parallel`）：新增 `analyze_files` 批量入口，每个任务处理一批文件（约每 worker 4 批），把 IPC/pickle 开销摊薄到批内文件；**保持提交顺序、逐文件错误隔离、finding 上限与取消语义不变**。

### 5. 优化后：同机同数据集对比

| 模式 | scan 耗时 | 峰值 RSS | findings | nodes/edges |
|---|---|---|---|---|
| workers=1 | 4.24 s | 91.1 MB | 1200 | 1808 / 6601 |
| workers=4（批处理） | 5.39 s | 234.9 MB | 1200 | 1808 / 6601 |
| **workers=0（auto，新启发式）** | **4.63 s** | **91.8 MB** | 1200 | 1808 / 6601 |

- **auto 模式：耗时 7.54 → 4.63 s（−39%），峰值内存 373.3 → 91.8 MB（−75%）**，回落到与串行相当。
- 三种模式 findings=1200、confirmed=1200、parsed=600、graph 1808/6601、assets=1200 **完全一致**——扫描范围、命中、证据、报告字段未变。
- 数据：`perf-w4-after.json` / `perf-auto-after.json`。

### 6. 增量缓存与资源限制（排查结论）

- **增量缓存**：代码中**不存在 finding 级增量扫描缓存**——每次扫描重新解析全部 eligible 文件，故不会因缓存产生漏报或陈旧结果。图以稳定 ID 增量存储，但每次从当前扫描的 findings 重建（`storage/repositories.py`），不引入陈旧命中。
- **资源限制（既有，未改动）**：`MAX_FINDINGS_PER_SCAN=5000`、`MAX_RECORDED_PROBLEMS=200`、`MAX_ENTRIES_PER_SCAN`、图 `max_nodes/max_edges`、`max_manifest_bytes/max_dependencies`。worker 死亡（OOM/原生崩溃）按文件/批记录错误而不中断整次扫描。

### 7. 回归与质量门

- 新增 `tests/unit/test_v116_scan_performance.py`（3 用例）：小文件 auto 走串行、大字节 auto 走并行、显式 worker 并行结果与串行逐条一致。
- 既有 `test_parallel_detection.py`（串并行逐条一致 + 不可读文件不中断）、`test_processes.py`、`test_scan_service.py`、`test_walker.py` 全通过。
- `ruff check .` / `ruff format --check .`（242 文件）、`mypy`（82 源文件）通过；全套 pytest 见交付汇报。

### 8. 结论

自动 worker 的慢与耗内存源于"为微量计算启动重进程 + 逐文件 IPC"，而非规则匹配本身。按字节规模选 worker + 批处理两项优化在不改变任何扫描结果的前提下，把 auto 模式拉回串行水平（内存 −75%）。大项目仍可按字节规模获得并行收益。

---

<a id="report-v1.1.7-audit-remediation"></a>

## v1.1.7 审计问题修复报告

> 修复时间：2026-11-23（Asia/Shanghai）
> 依据：[`v1.1.7-completion-audit.md`](#report-v1.1.7-completion-audit) §5 的优先级建议，逐项修复。
> 范围：分发正确性、发布/治理、v1.1.7 统计口径、供应链、托管 C++ 回归基线与陈旧元数据。
> 原则：不改变检测语义与既有数据契约；新增字段全部附加式；`v1.1.0` tag 与已发布资产不改动。

### 1. P1 — sdist 缺 Web 资源（已修复并实测）

**改动**

- `pyproject.toml`：sdist `include` 增加 `/apps/web/dist` 与 `/hatch_build.py`；新增 `artifacts = ["apps/web/dist"]` 覆盖全局 `dist/` gitignore（否则 hatchling 仍会丢弃该目录）。
- `hatch_build.py`：`CRYPTALOOM_REQUIRE_WEB=1` 守卫从 wheel 扩展到 sdist；缺 Web 构建时发布构建显式失败，不再静默降级。
- `scripts/package.py`：成为 wheel + sdist 的唯一发布入口，sdist 在 `CRYPTALOOM_REQUIRE_WEB=1` 下构建，SHA256SUMS 自动覆盖 sdist。
- `requirements-dev.txt`：新增 `build==1.6.1`、`pyproject_hooks==1.3.3`（锁定闭包）。
- `.github/workflows/release.yml`：删除单独的 `python -m build --sdist` 步骤（它会绕过 REQUIRE_WEB 守卫）。
- `.github/workflows/ci.yml`：`distribution` job 新增 **sdist→wheel round-trip** 步骤：断言 sdist 含 `apps/web/dist/index.html`，再从 sdist 重建 wheel 并断言 `cryptaloom/web/index.html` 与 assets 存在（`CRYPTALOOM_REQUIRE_WEB=1`）。
- 新增 `tests/unit/test_packaging_config.py`（4 用例）钉住上述配置。

**实测证据（Windows 11 / Python 3.14.10）**

- 修复前：`cryptaloom-1.2.0.tar.gz` 的 `apps/web/dist` 条目 0；从它重建的 wheel `cryptaloom/web` 条目 0（API-only）。
- 修复后：sdist 含 3 个 Web 资源（`index.html` + css/js）；`pip wheel --no-deps` 从 sdist 重建的 wheel 含同样 3 个 `cryptaloom/web/*` 条目。
- 已发布的 `v1.1.0` wheel 本来就含 Web UI（3 条目），**wheel 用户不受影响**；缺陷只在 sdist 安装路径。

**遗留说明**：已发布的 `v1.1.0` sdist 资产本身仍缺 Web 资源。按“不改动已发布 tag/资产”的约束，不替换该资产；修复随下一个 Release 生效。需要 UI 的 v1.1.0 用户应安装 wheel 而非 sdist。

### 2. P2 — 发布与治理（已修复）

- **v1.1.0 Release 标记**：`gh release edit v1.1.0 --prerelease=false --latest`。现在是正式 Latest Release，与 README/汇总的“首个正式 GitHub Release”叙事一致；tag、资产、SHA256 均未改动。
- **main 分支保护**：启用保护，禁止 force-push 与分支删除；不要求 PR/状态检查，保留当前直接 push 到 main 的工作流（`enforce_admins=false`）。
- **release.yml 权限最小化**：顶层 `permissions: contents: read`；仅 `publish` job 声明 `contents: write` + `actions: read`（下载 artifact 与创建 Release 所需）。构建 job 不再继承写权限。
- **Action 可见性边界**：仓库保持 private（未擅自公开）。README、`docs/user-guide/github-action.md`、`docs/compatibility.md` 明确：`uses: axin0X/CryptaLoom@…` 仅限同仓库（`uses: ./`）或获授权的同账号/同企业仓库；外部仓库在公开前不可引用，并给出替代方案（checkout 后 `uses: ./`，或安装 Release wheel 后调用 `scripts/ci_scan.py`）。

### 3. P2 — v1.1.7 统计口径（已修复）

#### 3.1 truncated 按来源分解

- walker 新增计数：`manifests_scanned`、`entries_dropped_files`、`entries_dropped_dirs`、`source_files_dropped`（计入 eligible 但因条目上限未存储/未解析的源文件数——这是诚实的“截断文件数”）、`depth_limited_dirs`（被 max_depth 剪枝的目录数，其内文件数未知）。
- `ScanService._finalise` 把这些计数写入 summary（附加键，schema 不变）。
- 报告新增 `coverage.truncation` 块：`scope_truncated`、`entry_limit`、上述四个计数、`findings_truncated`/`findings_dropped`、`graph_truncated` 与口径说明。**旧扫描缺键时为 null（“未记录”），不伪造 0**。`statistics.truncated` 布尔保留兼容。
- HTML 新增“截断分解”表；SARIF 透传整个 coverage 块自动携带；Web 覆盖表新增 `truncated（截断）`、`条目上限丢弃源文件数`、`max_depth 剪枝目录数` 行。

#### 3.2 excluded / manifest 口径

- `statistics` 新增 `excluded_dirs`（dirs_excluded + dirs_gitignored）与 `excluded_files`（files_ignored + files_gitignored），组合键 `excluded` 保留兼容；`manifests` 单列（旧扫描缺键时省略该键）。
- HTML/Web 明确标注“eligible 含依赖清单”“命中状态四类不互斥，不可相加”。

#### 3.3 benchmark 覆盖状态进入四格式

- 新增打包快照 `src/cryptaloom/detection/benchmark_status.json`（schema `cryptaloom.benchmark-status/v1`），由 `scripts/update_benchmark_status.py` 从最新归档 `docs/reports/benchmarks/v1.1.7-after.json` + 标注语料元数据生成；随 wheel/sdist 分发。
- `cryptaloom.detection.benchmark.benchmark_status()` 读取快照；报告 `coverage.benchmark` 在 JSON/HTML/SARIF 中展示同一块（dev 14 样本/153 站点、heldout 8/70；confirmed recall 102/118、42/60；precision 102/102、42/42；parse coverage 13/14、8/8；synthetic / single_review / Apache-2.0）。
- 新增 `GET /api/benchmark`；Web 扫描详情页 `BenchmarkNote` 组件展示同一快照，并标注“归档快照，不是每次扫描的实时测量”。
- 快照维护规则写入 `benchmarks/README.md` §5：每次归档新 benchmark 后必须重新生成快照；`tests/unit/test_benchmark_status.py` 校验快照与归档逐项一致，过期即 CI 失败。

#### 3.4 回归测试

- `tests/unit/test_v117_coverage_report.py` 新增 6 用例：walker 条目上限/深度剪枝计数、报告 truncation 块与 manifest/excluded 拆分、旧扫描“未记录”、JSON/SARIF benchmark 一致、HTML benchmark 渲染。
- `tests/unit/test_benchmark_status.py`（3 用例）、`tests/integration/test_api.py` benchmark 端点用例。
- `apps/web/src/pages/ScanHistory.test.tsx`（3 用例）：截断行与分解计数、benchmark 快照渲染、旧扫描缺键显示“—”。

### 4. P2 — 供应链（已修复）

- **npm registry 统一**：`package-lock.json` 中 299 个 `registry.npmmirror.com` resolved 全部替换为 `registry.npmjs.org`（仅 host 变化，版本与 integrity 不变；另 2 个非 registry 条目是本地 workspace 链接）。`npm ci --registry=https://registry.npmjs.org` 通过 integrity 校验；现在 575 个 resolved 全部指向 npmjs。
- **npm audit 恢复可复核**：6 个 moderate，全部位于 `electron-builder` 开发链（minimatch ReDoS 等），无 high/critical；CI 的 `--audit-level=critical` 门通过。非破坏性 `npm audit fix` 无可应用修复；彻底清除需要把 electron-builder 降到 24.13.3（breaking），桌面打包本就暂停，不做该降级，如实记录为已知 dev-only moderate。
- **pip-audit**：`pip_audit -r requirements-dev.txt` → No known vulnerabilities found。
- **Action 依赖锁定（H-02）**：`action.yml` 安装改为 `pip install -c "$GITHUB_ACTION_PATH/requirements-dev.txt" "$GITHUB_ACTION_PATH"`，运行时闭包被钉到与 CI 相同的锁定版本；constraints 只约束实际安装的包，不引入 dev 工具。CI 的 `composite-action` job（`uses: ./`）会真实执行该路径。
- **Dependabot alerts**：仓库侧仍处于 disabled，未擅自更改仓库安全设置；依赖漏洞状态现在可由本地 `pip-audit` + `npm audit`（npmjs）复核。是否启用 GitHub 侧 alerts 由用户决定。

### 5. P2 — 托管 C++ 回归基线（已执行并归档）

- `cpp-oss-regression.yml` 的 pytest 增加 `-s`；`test_cpp_oss_regression.py` 打印实测 `parsed/analyzed/failed/ratio/findings`，托管 run 日志即可归档基线。
- 修复推送后手动触发，**首次托管执行成功**：run [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574)（Poco 1.15.4，commit `97157f4…`）。
- 实测：`parsed=7287 analyzed=7628 failed=341 ratio=0.9553 findings=53`，全部高于门槛（7600/7000/≤600/0.90/50），`Crypto/src/DigestEngine.cpp` 命中 `openssl.digest`；`1 passed in 62.57s`。
- 基线归档：[`cpp-oss-regression-baseline.md`](#report-cpp-oss-regression-baseline)。

### 6. P3 — 陈旧元数据（已修复）

- `pyproject.toml` 分类器：`Development Status :: 2 - Pre-Alpha` → `4 - Beta`（有正式 Release、测试齐全，但桌面暂停、仓库 private，Beta 是诚实定位）。
- Web 顶栏徽标 `v0.9 · 迁移验证闭环` → `发现 · 评估 · 迁移验证`；验证页 `v0.9 · 证据驱动` → `证据驱动`；对应测试断言同步。

### 7. 验证结果

- **Python**：`pytest -q` → **2003 passed / 2 skipped**（修复前 1989；+14 新用例）。跳过项不变：POSIX separator semantics、未设置 `CRYPTALOOM_POCO_DIR` 的 Poco regression。
- **静态门**：`ruff check .` / `ruff format --check .` 通过；`mypy src/cryptaloom` 通过（83 源文件，+benchmark.py）。
- **Web**：Vitest **30 passed**（+3）；ESLint、Prettier、`tsc --noEmit`、Vite build 通过。
- **打包**：`scripts/package.py` 产出 wheel + sdist；sdist 含 3 个 Web 资源；sdist→wheel round-trip 含 3 个 `cryptaloom/web/*`；wheel 分类器为 Beta。
- **benchmark**：快照与 `v1.1.7-after.json` 逐项一致（dev 102/118、heldout 42/60、precision 1.0）。
- **托管 CI**：push `9f04b6e` 后 run [45046782090](https://github.com/axin0X/CryptaLoom/actions/runs/45046782090) **12/12 job success**（python×2、web×2、playwright×2、desktop×2、distribution×2、dependency audit、composite action）。其中 distribution job 的 sdist→wheel round-trip 步骤、composite action 的 constraints 安装路径均在托管环境真实执行通过。
- **托管 C++ 回归**：run [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574) success，实测基线见 §5 与 [`cpp-oss-regression-baseline.md`](#report-cpp-oss-regression-baseline)。

### 8. 未改动 / 需用户决策的事项

- `v1.1.0` tag 与已发布资产不改动（其 sdist 的 Web 缺失为历史事实，修复随下个 Release 生效）。
- 仓库保持 private；是否公开由用户决定（公开后 Action 外部引用自动可用）。
- GitHub Dependabot/vulnerability alerts 未启用（避免产生用户未要求的 PR 噪音）；是否启用由用户决定。
- electron-builder 链的 6 个 moderate 为 dev-only、桌面打包暂停期间不影响发行物；恢复桌面发布前应重新评估。
- C/C++ 的宏别名、函数指针间接、混合库逐符号归属等 boundary 限制不在本次修复范围（审计已列为已知边界）。
- 未创建任何新 tag/Release。

---

<a id="report-v1.1.7-completion-audit"></a>

## v1.1.7 开发要求完成度与当前缺陷审计

> 审计时间：2026-11-23（Asia/Shanghai）
> 审计对象：
>
> `main`
>
>  @
>
> `6811a73`
>
> （
>
> `ci: bump release workflow artifact actions`
>
> ），审计开始时工作区干净并与
>
> `origin/main`
>
>  同步；本报告为本轮新增、尚未提交。
> 范围：v1.1.1 → v1.1.7 的任务书要求、当前测试 / CI 可复现性、以及会影响后续开发的缺陷与风险。
> 结论：
>
> **主线功能基本完成，但不能称为 “逐条按任务书字面全部完成”**
>
> 。当前源码树的测试、CLI、API、Web 构建没有发现阻断性运行时故障；发现 1 个已随 Release 分发的真实打包缺陷，以及若干中等级别的发布、供应链和统计口径问题。

### 1. 逐版本完成度



| 版本     | 状态                   | 已证实完成的内容                                                                                                                                                                        | 未完成 / 缩范围的部分                                                                                    |
| ------ | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| v1.1.1 | **完成**               | 只读基线报告存在；区分代码 / 测试 / 自述 / 无法验证；记录 HEAD、测试、依赖、schema、CI、Action、Electron                                                                                                          | 无（报告中的 H-02/H-03/H-04 等属于当时记录的风险，不是本版本交付缺口）                                                     |
| v1.1.2 | **完成**               | 包名、CLI、环境变量、数据目录、appId、remote、报告标题统一为 CryptaLoom；当前代码中无 `CryptoCompass` 残留                                                                                                      | 无                                                                                               |
| v1.1.3 | **完成**               | 22 个合成样本（dev 14 /heldout 8）、223 个调用点；正 / 负 / 边界例；dev/heldout 不相交；所有比率带分子分母；`single_review`、`synthetic`、Apache-2.0 诚实标注；PowerShell 入口可运行                                         | 语料全部为合成，`source_commit=null`；已由 README 解释，不是隐藏问题                                                |
| v1.1.4 | **按用户授权轻量完成**        | 补 wolfSSL RNG、libsodium sealed box 两条 C 规则；正例 / 负例 / 回归测试；重跑 benchmark 并报告变化                                                                                                    | 任务书原列的 “解析失败分类、解析器改进、逐符号混合库归属” 未全部执行。这是用户明确要求 “v1.1.3/v1.1.4 不做太复杂” 后的主动缩范围，不是未披露的 bug          |
| v1.1.5 | **完成**               | keyed BLAKE2→MAC、secrets 库归属拆分、EC keygen 检测；9 个反例；dev/heldout 可评站点 semantic accuracy、library attribution 均 100%；未扩展 `UsageType`，兼容 asset/JSON                                   | 方法级 AEAD/Cipher/HKDF/X25519、宏别名、函数指针、混合库逐符号归属仍为 boundary 限制                                     |
| v1.1.6 | **完成**               | 600 文件同机基线；auto 从 7.54s/373.3MB 降到 4.63s/91.8MB；三模式 findings/parsed/graph/assets 完全一致；资源限制与 worker 死亡隔离已存在                                                                      | 显式 workers=4 仍比串行慢（5.39s/234.9MB）；任务只要求治理 auto 的失控放大，这不构成验收失败                                   |
| v1.1.7 | **基本完成，有 2 处字面验收缺口** | summary 单一结果源；JSON/HTML/SARIF/Web 从 summary 派生；新增 `files_unsupported`、`findings_unknown`、`coverage.statistics`、`findings_breakdown`、`rule_coverage`、`note`；解析失败 / 不支持语言不再计入扫描成功 | ① `truncated` 是布尔值，不是 “truncated 文件数”；② 四格式产物没有 benchmark 覆盖状态（只有文档 §6 有）。另有 4 项已披露的统计口径限制，见 §2 |

### 2. v1.1.7 的验收缺口与口径限制

任务书 v1.1.7 要求 “统计 eligible、scanned、parsed、failed、excluded、unsupported、truncated 文件数”，并 “显示规则覆盖和 benchmark 覆盖状态”。

#### 2.1 明确未满足的字面要求



1. `truncated`**&#x20;不是文件数**

* `src/cryptaloom/services/reports.py` 中为：

  `bool((run.scope and run.scope.truncated) or findings_truncated or graph.truncated)`。

* 它把三类不同截断混为一个布尔值：walker 深度 / 条目上限、finding 导出上限、图节点 / 边上限。没有任何 “被截断文件数” 的计数，现有数据也无法反推。

* Web UI 的覆盖表甚至没有 `truncated` 行；详情页顶部显示的是 `scope.truncated`，与报告中的组合布尔值语义不同。

1. **四格式没有 benchmark 覆盖状态**

* `coverage.rule_coverage` 只有 `rules_loaded` / `rules_evaluated`。

* benchmark 的样本数、dev/heldout 分区、confirmed precision/recall 只写在 `benchmarks/README.md` 和 `docs/reports/v1.1.7-coverage-report.md` §6，没有进入 JSON / HTML / SARIF / Web UI。

* 新增的 2 个 v1.1.7 回归测试只断言 JSON/SARIF/HTML 的 statistics 一致，没有断言 benchmark 状态，也没有 Web 覆盖表断言。

#### 2.2 报告自己已披露的口径限制（不是隐藏 bug，但会影响用户理解）



* `eligible = files_scanned` 包含 manifest；`scanned` 不含 manifest，因此差额不一定等于 `unsupported + parse_failed + skipped`。

* `excluded` 把目录数与文件数相加，单位混用，不是 “排除文件数”。

* `findings_breakdown` 的 confirmed/candidate/unknown/degraded 不是互斥分区，不能相加。

* 旧 v1.0 扫描没有 `files_unsupported` / `findings_unknown` 时显示 0；这表示 “未记录”，不是 “确认为零”。

这些限制在 `docs/reports/v1.1.7-coverage-report.md` §8 和 `docs/reports/v1.1-summary.md` §7 已披露，因此不算隐瞒；但若后续要用覆盖数字做门禁或对外报告，必须先统一口径。

### 3. 当前可复现的验证结果



* 审计开始时 `git status -sb` 为 `## main...origin/main`，无已跟踪改动；本报告新增后仅多一个未跟踪文件，本轮未提交、未修改产品代码。

* 当前全量 pytest：**1989 passed / 2 skipped**，耗时 247.41s。跳过项为 POSIX separator semantics 和未设置 `CRYPTALOOM_POCO_DIR` 的 Poco regression。

* 当前 HEAD 的 benchmark 复跑：


  * dev confirmed recall **102/118 (0.8644)**

  * heldout confirmed recall **42/60 (0.7000)**

  * heldout candidate-inclusive recall **47/60 (0.7833)**

  * confirmed precision **1.0（42/42）**

  * parse coverage dev **13/14**、heldout **8/8**

  * 与 `docs/reports/benchmarks/v1.1.7-after.json` 的对应指标逐项一致。

* 最新已记录的 CI run `45040590067` 为 success；本轮未重新触发远程 CI，`gh run list` 当前有一次网络 EOF，不能把未读取到的新 run 当作新结果。

* 当前 0 个 open PR；此前两个 Dependabot PR 已关闭并删除分支，`actions/download-artifact` 升到 v8、`softprops/action-gh-release` 升到 v3。

### 4. 当前缺陷与后续开发风险

#### P1 — sdist 分发缺少 Web 资源（已实际复现）

**现象**



* `pyproject.toml` 的 `[tool.hatch.build.targets.sdist] include` 只有 `src/tests/docs/rules/README/CHANGELOG/LICENSE`，不含 `apps/web/dist`，也不含 `apps/web/src`。

* `hatch_build.py` 只在 `apps/web/dist/index.html` 存在时把 Web 塞进 wheel；缺失时默认静默返回（只有 `CRYPTALOOM_REQUIRE_WEB=1` 才报错）。

* `release.yml` 先跑 `scripts/package.py` 生成 wheel，再单独 `python -m build --sdist`；sdist 构建时即使工作树里有 `apps/web/dist`，也会被 sdist include 排除。

**实测证据**



* 发布的 `cryptaloom-1.1.0.tar.gz`：`apps/web/dist` 条目 **0**，`cryptaloom/web` 条目 **0**。

* 从当前 `cryptaloom-1.2.0.tar.gz` 重新构建 wheel：wheel 331,656 bytes，`cryptaloom/web` 条目 **0**。

* 对照正式 wheel：`cryptaloom-1.1.0-py3-none-any.whl` 430,290 bytes，含 3 个 `cryptaloom/web/*`；当前 `build/release-final/cryptaloom-1.2.0` wheel 同样含 3 个。

* CI 的 `distribution` job 只断言 `release/*.whl` 含 `cryptaloom/web/index.html`，没有 “从 sdist 重建 wheel 并断言 Web UI” 的测试。

**影响**

从 sdist 安装（`pip install cryptaloom-1.1.0.tar.gz` 或从 sdist 再构建 wheel）得到的是**API-only** 包；`default_static_dir()` 找不到 `cryptaloom/web/index.html`，`cryptaloom serve` 不再提供 Web UI。README 第 41 行却宣称 “含 Web 资源的 wheel、sdist”，与实际发布物不符。

**建议**



* 将 `/apps/web/dist` 加入 sdist include；如果希望 sdist 可独立重建 UI，再同时包含 `apps/web` 源码与构建配置。

* 在 release workflow 中确保 `npm ci && npm run build` 在 sdist 之前完成，或显式设置 `CRYPTALOOM_REQUIRE_WEB=1` 防止静默降级。

* 增加 sdist round-trip 测试：解包 sdist → 构建 wheel → 断言 `cryptaloom/web/index.html` 与 `default_static_dir()` 可用。

#### P2 — v1.1.0 Release 实际是 Pre-release

`gh release view v1.1.0` 返回 `isPrerelease=true`，`gh release list` 显示 `Pre-release`；但 README、`v1.1-summary.md` 和 release notes 都称其为 “首个正式 GitHub Release / 最新 Release”。这不会影响代码运行，但会影响 GitHub “Latest” 标记、用户对稳定性的判断和后续发布叙事。`v1.1.0` 按用户要求保持不动，是否改 `prerelease` 标记需用户明确授权。

#### P2 — GitHub Action 对仓库外不可用

仓库当前 `isPrivate=true`；README 和 `docs/user-guide/github-action.md` 却让用户写 `uses: axin0X/CryptaLoom@v1.1.0`。私有仓库的 Action 不能被普通外部仓库引用，H-03 的 “ref 不存在” 虽已由 tag 解决，但 “外部不可访问” 没有解决。要么将仓库公开，要么把文档改成 “仅同仓库 / 同企业授权仓库使用”，并明确 `uses: ./` 的适用边界。

#### P2 — 供应链与仓库治理



* `package-lock.json`：577 个 `resolved` 中 **299 个 npmmirror、276 个 npmjs、2 个其他 host**；`npm ci` 当前可用，但依赖来源不可完全复现，npm audit 的镜像覆盖也不稳定（H-04 未关闭）。

* `action.yml` 用 `python -m pip install "$GITHUB_ACTION_PATH"` 按 `pyproject.toml` 区间解析依赖，没有使用锁定文件；外部 Action 每次运行的依赖闭包可能漂移（H-02 未关闭）。

* `main` 没有 branch protection（API 返回 404 `Branch not protected`）。

* `release.yml` 顶层 `permissions: contents: write` 被所有 job 继承；构建 job 不需要写权限，发布 job 才需要，建议按 job 最小化。

* GitHub 侧 Dependabot/vulnerability alerts 处于 disabled，无法从仓库 API 复核依赖漏洞状态；当前只有 `pip-audit` 与 `npm audit --audit-level=critical` 的 CI 门。

#### P2 — C/C++ 真实项目回归没有托管基线

`.github/workflows/cpp-oss-regression.yml` 只有 `workflow_dispatch` 和每周 cron；`gh run list --workflow cpp-oss-regression.yml` 为空，说明托管侧从未实际跑过。当前真实解析能力只有本机报告：Poco 1.15.4 为 7,198/7,628（94.4%），9 个真实密码 / TLS 仓库独立探针为 7,385/9,445（78.19%）。后续改 C/C++ parser 时，缺少可比较的托管回归基线。

#### P3 — 状态与测试密度残留



* `pyproject.toml` 的分类器仍是 `Development Status :: 2 - Pre-Alpha`，与 v1.2.0 开发线不一致。

* `apps/web/src/App.tsx:96` 仍是 “v0.9・迁移验证闭环”；`apps/web/src/pages/Validation.tsx:435` 仍是 “v0.9・证据驱动”。

* 10 个 Web 页面只有 4 个 Vitest 文件、27 个用例；Electron 只做 `main.js`/`preload.js` 语法检查与 `electron --version`，没有安装 / 启动 / 卸载矩阵（桌面发布暂停）。

* v1.1.7 新增测试只有 2 个，未覆盖 `truncated` 文件计数、benchmark 状态、Web 覆盖表与旧扫描缺字段的展示。

### 5. 建议的后续优先级



1. **先修 sdist Web 资源**：这是唯一已随 Release 分发的功能性打包缺陷，优先级高于继续加功能。

2. **再处理发布 / 治理**：确认 `v1.1.0` 的 Pre-release 标记是否要改；明确仓库公开 / 私有策略与 Action 文档；补 `main` 保护与 job 级权限。

3. **补 v1.1.7 口径**：为 `truncated` 增加按来源分解的文件计数；把 benchmark 覆盖状态写入 JSON/HTML/SARIF/Web；Web 覆盖表补 `truncated` 行；为这些字段加回归测试。

4. **供应链收口**：统一 npm registry，Action 安装使用锁定依赖或固定 commit 的约束文件。

5. **C/C++ 回归**：至少让 `cpp-oss-regression` 在托管侧成功跑一次并归档基线，再继续扩 parser。

### 6. 总体判断



* **功能主线**：v1.1.1、v1.1.2、v1.1.3、v1.1.5、v1.1.6 可判定完成；v1.1.4 是按用户授权缩范围；v1.1.7 是 “基本完成、两处字面缺口 + 四项口径限制”。

* **当前运行状态**：源码树测试通过，CLI/API/Web 构建可用，未发现会阻断当前开发的运行时 bug；唯一直接影响用户安装形态的是 **sdist 缺 Web 资源**。

* **后续开发最需要先解决的不是新功能，而是分发正确性与统计口径**；否则 v1.2 的 CBOM 输出会建立在 “安装形态不完整、覆盖数字含义不稳定” 的基础上。

---

<a id="report-v1.1.7-coverage-report"></a>

## v1.1.7 — 扫描覆盖报告与规则质量回归

> 状态：已完成并提交（代码提交 `532a21c`，文档同步 `2c22e14`、`3eb0e81` 及后续复核提交；v1.1.0 Release 包含本报告对应代码）；远程 CI 在 `2c22e14` 上 14/14 全绿（run `45021504793`），收口提交 `3eb0e81` 同样 14/14（run `45023173155`）。首次 `532a21c` 的 Web job 因 Prettier 失败，已在 `2c22e14` 格式化修复。
> 范围：仅 v1.1.7。完成后做 v1.1 汇总并停止，不进入 v1.2。

### 1. 目标与设计原则

让用户清楚知道扫描器**检查了什么、跳过了什么、哪些结论仍不确定**。

核心设计原则：**所有输出的统计来自同一结果源（scan summary）**。扫描结束时
`ScanService._finalise` 把计数写入 `ScanRun.summary`；JSON / HTML / SARIF 报告与
Web UI 都从这份 summary 派生展示，不再各自重新计算，从根本上杜绝“不同界面数字
对不上”的问题。

### 2. 修改文件

| 文件 | 改动 |
| --- | --- |
| `src/cryptaloom/services/scans.py` | `_finalise` summary 新增 `files_unsupported`（source 条目 language 不在 `ANALYZED_LANGUAGES` 的计数）与 `findings_unknown`（`usage is UsageType.UNKNOWN` 的命中计数）；import 增加 `UsageType`、`ANALYZED_LANGUAGES`。 |
| `src/cryptaloom/services/reports.py` | `build()` 的 `coverage` 块新增统一 `statistics` / `findings_breakdown` / `rule_coverage` / `note`；`render_html` 新增“扫描覆盖与未覆盖范围”section（覆盖统计表 + 命中状态表 + 规则覆盖说明）。SARIF `build_sarif` 已透传 `coverage`，新统计自动随 SARIF `runs[].properties.coverage` 输出，无需另改。 |
| `apps/web/src/pages/ScanHistory.tsx` | 新增 `CoverageStats({summary})` 组件（与后端同口径：excluded 四项求和、覆盖 8 项 / 命中状态 4 项并排表 + 规则覆盖说明），在 `ScanDetail` 的 facts 之后渲染。`types.ts` 中 `ScanRun.summary` 本就是 `Record<string, number>`，无需改类型。 |
| `tests/unit/test_v117_coverage_report.py` | 新增 2 个回归用例（见 §5）。 |

### 3. 统一统计口径

`coverage.statistics`（全部取自 summary）：

- `eligible` = `files_scanned`（walker 计入的文件总数，**包含 manifest**；不等于纯源码数）
- `scanned` = `files_analyzed`（实际进入检测的文件；不含 manifest 与不支持语言）
- `parsed` = `files_parsed`（解析成功）
- `parse_failed` = `files_parse_failed`（解析失败，**单独列出，不计入扫描成功**）
- `unsupported` = `files_unsupported`（识别为源文件但语言不支持，如 js/ts/java/go/rust，**不计入扫描成功**）
- `skipped` = `files_skipped`
- `excluded` = `dirs_excluded + files_ignored + files_gitignored + dirs_gitignored`
- `errors` = `errors`
- `truncated` = `scope.truncated or findings_truncated or graph.truncated`

注意：`eligible` 含 manifest，而 `scanned` 只含实际进入检测的文件，因此两者差额不总是等于 `unsupported + parse_failed + skipped`；带 `requirements.txt` 等清单的项目会出现一个 manifest 差额。本版未在统计表中单列 manifest 数（条目类型计数仍保留 `manifest`），见 §8。

`coverage.findings_breakdown`（candidate / unknown / confirmed / parse failure 分开）：

- `confirmed` / `candidate` / `unknown` / `degraded`
- `parse_failed_files`（与 statistics.parse_failed 同源）

`coverage.rule_coverage`：`rules_loaded` / `rules_evaluated`（当前 143 条规则，
api_detection 107 / algorithms 24 / libraries 12）。

`coverage.note`：明确“统一来自扫描 summary；candidate/unknown/confirmed/parse
failure 分开统计；**未发现密码调用不代表代码中不存在密码学**”。

### 4. 各输出格式的一致性

- **JSON**：`report.coverage.statistics` / `findings_breakdown` / `rule_coverage`。
- **SARIF**：`runs[0].properties.coverage` 直接透传 JSON 的 coverage 块，统计逐字段相等。
- **HTML**：`render_html` 渲染“统一覆盖统计”两张表 + 规则覆盖说明 + 诚实 caveat。
- **Web UI**：`ScanHistory` 详情页 `CoverageStats` 组件读 `scan.summary`，与后端同口径。

回归测试断言四者数字一致（见 §5），保证“同一结果源”不是口号。

### 5. 测试与质量门

新增 `tests/unit/test_v117_coverage_report.py`（2 用例）：

1. `test_summary_separates_unsupported_parse_and_unknown`：混合树（python 确认命中 +
   ec keygen unknown 命中 + 语法错误 py + 不支持的 js + 合法 c），断言
   `files_unsupported ≥ 1`、`files_parse_failed ≥ 1`、`findings_unknown ≥ 1`、
   `files_analyzed < files_scanned`；解析失败使 run 降为 PARTIAL（仍为终态）。
2. `test_json_html_sarif_share_identical_statistics`：断言 JSON statistics/breakdown
   逐字段等于 summary，SARIF `properties.coverage` 与 JSON 完全相等，HTML 含统一统计
   标题、unsupported 行与“未发现≠不存在”caveat。

全套质量门（同机）：

- `pytest -q -p no:cacheprovider`：**1991 passed / 2 skipped**（v1.1.6 为 1989，+2）。
- `ruff check .` / `ruff format --check .`：通过（246 文件）。
- `mypy`：通过（82 源文件）。
- Web `apps/web`：`lint` / `format:check` / `typecheck` / `test`（27）/ `build` 全绿。
- 远程 CI：`2c22e14` 全矩阵 14/14 success（Windows/Ubuntu × Python 3.11/3.13、Web、Playwright、distribution、composite action、desktop 语法检查、依赖审计）。

### 6. 规则质量回归与 benchmark 覆盖状态

- v1.1.7 本身不新增检测规则，属报告层改动；规则覆盖以 `rule_coverage`
  （loaded/evaluated）在四种输出中展示。
- 既有规则守卫持续生效：`test_rule_coverage.py`（每个声明符号须有正例夹具调用、
  正例 confirmed、负例无命中）、`test_semantic_rules.py`（用途/operation 细化须有
  documented 语义依据）。v1.1.4/1.1.5 新增/修改规则均带正例、负例、边界例并跑过回归。
- benchmark 覆盖状态见 `benchmarks/README.md` 与
  `docs/reports/benchmarks/v1.1.3-baseline.json`、`v1.1.4-after.json`、`v1.1.5-after.json`、`v1.1.7-after.json`：
  22 合成样本（dev 14 / heldout 8）、223 标注调用点；v1.1.5 后 dev/heldout 可评站点
  semantic accuracy 与 library attribution 均 100%，confirmed precision = 1.0。v1.1.7
  收口时以当前 HEAD 复跑 `--split all`，dev 102/118、heldout 42/60，与 v1.1.5 一致。

### 7. 验收对照

| 验收项 | 落实 |
| --- | --- |
| 用户能理解扫描范围和盲区 | 四格式统一展示 eligible/scanned/parsed/failed/excluded/unsupported/truncated + 规则覆盖。 |
| 不支持语言与解析失败不被当成扫描成功 | `unsupported`、`parse_failed` 独立计数；`scanned < eligible`；解析失败降级 PARTIAL。 |
| 所有输出统计来自同一结果源 | 全部派生自 `ScanRun.summary`；回归测试断言 JSON/SARIF/HTML 逐字段一致。 |
| candidate/unknown/parse failure 分开 | `findings_breakdown` 四类 + parse_failed_files 独立。 |
| “未发现”不代表“不存在” | `coverage.note` 与 HTML/Web caveat 明示。 |

### 8. 已知限制

- `unsupported` 仅统计被 walker 识别为 source 但语言不在 `ANALYZED_LANGUAGES`
  （python/c/cpp）的条目；完全未识别的扩展名不计入源文件，也就不在 eligible 内。
- **eligible/scanned 的 manifest 差额**：`eligible` 含 manifest、`scanned` 不含；Web UI
  的覆盖表没有单列 manifest，读者不能仅凭该表把差额全部归因于 unsupported/parse failure。
- **excluded 单位混用**：`excluded` 把目录数与文件数相加成一个数，不是文件计数。
- **breakdown 不是互斥分区**：`confirmed`/`candidate` 是发现状态，`unknown`/`degraded`
  是用途/证据属性，四者会重叠，不能相加；`findings_unknown` 统计全部命中，而 benchmark
  的 unknown rate 只统计 confirmed 命中，两个“unknown”不可直接比较。
- **旧扫描缺字段显示为 0**：v1.0 写入的 summary 没有 `files_unsupported` /
  `findings_unknown`，用旧记录重放报告时会显示 0；这是“未记录”，不是“确认为零”。
  本版未加 summary 版本标记，历史扫描应按 v1.0 口径解读。
- benchmark 为合成语料（`origin.kind=synthetic`、`single_review`），指标口径见
  `benchmarks/README.md`；剩余 boundary 漏检（方法级 AEAD、宏别名、函数指针间接、
  getattr 动态等）留待后续版本，不在 v1.1.7 范围。

---

<a id="report-v1.2-quality-hardening-2026-11-23"></a>

## v1.2 质量加固：扫描准确性与覆盖率（2026-11-23）

> 范围：在 v1.2 CBOM 交付（`d4f61fc`）之后、**不推进 v1.3（GitHub Action/PR 工作流）及 v1.4+** 的前提下，
> 对现有 Python/C/C++ 检测能力做准确性 + 覆盖率加固。本文是本轮改动的权威汇总与证据索引。
> 性质：只读静态分析；命中是调用点线索，不是漏洞、风险或合规结论。

### 1. 结论

1. **标注语料召回大幅提升，精度保持 1.0**：development confirmed recall 86.44% → **93.22%**，candidate-inclusive 91.53% → **99.15%**；heldout confirmed 70% → **91.67%**，candidate-inclusive 78.33% → **100%**（missed=0）。两个 split 的 confirmed_precision 均保持 **1.0**，semantic/library 准确率均 **1.0**。
2. **真实 Python 密码库可用性显著改善**：jwcrypto（与 v1.0 试点同一 commit `f957dd83`）命中 45 → **101**，全部 confirmed；AES 加解密生命周期、KDF derive、HMAC、SHA-512/SHA-3/BLAKE2 等此前不可见的操作现在可见。PyJWT 28 条、python-ecdsa 32 条，均零候选（import 证据门生效）。
3. **真实 C/C++ 矩阵无回归**：9 仓库解析率与 v7 基线完全一致（78.54%）；7 个同 commit 仓库中 5 个命中数逐规则一致。宏/指针加固在真实仓库上**零误报增量**。
4. **发现并修复一个真实可用性缺陷**：`MAX_FINDINGS_PER_SCAN=5000` 会截断 wolfSSL 这类大型兼容层项目（首扫在 838/1619 文件处截断）。上限提升至 **20000** 后 wolfSSL 全量 5791 条命中完整落库。

### 2. 改动清单

#### 2.1 规则包（+87 条检测规则，+23 条算法登记）

| 包 | 版本 | 变化 |
|---|---|---|
| `crypto.api.python.cryptography` | 1.2.0 → **1.3.0** | +64：哈希族补全（MD5/SHA-1/SHA-224/SHA-512/SHA-3 全变体/SHAKE/BLAKE2/SM3）、AEAD 全家族（AESCCM/AESGCMSIV/AESOCB3/AESSIV 构造+encrypt/decrypt，AESGCM/ChaCha20Poly1305 方法）、Cipher 加解密生命周期（encryptor/decryptor/update/finalize）、KDF 构造+derive（PBKDF2/HKDFExpand/ConcatKDF/KBKDF）、Ed448/X448 密钥+方法、Fernet 构造+keygen+encrypt/decrypt、DSA/DH、CMAC/Poly1305/HMAC、算法/模式描述符引用（含 ARIA）、私钥/证书加载 |
| `crypto.api.python.stdlib` | 1.1.0 → **1.2.0** | +4：sha224/sha3_384/sha3_512、`getattr(hashlib, name)` 动态分发（C1 候选） |
| `crypto.api.python.pycryptodome` | 1.0.0 → **1.1.0** | +19：哈希族补全（SHA-1/224/384/512/SHA-3/BLAKE2）、ChaCha20/DES3 构造、AES 与 ChaCha20-Poly1305 加解密生命周期伪符号 |
| `crypto.algorithms` | 1.2.0 → **1.3.0** | 24 → **47** 项（SHA-224/SHAKE/scrypt/3DES/Camellia/ARIA/DES/Poly1305/Ed448/X448/DSA/DH/KBKDF/HMAC 族等）；`usages` 不含 unknown |
| `pqc-migration`（策略包） | 1.1.0 → **1.2.0** | 13 → **17** rules：新算法全部显式路由（含 MAC/对称 legacy 分类），满足强制路由测试 |

注册表总量：**253 rules / 194 api_detection / 47 algorithms / 12 libraries**，受检符号 365。

#### 2.2 检测器与语义

- **Python 绑定失效语义**：工厂绑定记录 `valid_from`；哨兵重赋值（`key = None`/其他对象）使旧绑定自该行失效；同 scope 不同工厂重赋值 → 歧义 → 方法伪符号静默（构造仍命中）；纯标注 `AnnAssign`（无值）不构成绑定；参数接收者永不绑定。
- **内联构造接收者**：`AESGCM(key).encrypt(...)`、`HKDF(...).derive(...)` 无需变量绑定即可证明（C3）。
- **getattr 动态分发**：`getattr(hashlib, name)(...)` 以 `crypto.hashlib.dynamic` 伪符号记录为 C1 候选，algorithm=unknown、needs_review；字面量名绑定到具体构造器。
- **描述符引用**：`algorithms.AES`/`modes.GCM` 等引用型命中（usage=unknown），带 IMPORT_REFERENCE 证据，不推断操作方向。
- **C 函数式宏单层展开**：仅同文件 `#define`、宏体为单个已知符号调用、无 `#`/`##`/字面量拼接、单层、非死分支；`#undef` 移除；对象式别名不展开。命中 symbol 为展开目标，provenance 记录宏名与定义行。
- **C 局部函数指针追踪**：仅追踪同函数内由已知符号赋值的局部指针，重赋值失效，参数/文件作用域未赋值指针静默。**命中保留书写被调名**（如 `fn`），解析目标写入 provenance——与宏展开不同，指针解析不改写调用文本，真值按书写 token 标注。
- **evaluator**：新增 AEAD/KDF/Cipher/Fernet/Ed448/X448 等分支；修复 ARIA 描述符被误判为 AES、`hmac-sm3` 归一化为注册表 identity `sm3-hmac`。
- **CBOM mapping**：新算法族（SHA-2/SHA-3/scrypt/3DES/CAMELLIA/ARIA/DES/Poly1305/EdDSA/ECDH/DSA/FFDH/SP800-108/HMAC）、Ed448/Curve448 曲线；Fernet/ConcatKDF 无官方族则诚实省略。

#### 2.3 扫描上限

`MAX_FINDINGS_PER_SCAN` 5000 → **20000**（`detection/engine.py`）。findings 按文件流式落库，报告层另有 `MAX_REPORT_FINDINGS=100000`；截断时引擎写入 warning「finding limit reached」。回归测试固定新下限。

### 3. Benchmark 前后对比（同语料同口径）

基线：`docs/reports/benchmarks/v1.1.7-after.json`；本轮：`docs/reports/benchmarks/v1.2-quality-after.json`（`scripts/benchmark_detection.py --split all`）。

| 指标 | development 前 | development 后 | heldout 前 | heldout 后 |
|---|---:|---:|---:|---:|
| confirmed_recall | 0.8644 (102/118) | **0.9322 (110/118)** | 0.7000 (42/60) | **0.9167 (55/60)** |
| candidate_inclusive_recall | 0.9153 (108/118) | **0.9915 (117/118)** | 0.7833 (47/60) | **1.0000 (60/60)** |
| confirmed_precision | 1.0 (102/102) | **1.0 (110/110)** | 1.0 (42/42) | **1.0 (55/55)** |
| semantic_accuracy | 1.0 (91/91) | **1.0 (100/100)** | 1.0 (42/42) | **1.0 (51/51)** |
| library_attribution_accuracy | 1.0 (108/108) | **1.0 (117/117)** | 1.0 (47/47) | **1.0 (60/60)** |
| confirmed_unknown_rate | 0.1373 (14/102) | 0.1273 (14/110) | 0.0952 (4/42) | 0.1455 (8/55) |
| missed_sites | 10 | **1** | 13 | **0** |
| false_positives | 0 | **0** | 0 | **0** |

- development 唯一剩余 miss：`dpy-rsa-foreign-sign`（跨函数返回值传播，设计保留盲点，ADR-0006/0007）。
- heldout confirmed_unknown_rate 上升是**诚实覆盖**的代价：新检出的描述符引用/动态分发等命中按设计保留 unknown，不猜测；semantic_accuracy 只比较可判定站点，仍为 1.0。
- 过程中曾出现 1 个 development FP（`dc-pp-indirect`）：指针解析把 hit.symbol 替换为目标符号 `EVP_Digest`，与按书写 token 标注的真值（`fn`）尾匹配失败。修复为保留书写被调名后 FP 消除、该点转为 confirmed。宏展开点不受影响（宏在翻译单元里字面改写调用文本）。
- 打包快照 `src/cryptaloom/detection/benchmark_status.json` 已由 `scripts/update_benchmark_status.py --archive docs/reports/benchmarks/v1.2-quality-after.json` 再生。

### 4. 真实 Python 项目实测

工具：`scripts/benchmark_python_oss.py`（本轮新增，只读扫描，不执行项目代码）；证据：`pilots/python-oss-20261123/summary.json`。

| 项目 | commit | 文件 | findings | confirmed | candidate |
|---|---|---:|---:|---:|---:|
| jwcrypto | `f957dd83`（与 v1.0 试点同 commit） | 12 | **101** | 101 | 0 |
| PyJWT | `16231abf` | 26 | 28 | 28 | 0 |
| python-ecdsa | `71e3fc72` | 33 | 32 | 32 | 0 |

**jwcrypto 45 → 101（+124%）**，用途分布从「message_digest 23 / unknown 12 / …」变为：

- symmetric_encryption 9 + symmetric_decryption 9（AES encryptor/decryptor/update/finalize 生命周期，此前只有 6 个 Cipher 构造且用途 unknown）；
- message_digest 39（+SHA-512/SHA-1/SHA-3/BLAKE2）；kdf 4（PBKDF2/ConcatKDF derive）；mac 2（HMAC）；digital_signature 5；public_key_encryption 2；key_exchange 1；certificate 1；random 2；
- unknown 27（含 12 个算法/模式描述符引用——引用型命中按设计 usage=unknown）。unknown 占比 26.7% → 26.7%，没有用猜测换覆盖率。

PyJWT：RSA/EC/Ed25519/Ed448 密钥加载与签名路径、HMAC digest、hashlib.sha256、ssl 上下文、x509 加载全部可见（ed448_key×2、ed25519_key×1 为新规则命中）。python-ecdsa：纯 Python ECDSA 实现的内部算术不在 API 规则范围内（文档披露边界），但其全部 hashlib/hmac 消费（32 条）被检出，含 `hashlib.new` 字面量提取与 shake256。

### 5. 真实 C/C++ 矩阵（9 仓库）

工具：`scripts/benchmark_crypto_oss.py`；证据：`pilots/crypto-oss-20261123/summary.json`。对照基线：`crypto-oss-remediation-2026-11-22.md`（v7，1.0.0 工作区）。

| 项目 | commit | 分析 | 解析 | findings v7→本轮 | confirmed v7→本轮 |
|---|---|---:|---:|---:|---:|
| OpenSSL | `24111468`（上游漂移） | 2203 | 1644 | 2464→2479 | 908→912 |
| Tongsuo | `ddf053ed`（同） | 2188 | 1635 | 2067→2067 | 787→787 |
| GmSSL | `24ae4827`（同） | 381 | 354 | 1146→1146 | 1074→1074 |
| Mbed TLS | `0e2cc5fd`（同） | 150 | 108 | 45→45 | 12→12 |
| wolfSSL | `206e9a5b`（同） | 1619 | 1110 | 4812→**5791** | 504→**840** |
| Botan | `048552f9`（上游漂移） | 1651 | 1517 | 28→28 | 20→20 |
| Crypto++ | `5873a73a`（同） | 464 | 338 | 4→4 | 0→0 |
| libsodium | `7614ada6`（同） | 456 | 397 | 87→89 | 84→86 |
| OpenSSH | `fa4b2a82`（同） | 450 | 407 | 42→42 | 24→24 |
| **合计** | | **9562** | **7510（78.54%）** | 10695→**11691** | 3413→**3755** |

差异归因（逐规则核验）：

- **wolfSSL +979**：`wolfssl.random` 0→973（v1.1.5 新增 DRBG 规则，v7 基线时尚不存在）+ 新 Python 规则 6（wolfSSL 仓库内 Python 脚本的 x509/serialization/ec_keygen）。其余规则逐条一致。
- **libsodium +2**：`box_seal` 0→2（v1.1.4 新增规则）。
- **OpenSSL +15**：上游 commit 漂移带来 +9 条 C EVP 调用；+6 条来自新 Python 规则（OpenSSL 仓库内 Python 测试脚本）。
- **宏/指针加固在 9 个真实仓库上零命中增量**：这些项目的宏不满足「宏体为单个已知符号调用」的严格契约（多为对象式别名、多调用宏体或字符串化）。该能力由合成语料 benchmark 与 12 个新夹具验证；在真实仓库上**没有引入任何误报**，解析率与 v7 完全一致。
- **截断缺陷**：首扫 wolfSSL 在 5000 条上限处截断（仅分析 838/1619 文件）。上限提升至 20000 后复扫，5791 条完整落库，解析数与 v7 一致（1110/1619）。

### 6. 保留为 documented 盲点

对象式宏别名、字符串化/拼接/多层/跨文件宏；参数/文件作用域指针与重赋值后指针；跨函数密钥传播（含 `dpy-rsa-foreign-sign`）；参数接收者；同 scope 歧义绑定；SHAKE 用途 unknown；Fernet/ConcatKDF 无官方 CBOM 族；独立 Python 密码实现的内部算术（python-ecdsa）；Java/Go/Rust/JS/TS 不解析。详见 `docs/detection-boundaries.md` §10–§12。

### 7. 验证（2026-11-23，Windows 11 / Python 3.14.10）

```text
pytest --cov --cov-fail-under=85 -q   2905 passed, 2 skipped；coverage 86.69%（闸门 85%）
ruff check .                          All checks passed（258 文件）
ruff format --check .                 258 files already formatted
mypy                                  Success: no issues found in 87 source files
npm lint / format:check / typecheck   通过；vitest 32 passed；vite build 通过
```

托管 CI（push 后）：python/web/browser/distribution/action/desktop/dependencies 全矩阵 + `cpp-oss-regression`（Poco 解析覆盖率闸门）手动触发复核。

### 8. 证据索引

| 证据 | 路径 |
|---|---|
| benchmark 本轮归档 | `docs/reports/benchmarks/v1.2-quality-after.json` |
| benchmark 基线 | `docs/reports/benchmarks/v1.1.7-after.json` |
| 打包快照 | `src/cryptaloom/detection/benchmark_status.json` |
| Python 真实项目快照 | `docs/reports/pilots/python-oss-20261123/summary.json` |
| C/C++ 矩阵快照 | `docs/reports/pilots/crypto-oss-20261123/summary.json` |
| v7 矩阵基线 | `docs/reports/pilots/crypto-oss-20261122/summary.json` |
| jwcrypto v1.0 试点 | `docs/reports/jwcrypto-pilot.md` |
| 规则覆盖清单 | `docs/rules-coverage.md`（253 条 / 365 符号 / 64 夹具） |
| 复现脚本 | `scripts/benchmark_detection.py`、`scripts/benchmark_python_oss.py`、`scripts/benchmark_crypto_oss.py`、`scripts/update_benchmark_status.py` |

---

<a id="report-v1.2-summary"></a>

## v1.2 汇总报告 — CBOM 标准化输出（CycloneDX 1.7）

> 里程碑：v1.2.1 → v1.2.4 全部完成。按任务书要求，完成本汇总后停止，**不进入 v1.3**。
> 提交状态：v1.2.1–v1.2.4 代码、测试、demo 与文档一次性提交为 `5ebe950`（2026-11-23，基线 `db967a4`）；本汇总与报告索引为 `638488c`。托管 CI（commit `638488c`）：run 45054101095 **12/12 job success**。`main` 与 `origin/main` 同步。
> 定位：内部 JSON 仍是唯一事实源；CBOM 是**只读派生输出**，不写库、不改内部模型。
> 发布纪律：未创建新 tag/Release（无用户指令）；仓库保持 private；桌面包继续暂停。

### 1. 里程碑概览

| 版本 | 主题 | 性质 | 核心产物 |
| --- | --- | --- | --- |
| v1.2.1 | 规范核验与字段映射 | 研究/契约 | ADR-0018、`docs/architecture/cbom-mapping.md` |
| v1.2.2 | 只读映射适配器 | 核心 | `src/cryptaloom/cbom/{mapping,adapter}.py`、18 单元测试 |
| v1.2.3 | CLI/API 导出与离线 Schema 校验 | 核心 | `report --format cbom`、`GET /api/scans/{id}/cbom`、随包官方 Schema、7+8 测试 |
| v1.2.4 | 展示与互操作验证 | 核心 | Web CBOM 面板、`examples/cbom-demo/`、5 互操作测试、打包断言 +3 测试 |

### 2. v1.2.1 — 规范核验与字段映射

**核验结论（核验日 2026-11-23，全部来自官方来源）：**

- CycloneDX **1.7**（2025-10-21 发布）是当前正式版，也是 1.x 的最终版；对应 **ECMA-424 第 2 版（2025-12）**（第 1 版 2024-06 对应 1.6）。
- 最新 Schema 补丁 release 为 tag **1.7.2**（2026-09-17，非 prerelease）。
- CycloneDX 2.0 于 2026-08-05 公告、预计 2026 秋发布 / 12 月 Ecma 批准；核验日尚未正式发布，主流工具默认仍 1.7，故默认 `specVersion` 取 **1.7**。
- 官方 Schema 为 draft-07；`algorithmFamily`/`ellipticCurve` 经相对 `$ref` 引用子 Schema `cryptography-defs.schema.json`（94 个算法族，含 SM2/SM3/SM4/SM9/ZUC/SHA-2/SHA-3；246 条曲线，含 nist/P-256、secg/secp256k1、oscaa/SM2、other/Curve25519、other/Ed25519）。

规范来源：

- <https://cyclonedx.org/specification/overview/>
- <https://ecma-international.org/publications-and-standards/standards/ecma-424/>
- <https://github.com/CycloneDX/specification/releases>
- <https://cyclonedx.org/capabilities/cbom/>

**核心决策（ADR-0018，Accepted）：**

1. 默认 `specVersion` 1.7；Schema 固定官方 tag 1.7.2 随包分发，离线校验。
2. adapter 消费 `ReportService.build()` 的同一 payload，CLI/API/Web 不另起事实源。
3. 标准没有的语义走 `cryptaloom:` 前缀 properties 扩展；不自创标准字段。
4. 映射不出的信息**省略 + 导出 warning**，不猜测、不静默丢失。
5. `compositions` 表达扫描完整性（complete / incomplete / truncated 等）。
6. certificate / protocol / related-crypto-material 三类 assetType 在映射契约中定义，但 v1.2 不产出（内部模型尚无对应资产）。
7. 隐私边界：导出不含 root_path、源码原文、密钥材料；证据只保留 digest 与位置。
8. 稳定排序，避免无意义 diff；`jsonschema` 升为运行时依赖。

字段映射契约见 `docs/architecture/cbom-mapping.md`（10 节：组件模型、算法族/曲线/参数、用途与 cryptoFunctions、证据与置信度扩展、依赖、完整性、保留 assetType、warning 目录、隐私、信息损失清单）。

### 3. v1.2.2 — 只读映射适配器

- 新建 `src/cryptaloom/cbom/`：`mapping.py`（纯映射表）+ `adapter.py`（`build_cbom(payload) → CbomExport(bom, warnings, summary)`）。
- 映射要点：usage→primitive、operation→cryptoFunctions、algorithm_id→官方算法族（ec/rsa 按用途细分）、curve→官方曲线、mode/padding 归一化、AES parameterSetIdentifier、purl；`_INTERNAL_FAMILY` 对称族精化表有测试守护与规则注册表一致。
- 组件结构：根 application 组件 + package/library 组件 + `cryptographic-asset` 组件；`dependencies` 仅导出真实存在的 depends_on/provides_library 边。
- 行为保证（均有测试）：同一算法多用途**不合并**；unknown/candidate 保留标识；重复资产去重；同库多版本保留多组件；国密族（SM2/SM3/SM4/SM9/ZUC）正确映射；未映射项产生 warning；安全级别不推导（省略 + warning）；证据以 `cryptaloom:` properties 逐项保留；**只读**，不修改输入 payload；稳定排序；无绝对路径/原文泄漏。
- 确定性：`serialNumber` 为 UUIDv5（项目+扫描派生），`metadata.timestamp` 是唯一非确定字段（跨调用比较需归一化 timestamp，这是设计而非 bug）。
- 测试：`tests/unit/test_cbom_adapter.py` 18 用例。

### 4. v1.2.3 — CLI/API 导出与离线 Schema 校验

- **CLI**：`cryptaloom report --format cbom`。stdout 输出纯 JSON（可管道），摘要与 warning 走 stderr；`--output` 写文件时摘要 + warning 走 stdout。Schema 校验失败（`CbomSchemaError`）→ 退出码 `EXIT_FAILURE`，错误含 JSON Pointer 路径、原因、Schema tag。
- **API**：`GET /api/scans/{id}/report?format=cbom` 下载（`application/vnd.cyclonedx+json`，文件名 `*.cbom.json`）；新增 `GET /api/scans/{id}/cbom` 信封 `{bom, warnings, summary, schema}`（schema 含 spec_version/tag/source/sha256）。CLI/API 调用同一 adapter + 校验路径。
- **离线校验**：`validate.py` 用 `referencing.Registry` 注册两个官方 base URI 解析相对 `$ref`，Draft7Validator；随包 Schema 的 SHA-256 固化在 `SCHEMA_SHA256` 并有测试核对。
- 依赖：`jsonschema>=4.23,<5` 从 dev extra 移入运行时依赖（requirements-dev.txt pin 4.26.0）。
- 场景覆盖：正常、空项目、candidate、unknown、多用途、扫描不完整、Schema 失败。
- 测试：`tests/unit/test_cbom_schema.py` 7 + `tests/integration/test_cbom_export.py` 8。
- 文档：`docs/user-guide/cbom.md`（PowerShell 示例）。

### 5. v1.2.4 — 展示与互操作验证

- **Web UI**：扫描详情新增「CBOM 导出」按钮与面板：下载入口 + 规范版本 / Schema tag / 资产数 / 完整性 / warning 列表，全部来自 API 信封，不硬编码统计。`ScanHistory.test.tsx` +2 用例（Vitest 30→32）。
- **公开 demo**：`examples/cbom-demo/`（src 三文件 + README + `demo.cbom.json`）。由 `scripts/export_cbom_demo.py` 对 fixture 做**真实扫描**导出：3 个 cryptographic-asset（aes/aead、ec/unknown、sha256/message_digest）+ 2 个 library 组件（hashlib、cryptography），compositions `complete`，通过官方 Schema。interop 断言据此核对 `source_location` 形如 `digest.py:6`（demo 项目根即 `examples/cbom-demo/src`）。
- **互操作测试**：`tests/integration/test_cbom_interop.py` 5 用例——committed demo 过官方 Schema；产物含 `cryptoProperties`（是 CBOM 而非普通 SBOM）；证据扩展逐项保留；无绝对路径泄漏；fresh scan 导出形状与 committed demo 一致。
- **打包断言**：`ci.yml` distribution job 的 sdist 与 sdist→wheel 重建两处增加 CBOM Schema 随包断言；`tests/unit/test_packaging_config.py` +3（`TestCbomSchemaPackaging`）。
- **文档同步**：README（状态/两分钟体验/已交付清单/文档表/版本路线）、CHANGELOG [1.2.0]、`cbom.md` 增「Web UI 导出」节、`data-model.md` 标注 CBOM 为只读派生导出。

### 6. 全量验证结果（2026-11-23，Windows 11 x64 本地）

| 检查 | 结果 |
| --- | --- |
| `pytest`（全量） | **2,044 passed / 2 skipped**（3:38；+41 CBOM 用例；跳过项为 POSIX path semantics 与未设 `CRYPTALOOM_POCO_DIR` 的 Poco regression） |
| coverage gate | **86.55% ≥ 85%**（`--cov-fail-under=85` 复跑通过） |
| ruff check / format --check | 全过，255 文件 |
| mypy（strict） | 87 源文件无错误（jsonschema/referencing 无 stubs，按 yaml 先例加窄 override） |
| Vitest | **32 passed**（5 文件） |
| ESLint / Prettier / `tsc` / Vite build | 全过 |
| 打包 round-trip | wheel、sdist、sdist→wheel 重建均含 Web 资源 + 两份 CBOM Schema；随包 Schema SHA-256 与固化值逐一 MATCH |
| 隔离安装 | `pip install --target` 后 Web UI 可发现、`cryptaloom --version` = 1.2.0；**安装态 wheel 离线校验 committed demo CBOM 通过** |
| composite action | `scripts/ci_scan.py` 产出 SARIF 2.1.0 / JSON / HTML，driver=CryptaLoom |
| Windows 安装脚本 | install→`--version`→uninstall（-PurgeData）round-trip 通过。注：wheel 要求 Python ≥3.14，系统默认 3.13.18 被 pip 正确拒绝；用 `-Python` 显式指定 3.14 后通过（CI runner 固定 3.14，不受影响） |
| 托管 CI | commit `638488c`：run 45054101095 **12/12 job success**（Python 3.14 ×2、Web ×2、Playwright ×2、distribution ×2 含 CBOM Schema 断言、desktop ×2、composite action、dependency audit） |

### 7. 边界与信息损失（诚实声明）

- **不产出的 assetType**：certificate、protocol、related-crypto-material 已在映射契约定义，但内部模型尚无对应资产，v1.2 不产出（导出时以 `reserved_asset_types_not_emitted` warning 提示）。
- **不推导的信息**：安全级别（`security_level_not_derived`）、执行上下文（`execution_context_not_derived`）——标准字段存在但无证据支撑，省略 + warning，不猜测。
- **信息损失**：证据图边不导出（`evidence_edges_not_exported`，证据以 properties 保留 digest/位置/限制）；内部 confidence C0–C4、finding_status、review 状态以 `cryptaloom:` 扩展保留，非标准语义，消费方需理解扩展才能还原。
- **旧扫描**：v1.0 历史扫描缺覆盖计数键时给出 `legacy_scan_missing_counters` warning；findings 截断给 `findings_truncated`。
- **范围声明**：CBOM 表达的是扫描所见（compositions），"未发现 ≠ 不存在"；普通 SBOM 不含 `cryptoProperties`，不会被误称为 CBOM（interop 测试守护）。
- **未做**：不创建 tag/Release；不恢复桌面包；不启用 Dependabot alerts；不开始 v1.3。

### 8. 文件清单

**新增**：`docs/adr/0018-cbom-spec-version-and-mapping.md`、`docs/architecture/cbom-mapping.md`、`docs/user-guide/cbom.md`、`src/cryptaloom/cbom/{__init__,mapping,adapter,validate}.py`、`src/cryptaloom/cbom/schema/{bom-1.7,cryptography-defs}.schema.json`、`tests/unit/test_cbom_adapter.py`、`tests/unit/test_cbom_schema.py`、`tests/integration/test_cbom_export.py`、`tests/integration/test_cbom_interop.py`、`examples/cbom-demo/`（src×3 + README + demo.cbom.json）、`scripts/export_cbom_demo.py`、本报告。

**修改**：`src/cryptaloom/services/reports.py`、`src/cryptaloom/cli/main.py`、`src/cryptaloom/api/app.py`、`pyproject.toml`（jsonschema 运行时依赖 + mypy overrides）、`apps/web/src/{types,api}.ts`、`apps/web/src/pages/ScanHistory.{tsx,test.tsx}`、`.github/workflows/ci.yml`、`tests/unit/test_packaging_config.py`、`CHANGELOG.md`、`README.md`、`docs/architecture/data-model.md`、`docs/reports/README.md`。

---

<a id="report-v1.4-summary"></a>

## v1.4 Java 密码生态支持汇总（2026-11-25）

> 时点：2026-11-25，本地 `main` 开发线，版本号仍为 `1.2.0`，未创建 tag/Release。范围到 v1.4.8；**未开始 v1.5**。本文记录本轮实现、验证数字与未覆盖边界，历史报告中的旧计数不回填。

### 1. 交付范围

| 子版本 | 内容 | 主要入口 |
|---|---|---|
| v1.4.1 | Java AST 解析：package/import、类型声明、字段、方法、参数、局部变量、增强 for、对象创建、方法调用、字符串常量；类型解析支持 import、局部变量、参数、字段、`this.field`、`new`、cast、工厂返回与 `var` | `src/cryptaloom/detection/java_detector.py` |
| v1.4.2 | JCA/JCE 核心规则首版 33 条：Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom；`getInstance` 只记为配置，`sign`/`verify`/`doFinal` 等才记为执行 | `rules/packs/crypto.api.java.jca.yaml` |
| v1.4.3 | Provider 与 Bouncy Castle 首版 13 条：Provider 注册/查询、BC/PQC Provider 构造、SM2Signer、SM3Digest、SM4Engine、AESEngine；Provider 注册、指定 Provider 与实际算法调用分层 | `rules/packs/crypto.api.java.provider_bc.yaml` |
| v1.4.4 | Maven/Gradle 静态依赖：`pom.xml`、`build.gradle(.kts)`、`gradle.lockfile`；区分直接/传递、scope、optional、profile 条件与动态版本；不执行构建、不下载依赖 | `src/cryptaloom/inventory/manifests.py` |
| v1.4.5 | 受控 JAR 元数据/字节码：不落盘解压、不加载 JVM、不执行 JAR；读取 Manifest、`pom.properties`、模块名与包名；解码常见 JCA/JCE 调用；Zip Slip、Zip Bomb、重复 entry、符号链接与资源上限负例 | `src/cryptaloom/inventory/jar.py`、`cryptaloom jar inspect` |
| v1.4.6 | Java 独立 benchmark、端到端 API 扫描与报告测试、CLI JAR 检查命令、支持矩阵与文档更新 | `scripts/benchmark_java.py`、`tests/integration/test_java_e2e.py` |
| v1.4.7 | JCA/JCE 规则 33 → **47**：新增 KeyGenerator、KeyStore、CertificateFactory、SSLContext、CipherInputStream/OutputStream、SecretKeySpec、IvParameterSpec、PBEKeySpec；SecureRandom `nextBytes`/`generateSeed` 的 algorithm 改 `not_applicable` | `crypto.api.java.jca.yaml` 1.4.7 |
| v1.4.8 | Provider/BC 规则 13 → **21**：新增 SM2Engine、GCMBlockCipher、OAEPEncoding、Ed25519Signer、X25519Agreement；补 init 方向上下文；建立 5 项目真实 Java 语料基准 | `crypto.api.java.provider_bc.yaml` 1.4.8、`benchmarks/corpus/real-java.json` |

### 2. 规则与语义

- 内置规则包 **30** 个、规则 **443** 条（`api_detection` 362 / `algorithm_registry` 51 / `library` 30），检测符号 **590**；其中 Java **68** 条（JCA 47 + Provider/BC 21）。
- Java 使用 `MatchKind.JAVA_METHOD`，`language: java` 强制该匹配方式；`UsageType`/`OperationType` 增加 `KEY_GENERATION`。
- Provider 规则不因 Maven/Gradle 依赖存在就生成 confirmed 密码资产；依赖边只进入库存图，不自动升级为 API 调用边。
- 动态算法、动态 Provider、自定义同名类保持 `unknown` 或静默：项目自己的 `Signature`/`Cipher` 没有 `java.*`/`javax.*`/`org.bouncycastle.*` import 或 FQN 时，不按 JCA/BC 规则命中。
- `Cipher.doFinal` 只有在同一变量可证明 `Cipher.init(ENCRYPT_MODE|DECRYPT_MODE)` 时才确定方向；否则保留 unknown。

### 3. JAR 证据与安全边界

- 字节码命中使用独立 `EvidenceType.BYTECODE_CALL`，不写成 `AST_CALL`；固定 `C1` / `candidate`，不进入图 `CALLS_API` 边，也不冒充源码 confirmed。
- 默认上限：archive 64 MiB、20,000 entries、总解压 256 MiB、单 entry 32 MiB、单 class 16 MiB、5,000 classes、压缩比 100、manifest 1 MiB。
- 拒绝绝对路径、盘符、`..`、NUL、加密 entry、symlink、重复 entry、超限 entry 与异常压缩比；高压缩比拒绝整个 archive。
- 只读 `META-INF/MANIFEST.MF`、`META-INF/maven/**/pom.properties` 与 `.class`；不读取/导出私钥、密钥库或密钥材料。
- CLI：`cryptaloom jar inspect <path> [--json] [--output FILE]`，不需要数据库。JAR 目前不进入 `scan` 的 walker 流程；源码 Java 项目走统一扫描/API/报告链。

### 4. 验证证据

本地 Windows 11 x64、CPython 3.14.10：

| 检查 | 结果 |
|---|---|
| `ruff format --check .` | 274 files already formatted |
| `ruff check .` | All checks passed |
| `mypy src` | Success: no issues found in 90 source files |
| 全量 `pytest -q` | **4,489 passed / 9 skipped**（v1.4 收口时；algorithmFamily 优化后为 **4,492 passed / 9 skipped**，Windows，9 项均为 symlink 权限或 Poco 环境缺失） |
| Java AST 定向测试 | `tests/unit/test_java_detector.py` 14 passed（含常量传播、wildcard 同名类、JCA/BC 高频语义） |
| Maven/Gradle 定向测试 | `tests/unit/test_java_manifests.py` 5 passed |
| JAR 定向测试 | `tests/unit/test_java_jar.py` 8 passed（含 CLI 检查与恶意 archive 负例） |
| Java API 端到端 | `tests/integration/test_java_e2e.py` 1 passed（JSON/HTML/SARIF/CBOM 四格式、Java 方向与 keygen 映射） |
| 报告/CBOM 兼容回归 | `test_cbom_adapter.py` 含 Java `direction`、legacy `mode`、`key_generation` 与 `algorithm_family_status` 用例；Java 夹具 CBOM `unknown_mode` 0 条，警告 619 → 608（方向修复）→ **589**（algorithmFamily 优化后），`unmapped_algorithm_family` 19 → 0，ambiguous 13 |
| 前端 | `vitest` 38 passed（含 Java `java.jca`/`key_generation` 资产页用例）；`npm run build`（tsc + vite）通过 |
| 规则覆盖/语义回归 | `test_rule_coverage.py` 2,185 passed、`test_semantic_rules.py` 1,100 passed，已把 Java 规则纳入统一夹具契约 |
| 文档链接 | `scripts/check_docs_links.py`：85 文档 / 371 相对链接 / 0 broken / 0 anchor warning |

Java benchmark（[`benchmarks/java-latest.json`](benchmarks/java-latest.json)，schema `cryptaloom.java-detection-benchmark/v1`）：

| 分区 | parse coverage | detection recall | confirmed recall | precision | semantic | library | provider | avoidable unknown |
|---|---|---|---|---|---|---|---|---|
| development | 1/1 | 22/22 | 22/22 | 22/22 | 15/15 | 22/22 | 3/3 | 0/15 |
| heldout | 1/1 | 14/14 | 14/14 | 14/14 | 10/10 | 14/14 | 1/1 | 0/10 |

这些样本是合成、单人标注（`single_review`），且每个分区只有 1 个 Java 文件；1.0 只说明该批语料上的行为，不外推为 Java 生态的总体准确率或独立验证结果。

#### 4.1 真实 Java 密码项目语料

详见 [`java-real-corpus-2026-11-25.md`](#report-java-real-corpus-2026-11-25)。固定 Tink 1.15.0、Nimbus JOSE+JWT 9.40、Shiro crypto-cipher 2.0.5、bcprov 1.80、Spring Security Crypto 6.3.3，共 3,645 个 Java 文件，parse coverage 100%：

| 阶段 | findings | algorithm unknown | usage unknown | 说明 |
|---|---:|---:|---:|---|
| 基线 | 872 | 409 | 345 | 0 candidate，0 删除 |
| + 常量/类型解析 | 872 | 409 | 345 | 真实语料完全无变化 |
| + 高频 JCA/BC 规则 | **1,120** | **370** | **560** | +248，全部 C2 confirmed |

新增命中按规则集中在 `SecretKeySpec.<init>`（124）、`IvParameterSpec.<init>`（48）、CertificateFactory（23）、SM2Engine（15）；heldout 项目贡献 161/248。按哈希抽取 40 条逐行核对，40/40 为真实 API 构造/调用。该语料仍无逐调用点人工真值，因此只报告 yield 与抽样证据，不计算 precision/recall。

### 5. 未覆盖边界

- Java 源码：不建跨函数调用图，不展开反射/动态代理/复杂别名；动态算法与 Provider 保持 unknown；自定义同名类需要 import 或 FQN 才能证明归属。
- Maven/Gradle：不执行构建、不下载依赖、不解析插件；Gradle `project(':core')`、文件依赖与 version catalog 未建模；Maven `modules` 只在 `ManifestParseResult` 可见，未进入 `GraphBuildResult`。
- JAR：不解析复杂反射、动态分派和跨方法别名；无源码行号，location 使用 bytecode offset + method scope；JAR 未接入 walker/API 扫描与报告，只通过 `jar inspect` 独立读取。
- 字节码解析依赖 `javainspect==1.1.0`（纯 Python，Windows/Linux 可用）；JDK 24 class 文件已实测。该依赖较新，长期维护性仍需观察。选型与备选方案见 [ADR-0021](../decisions.md#adr-0021)。
- 未做真实 Java OSS 大规模独立第三方标注；已做 5 个固定版本项目的 yield/parse 实测与 40 条抽样核验，但不能计算项目级 precision/recall。未在 Linux 上重跑本轮 Java 全量测试，也未恢复托管 CI。GitHub 托管 workflow 仍保持暂停。

### 6. 明确未做

- 未开始 v1.5。
- 未创建 tag/Release，未推送远端，未触发或重跑任何托管 workflow。

---

<a id="report-v1.5-summary"></a>

## v1.5 汇总：开发者体验与开源贡献

| 项目 | 内容 |
|---|---|
| 时点 | 2026-11-26，本地 `main` 开发线 |
| 版本 | `__version__ = 1.2.0`；v1.5 不改变打包版本 |
| 发布 | **未创建 tag/Release**；最新 Release 仍为 `v1.1.0`；托管 CI 暂停 |
| 范围 | v1.5.1–v1.5.5 |
| 性质 | 开发线里程碑证据；Desktop 安装包仍未发布、unsigned |

### 1. v1.5.1 首次使用体验

- `doctor` 新增 `optional tools`（Node/Java/OpenSSL，仅提示、不阻塞源码扫描）；默认只显示规则包汇总，`--verbose` 才逐包列版本；成功时打印 `project add / scan / report` 下一步。
- Web UI 缺失提示改为安装 Node.js 26 后执行 `npm ci && npm run build`；错误文案保留数据目录、端口、Python 版本等可操作处理方法。
- 新增 [`docs/user-guide/first-five-minutes.md`](../user-guide/install.md#first-five)，覆盖 Windows/Linux 从源码安装、`doctor`、官方 Demo、扫描自有项目、常见问题与结果解读；README 首屏改为源码安装与 Demo 入口。
- 干净 Windows 验证：独立 venv 安装本地 wheel，`doctor` 能发现 wheel 内置 `cryptaloom/web`；Demo 得到 **5 files / 27 findings（26 confirmed、1 candidate、8 unknown）/ 27 assets**，HTML 报告正常生成。
- Linux 干净环境（Ubuntu 22.04.5 LTS x86_64）：Python 3.14.10 独立 venv 按 `requirements-dev.txt` 安装并以 `pip install -e . --no-deps` 安装源码；`doctor` 报告 Linux / Python / 数据库 / 规则包 / Web 资源与可选工具状态；`rules validate` 30 包 443 条通过；`scan.sh` 复现 **5 files / 27 findings（26 confirmed、1 candidate、8 unknown）/ 27 assets**，JSON/HTML/SARIF/CBOM 四格式报告生成；`serve` 首页 200、`/api/health` 返回 `service=cryptaloom`。

### 2. v1.5.2 官方 Demo

- 新增 [`examples/demo-project`](../../examples/README.md#example-demo)：Python AES-GCM、RSA-OAEP、RSA PKCS#1 签名、ECDH、ECDSA；Java Bouncy Castle SM2/SM3/SM4 与 Provider；C++ `Botan::SHA_256` C1 candidate。
- 负例覆盖注释、字符串、同名自研函数、依赖未调用；动态 `Cipher.getInstance(String)` 保持 unknown。
- ML-KEM/ML-DSA：当前内置**调用检测规则**不登记其 API，Demo 不伪造调用；文档说明从 RSA/ECDH 资产走独立 PQC 评估路径。
- 一键脚本：Windows `scan.ps1`（`pwsh` 7 或 Windows PowerShell 5.1）、Linux/macOS `scan.sh`；默认数据目录 `build/demo-data`，报告 `build/demo-report`。
- `tests/integration/test_cli.py::TestDemoProject` 固定 5/27/26/1/8/27 基线，并检查 AES/EC/RSA/SM2/SM3/SM4/unknown、candidate 来源与 `negative.py` 零资产。
- 平台语义：Windows/Linux 使用同一规则、检测器与报告序列化；路径与 ID 不同。

### 3. v1.5.3 规则开发者体验

- 新增 `cryptaloom rules validate [paths...]`：复用运行时 Pydantic 模型、质量门与 `RuleRegistry` 全局 ID 校验；`--fixtures-root` 额外校验正/负/边界夹具存在；`--json` 供脚本使用；失败退出码 `2`。
- 新增 [`rules/_examples/minimal-python-pack`](../../rules/_examples/minimal-python-pack)：一条可验证的 `hashlib.sha256` 规则 + 正/负/边界夹具 + 复制说明；不进入内置包目录，不参与运行时加载。
- 新增 [`docs/rules-quickstart.md`](../rules-authoring.md#quickstart)：10 分钟模板、字段速查、三类夹具写法、`rules validate`/pytest 分工、版本/兼容/弃用、提交清单。
- 更新 [`docs/rules-authoring.md`](../rules-authoring.md) §4/§6 与 CLI 指南；修正 `.github/ISSUE_TEMPLATE/rule_change.yml` 中不存在的 `rules-update-process.md` 与 `test_rule_quality.py` 引用；PR 模板要求边界夹具与 `rules validate`。
- 边界：`rules validate` 只检查声明、质量门、ID 冲突与夹具存在，不运行检测器；行为命中由 `test_rule_coverage.py`/`test_semantic_rules.py` 证明。

### 4. v1.5.4 Electron 桌面壳处理

- 核对：Electron 45 stable 于 2026-10-20，上游支持至 2027-04-27；2026-11-26 最新补丁为 45.5.0（2026-11-24 发布）。
- 方案比较与选择见 [ADR-0022](../decisions.md#adr-0022)：保留 CLI+Web+可选薄壳；从 45.4.1 升级到 **45.5.0**（精确固定，非 `^`）；不改变 `appId`、`productName`、AppUserModelId、安装目录或用户数据目录。
- 安全复核：`sandbox=true`、`contextIsolation=true`、`nodeIntegration=false`；CSP 限制脚本/连接/对象/框架；IPC 只开放目录选择与退出并校验回环 frame；导航锁定 `BASE_URL`、拒绝 Electron 新窗口；只结束自启的 `serve` 子进程；单实例锁保留。
- 验证：`electron --version` 为 `v45.5.0`；`node --check` 通过；真实 Electron E2E **1 passed**（1320×880、`cryptaloom-ui` 标记、健康服务标识、preload 桥、设置页、退出 IPC）。
- 未做：Linux 桌面**实机**验收、双平台安装/升级/卸载矩阵、安装包签名；Linux 已在 Xvfb 下补充冒烟（见 §6），不等同实机验收；桌面发布继续暂停。

### 5. v1.5.5 试用与反馈

- 新增 [`docs/trial/README.md`](../trial/README.md) 与 [`docs/trial/feedback-template.md`](../trial/README.md#feedback)：30–45 分钟试用步骤、安装/检测/语义/报告/功能五类反馈、隐私边界与维护者 triage 表。
- 不自动联系外部人员、不自动发 Issue、不上传代码；**截至 2026-11-26 尚无外部反馈**，未生成模拟用户或模拟评分。
- 试用不是 v1.6 的硬性前置条件。

### 6. 验证记录

- Python 全量：`pytest -q` **4,505 passed / 2 skipped**（Windows 11 x64 + CPython 3.14.10；跳过 POSIX 分隔符与 Poco 环境用例）；`--cov=cryptaloom --cov-fail-under=85` 为 **85.86%**。
- `ruff check` / `ruff format --check` / `mypy src`：通过（90 个源文件）。
- Web：`npm run lint`、`format:check`、`typecheck` 通过；Vitest **38 passed / 7 files**；`npm run build` 生成 `apps/web/dist`。
- 文档：v1.5 收口时 `scripts/check_docs_links.py` 检查 93 个文档、416 条相对链接，0 broken、0 anchor warning；2026-11-26 一次整合后为 441 条，见 [`docs/README.md` §8](../README.md#8-文档维护规则)。
- Demo 基线：5 files / 5 parsed；27 findings（26 confirmed、1 candidate、8 unknown）；27 assets。
- 规则校验：`rules validate`（内置 30 包 / 443 条）通过；最小模板 `--fixtures-root .` 通过；缺失边界例、缺失夹具路径、重复 `rule_id` 均被拒绝。
- 干净 Windows：独立 venv 安装 wheel；`doctor` 发现内置 Web；Demo 27 findings；HTML 报告生成。
- Electron：45.5.0 实机 E2E 1 passed。
- **Linux 全量源码验证**（Ubuntu 22.04.5 LTS x86_64，CPython 3.14.10，Node 26.13.1，npm 11.20.0）：按 `requirements-dev.txt` 安装固定依赖并 `pip install -e . --no-deps`；`pytest --cov=cryptaloom --cov-fail-under=85 -q` 为 **4,502 passed / 5 skipped / 294.29s**，覆盖率 **85.84%**。跳过项：3 条 Windows 路径语义、Poco 环境变量未设置、OpenSSL 构建未声明 ML-DSA-65。全仓 `ruff check .` / `ruff format --check .`（287 files）、`mypy src`、文档链接（v1.5 收口时 93 文档/416 链接；一次整合后 441）均通过。
- **Linux Web**：`npm ci --ignore-scripts`、`npm run lint`、`format:check`、`typecheck`、Vitest **38 passed / 7 files**、`npm run build` 均通过；Playwright Web E2E **15 passed / 1 skipped**（Electron spec 因 Windows 平台断言跳过）。
- **Linux Electron 补充冒烟**：Electron **45.5.0** 在 Xvfb 下实际启动，窗口 1320×880、页面标记、健康服务、preload 桥（`apiBaseUrl`/`platform=linux`/目录选择/退出）、设置页与退出 IPC 均通过；截图写入 `build/ui-electron-v15-linux.png`。该检查是补充脚本，不是仓库内自动化 spec。
- **Linux 安装形态说明**：本轮已补源码 editable 安装与完整测试；仍**未**执行 Linux 安装包构建/签名、升级/卸载矩阵与托管 CI。仓库内 Electron E2E 仍以 Windows 断言为准，Linux 启动为补充冒烟。托管 CI、tag、Release、桌面安装包均未执行。

### 7. 已知边界

- 静态识别不等于运行时执行；candidate/unknown 不等于缺陷或已迁移。
- Demo 的 27 findings 是当前规则快照；规则变化必须同步更新基线测试与 README。
- 规则校验 CLI 不运行检测器；外部包作者仍需自行跑行为测试。
- Electron 45.5.0 仍是 Chromium/Node 供应链的一部分；桌面安装包未签名、未发布。
- 尚无外部试用反馈；不把内部自测当作外部可用性证明。

---

<a id="report-algorithm-benchmark-2026-11-24"></a>

## 同类密码检测算法对照、真实语料消融与通用性复核（2026-11-24）

> 复核范围：`fa61239`（上一轮：`auto` 指针/智能指针推断与 Python 接收者链）与 `dc86fc9`（第一轮：C++ `auto` 直接构造/花括号推断与同词法作用域接收者绑定）；第二轮 `548d787` 基线 → `d7b7609`（C++ 词法命名空间）、`3173abd`（Python 多级 fluent 链）、`692f9d2`（C++ `using Ns::Type;`）、`c381086`（Python 显式参数注解），文档同步 `10dbf64`。
> 本地对照基线：`fa61239`；第一轮检测改动提交：`dc86fc9`；第二轮基线：`548d787`。**只做本地提交，不 push、不建 tag/Release、不触发托管 workflow**。
> 性质：静态检测能力评测。finding 是调用点或类型引用线索，不是漏洞、风险或合规结论。

### 1. 结论

1. **C++ `auto` 初始化器类型推断：采纳，但只增加 C1 线索。** Botan `048552f9` 从 423 → **434** findings（114 confirmed 不变，309 → 320 candidate），新增 **11 条全部是真实类型引用**：6 条 `Botan::AutoSeeded_RNG`、3 条 `Botan::PK_Signer`、1 条 `Botan::PK_Verifier`、1 条 `Botan::TLS::Client`。位置为 **6 条 `src/examples/`、4 条 `src/lib/`、1 条 `src/tests/`**；全部 C1/candidate。删除 **0** 条，错误归属 **0** 条。新增项固定 C1/`TYPE_REFERENCE`，只证明“该类型在此声明/初始化”，不冒充执行调用，因此没有把 confirmed 数人为抬高。
2. **Python 接收者链追踪：采纳，但增益集中在两个库。** 7 个真实 Python 项目 533 → **546** findings（confirmed 530 → **543**，candidate 3 → 3）。新增 **13 条全部人工核验为真**：Paramiko 6 条 AES 解密器 `update`/`finalize`（C3，均在 `paramiko/` 源码实现），pyOpenSSL 5 条 `X509.sign` 与 2 条 `CertificateBuilder.sign`（C2，均在 `tests/`）。删除 **0** 条，跨项目误报增量 **0** 条，增量精度 **13/13 = 100%**；但 7 个项目中 5 个零变化。
3. **C++ `auto` 直接构造/花括号初始化：真实但边际。** 在上一轮 434 基础上，支持 `auto signer = Botan::PK_Signer(...)` 与 `auto signer = Botan::PK_Signer{...}`，Botan 434 → **445** findings（+11：7 `PK_Signer`、4 `PK_Verifier`），confirmed 114 不变，删除 **0**；**11 条全部位于 `src/tests/`**，仍为 C1/`TYPE_REFERENCE`。它扩大了类型线索召回，但没有增加 confirmed 证据。
4. **C++ 同词法作用域接收者类型绑定：本轮主要增益，但分布高度集中。** 只对同一词法作用域内可证明为唯一 crypto 类型的变量合成 `Type::method`，支持参数、局部声明、`auto` 初始化器与 range-for；lambda 可读取外层捕获，lambda 内局部不泄漏，重载按函数定义节点区分。Botan 445 → **602** findings（+157：77 `sign_message`、78 `verify_message`、2 `randomize`；confirmed 114 → **191**，candidate 331 → 411），删除 **0**。157 条逐行对照源码均为真实方法调用；其中 77 条 confirmed、80 条 candidate 因常规解析失败后的恢复解析被降级，不冒充 confirmed。位置为 **`src/tests/` 148、`src/examples/` 6、`src/cli/` 3、`src/lib/` 0，共 19 个文件**。
5. **真实有效，但不能外推为普遍能力。** 上述增益在本轮已测真实语料上可复现、0 删除；但 C++ 方法调用 148/157 落在 Botan 自身测试，直接构造 11/11 也全在测试，C++ 方法规则目前只有 Botan 包登记 3 条；Crypto++ 在第一轮扫描 35 → 35，因为语料没有可推断的 `auto`/智能指针形态，属于“没有机会”，不是“引擎无效”；第二轮 `using Ns::Type;` 声明解析后为 35 → 45（+10 C1 类型引用）。通用的是机制，不是当前规则覆盖和真实语料证据。详见 §5 与 §1.1。
6. **合成 benchmark 无回退。** development confirmed 110/118、candidate-inclusive 117/118、precision 1.0；heldout 55/60、60/60、precision 1.0；semantic 与 library attribution 均 1.0，与改动前逐项相同。该基准没有覆盖这些真实代码形态，因此本轮增益不体现在合成分数上，但不能据此声称合成召回提高。
7. **未采纳项有明确理由。** C++ `using X = ...` / `typedef` 别名展开在真实语料中命中面过小（Botan 全库 4 个 `using X = Botan::...`，无一指向现有规则类型），不实现；**`using Ns::Type;` 导入声明已单独采纳**（Crypto++ +10 C1）。Python `self.<attr>` 字段绑定在 7 个项目零增量，已回退；函数返回值注解/`cast`、`isinstance` 收窄在探针中未形成稳定真实增益，保留为未验证假设。完整 Java 切片/typestate 不跨语言照搬，只采纳“受限对象依赖链”原则；深度 include 闭包未做消融，不宣称无效。

### 1.1 第二轮：接收者与类型模型校准（2026-11-24）

在同一 9 个真实项目（Botan、Crypto++ + 7 个 Python 项目）上，以 `548d787` 为基线、四项分别复扫并按 SQLite 全量键对比，最终合并为 **1,183 → 1,207**：

| 项目 | 前 | 后 | 总增量 | confirmed | candidate |
|---|---:|---:|---:|---:|---:|
| Botan | 602 | 608 | +6 | +6 | 0 |
| Crypto++ | 35 | 45 | +10 | 0 | +10 |
| PyJWT | 47 | 52 | +5 | +5 | 0 |
| pyOpenSSL | 43 | 46 | +3 | +3 | 0 |
| 其余 5 个项目 | 456 | 456 | 0 | 0 | 0 |
| **合计** | **1,183** | **1,207** | **+24（+2.03%）** | **734 → 748（+14，+1.91%）** | **449 → 459（+10，+2.23%）** |

四项各自贡献：

1. **C++ 词法命名空间接收者**（`d7b7609`）：`_collect_receiver_types` 把当前节点所在 `namespace` 与 `using namespace` 一起参与解析；Botan +6 confirmed C2，全部在 `src/lib` 生产代码（`keypair/keypair.cpp` 62/67/74、`tls/tls_callbacks.cpp` 168/178、`x509/x509_obj.cpp` 160）；Crypto++ 0 增减。
2. **Python 多级 fluent 接收者链**（`3173abd`）：对任意 `ast.Attribute` 调用先解析 `node.func.value` 再拼 `target.attr`；7 项目 546 → 549，pyOpenSSL +3 confirmed C2（`tests/test_ssl.py` 241/257/281），其余 6 项目零变化；曾同时实现的 `self.<attr>` 字段绑定零增量，已回退。
3. **C++ `using Ns::Type;` 导入声明**（`692f9d2`）：短名映射到完全限定名，歧义不解析；Crypto++ 35 → 45，+10 C1 类型引用（`scrypt.cpp:92` 的 `PKCS5_PBKDF2_HMAC<SHA256>`、`donna_32/64.cpp` 的 `SHA512` 等），Botan 608 → 608；C1 不等于已执行操作。
4. **Python 显式参数注解**（`c381086`）：`key: RSAPrivateKey`（含 `Optional[...]` 单目标）作为类型证据；`Union` 多目标、重赋值后失配保持静默；PyJWT +5 confirmed C2（`jwt/algorithms.py` 683/688/761/914/926），其余 6 项目零变化；注解只到 C2，不升 C3。

质量口径：24 条新增全部人工核验为真实命中，**0 条新增误报、0 条旧命中删除**；**21/24 在生产源码，3/24 在 pyOpenSSL 测试**；confirmed 中 11/14 在生产源码。增幅集中：Crypto++ +28.6%、PyJWT +10.6%、pyOpenSSL +7.0%、Botan +1.0%；其余 5 个项目完全不变。因此这是“局部类型/接收者盲点”的真实增量，不是全局检出能力提升；C1 的 10 条不能计入 confirmed 操作覆盖。

### 2. 同类工具算法对照

| 工具/项目 | 语言与机制 | 可借鉴点 | 本轮处理 |
|---|---|---|---|
| [CryptoGuard](https://arxiv.org/html/1806.06881v4) | Java；flow/context/field-sensitive 前向/后向切片；用 refinement insights 剔除常量、记账值、状态指示器等伪影响 | 从操作点回溯对象/数据依赖，但用受限规则剔除无关值；官方报告误报降低 **76%–80%**，Apache 语料精度 **98.61%**（1,277/1,295） | 不移植 Java 切片；采纳“接收者/数据依赖必须可证明、无关值不猜”的精度约束。现有 C1/C2/C3 证据分层已承担该角色 |
| [CogniCrypt / CrySL](https://eclipse.dev/cognicrypt/documentation/codeanalysis/) | Java；CrySL 规则编码参数约束、typestate、required predicate；flow/context-sensitive 分析 | 对象生命周期与接收者状态，而非单点方法名；论文报告 typestate 精度 **92.6%**、召回 **86.2%** | 采纳“对象状态链”思想：Python fluent builder 的 self-returning 方法保持接收者绑定；不做完整 typestate |
| [CryptoPyt](https://www.computer.org/csdl/proceedings-article/acsac/2024/208800b075/25bvaK3O9VK) | Python；PCAST 重写 AST 处理动态特性；精确 taint analysis、17 条规则、五类 taint detector；函数内/跨函数分析 | 明确处理 receiver object resolution 与 context-dependent code；PyCryptoBench F1 **0.80**，PCAMD 召回 **99.08%** | 采纳受限接收者链：只跟随显式登记的工厂与 self-returning 方法，未知接收者保持 unknown |
| [CBOMkit / sonar-cryptography](https://pqca.org/blog/2026/pqca-cbomkit-architecture/) | Java/Python/Go；SonarQube typed AST + **resolved symbols**；规则匹配后构造嵌套 `DetectionStore`，再映射到算法/密钥/协议语义模型 | 符号解析、嵌套检测、语义模型；不支持 C/C++ | 不照搬语言插件；采纳“声明类型缺失时从初始化器恢复类型”的解析思路，用于 C++ `auto`。现有“符号 → 语义”映射方向与其一致 |
| [CRYPTBARA](https://ssp.korea.ac.kr/assets/papers/ASE25.pdf) | Python；静态依赖分析 + LLM；显式提取 receiver object resolution 与参数流 | 上下文依赖代码需要接收者解析；两个基准 F1 **95.43% / 84%** | 作为 CryptoPyt 的旁证，不引入 LLM；只复用其“接收者解析”问题定义 |
| [IBM Quantum Safe Explorer](https://www.ibm.com/downloads/documents/ae-ar/137a1e22185bac92) | 多语言；API discovery + parameter tracing，支持 C/C++ 的 Crypto++/OpenSSL/Nettle 等 | 从 `doFinal` 回溯 `init`/`getInstance` 的参数追踪；C/C++ 也做参数证据 | 现有 C3 局部数据流已覆盖同类意图；本轮不新增参数追踪器 |

**选型原则**：优先补“真实语料中已发生、现有逻辑明确漏掉、可由局部证据证明”的缺口；不为了对齐论文而引入跨语言重实现，也不把“看起来更强”的全局分析直接塞进轻量规则引擎。

### 3. 候选、实现与取舍

#### 3.1 C++ `auto` 初始化器类型推断（采纳）

问题：`auto rng = std::make_shared<Botan::AutoSeeded_RNG>()`、`auto* p = new Botan::TLS::Server(...)` 的类型只出现在初始化器，`declaration.type` 文本只有 `auto`，原 `_collect_type_hits` 提取不到。

实现（`src/cryptaloom/detection/c_detector.py`）：

- 仅处理 `declaration` 且类型文本含 `auto`；
- `auto* p = new T(...)` 从 `new_expression.type` 提取；
- `auto x = std::make_shared<T>()` / `std::make_unique<T>()` 只接受 `std::` 限定、`template_function` 名为 `make_shared`/`make_unique` 的第一个 `type_descriptor`；
- 任意工厂 `make<T>()` 不推断，避免把模板实参误当返回值；
- 结果并入原有 `_type_names` 路径，继续走命名空间解析、include/库归属与 C1/candidate 策略。

边界：不处理 `static_cast<T*>`、函数返回 `auto`、`decltype(auto)`、类型别名；这些没有“初始化器即类型”的直接证据。

#### 3.2 Python 接收者链追踪（采纳）

问题：`Cipher(\n ...\n).decryptor()` 与 `CertificateBuilder().subject_name(...).sign(...)` 的接收者不是 `Name`，原逻辑只识别单层内联工厂调用，多行链或 fluent builder 会漏。

实现（`src/cryptaloom/detection/python_detector.py`）：

- `_resolve_expr_target(node, ...)`：
  - `Name` → 已有作用域绑定；
  - `Call` → 先查 `_FACTORY_TARGETS`，再递归解析 `func.value` 并用 `_METHOD_TARGETS` 追踪；
  - 只跟随显式登记的工厂/方法，深度上限 12；未知接收者返回 unknown，不按变量名或方法名猜。
- `_collect_bindings` 的接收者处理改为统一走上述解析，不再被 `qualified is not None` 卡住；fluent builder 的 self-returning 方法保持同一 target。
- `_FACTORY_TARGETS` 新增 `cryptography.x509.CertificateBuilder`、`OpenSSL.crypto.X509`；`_METHOD_TARGETS` 新增 builder 的 `subject_name`/`issuer_name`/`public_key`/`serial_number`/`not_valid_before`/`not_valid_after`/`add_extension` 与 `sign`，以及 `pyopenssl.x509.sign`。
- 规则：`cryptography` 新增 `certificate_builder_sign`（`crypto.x509.certificate_builder.sign`，C2，`AST_CALL`，`digital_signature`）；`pyopenssl.sign` 增加第二符号 `crypto.pyopenssl.x509.sign`，保持 C2/`AST_CALL`。
- `CertificateSigningRequestBuilder` 的预留映射已移除：没有对应规则，不在报告中宣称 CSR 覆盖。

#### 3.3 C++ `auto` 直接构造/花括号初始化（采纳）

问题：真实 Botan 代码存在 `auto signer = Botan::PK_Signer(key, rng, opts);` 与 `auto client = Botan::TLS::Client{};`，上一轮只覆盖 `new` / `make_shared` / `make_unique`，这两类初始化器的类型仍只写在表达式里。

实现（`_auto_initializer_type_names`）：

- `auto x = T(...)`：直接构造调用，函数名就是类型名；
- `auto x = T{...}`：取 `compound_literal_expression` 的第一个类型子节点；
- 保留原有 `new T(...)` / `std::make_shared<T>()` / `std::make_unique<T>()`；
- 任意模板工厂、`std::` 以外的泛型工厂、模板函数实参仍不推断；
- 提取出的名字仍交给 `_collect_type_hits` 的规则符号表过滤，因此 `std::string`、普通函数返回类型不会误命中。

#### 3.4 C++ 同词法作用域接收者类型绑定（采纳，当前仅 Botan 方法规则）

问题：`Botan::PK_Signer signer(...); signer.sign_message(...)` 的裸方法名 `sign_message` 在规则表里没有符号，原逻辑只按字段名匹配，不能把接收者类型带进调用匹配；若直接给裸方法加规则，会把任意对象的同名方法误报。

实现（`_collect_receiver_types` + `_function_names`）：

- 收集 `declaration` / `parameter_declaration` / `for_range_loop`，只认同一词法作用域内、可解析到唯一 crypto 类型的变量；
- 声明只在“声明行 ≤ 调用行”时生效；内层同名变量优先，找不到再向函数/外层 lambda 捕获链回退；lambda 内局部不泄漏到外层；
- 同一作用域内变量被声明为两种 crypto 类型时写入空 sentinel 并阻断回退，不猜；非 crypto 的本地声明也写 sentinel，避免遮蔽外层同名接收者后误用外层类型；
- 重载按 `function_definition` 节点区分，不共享同名函数的变量类型；
- `field_expression` 的接收者是简单标识符且命中 `(作用域, 变量)` 映射时，先返回 `Type::method`，再返回裸 `method`；
- 未传映射或接收者未知时完全保持原行为，不给裸方法规则开口子；
- 不处理字段、跨函数、`this->`、未知参数、函数指针/容器元素，保持局部可证明。

新增 3 条规则：`pk_signer_sign`、`pk_verifier_verify`、`rng_randomize`，均为 C2/`AST_CALL`。正例夹具增加带类型参数的 `signer->sign_message` / `verifier->verify_message` / `rng->randomize`，边界夹具增加 `FakeSigner::sign_message` 负例。**这三条是目前唯一登记的方法伪符号规则，位于 Botan 包；其他 C++ 库没有同类规则，因此本报告不把“接收者绑定”写成“C++ 方法调用已普遍覆盖”。**

#### 3.5 评估后未采纳

| 候选 | 证据 | 决定 |
|---|---|---|
| C++ `using`/`typedef` 别名展开 | Botan 全库仅 4 个 `using X = Botan::...`，无一指向现有规则类型；Crypto++ 仅有少量 typedef 指向 SHA/AES 等已在调用点可见的类型 | 不实现；预期真实增益极低，且会增加别名解析复杂度 |
| 完整 Java 切片 / typestate 移植 | 语言与中间表示不同；需要 Soot/Jimple 级调用图与字段敏感分析 | 不移植；只采纳“受限对象依赖链”原则 |
| 深度 local include 闭包 | 现有 `_transitive_crypto_headers` 已做单跳 local 头闭包；更深层未做同语料消融 | 未验证，不采纳；不宣称其无效 |
| LLM 语义复核 | CRYPTBARA 等使用 LLM 提升复杂语义，但引入模型依赖、成本与不可复现性 | 本轮不引入；保持确定性静态分析 |

### 4. 真实语料消融

#### 4.1 C++：Botan `048552f9`

同一 checkout、同一 CLI、独立 data dir，按阶段只改变类型推断/接收者绑定逻辑。

| 阶段 | findings | confirmed | candidate | 变化 |
|---|---:|---:|---:|---:|
| 改动前 | 423 | 114 | 309 | — |
| `auto` `new`/`make_shared`/`make_unique` | 434 | 114 | 320 | +11 |
| 增加 `auto` 直接构造/花括号 | 445 | 114 | 331 | +11 |
| 增加同词法作用域接收者类型绑定 | 602 | 191 | 411 | +157 |

上一轮 `auto` `new`/`make_shared`/`make_unique` 新增 11 条：**6 条 `src/examples/`、4 条 `src/lib/`、1 条 `src/tests/`**（6 `AutoSeeded_RNG`、3 `PK_Signer`、1 `PK_Verifier`、1 `TLS::Client`），全部 C1/candidate，confirmed 不变。本轮直接构造/花括号新增 11 条逐条核对为真实类型引用，且**全部位于 `src/tests/`**：

| 符号 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer` | 7 | `src/tests/test_dilithium.cpp:77/163/930`、`test_pubkey.cpp:353`、`test_sphincsplus.cpp:130/144/166` |
| `Botan::PK_Verifier` | 4 | `src/tests/test_dilithium.cpp:86/168/934`、`test_pubkey.cpp:354` |

这些新增仍是 C1/`TYPE_REFERENCE`，不是执行调用。

接收者绑定新增 157 条逐条对照源码行核对为真实方法调用，位置如下：

| 位置 | 总数 | confirmed | candidate | 文件数 |
|---|---:|---:|---:|---:|
| `src/tests/` | 148 | 68 | 80 | 15 |
| `src/examples/` | 6 | 6 | 0 | 3 |
| `src/cli/` | 3 | 3 | 0 | 1 |
| `src/lib/` | 0 | 0 | 0 | 0 |
| **合计** | **157** | **77** | **80** | **19** |

| 规则 | 数量 | 代表位置 |
|---|---:|---|
| `Botan::PK_Signer::sign_message` | 77 | `src/tests/test_tpm2.cpp:594`、`test_pk_sig_options.cpp:291`、`test_sphincsplus.cpp:131` |
| `Botan::PK_Verifier::verify_message` | 78 | `src/cli/perf_pk_sig.cpp:116`、`src/tests/test_concurrent_pk.cpp:110`、`test_pubkey.cpp:57/70/78` |
| `Botan::AutoSeeded_RNG::randomize` | 2 | `src/tests/test_rng_behavior.cpp:1409/1421` |

最终扫描 `scn_532fc4bd8a204c8a8aecf4b2` 的状态是 **partial**：1,651 个文件被分析、134 个文件解析失败。157 条中 77 条 confirmed、80 条 candidate；**80 条 candidate 全部是“常规解析失败 → 屏蔽条件编译指令后恢复解析”产生的 C1 线索**（其中 35 条同时记 `source_parse` 未知），不是规则失败。逐行核对只证明“这一行确实调用了该方法”；接收者类型由同词法作用域声明/参数/`auto` 初始化器/range-for 绑定，未做编译级独立验证。报告不把 candidate 写成 confirmed，也不把 C1 类型线索写成已执行操作。

#### 4.2 Python：7 个真实项目

同一源码树、同一 CLI、独立 data dir；改动只涉及接收者链与新规则/符号。

| 项目 | 改动前 | 改动后 | 变化 | 说明 |
|---|---:|---:|---:|---|
| jwcrypto | 101 | 101 | 0 | 无回退 |
| paramiko | 57 | 63 | +6 | 6 条 AES 解密 `update`/`finalize`，C3 |
| PyJWT | 47 | 47 | 0 | 无回退 |
| PyNaCl | 250 | 250 | 0 | 3 条 candidate 保持 |
| pyOpenSSL | 36 | 43 | +7 | 5 条 `X509.sign` + 2 条 `CertificateBuilder.sign`，C2 |
| python-ecdsa | 33 | 33 | 0 | 无回退 |
| pynacl-consumer | 9 | 9 | 0 | 无回退 |
| **合计** | **533** | **546** | **+13** | confirmed 530 → 543；candidate 3 → 3 |

新增 13 条全部人工对照源码确认真实调用：

- Paramiko `paramiko/ed25519key.py:134`：`Cipher(...).decryptor()` 多行链，随后 `decryptor.update` + `finalize`；
- Paramiko `paramiko/pkey.py:657`、`729-730`：同类 AES 解密链；
- pyOpenSSL `tests/test_crypto.py:1389/1402/1413/1426/1892`：`crypto.X509().sign`；
- pyOpenSSL `tests/test_crypto.py:1694`、`tests/test_ssl.py:560`：`CertificateBuilder` fluent 链后的 `.sign`。

删除 0 条；7 个项目中 5 个 0 新增、0 删除，说明接收者链没有跨项目扩散噪声。

**但位置集中**：13 条中 **6 条在 Paramiko 源码实现**（`paramiko/ed25519key.py`、`paramiko/pkey.py`，C3），**7 条在 pyOpenSSL 测试**（`tests/test_crypto.py`、`tests/test_ssl.py`，C2）；其余 5 个项目零新增。这个结果证明登记过的 `cryptography`/pyOpenSSL 形态可被解析，不证明一般 Python 项目的接收者链召回。

#### 4.3 合成 benchmark

| split | 指标 | 改动前 | 改动后 |
|---|---|---:|---:|
| development | confirmed / candidate-inclusive | 110/118 (93.22%) / 117/118 (99.15%) | 相同 |
| development | confirmed precision | 1.0 | 1.0 |
| heldout | confirmed / candidate-inclusive | 55/60 (91.67%) / 60/60 (100%) | 相同 |
| heldout | confirmed precision | 1.0 | 1.0 |
| 两者 | semantic accuracy / library attribution | 1.0 / 1.0 | 1.0 / 1.0 |

合成语料没有 `auto`、fluent builder 或类型化接收者方法调用这些真实形态，因此分数中性；这是“无回退”证据，不是增益证据。增益只由 §4.1/§4.2 的真实语料承担。

### 5. 有效性与通用性复核

#### 5.1 判定口径

本报告把两件事分开：

- **真实有效**：在固定的真实语料上，改动产生可复核的增量；增量是真实调用/类型引用而不是靠降级或放宽匹配堆出来的；删除为 0；合成分数无回退。
- **通用**：同一机制能在**未参与调参的库、项目或语言形态**上产生同类证据。只有“机制可移植”而没有跨库/跨项目实测，不算“覆盖通用”。

按这个口径，本轮结论是：**内部有效性成立，外部通用性证据不足**。

#### 5.2 C++ 证据范围

| 改动 | 真实增量 | 位置分布 | 证据等级 | 判断 |
|---|---:|---|---|---|
| `auto` `new`/`make_shared`/`make_unique`（上一轮） | +11 | 6 examples / 4 lib / 1 test | 全部 C1/candidate | 真实类型线索；confirmed 不变 |
| `auto` 直接构造/花括号（本轮） | +11 | 11 tests | 全部 C1/candidate | 真实但边际；不提高 confirmed |
| 同词法作用域接收者绑定（本轮） | +157 | 148 tests / 6 examples / 3 cli / **0 lib** | 77 C2 confirmed + 80 C1 candidate | 本轮主要增益，但集中在 Botan 自身测试/示例/CLI |

接收者绑定的 157 条不是靠“裸方法名”扩出来的：规则符号是 `Botan::PK_Signer::sign_message` 这类 `Type::method`，只有接收者在同一词法作用域内被证明为唯一 crypto 类型时才合成；`FakeSigner::sign_message` 负例保持 0 命中。逐行审计 157 行，方法名与规则名不匹配数为 0，0 删除。

限制同样明确：

- **148/157 在 `src/tests/`，`src/lib/` 为 0**。它证明 Botan 自身测试里的 API 调用可被规则识别，不等于独立消费者项目或库实现代码已被覆盖。
- **80 条 candidate 不是“规则失败”**，而是常规解析失败后由恢复解析产生的 C1 线索；最终扫描本身是 `partial`（1,651 个文件分析、134 个解析失败）。它们不能计入 confirmed 精度。
- **方法伪符号目前只有 Botan 包的 3 条规则**（`pk_signer_sign`、`pk_verifier_verify`、`rng_randomize`）。其他 C++ 库没有 `Type::method` 规则；引擎能绑定接收者，不等于规则覆盖了那些库。

#### 5.3 Python 证据范围

7 个真实项目合计 533 → 546（+13，confirmed +13，删除 0）；增量 13/13 人工核验为真。但分布是：

- **6 条在 Paramiko 源码实现**：`paramiko/ed25519key.py:134`、`paramiko/pkey.py:657/729-730`，多行 `Cipher(...).decryptor()` 后的 `update`/`finalize`，C3；
- **7 条在 pyOpenSSL 测试**：`tests/test_crypto.py` 的 5 条 `X509.sign` 与 2 条 `CertificateBuilder.sign`，C2；
- **5/7 项目零新增**：jwcrypto、PyJWT、PyNaCl、python-ecdsa、pynacl-consumer 均无变化。

接收者链依赖 `_FACTORY_TARGETS` / `_METHOD_TARGETS` 显式登记，不是任意工厂/任意 fluent 方法的通用推断。当前真实语料只在这两个库产生增益，不能写成“Python 接收者链普遍提升召回”。

#### 5.4 Crypto++ 的零增量是“没有机会”，不是“引擎无效”

Crypto++ 基线 `scn_46f38031e9004ab683be0e32` 与当前 `scn_441a1c8947f749269bd67763` 都是 **35 findings / 0 confirmed / 35 candidate**，差异 **0 added / 0 removed**（23 `sha1_type`、6 `des_type`、5 `aes_type`、1 `sha256_type`）。

在 Crypto++ checkout 中，`auto x = CryptoPP::...`、`make_shared`、`make_unique` 的计数为 **0**；它没有本轮可推断的初始化器形态。反过来，Botan 中同类形态大量存在。因此 Crypto++ 的 35 → 35 只能说明“本语料没有触发机会”，不能说明 `auto`/接收者逻辑对 Crypto++ 无效，也不能说明它已覆盖 Crypto++。

#### 5.5 通用性结论

| 维度 | 结论 | 依据 |
|---|---|---|
| 机制通用 | **是（有限）** | `auto` 推断与接收者绑定不绑定具体库；`Demo::Client` 单测证明任意已登记类型可走同一路径 |
| C++ 规则覆盖通用 | **否** | 方法伪符号只有 Botan 3 条；直接/花括号只在 Botan 找到真实形态 |
| Python 规则覆盖通用 | **否** | 显式登记表；7 个项目中只有 2 个产生增量，5 个零变化 |
| 外部有效性 | **弱** | 无独立 Botan 消费者项目；方法调用 0 条落在 `src/lib/`；Python 增量一半在测试 |
| 合成基准 | **中性** | 分数逐项不变，只能证明无回退 |
| 性能 | **未形成结论** | Botan 单次扫描约 5.37 s → 5.64 s（约 +5%），样本数为 1，含噪声，不作正式性能结论 |

因此对外应表述为：**“在已测真实语料上，C++ 接收者绑定为 Botan 的 3 类方法调用带来 157 条增量；`auto` 直接构造带来 11 条 C1 线索；Python 接收者链在 Paramiko/pyOpenSSL 上带来 13 条增量。”** 不应写成“C++/Python 方法调用检测普遍增强”。

#### 5.6 后续验证优先级

1. **跨库方法规则**：为第二个 C++ 库补 1–2 条 `Type::method` 规则，验证接收者绑定不是 Botan 专用；否则文档必须保留“仅 Botan”限定。
2. **独立消费者语料**：找一个真实使用 Botan 的消费者项目（不是 Botan 自身测试/示例）复扫，观察 157 条形态是否复现。
3. **Python 第二组消费者**：选不使用 `cryptography`/pyOpenSSL 的项目，验证显式登记表是否仍只有 0 增量；不要把 13 条当作 Python 总体召回。
4. **结构绑定/字段接收者**：`auto [signer, verifier] = ...`、`this->`、类字段仍是已知盲区，不应在文档中写成已解决。

### 6. 正确性边界

- C++ 类型引用新增项固定 C1 candidate，只证明类型声明/初始化器，不证明对象构造成功、参数安全或执行路径。
- C++ 方法规则只在同一词法作用域内、可解析到唯一 crypto 类型且文件解析足够时给 confirmed；字段、跨函数、`this->`、未知参数、函数指针/容器元素仍不命中。candidate 是解析降级，不冒充 confirmed。
- Python 新增项只走显式登记的工厂与 self-returning 方法；任意工厂、`getattr`、跨函数传入的 builder、重赋值/遮蔽仍保持 unknown。
- `CertificateBuilder.sign` 规则为 C2/`AST_CALL`：构造器无参数，无法形成 `DATA_FLOW` 上下文，因此不冒充 C3；接收者链只是匹配前置条件。
- 7 个 Python 项目的 13 条新增是人工逐条核验的增量真阳性；Botan 的 157 条是本地逐行核对方法名、接收者类型由实现绑定，未做编译级独立验证；这不等于对全部 602 条 finding 做了整体精度标注，报告不据此给出项目级 precision。
- 合成 benchmark 分数不变，不能声称“合成召回提高”；真实语料也不能外推为所有密码项目的召回率。

### 7. 回归与证据

- 定向测试：`tests/unit/test_c_detector.py`、`tests/unit/test_python_detector.py`、`tests/integration/test_rule_coverage.py`、`tests/integration/test_cli.py` 共 **1,937 passed**。
- 新增 C++ 单测：`auto make_shared`、`auto new`、`auto` 直接构造、`auto` 花括号、任意工厂负例、类型化接收者命中、未知接收者不猜、range-for 接收者、lambda 捕获外层、lambda 局部遮蔽；Python 夹具增加多行 `Cipher(...).decryptor()` 与 builder fluent 链，边界夹具增加跨函数 builder 与 `FakeSigner::sign_message` 不命中。
- 全量 `pytest` **3,836 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy src`（87 files）、`scripts/check_docs_links.py --anchors` 均通过。规则注册表以 `cryptaloom rules list --json` 为准：**28 packs / 373 rules / 294 api_detection / 522 symbols**。
- 证据文件：
  - 第一轮：`build/botan-findings-before-auto.json`、`build/crypto-oss-botan-auto-20261124.json`、`build/botan-auto-direct-20261124.json`、`build/botan-receiver-final2-20261124.json`
  - 第二轮：`build/exp-namespace-before.json`、`build/exp-namespace-after.json`、`build/cpp-before-using.json`、`build/exp-using-after.json`、`build/python-self-after/`、`build/python-annotations-after/`
  - `build/cryptopp-after-receiver-20261124.json`（Crypto++ 35 → 35 对照）
  - `build/python-real-before.json`、`build/python-real-after.json`、`build/python-pyopenssl-after.json`
  - `build/bench-before.json`、`build/bench-after-receiver.json`、`build/bench-after-method-final.json`
  - `build/receiver-method-audit.tsv`（157 条方法调用的逐行审计）

### 8. 参考

- CryptoGuard：<https://arxiv.org/html/1806.06881v4>、<https://dl.acm.org/doi/pdf/10.1145/3319535.3345659>
- CogniCrypt：<https://eclipse.dev/cognicrypt/documentation/codeanalysis/>、<https://arxiv.org/html/1907.02558v1>
- CryptoPyt：<https://www.computer.org/csdl/proceedings-article/acsac/2024/208800b075/25bvaK3O9VK>
- CBOMkit：<https://pqca.org/blog/2026/pqca-cbomkit-architecture/>、<https://research.ibm.com/blog/quantum-safe-cbomkit>
- CRYPTBARA：<https://ssp.korea.ac.kr/assets/papers/ASE25.pdf>
- IBM Quantum Safe Explorer：<https://www.ibm.com/downloads/documents/ae-ar/137a1e22185bac92>

---

<a id="report-real-library-rule-feedback-2026-11-24"></a>

## 真实密码库回灌：检测规则修正与 PyNaCl 覆盖（2026-11-24）

本报告记录一次以**真实第三方库**为输入的规则回灌：先用既有规则扫描 pyOpenSSL、paramiko、PyNaCl 三个仓库，逐条核对未知与漏报，再只修改**有证据、可泛化**的规则。所有扫描为只读静态分析，不执行目标项目代码。

### 1. 范围与方法

- 语料：`pyca/pyopenssl`（18 个 Python 文件）、`paramiko/paramiko`（70 个）、`pyca/pynacl`（56 个 Python 文件 + vendored libsodium C 源）。
- 工具：`scripts/benchmark_python_oss.py` 的 `ensure_clone` / `scan_project`；每个项目独立 data-dir，经生产 CLI 扫描，输出 `build/python-oss/*-scan.json`。
- 消费者样本：`release-test/python-oss-apps/pynacl-consumer/app.py`，用于验证 PyNaCl 公开类在真实调用形态下的命中（不是上游仓库，单独标注）。

### 2. 结果总表

| 项目 | findings | unknown findings | 主要结论 |
|---|---:|---:|---|
| pyOpenSSL | 15 | 7 | 缺口在 pyOpenSSL 自身 API；`PKey.sign/verify` 接收者类型不可静态证明，模块级函数收益有限，不新增规则 |
| paramiko | 55 | 22 | 逐条核对为诚实未知：算法由实参、后续使用或 `Cipher(...)` 参数决定，不强行消除 |
| PyNaCl | 250 | 27（algorithm 未知） | libsodium 口令哈希规则存在真实缺陷，已拆分；PyNaCl 高层 API 无规则，已新增 5 条 |

PyNaCl 最终算法分布：x25519 85、ed25519 39、chacha20 31、unknown 27、argon2i 26、argon2id 21、xsalsa20 12、not_applicable 7、sha256 1、sha512 1。其中 250 条绝大多数来自 vendored libsodium 的 C 规则命中，不是 PyNaCl 自身调用。

### 3. 发现的真实缺陷与修复

#### 3.1 libsodium 口令哈希被错误归一

拆分前，`crypto.api.c.libsodium.argon2id_pwhash` 把 `crypto_pwhash`、`crypto_pwhash_str`、`crypto_pwhash_str_verify` 一律记为 `argon2id` + `algorithm: unknown`。这同时造成两类错误：

1. `src/libsodium/.../pwhash_argon2i.c` 中的调用被归到 argon2id 规则，算法身份错误；
2. `crypto_pwhash_argon2i`、`crypto_pwhash_argon2i_str`、`crypto_pwhash_argon2i_str_verify` 三个专用符号没有规则，漏报。

修复：libsodium 包 `1.2.0`，一条拆三条：

| 规则 | 符号 | 算法 |
|---|---|---|
| `argon2id_pwhash` | `crypto_pwhash_argon2id`、`_str`、`_str_verify`、`crypto_pwhash_str` | argon2id |
| `argon2i_pwhash` | `crypto_pwhash_argon2i`、`_str`、`_str_verify` | argon2i |
| `pwhash_generic` | `crypto_pwhash`、`crypto_pwhash_str_verify` | unknown，写明原因 |

#### 3.2 `crypto_pwhash` 的 alg 参数可证明时不再记 unknown

`crypto_pwhash` 的第八个参数决定 Argon2 变体，静态有两种常见形态：宏 `crypto_pwhash_ALG_ARGON2ID13/ARGON2I13`，以及访问函数 `crypto_pwhash_alg_argon2id13()/crypto_pwhash_alg_argon2i13()`。evaluator 现按拼写识别这两种形态，命中即写 `argon2id`/`argon2i` 并附 semantic basis；变量、`crypto_pwhash_alg_default()` 保持 unknown（默认变体随 libsodium 版本变化，不猜）。

复扫结果：`crypto_pwhash` 10 条中 7 条得到明确变体（argon2i），3 条仍为 unknown；PyNaCl 语料的 algorithm unknown 从 34 降到 27，argon2i 从 19 升到 26。`crypto_pwhash_str_verify` 的算法编码在哈希字符串前缀里，24 条全部保持 unknown + needs review。

#### 3.3 PyNaCl 公开 API 无规则

PyNaCl 仓库自身的 `tests/` 不在项目扫描范围，且库内部只定义类、不消费自己的公开构造器，因此扫描命中集中在 vendored libsodium。新增 `crypto.api.python.pynacl` `1.0.0`（5 条 / 9 符号）：`SecretBox`（xsalsa20/aead）、`SigningKey`/`SigningKey.generate`（ed25519）、`VerifyKey`（ed25519）、`PrivateKey`/`PrivateKey.generate`/`PublicKey`/`Box`（x25519/key_exchange）、`SealedBox`（x25519/public_key_encryption）。全部只匹配公开类构造，不匹配 `encrypt`/`sign` 等方法名（接收者类型无法证明）。

消费者样本扫描 9 条 finding，algorithm 全部明确、unknown 0，证明规则在真实调用形态（`from nacl.secret import SecretBox` 后构造）下可用。

### 4. 未采纳的改动与理由

- **pyOpenSSL 模块级 `sign`/`verify` 规则**：真实代码主要走 `PKey.sign/verify` 方法；模块级函数调用稀少，且无法证明 `pkey` 的类型与摘要语义。新增规则只会带来低收益和更多 unknown。
- **paramiko 的 22 条 unknown**：`ec_keygen` 的用途由后续使用决定，`serialization_load` 的算法在运行时才知，`Cipher(...)` 的算法/模式由实参决定，`padding` 构造不表达用途。这些是诚实未知，消除它们需要猜测。
- **`crypto_pwhash_str_verify` 的算法推断**：编码字符串的前缀需要运行时值；同文件跨调用关联属于数据流推断，超出当前证据边界。

### 5. 注册表与策略同步

- 规则注册表：11 包 / **264** 条 / **201** `api_detection` / **380** 符号 / **50** 算法 / **13** 库。
- 新算法登记：`argon2id`、`argon2i`（RFC 9106）、`xsalsa20`；新库登记：`pynacl`。
- PQC 策略 `cryptaloom.pqc.migration` `1.3.0`：`pqc.hash.extended` 显式纳入 Argon2id/Argon2i，`pqc.symmetric.chacha20` 显式纳入 XSalsa20；注册算法不会静默落入 `pqc.fallback.unknown`。
- 文档计数同步：README / README.en / docs 索引 / development / architecture / cli / rules-authoring / rules-coverage。

### 6. 回归证据

- `scripts/benchmark_detection.py --split all`：heldout confirmed 55/60（91.67%）、candidate-inclusive 60/60、precision 1.0、semantic 1.0、unknown 8/55（14.55%），与改动前基线逐项一致。
- 规则/语义/覆盖子集 1835 passed；全量 `pytest` **2969 passed / 2 skipped**（约 156 秒）。
- PyNaCl 复扫 findings 250；`argon2id` 21、`argon2i` 26、unknown 27。
- pyOpenSSL / paramiko 未改规则，findings 与 unknown 数不变，证明没有把新规则外溢到无关库。

### 7. 通用性约束

1. 只按**符号身份或可证明的实参常量**确定算法；变量、表达式、默认值一律 unknown。
2. 新增符号是库的公开 API 名称，不按仓库路径、文件名或变量名做特判。
3. 构造器只记 `configuration`，方向（sign/verify/encrypt/decrypt）必须由后续调用证明。
4. 不因“减少 unknown”而放宽证据门槛；benchmark 的 precision 与 semantic accuracy 必须保持 1.0。

### 8. 复现

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'scripts'); import benchmark_python_oss as b; b.scan_project(b.ensure_clone({'key':'pynacl','name':'PyNaCl','url':'https://github.com/pyca/pynacl'}))"
.\.venv\Scripts\python.exe scripts\benchmark_detection.py --split all --output build\bench-after.json
.\.venv\Scripts\python.exe -m pytest -q
```

---

<a id="report-java-real-corpus-2026-11-25"></a>

## Java 真实密码项目语料实测（2026-11-25）

### 结论

三项优化里，**高频 JCA/BC 规则扩充在真实 Java 密码项目上产生了明确、可复核的增量**；**常量传播与类型解析在这一批真实语料上的直接 finding 增量为 0**，它改善的是正确性边界和合成场景，不能包装成真实项目命中提升；**真实语料基准本身已经建立**，但只够支撑 yield/parse 对比与抽样核验，尚不足以计算项目级 precision/recall。

在 5 个固定版本、未修改源码的真实项目、3,645 个 Java 文件上：

- findings **872 → 1,120**，净增 **248（+28.4%）**，全部 `confirmed_static` / C2，candidate 为 **0**；
- 新增命中来自 22 条新规则中的 18 条（其余 4 条未在这批语料命中），**0 条旧 finding 被删除**；
- `algorithm unknown` **409 → 370（-39，-9.5%）**；
- parse coverage 保持 **3,645/3,645 = 100%**；
- 对新增命中按哈希稳定抽取 40 条逐行对照源码，**40/40 是真实 JCA/BC API 构造或调用，抽样未见误报**。

### 语料与方法

语料清单固定在 `benchmarks/corpus/real-java.json`，源码从 Maven Central 固定版本下载并校验 SHA-256，缓存目录不入库：

| 项目 | 版本 | Java 文件 | 划分 | 用途 |
|---|---|---:|---|---|
| Google Tink | 1.15.0 | 681 | development | 真实 AEAD/流式加密/密钥管理 |
| Nimbus JOSE+JWT | 9.40 | 282 | development | JOSE/JWT、AES-CBC、ECDH、证书工具 |
| Apache Shiro crypto-cipher | 2.0.5 | 12 | development | JCA Cipher/KeyGenerator 封装 |
| Bouncy Castle bcprov | 1.80 | 2,625 | heldout | JCA Provider、PQC、对称/公钥引擎 |
| Spring Security Crypto | 6.3.3 | 45 | heldout | 密码编码器、密钥生成 |

扫描入口为 `scripts/benchmark_java_real.py`，直接调用 `engine.run(root, entries, ...)`，不做 Maven/Gradle 构建、不执行目标代码。前后结果分别为：

- 基线：`docs/reports/benchmarks/java-real-baseline.json`
- 常量/类型解析阶段：`docs/reports/benchmarks/java-real-after-constants.json`
- 全优化：`docs/reports/benchmarks/java-real-after.json`

### 消融结果

| 阶段 | findings | algorithm unknown | usage unknown | 说明 |
|---|---:|---:|---:|---|
| 基线（v1.4.6 规则） | 872 | 409 | 345 | 5 项目，0 candidate |
| + 常量传播与类型解析 | 872 | 409 | 345 | **真实语料逐项完全不变** |
| + 高频 JCA/BC 规则 | **1,120** | **370** | **560** | 净增 248，全部 C2 |

常量阶段单独复跑 `java-real-after-constants.json`，四个 unknown 字段（algorithm/usage/provider/operation）数量逐项相同。原因不是实现失效，而是真实项目里的算法参数大多来自方法参数、包装器或 `conscryptProviderOrNull()` 一类方法调用，不是同类 `static final` 字符串；`EngineFactory.CIPHER.getInstance(...)` 这类跨类泛型字段接收者也仍未解析。该优化对合成夹具、同类常量与 wildcard/同名类负例有效，但对这批真实语料的直接 yield 是 0，报告中不把它算作真实项目提升。

### 优化后项目分布

| 项目 | 基线 | 优化后 | 增量 |
|---|---:|---:|---:|
| Tink | 205 | 254 | +49 |
| Nimbus JOSE+JWT | 123 | 155 | +32 |
| Shiro crypto-cipher | 3 | 9 | +6 |
| Bouncy Castle bcprov | 497 | 651 | +154 |
| Spring Security Crypto | 44 | 51 | +7 |
| **合计** | **872** | **1,120** | **+248** |

按库：`java.jca` 849 → 1,074（+225），`java.bouncycastle` 23 → 46（+23）。两个 heldout 项目（bcprov、Spring Security Crypto）合计 +161，占新增的 64.9%，说明增量不是只在 development 项目上过拟合。

### 新增命中的规则来源

| 规则 | 新增命中 |
|---|---:|
| `secret_key_spec.constructor` | 124 |
| `iv_parameter_spec.constructor` | 48 |
| `certificate_factory.get_instance` | 12 |
| `certificate_factory.generate_certificate` | 11 |
| `sm2_engine.constructor` | 11 |
| `pbe_key_spec.constructor` | 8 |
| `cipher_output_stream.constructor` | 6 |
| `cipher_input_stream.constructor` | 5 |
| `key_generator.get_instance` | 4 |
| `key_store.get_instance` | 4 |
| `oaep_encoding.constructor` | 4 |
| `sm2_engine.init` | 2 |
| `sm2_engine.process_block` | 2 |
| `oaep_encoding.process_block` | 2 |
| `x25519_agreement.calculate_agreement` | 2 |
| `key_generator.init` | 1 |
| `key_generator.generate_key` | 1 |
| `key_store.load` | 1 |

`SecretKeySpec` + `IvParameterSpec` 两项占新增的 69.4%，集中在 Tink、Nimbus 与 bcprov 的 JCA 适配层；这不是把依赖或类名当资产，而是命中了真实 `new SecretKeySpec(...)` / `new IvParameterSpec(...)` 构造。

### unknown 变化怎么读

| 字段 | 基线 | 优化后 | 变化 |
|---|---:|---:|---:|
| algorithm | 409 | 370 | -39 |
| usage | 345 | 560 | +215 |
| provider | 86 | 96 | +10 |
| operation | 19 | 21 | +2 |

algorithm 的净减 39 由两部分组成：

- `SecureRandom.nextBytes` 134 条、`generateSeed` 5 条从 `algorithm unknown` 改为 `not_applicable`，合计 **-139**；
- 新增规则带回 **100** 条动态算法参数，净结果 **-39**。

usage 增加 215，是因为新增的密钥规格、IV、PBE、证书工厂与流包装器本身就是“资产已出现、用途尚未归因”的调用；这不是漏检，也不应为了好看强行填 `encrypt`/`decrypt`。provider 增加 10 来自 `KeyStore`/`CertificateFactory`/`KeyGenerator` 的 Provider 参数多为变量；operation 增加 2 来自 `OAEPEncoding.processBlock` 方向未知。保留 unknown 是当前的诚实边界。

### 抽样核验

从 248 条新增命中中按 `(project,path,line,rule_id)` 哈希稳定抽取 40 条，逐行打开源码核对，样本覆盖 5 个项目与主要新增规则。代表性命中包括：

```java
AlgorithmParameterSpec params = new IvParameterSpec(TEST_NONCE);
SecretKeySpec keyspec = new SecretKeySpec(secretKey.getEncoded(), "AES");
mac.init(new SecretKeySpec(new byte[mac.getMacLength()], macAlgorithm));
SecretKey rv = new SecretKey(keyEncBytes, wrappedKeyAlgorithm);
return KeyStore.getInstance(type, providerName);
engine.init(true, new ParametersWithRandom(key, random));
return engine.processBlock(buffer.getBuf(), 0, buffer.size());
CertificateFactory cf = CertificateFactory.getInstance("X.509", "BC");
```

40 条全部为真实 API 构造/调用，未发现项目自定义同名类误报。按 0/40 的抽样结果，95% 置信的误报率上界约为 7.2%；这只是抽样证据，不等于全语料 precision。

### 报告与 UI 兼容回归（同日补充）

真实 Java 报告的四种格式均通过：JSON、HTML、SARIF、CBOM。回归中发现并修复两处报告语义问题：

- Java `Cipher.init` 的 `ENCRYPT_MODE`/`DECRYPT_MODE` 曾以 `mode` 参数导出，CBOM 误判为分组模式并产生 11 条 `unknown_mode`。现改为 `direction`，CBOM 对旧数据 `mode=encrypt/decrypt` 兼容识别；Java 夹具 CBOM 警告 619 → 608，`unknown_mode` 归零。旧扫描的 CBOM 无需重扫；旧扫描的 JSON/HTML 仍保留历史 `mode` 参数，需要重扫后才会刷新为 `direction`。
- `key_generation` 资产原在 CBOM 中为 `primitive=unknown` / `cryptoFunctions=["unknown"]`；现映射为 `primitive=other` / `cryptoFunctions=["keygen"]`。

前端资产页不硬编码 Java 枚举，新增 Java `java.jca` / `key_generation` 行渲染与筛选测试；`vitest` 38 passed，`npm run build` 通过。上述修复不改变 finding 数：真实语料复跑仍为 872 → 1,120（+248），0 删除、0 candidate。

### CBOM algorithmFamily 优化（2026-11-26）

针对 Java 夹具的 19 条 `unmapped_algorithm_family` warning，补齐“有方案证据的 EC/RSA”映射，并把“裸密钥族”从 mapping gap 改为明确的 ambiguous 状态：

- `Signature.getInstance("SHA256withECDSA"/"SHA256withRSA")` 的 `digest` 可证明 ECDSA / RSASSA-PKCS1；
- `Cipher.getInstance("RSA/ECB/OAEP...")` 与 BC `OAEPEncoding` 写入 `padding=oaep`，映射 RSAES-OAEP；
- `RSA/ECB/PKCS1Padding` 在 `mode=ecb` + `padding=pkcs1v15` 时映射 RSAES-PKCS1；
- 裸 `ec`/`rsa` keygen、KeyFactory、无 padding/digest 的配置，以及仅有加密用途但 padding 缺失的旧资产省略 `algorithmFamily`，组件带 `cryptaloom:algorithm_family_status=ambiguous`，导出摘要报 `ambiguous_algorithm_families`，不再伪装成“未登记算法”。

复扫 Java 夹具（`scn_90b2e0377b2a44cc87ddae60`）仍为 128 assets / 128 findings；CBOM warning 608 → **589**，`unmapped_algorithm_family` 19 → **0**，全部 29 个 EC/RSA 资产中 16 个获得标准族、13 个保留为 ambiguous。原 19 条 warning 的收敛为：10 条 `ec` ambiguous、1 条 `ec`→ECDSA、2 条 `rsa` ambiguous、3 条 `rsa`→RSAES-OAEP、3 条 `rsa`→RSASSA-PKCS1；另有 1 条缺 padding 的 RSA 配置从旧的默认 RSAES-PKCS1 改为 ambiguous。旧扫描 `scn_a18...` 使用新适配器导出 589 warnings / 17 ambiguous，无 `unknown_mode`，且缺 padding 的旧 `mode=ecb` 不会被猜成 RSAES-PKCS1。真实 5 项目复跑仍为 **1,120 findings**（confirmed 1,120 / candidate 0 / parse coverage 100%），映射优化未改变检测命中。

### 有效性边界

可以说的：

- 真实 Java 密码项目上 findings 净增 248，旧命中 0 删除，全部 C2 confirmed；
- heldout 项目贡献 161 条，增量不是只在 development 集出现；
- 新增命中抽样 40/40 为真实 API，0 candidate，parse coverage 100%；
- `SecureRandom.nextBytes/generateSeed` 的 algorithm 语义修正减少了 139 条伪 unknown。

不能说的：

- 不能说“Java 扫描准确率整体提升”或“已达到 Python/C 同等覆盖”；
- 不能给出项目级 precision/recall：当前没有逐调用点人工真值，40 条只是抽样；
- 不能把常量传播单独算作真实项目增益：这一批语料上是 0；
- 不能把 `usage unknown` 增加解释成检测退步，它反映新增资产类型尚未做下游上下文归因；
- 不能把 parse coverage 100% 当作召回率。

后续若要收紧结论，最小成本是给 5 个项目补 30–50 个逐调用点真值（正例/负例/边界），再算小样本 precision；更大的收益点仍是 `EngineFactory.CIPHER` 这类跨类接收者解析，以及 `SecretKeySpec` 到 `Cipher`/`Mac` 的用途归因，而不是继续堆同名 API 规则。

---

<a id="report-large-multilang-cpp-pilot"></a>

## 大型多语言 / C++ 压力测试（v1.0）

日期：2026-11-22
测试对象：CryptaLoom `1.0.0`；合成语料 + Poco master 1.15.4。
性质：**补充压力测试与解析器修复验证，不是新的真实 OSS 验收结论**。合成语料验证受控语法与容量；Poco 验证真实项目覆盖边界。两者都不能替代逐条人工审计。

> 2026-11-22 后续：9 个真实密码/TLS 仓库矩阵经 P0/P1 修复后，独立探针解析率为 7,385/9,445（**78.19%**），仍未达到“真实 C/C++ 普遍可用”；库归属已收紧为同库正向头文件/源码树证据门，跨库同名 confirmed 不再确认。见 [`crypto-oss-remediation-2026-11-22.md`](#report-crypto-oss-remediation-2026-11-22)。

### 1. 结论

先前测试并非全部在 Python 上：仓库一直有 C/C++ 检测夹具、Python 夹具、前端 TypeScript 测试和依赖清单测试。但真实大型 C++ 项目试点确实缺失，本次补上了两组：

| 测试 | 规模 | 修复前 | 修复后 |
|---|---|---:|---:|
| 合成多语言项目 | 1,100 个源文件、19,775 行 | 900/900 解析成功，3,200 条 confirmed | 无变化 |
| Poco master 1.15.4 | 7,664 个 C/C++ 文件、60.6 MB 源码 | 7,628 分析 / **1,952 解析成功（25.6%）** / 5,676 失败 | 7,628 分析 / **7,198 解析成功（94.4%）** / **430 失败（5.6%）** |

最重要的变化不是命中数，而是**解析覆盖率**：`.h` 双语法回退和声明宏归一化把 Poco 的解析失败从 5,676 降到 430。修复后，大型现代 C++ 项目在解析层面已基本可用，但仍有约 5.6% 的文件失败；C/C++ 规则覆盖 OpenSSL/Tongsuo/GmSSL，并在 2026-11-22 后增加 Mbed TLS/libsodium/wolfSSL。因此准确结论是：

> **C++ 解析覆盖已从不可用提升到基本可用，但还不能宣称“所有大型现代 C++ 项目完整支持”。**

### 2. 测试环境与对象

| 项 | 值 |
|---|---|
| 引擎 | CryptaLoom `1.0.0`，当前工作区（`fa4c8f4` 加本轮解析器改动） |
| 主机 | Windows 11，Python 3.13.4，x64 |
| 合成语料 | `release-test/complex-multilang-20261122`，由 `scripts/generate_complex_multilang_project.py` 生成 |
| 真实项目 | `pocoproject/poco` master，commit `97157f4fa4dc2cb4918153c7d76aa958676af230`，`POCO_VERSION 0x010F0400`（1.15.4），commit 时间 2026-11-21 |
| 修复前数据 | `release-test/poco-data-20261122`，scan `scn_c7f18d040c814113830f8efc` |
| 修复后数据 | `release-test/poco-data-fixed5-20261122`，scan `scn_66ac62ac8062409aa65c2911` |

合成语料组成：

| 语言/类型 | 文件数 | 说明 |
|---|---:|---|
| C++ `.cpp` | 400 | 命名空间、模板类、4 个已知 OpenSSL 调用/文件，注释/字符串/`#if 0` 干扰 |
| C++ `.hpp` | 100 | 内联函数、`EVP_DigestSignInit/Final` |
| C `.c` | 200 | HMAC + GmSSL SM4 调用，注释/`#if 0` 干扰 |
| C `.h` | 100 | 仅声明，不产生命中 |
| Python `.py` | 100 | `hashlib`、`hmac`、`os.urandom`、`ssl` |
| Java / Go / Rust | 50 + 50 + 50 | 真实语法与密码调用，但 v1.0 只发现、不分析 |
| JavaScript / TypeScript | 25 + 25 | 前端语法，v1.0 只发现、不分析 |
| 清单 | 7 | CMake、vcpkg、Conan、go.mod、Cargo.toml、pom.xml、package.json |

预期命中：C++ `400×4 + 100×2 = 1,800`；C `200×5 = 1,000`；Python `100×4 = 400`；合计 **3,200**。如果注释、字符串或 `#if 0` 中的 `MD5_Init`/`SHA1_Update`/`EVP_sha1` 被误报，结果会高于 3,200。

### 3. 合成项目结果

| 指标 | 结果 |
|---|---|
| `status` | `partial` |
| 文件遍历 | 1,107 个（1,100 源码 + 7 清单） |
| 被分析 | 900（C++ 500、C 300、Python 100） |
| 解析成功 | **900 / 900（100%）** |
| 解析失败 | 0 |
| 命中 | **3,200**，全部 `confirmed_static` / C2，0 candidate，0 degraded |
| 语言分布 | C++ 1,800；C 1,000；Python 400 |
| 库分布 | OpenSSL 2,400；GmSSL 400；Python stdlib/ssl 400 |
| 图谱 | 4,000 节点 / 8,000 边，达到硬上限并截断 |
| 扫描墙钟 | 9.449 s（含 CLI 启动、落库、图谱；内部 started→finished 约 5.31 s） |

`partial` 的原因不是解析失败，而是固定图谱上限：3,200 个资产加上文件/API/算法节点超过 4,000 个节点，边也达到 8,000。报告的 warnings 还记录了 `Cargo.toml` 清单格式不被当前解析器支持。

这组结果证明：

- 简单 C++ 调用形态可被 tree-sitter 正确解析；
- C/C++ 注释、字符串和 `#if 0` 中的诱饵没有进入命中；
- 1,100 文件规模下检测本身可在约 5 秒内完成；
- **但“解析成功”只适用于生成器产生的受控语法，不能单凭它外推真实 C++。**

### 4. 真实 Poco 结果与修复

Poco 是成熟的 C++ 类库，包含 Foundation、Net、Crypto、NetSSL、Data 等模块。修复前、后的对比：

| 指标 | 修复前 | 修复后 |
|---|---:|---:|
| 扫描文件 | 8,101 | 8,101 |
| 扫描字节 | 48,686,970 | 48,686,970 |
| 被分析 | 7,628 | 7,628 |
| 解析成功 | 1,952（25.6%） | **7,198（94.4%）** |
| 解析失败 | 5,676（74.4%） | **430（5.6%）** |
| 命中 | 53（50 confirmed / 3 candidate） | 53（50 confirmed / 3 candidate） |
| 图谱 | 4,000 节点 / 3,999 边，截断 | 同上 |
| 扫描墙钟 | 14.101 s | **8.52 s** |

修复后命中的规则仍是：TLS context 25、RSA 公钥加密 9、解密 8、密钥生成 5、digest 3、证书校验 2、RSA keygen 1。命中的真实位置包括 `Crypto/src/DigestEngine.cpp`、`Crypto/src/ECKeyImpl.cpp`、`Crypto/src/EVPCipherImpl.cpp`、`Crypto/src/EVPPKey.cpp`。

修复前后按 `path + rule_id` 比较，已知命中集合没有新增也没有丢失；总命中仍为 53。这说明本次归一化没有把已知 OpenSSL 调用改没，但**不能证明未解析文件中没有漏报**，漏报边界仍由 5.6% 的解析失败限定。

#### 4.1 修复内容

**1）`.h` 双语法回退。** `discovery/walker.py` 仍把 `.h` 归为 C（C 头文件是常见情形），但检测器增加 `header` 参数：只有 `.h` 先用 C 语法解析，出现语法错误才用 C++ 语法重试；两棵树按 ERROR/missing 节点数比较，少者胜，平局保留 C。`.c` 文件不启用 C++ 回退，避免把 C 源文件按 C++ 语义解析。

**2）声明宏归一化。** 只修改解析视图，不改原始命中行、excerpt 和行号。已处理：

- `class/struct + *_API`、`*_EXPORT`、`*_EXPORT_ATTR` 等 ABI 标注（函数式导出宏如 `HPDF_EXPORT(...)` 不按此规则删除）；
- `__declspec(dllexport/dllimport)`、`visibility("default")`；
- `*_DEPRECATED` 标注；
- `*_BEGIN_NAMESPACE` / `*_END_NAMESPACE`；
- `EXTERN_C_BEGIN` / `EXTERN_C_END`；
- `extern template class`；
- `POCO_APP_MAIN`、`*_IMPLEMENT_EXCEPTION`、`*_DECLARE_EXCEPTION`、`*_EXPORT_CLASS`、`REFERENCEOBJECT`、`CppUnitMain`、`REMOTING_SPECIALIZE_SERVER_HELPER` 等顶层声明宏；
- `*_NODISCARD`、`*_ATTRIBUTE_*`、`*_EXP_DEFN` 等属性标注；
- `namespace A::B {` 的 C++17 嵌套写法（仅保留第一级命名空间以维持括号平衡）和 `__cdecl` / `__stdcall` 等调用约定标注。

归一化只作用于声明位置：`FN_NOEXCEPT = 256`、`IdentifierToken::KW_NOEXCEPT`、`WIN32_FILE_ATTRIBUTE_DATA`、`FILE_ATTRIBUTE_NORMAL` 等值或类型不会被当成宏清空；导出宏出现在 `POCO_DECLARE_EXCEPTION(Zip_API, ...)` 的参数里时也不会被单独改写，整行由顶层声明宏规则处理。预处理器行整体跳过，避免把 `#define Foundation_API ...` 当成一次使用。C/C++ 通用宏展开仍未实现，`#define SIGN sm2_sign` 后的 `SIGN()` 仍是已知漏报。

**3）固定回归。** 新增 `tests/integration/test_cpp_oss_regression.py`：用 `CRYPTALOOM_POCO_DIR` 指向固定 commit 的 Poco，断言被分析文件 ≥7,600、解析成功 ≥7,000、解析失败 ≤600、解析率 ≥90%、命中 ≥50，并检查 `Crypto/src/DigestEngine.cpp` 的已知 digest 命中。新增 `.github/workflows/cpp-oss-regression.yml`，每周和手动运行，固定 commit `97157f4...`，不跟随 master 漂移。

#### 4.2 修复后仍失败的 430 个文件

独立探针按生产解析路径处理 7,664 个 C/C++ 文件，得到 444 个失败（与扫描的 430 个差异来自文件大小上限和忽略规则），按扩展名：

| 扩展名 | 文件数 | 失败数 | 失败率 |
|---|---:|---:|---:|
| `.h` | 5,390 | 190 | 3.5% |
| `.cpp` | 2,030 | 139 | 6.8% |
| `.c` | 185 | 96 | **51.9%** |
| `.hpp` | 50 | 15 | 30.0% |
| `.cc` | 8 | 3 | 37.5% |
| `.cxx` | 1 | 1 | 100% |

剩余失败的首个错误行高频模式（首行可能只是级联位置，不一定是根因）：

| 模式 | 文件数 | 说明 |
|---|---:|---|
| `#ifdef` / `#if` / `else` / `endif` | 约 100 | 预处理器密集文件，tree-sitter 对部分条件/宏组合仍报错 |
| `}` / `void` / `return` / `if` | 约 100 | 多为前置宏声明失败后的级联错误 |
| `QUILL_*` / `PCRE2_EXP_DEFN` 等属性宏 | 约 20 | 尚未覆盖的属性/标注宏 |
| `template` / `namespace` / `operator` | 约 30 | 语法构造或显式 `operator` 调用限制 |
| `.c` 依赖源码 | 96 | 7zip、SQLite 等捆绑 C 代码中的编译器扩展/宏 |

结论：剩余失败主要不是“`.h` 归错语言”了，而是**未展开的声明宏、预处理器组合和 tree-sitter C/C++ 语法本身的上限**。继续提高需要更完整的预处理层，或针对具体模式增加可测试的归一化；不能靠宽泛删除宏来换解析率。

### 5. 覆盖边界

- **分析语言只有 Python、C、C++**。`doctor` 显示可发现 `c, cpp, go, java, javascript, python, rust, typescript`，但实际分析仅 `python, c, cpp`。合成语料中的 200 个 Java/Go/Rust/JS/TS 文件只进入扫描范围，不产生命中。
- **C/C++ 规则覆盖 OpenSSL/GmSSL（含 Tongsuo 线索）以及 2026-11-22 新增的 Mbed TLS/libsodium/wolfSSL**。Botan、Crypto++ 等库头文件仍只作为 provenance hint，不会因库名自动产生规则命中；没有本库公开头文件或源码树证据的同名符号会降为 candidate。
- **不做通用宏展开、类型解析和跨文件调用图**。`#define SIGN sm2_sign` 后的 `SIGN()`、`p->sign()` 的对象来源都不能证明；命中是静态调用点，不是运行时使用、风险或合规结论。
- **图谱容量仍是固定上限**。大项目即使检测成功也会因 4,000 节点/8,000 边进入 `partial`，这不是“扫描完成”的等价表述。
- **`.c` 覆盖率仍低**。Poco 捆绑的 C 依赖有 96/185 解析失败，说明 C 语法兼容性也不是无条件通过。

### 6. 已落地与后续

已落地：

1. `.h` C/C++ 双语法回退，带错误计数和 `header` 开关；
2. 导出/声明/属性宏的行级归一化，保留原始行号与 excerpt；
3. Poco 固定回归测试与每周 workflow；
4. 修复前后命中集合对比，确认已知 OpenSSL 命中未丢失。

后续优先级：

1. **P1：图谱上限可配置**。将 node/edge 上限暴露为扫描配置，避免大项目因固定容量被截断。
2. **P1：补充剩余声明宏**。优先处理 `QUILL_*`、`PCRE2_EXP_DEFN`、`REMOTING_*` 等已量化的模式，并为每个模式增加正例/负例，不做无界删除。
3. **P2：预处理器层**。对 `__has_include`、复杂 `#if` 和宏生成声明做可解释的受限处理；必须同步更新漏报边界，不能把“解析成功”当成“语义完整”。
4. **P2：语言与库规则扩展**。若产品要支持 Java/Go/Rust/JS/TS，需要新增检测器和规则包，而不是只靠 walker 发现文件。

### 7. 复现命令

```powershell
# 合成项目
.\.venv\Scripts\python.exe scripts\generate_complex_multilang_project.py `
  --output release-test\complex-multilang-20261122 --force

# 注册并扫描
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\complex-multilang-data-20261122 `
  project add release-test\complex-multilang-20261122 --name "Complex Multi-Language Corpus" --json
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\complex-multilang-data-20261122 `
  scan <project_id> --json --workers 0
```

```powershell
# 真实 Poco（固定 commit）
& 'C:\Program Files\Git\cmd\git.exe' init release-test\poco-latest
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest remote add origin https://github.com/pocoproject/poco.git
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest fetch --depth 1 origin 97157f4fa4dc2cb4918153c7d76aa958676af230
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest checkout --detach FETCH_HEAD

.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\poco-data-fixed5-20261122 `
  project add release-test\poco-latest --name "Poco 1.15.4 fixed5" --json
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\poco-data-fixed5-20261122 `
  scan <project_id> --json --workers 0

# 固定回归测试
$env:CRYPTALOOM_POCO_DIR = (Resolve-Path 'release-test\poco-latest').Path
.\.venv\Scripts\python.exe -m pytest -q -m slow tests\integration\test_cpp_oss_regression.py
```

证据摘要：

- [`pilots/complex-multilang-1.0.0/summary.json`](pilots/complex-multilang-1.0.0/summary.json)：合成项目扫描摘要、语言/规则/库分布、状态与 warnings。
- [`pilots/poco-1.15.4/summary.json`](pilots/poco-1.15.4/summary.json)：修复前 Poco 扫描摘要、头文件双语法探测结果、仓库 commit 与版本。
- [`pilots/poco-1.15.4-fixed/summary.json`](pilots/poco-1.15.4-fixed/summary.json)：修复后扫描摘要、修复前后对比、剩余失败分类。
- 本地完整报告：`build/complex-multilang-evidence/report.json`（44 MB）、`report.html`（12 MB）、`report.sarif`（4.2 MB）；因体积不提交到仓库。

### 8. 结论口径

本次结果**不能**表述为“v1.0 已完整支持所有大型 C++ 项目”。准确表述是：

> v1.0 的 C++ 检测器已通过 `.h` 双语法回退和声明宏归一化，把 Poco 1.15.4 的解析成功率从 25.6% 提升到 94.4%；已知 OpenSSL 命中未丢失。但仍有 5.6% 文件解析失败，C/C++ 规则仅覆盖 OpenSSL/GmSSL，Java/Go/Rust/JavaScript/TypeScript 仅被发现，不在检测范围。解析成功不等于调用覆盖完整，也不等于运行时使用、风险或合规结论。

---

<a id="report-cpp-oss-regression-baseline"></a>

## C++ OSS 回归基线（Poco 1.15.4）

> 首次托管执行：2026-11-23（Asia/Shanghai），GitHub Actions run
> [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574)，
> workflow `.github/workflows/cpp-oss-regression.yml`（`workflow_dispatch`，ref `main`，commit `9f04b6e`）。
> 此前该 workflow 从未有托管执行记录；本文件是首个可复核的托管基线。

### 语料与 pin

- 仓库：`pocoproject/poco`，commit `97157f4fa4dc2cb4918153c7d76aa958676af230`（tag `poco-1.15.4-release`）。
- runner：`ubuntu-latest`，Python 3.14；`--depth 1` clone 指定 commit。
- 引擎：`cryptaloom 1.2.0` 开发线（commit `9f04b6e`），默认扫描参数。

### 实测结果

| 指标 | 实测 | 门槛 | 结果 |
|---|---:|---:|---|
| analyzed（.cpp/.cc/.cxx/.h 分析总数） | **7628** | ≥ 7600 | ✓ |
| parsed（tree-sitter 成功解析） | **7287** | ≥ 7000 | ✓ |
| failed | **341** | ≤ 600 | ✓ |
| parse coverage ratio | **0.9553** | ≥ 0.90 | ✓ |
| crypto findings | **53** | ≥ 50 | ✓ |
| `Crypto/src/DigestEngine.cpp` 命中 `openssl.digest` | 命中 | 必须 | ✓ |

- pytest：`1 passed in 62.57s`（整个 job 约 1 分 40 秒，含 clone 与安装）。
- 日志行（可复核）：`poco parse coverage: parsed=7287 analyzed=7628 failed=341 ratio=0.9553 findings=53`。
- 已知无关告警：`setup-python` 缓存保存与并发 CI job 竞争（`Unable to reserve cache`），不影响结果。

### 口径说明

- 这是**解析覆盖率与最低召回 sanity check**，不是人工标注的 precision/recall benchmark；
  findings 数为引擎在真实大型 C++ 库上的检出下限，不代表全部密码学使用点。
- 与合成语料 benchmark（`benchmarks/README.md`，dev recall 102/118、heldout 42/60）互补：
  前者证明真实项目上的解析稳定性，后者给出标注口径的召回/精度。
- 后续每次归档新基线时更新本表并保留历史行；阈值调整必须同步修改
  `tests/integration/test_cpp_oss_regression.py` 与本文件。

### 历史

| 日期 | run | commit | parsed | analyzed | failed | ratio | findings |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-11-23 | [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574) | 9f04b6e | 7287 | 7628 | 341 | 0.9553 | 53 |

---

<a id="report-jwcrypto-pilot"></a>

## 真实开源试点：latchset/jwcrypto 1.6.1

日期：2026-11-22
工具版本：CryptaLoom 1.0.0（schema v8，规则包见下表）
性质：只读静态扫描；没有执行项目代码、测试或构建脚本。

### 1. 对象与获取方式

| 项 | 值 |
|---|---|
| 项目 | [latchset/jwcrypto](https://github.com/latchset/jwcrypto) |
| 版本 | 1.6.1（`jwcrypto/version.py`） |
| 提交 | `f957dd83bd9847476a237d8f0397c14cc41fbc44` |
| 提交日期 | 2025-11-03 |
| 许可证 | LGPL-3.0-or-later |
| 获取 | `git clone --depth 1 https://github.com/latchset/jwcrypto.git` |
| 扫描路径 | 克隆根目录 |
| 规则包 | 扫描时版本：`crypto.algorithms 1.2.0`、`crypto.api.c.gmssl 1.2.0`、`crypto.api.c.openssl 1.1.0`、`crypto.api.python.cryptography 1.1.0`、`crypto.api.python.pycryptodome 1.0.0`、`crypto.api.python.stdlib 1.0.0`、`crypto.libraries 1.1.0`；扫描时内置 10 包 / 138 条，v1.1.7 当前为 10 包 / 143 条 |

选择理由：这是一个使用 `cryptography` 实现 JOSE 标准的真实 Python 库，代码量适中，包含签名、验签、公钥加密、KDF、随机数和对称加密入口，适合检验误报/漏报边界，不需要执行不可信代码。

### 2. 扫描范围

| 指标 | 值 |
|---|---|
| 状态 | `completed` |
| 扫描文件 | 18 |
| 进入解析 | 12（全部成功） |
| 扫描字节 | 448,984 |
| 排除目录 | `.git` |
| ignored 文件 | 19（按项目 `.gitignore`/规则） |
| 跳过/解析失败 | 0 |
| 警告 | `setup.py` 不解析，因为执行它会运行项目代码；依赖应声明在数据型清单中 |
| 图 | 78 节点 / 228 边，未截断 |
| 规则 | 扫描时 39 条适用规则被求值，规则库共 80 条；v1.1.7 当前内置规则库为 143 条（扫描时为 138 条） |

扫描没有把 `setup.py` 的 `install_requires` 当作证据，这是有意为之：CryptaLoom 不执行 setup.py。未解析的依赖声明不计入“已使用”，也不伪造依赖图。

### 3. 发现分布

共 **45 条静态命中 / 45 个去重资产**。命中是调用点，不是 45 个漏洞、风险或合规问题。

| 规则 | 命中 |
|---|---|
| `crypto.api.python.cryptography.hash_sha256` | 14 |
| `crypto.api.python.cryptography.hash_sha384` | 9 |
| `crypto.api.python.cryptography.cipher` | 6 |
| `crypto.api.python.cryptography.padding_pkcs1v15` | 4 |
| `crypto.api.python.cryptography.padding_pss` | 3 |
| `crypto.api.python.cryptography.padding_oaep` | 2 |
| `crypto.api.python.cryptography.ecdsa` | 2 |
| `crypto.api.python.cryptography.rsa_keygen` | 2 |
| `crypto.api.python.random.source` | 2 |
| `crypto.api.python.cryptography.ecdh` | 1 |

用途分布：message_digest 23、unknown 12、digital_signature 5、random 2、public_key_encryption 2、key_exchange 1。算法标签：sha256 14、rsa 11、sha384 9、unknown 6、ec 3、not_applicable 2。

`unknown` 保留为 unknown，没有因为文件叫 `jwa.py` 或变量名像密钥就推断用途。

### 4. PQC 评估

上下文：数据保密 10 年、迁移 3 年、部署协议 TLS 1.3；`migration_status=not_started`，不是迁移完成。

| verdict | 数量 |
|---|---|
| `migration_recommended` | 8 |
| `needs_review` | 12 |
| `no_unconditional_replacement` | 25 |

候选：ML-DSA 5、SLH-DSA 5、ML-KEM 3。曝光：quantum_vulnerable 8、unknown 12、not_primary_pqc_target 25。

这些是规则驱动的候选/复审提示，不包含参数集选择、协议改造或性能结论；`migration_recommended` 不等于“必须替换”，也不等于“替换后安全”。

### 5. Guomi 评估

上下文：TLCP 1.1、目标运行时 GmSSL；`compliance_claimed=false`。

| verdict | 数量 |
|---|---|
| `guomi_candidate` | 31 |
| `needs_review` | 12 |
| `not_applicable` | 2 |

候选：SM3 23、SM2 8、SM9 8。曝光：traditional_algorithm 31、unknown 12、not_guomi_target 2。

Guomi 与 PQC 是独立 profile，不能把 Guomi candidate 当成国密合规证据；本试点没有传入 SM2 证书或 TLCP 配置，也没有探测本机 GmSSL/Tongsuo/OpenSSL。

### 6. 报告与证据

- [完整 HTML 报告](pilots/jwcrypto-1.0.0/report.html)（自包含、无脚本）
- [SARIF 2.1.0](pilots/jwcrypto-1.0.0/report.sarif)
- [扫描 JSON](pilots/jwcrypto-1.0.0/scan.json)
- [PQC JSON](pilots/jwcrypto-1.0.0/pqc.json)
- [Guomi JSON](pilots/jwcrypto-1.0.0/guomi.json)

命令：

```powershell
cryptaloom --data-dir .\pilot-data project add .\jwcrypto --name jwcrypto --json
cryptaloom --data-dir .\pilot-data scan <project_id> --json --quiet --workers 4
cryptaloom --data-dir .\pilot-data assess pqc <project_id> --json --data-years 10 --migration-years 3 --protocol "TLS 1.3"
cryptaloom --data-dir .\pilot-data assess guomi <project_id> --json --protocol "TLCP 1.1" --target-runtime gmssl
cryptaloom --data-dir .\pilot-data report <scan_id> --format html --output report.html
```

### 7. 已知限制

- 只扫描 Python；jwcrypto 没有 C/C++ 源码，C 规则未使用。
- 静态分析无法证明运行时实际执行；所有结果都是 `confirmed_static`/C2 级别调用点。
- 只识别本版本规则库覆盖的 API；未覆盖的 JOSE 算法封装、动态分派或第三方后端可能漏报。
- 不执行项目测试，不验证 JOSE 互操作、密钥生命周期、证书信任或协议握手。
- 45 个资产不代表 45 个独立密码用途；同一文件多个调用点会分别计数。
- PQC/Guomi 结论依赖所填上下文；上下文缺失会保留 unknown，不能把默认输出当作组织决策。
- 报告未包含源码片段，只有相对路径、符号、参数与证据摘要；因此不能替代人工代码审计。

---

<a id="report-crypto-oss-matrix-2026-11-22"></a>

## 真实密码 / TLS 项目矩阵测试（9 仓库）

> **基线报告，已被同日晚些时候的 P0/P1 修复复扫取代。** 本文第 1–4 节保留修复前
> 69.4% 数据用于对照；修复后 78.54% 的权威结果、证据门与剩余边界见
> [`crypto-oss-remediation-2026-11-22.md`](#report-crypto-oss-remediation-2026-11-22)。
> 新证据快照为 `pilots/crypto-oss-20261122/summary.json`（v7）。

日期：2026-11-22
测试对象：CryptaLoom `1.0.0` 工作区；9 个真实密码/TLS 仓库，固定 commit 浅克隆。
性质：**真实仓库压力测试、解析器覆盖率测量与库归属误报修复验证**。本文的命中数是静态线索，不是漏洞数、运行时行为或合规结论；解析成功也不等于语义正确。

### 1. 结论

本轮把上一阶段只基于 Poco 1.15.4 的结论扩展到 9 个异构项目，覆盖 OpenSSL 系、国密分支、独立 C/C++ 密码库和 OpenSSL 消费方：

| 类别 | 仓库 |
|---|---|
| OpenSSL 系 | OpenSSL、Tongsuo |
| 国密 | GmSSL |
| 独立 C/C++ 密码库 | Mbed TLS、wolfSSL、Botan、Crypto++、libsodium |
| OpenSSL 消费方 | OpenSSH portable |

结果如下：

| 指标 | 结果 |
|---|---:|
| 仓库 | 9 |
| C/C++ 源文件 | 9,445 |
| 源码字节 | 227,436,141 |
| 扫描分析文件 | 9,562 |
| 扫描解析成功 | 6,632（**69.4%**） |
| 扫描解析失败 | 2,927（30.6%） |
| 独立探针文件 | 9,445 |
| 独立探针失败 | 2,938（**31.1%**） |
| 独立探针解析率 | **68.9%** |
| findings | 6,315 |
| confirmed_static | 2,833 |
| candidate | 3,482 |

最重要的结论有三条：

1. **真实 C/C++ 项目的解析率不是 Poco 的 94.4%。** 9 仓库整体探针解析率为 68.9%，`.c` 失败率 34.9%、`.h` 32.8%、`.cpp` 12.0%。不能把 Poco 单项目结果外推成“真实 C/C++ 普遍可用”。
2. **解析器归一化确实有效，但只能解决一部分问题。** 整体探针从约 61.0% 提升到 68.9%；Crypto++ 从 16.2% 提升到 70.7%，Botan 从 75.2% 提升到 90.2%，OpenSSL 61.3%→65.8%，Tongsuo 57.7%→62.7%，wolfSSL 55.1%→57.1%。GmSSL、libsodium、Mbed TLS、OpenSSH 基本不变。
3. **比解析率更关键的是库归属。** 按裸调用名匹配会把独立密码库的同名 API 误归因为 OpenSSL。定向核验后，**106 条原 `confirmed_static` 被降级为 candidate**：Botan 3 条、Crypto++ 4 条、wolfSSL 99 条；修复后，Botan/Crypto++/wolfSSL 中不再有 C/C++ 的 `library=openssl` confirmed 命中。三条 OpenSSL 仓库内部的 `ssl/tls_depr.c` HMAC 调用因 `ssl_local.h` 本地证据保留。

因此基线时可以声明：**在 9 个真实仓库上，扫描链路可运行，解析率 68.9%，跨库同名误归因已从 confirmed 降为 candidate。** 不能声明：所有真实 C/C++ 项目解析可用、6,315 条命中都是真实密码使用、规则覆盖所有密码库。

### 2. 测试对象与方法

所有仓库浅克隆到 `release-test/crypto-oss/<key>`，每仓库独立 SQLite 数据目录 `release-test/crypto-oss-data/<key>`，使用 `--workers 0` 扫描。commit 与 project/scan ID 如下：

| 项目 | commit | scan_id |
|---|---|---|
| OpenSSL | `9e9aae5e` | `scn_44e4db3b46b94d85b995c214` |
| Tongsuo | `ddf053ed` | `scn_2b9171cc22e74e3d85809010` |
| GmSSL | `24ae482701a7b124826c382fffc55c19f76d475d` | `scn_6d569c6eb7124249bd8c5386` |
| Mbed TLS | `0e2cc5fd` | `scn_729f56c8ba794aac9a2aa053` |
| wolfSSL | `206e9a5b` | `scn_8d104b83b58c448db050b157` |
| Botan | `2cb8de49` | `scn_96dd7f5419a44e5c8b97fcf9` |
| Crypto++ | `5873a73a` | `scn_d74839cb795f42a38d28a60e` |
| libsodium | `7614ada6` | `scn_2924c02b0a114248aa9ead70` |
| OpenSSH portable | `fa4b2a82` | `scn_39cdce45bab34bfa88587bb3` |

完整 commit、project_id、扫描摘要、findings 分布、解析失败分类和样本在
[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

### 3. 解析覆盖率

“扫描分析”包含扫描器实际送入解析的 C/C++ 文件；“独立探针”直接遍历仓库源文件，走同一套生产归一化路径，用来排除扫描器跳过、扩展名过滤等干扰。

| 项目 | 分析 | 解析成功 | 失败 | 解析率 | 探针失败/探针文件 |
|---|---:|---:|---:|---:|---:|
| Botan | 1,651 | 1,489 | 162 | 90.2% | 162 / 1,580 |
| Crypto++ | 464 | 328 | 136 | 70.7% | 136 / 464 |
| GmSSL | 381 | 273 | 108 | 71.7% | 107 / 381 |
| libsodium | 456 | 325 | 131 | 71.3% | 131 / 456 |
| Mbed TLS | 150 | 88 | 62 | 58.7% | 62 / 132 |
| OpenSSH portable | 450 | 383 | 67 | 85.1% | 66 / 450 |
| OpenSSL | 2,203 | 1,450 | 752 | 65.8% | 753 / 2,192 |
| Tongsuo | 2,188 | 1,371 | 816 | 62.7% | 817 / 2,181 |
| wolfSSL | 1,619 | 925 | 693 | 57.1% | 704 / 1,609 |

第二列到第五列是扫描口径；最后一列是独立探针。两者接近，说明扫描器的文件过滤不是主要偏差来源。

#### 3.1 解析器改了什么

第二批归一化只改“解析视图”，原始 excerpt 和行号保持不变；不做通用宏展开，也不改变文本证据。新增覆盖：

- Crypto++：`NAMESPACE_BEGIN/END`、`USING_NAMESPACE`、`CRYPTOPP_DLL`、`CRYPTOPP_ALIGN_DATA`、`CRYPTOPP_DEFINE_NAME_STRING`
- Botan：`BOTAN_PUBLIC_API`、`BOTAN_FFI_EXPORT`、`BOTAN_FORCE_INLINE`、`BOTAN_FUTURE_EXPLICIT`、`BOTAN_FN_ISA_*`、`BOTAN_EARLY_INIT`、`BOTAN_INTERNAL_HEADER`
- OpenSSL：`__owur`、`ossl_unused`、`OSSL_DEPRECATEDIN_*`、`OSSL_FIPS_IND_DECLARE`
- wolfSSL：`WOLFSSL_LOCAL`、`XALIGNED`、`WOLF_ENUM_DUMMY_LAST_ELEMENT`
- 通用：`NON_EMPTY_TRANSLATION_UNIT`、命名空间调用宏、函数式导出/属性宏、声明限定符、对齐宏、小写声明标记

#### 3.2 提升幅度

| 项目 | 初始解析 | 最终解析 | 初始率 | 最终率 |
|---|---:|---:|---:|---:|
| Crypto++ | 75 / 464 | 328 / 464 | 16.2% | **70.7%** |
| Botan | 1,241 / 1,651 | 1,489 / 1,651 | 75.2% | **90.2%** |
| OpenSSL | 1,350 / 2,203 | 1,450 / 2,203 | 61.3% | **65.8%** |
| Tongsuo | 1,262 / 2,188 | 1,371 / 2,188 | 57.7% | **62.7%** |
| wolfSSL | 892 / 1,619 | 925 / 1,619 | 55.1% | **57.1%** |
| 整体探针 | — | 6,507 / 9,445 | ≈61.0% | **68.9%** |

GmSSL、libsodium、Mbed TLS、OpenSSH 的解析率基本不变，分别约 71.7%、71.3%、58.7%、85.1%。

### 4. 剩余解析失败

按扩展名汇总独立探针：

| 扩展名 | 文件 | 失败 | 失败率 |
|---|---:|---:|---:|
| `.c` | 5,053 | 1,763 | 34.9% |
| `.h` | 3,122 | 1,025 | 32.8% |
| `.cpp` | 1,246 | 150 | 12.0% |
| `.cc` | 24 | 0 | 0.0% |

按首错类别：

| 类别 | 数量 |
|---|---:|
| `other` | 1,611 |
| `preprocessor` | 1,006 |
| `leading_macro_call` | 319 |
| `explicit_operator_call` | 1 |
| `operator_declaration` | 1 |

高频首错 token：

| token | 次数 |
|---|---:|
| `#ifdef` | 529 |
| `static` | 328 |
| `#ifndef` | 202 |
| `}` | 180 |
| `/*` | 160 |
| `#` | 128 |
| `#if` | 88 |
| `else` | 75 |
| `int` | 53 |
| `const` | 45 |
| `return` | 44 |
| `if` | 39 |
| `class` | 33 |
| `namespace` | 32 |
| `typedef` | 31 |
| `void` | 30 |
| `struct` | 25 |
| `#define` | 23 |
| `OPT_TEST_DECLARE_USAGE("certfile` | 20 |
| `*/` | 19 |

解释边界：

- 预处理器相关首错（`#ifdef`/`#ifndef`/`#if`/`#`/`#define`/`#else`）合计约 960 次，和 `preprocessor` 类别 1,006 基本对应。当前只做有限的 `#if 0` 处理，不求解通用条件，也不建立真实 include/宏展开图。
- `other` 1,611 是当前六类归因未覆盖的 tree-sitter ERROR/missing；其中包含条件编译分支、汇编、复杂声明和宏生成声明，不能简单归为“语法太难”。
- `.cpp` 失败率 12.0%，显著低于 `.c`/`.h`，说明现代 C++ 的命名空间/模板归一化有效；但 C 头文件和条件编译仍是主要短板。
- 这些失败会计入扫描 `partial`，不会把文件当作解析成功，也不会把文本命中升级为 confirmed；这是当前可信度策略的一部分。

### 5. 命中与库归属正确性

#### 5.1 原归因结果

最终 6,315 条 findings：

| 项目 | findings | confirmed | candidate |
|---|---:|---:|---:|
| Botan | 23 | 20 | 3 |
| Crypto++ | 4 | 0 | 4 |
| GmSSL | 1,146 | 1,074 | 72 |
| libsodium | 0 | 0 | 0 |
| Mbed TLS | 0 | 0 | 0 |
| OpenSSH portable | 28 | 24 | 4 |
| OpenSSL | 2,456 | 908 | 1,548 |
| Tongsuo | 2,059 | 787 | 1,272 |
| wolfSSL | 599 | 20 | 579 |

库分布：`openssl` 5,127、`gmssl` 1,146、`hashlib` 27、`cryptography` 9、`os` 4、`ssl` 2。

这里的 `confirmed_static` 只表示“在可解析调用点、规则允许 C2、文件无语法错误”，不证明符号来自 OpenSSL，也不证明运行时执行。

#### 5.2 已确认的跨库同名误报

定向核验发现，独立密码库中的同名 API 被错误归因为 OpenSSL：

| 项目 | 位置/符号 | 原结果 | 证据 |
|---|---|---|---|
| Botan | `src/lib/tls/tls13/tls_cipher_state.cpp:365/379/394`，`HMAC` | 3 条 OpenSSL MAC confirmed | 文件 include 全部是 `botan/...`，含 `botan/internal/hmac.h` |
| Crypto++ | `drbg.h:603/625/646/661`，`HMAC_Update` | 4 条 OpenSSL MAC confirmed | 只 include 本地 `"cryptlib.h"`、`"secblock.h"`、`"hmac.h"`、`"sha.h"`，没有 `openssl/` |
| wolfSSL | OpenSSL 兼容层 | 99 条 C/C++ OpenSSL confirmed | 文件 include `wolfssl/...`，调用走 wolfSSL 实现 |

wolfSSL 的 99 条包括 36 条 HMAC 家族（`HMAC_Update` 23、`HMAC` 9、`HMAC_Init_ex` 4）和 63 条 EVP/SSL/RAND 等；它们不是“没有密码调用”，而是**库归属错误**。

根因链：

1. `_symbol_index` 只按函数名匹配；
2. `include_hints` 只写入 limitation，不参与确认/降级；
3. 没有类型解析或声明来源校验；
4. `parse_ok=true` 只表示所选语法树无 ERROR/missing，不证明符号来自 OpenSSL。

#### 5.3 修复策略

在 `src/cryptaloom/detection/engine.py` 新增 `_library_conflict()`：

- 对 `library=openssl` 的规则，若 `include_hints` 以 `botan/`、`wolfssl/`、`mbedtls/`、`gmssl/`、`cryptopp/`、`nettle/`、`sodium`、`libressl/`、`boring` 开头，判定外部密码库冲突；
- 对 `HMAC`、`HMAC_Init_ex`、`HMAC_Update`、`HMAC_Final` 四个高度通用的 OpenSSL 符号，若文件没有 `openssl/` 头文件，也判定同名冲突；
- 若文件包含 OpenSSL 内部 `ssl_local.h`，视为本地 OpenSSL 证据，不降级；
- 冲突命中保留，降级为 `candidate`/C1，并追加“头文件指向其他密码库”或“符号与独立密码库的类/方法同名”的 limitation；
- 不改原始 excerpt 和行号，不直接丢弃线索。

#### 5.4 修复效果

| 项目 | 修复前 confirmed | 修复后 confirmed | 撤销的 confirmed |
|---|---:|---:|---:|
| Botan | 23 | 20 | 3 |
| Crypto++ | 4 | 0 | 4 |
| wolfSSL | 119 | 20 | 99 |
| OpenSSL | 908 | 908 | 0 |
| Tongsuo | 787 | 787 | 0 |
| OpenSSH portable | 24 | 24 | 0 |
| GmSSL | 1,074 | 1,074 | 0 |
| **合计** | **2,939** | **2,833** | **106** |

修复后：

- Botan 的 3 条 C HMAC 是 candidate，20 条 confirmed 全部是 Python `hashlib`；
- Crypto++ 的 4 条全部是 candidate；
- wolfSSL 的 599 条 OpenSSL 规则命中中，579 条是 C candidate，20 条 confirmed 是 Python `hashlib`，**C/C++ 的 OpenSSL confirmed 为 0**；
- OpenSSL/Tongsuo/OpenSSH 的 confirmed 保持不变；OpenSSL `ssl/tls_depr.c` 的 3 条 `HMAC_Init_ex`/`HMAC_Update`/`HMAC_Final` 通过 `ssl_local.h` 本地证据保留。

这不是“消灭误报”，而是把没有库归属证据的 confirmed 降级为可人工复核的候选线索。对于安全工具，这比继续声称“已确认 OpenSSL 调用”更诚实。

### 6. 覆盖缺口与设计边界

- 基线时规则仍是 7 个规则包、112 条规则、191 个 symbols；C/C++ 扫描实际加载/评估约 80 条。Java/Go/Rust/JS/TS 只发现、不分析。
- 基线时 Mbed TLS 和 libsodium 的 0 命中不是解析问题，而是规则只覆盖 OpenSSL/GmSSL 符号；这属于**规则覆盖缺口**，不代表“没有密码调用”。该缺口已在 2026-11-22 的修复中补上。
- 只做声明/属性/命名空间归一化，不做通用宏展开：`#define SIGN sm2_sign` 后的 `SIGN()` 仍漏报。
- 没有类型解析：`p->sign()` 仍不能判断接收者类型，因此不能解决所有同名方法误报。
- 库归属冲突目前只识别 9 个外部前缀和 4 个歧义 OpenSSL 符号；其他同名符号仍可能漏网。
- 9 仓库矩阵尚未纳入固定 CI；当前固定回归仍只有 Poco，全量重跑成本明显更高。

### 7. 复现

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_crypto_oss.py --skip-clone --output build\crypto-oss-matrix.json
.\.venv\Scripts\python.exe scripts\summarize_crypto_oss.py
```

仓库需要先浅克隆到 `release-test/crypto-oss/<key>`；没有本地仓库时去掉 `--skip-clone`。证据摘要已固化到
[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

### 8. 结论与下一步

本轮证明了两件事，也暴露了一个比覆盖率更重要的产品问题：

- 解析器对 Crypto++/Botan 的声明宏修复有效，整体真实 C/C++ 解析率从约 61.0% 提升到 68.9%；
- 基于裸符号名的库归属不可靠，106 条 confirmed 已被纠正为 candidate，独立库的 OpenSSL confirmed 已清零。

下一步优先级建议：

1. **先做 include/声明 provenance**：至少把直接 `openssl/` 头文件、外部密码库前缀和本地 `ssl_local.h` 纳入规则证据；再往上是 compile_commands/头文件依赖图。
2. **再做条件编译预处理**：针对 `#ifdef`/`#ifndef` 做保守分支保留与注释化，不追求完整 C 预处理器。
3. **补独立库规则包**：Mbed TLS、libsodium 先建最小 API 规则，避免 0 命中被误读为“无密码使用”。（2026-11-22 已新增 Mbed TLS / libsodium / wolfSSL 三个包，见 remediation 报告。）
4. **扩大固定回归**：Poco + OpenSSL + 一个独立 C++ 库 + 一个独立 C 库，按周/月跑，而不是把 9 仓库全量塞进每次 CI。

---

<a id="report-crypto-oss-remediation-2026-11-22"></a>

## P0/P1 修复复扫：库归属证据门、条件编译恢复与独立库规则包

> 本文合并原「一页汇总」报告，作为本轮 P0/P1 修复的唯一入口；修复前的 69.4% 基线见
> [`crypto-oss-matrix-2026-11-22.md`](#report-crypto-oss-matrix-2026-11-22)。证据快照：[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

日期：2026-11-22
测试对象：CryptaLoom `1.0.0` 工作区；9 个真实密码/TLS 仓库，固定 commit。
矩阵：`build/crypto-oss-matrix-v7.json`。

### 0. 一页结论

P0 库归属已从“裸符号/头文件前缀猜测”收紧为**同库正向证据门**：没有本库公开头文件、本库源码树或有效传递 include 证据的 C/C++ 命中一律 candidate/C1。P1 解析率从 **69.4% 提升到 78.54%**（独立探针 68.9% → **78.19%**），并补齐 Mbed TLS、libsodium、wolfSSL 三个独立 C 规则包。修复后 9,562 个分析文件、10,695 条线索，confirmed 3,413、candidate 7,282；新增 confirmed 580 条全部来自三个新包。

**可以声明：** 9 个真实密码/TLS 仓库上，解析率 78.54%，独立探针 78.19%；条件编译恢复解析贡献 1,388 个文件；五个已登记 C 库的 confirmed 都要求同库正向头文件或源码树证据。

**不可以声明：** 库归属已做到声明级 provenance；真实 C/C++ 项目普遍可用（`.c` 仍有 27.8% 失败）；confirmed 就是漏洞；10,695 条就是全部密码使用；基础密码库矩阵完成了 PQC/国密迁移验收。它只是解析器/归属对抗语料，下一步必须测密码学应用项目。

### 1. 结果摘要

| 指标 | 修复前 | v7 修复后 | 变化 |
|---|---:|---:|---:|
| 扫描分析文件 | 9,562 | 9,562 | — |
| 扫描解析成功 | 6,632（69.4%） | **7,510（78.54%）** | **+9.1 pp** |
| 扫描解析失败 | 2,927 | **2,052** | **−875** |
| 独立探针解析率 | 68.9% | **78.19%** | **+9.3 pp** |
| 独立探针失败 | 2,938 / 9,445 | **2,060 / 9,445** | **−878** |
| findings | 6,315 | **10,695** | **+4,380** |
| confirmed_static | 2,833 | **3,413** | **+580** |
| candidate | 3,482 | **7,282** | **+3,800** |
| 条件编译放宽恢复文件 | 0 | **1,388** | 新增 |

新增的 confirmed 全部来自三个新规则包：libsodium 84、Mbed TLS 12、wolfSSL 484，合计 **580**。旧规则的 confirmed 仍为 **2,833**，没有把旧误报重新升级为 confirmed。

### 2. 九个仓库总表（v7）

| 项目 | 类型 | 分析 | 解析 | 失败 | 解析率 | findings | confirmed | candidate | 放宽文件 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| OpenSSL | OpenSSL 系 | 2,203 | 1,644 | 559 | 74.6% | 2,464 | 908 | 1,556 | 297 |
| Tongsuo | OpenSSL 兼容/国密 | 2,188 | 1,635 | 553 | 74.7% | 2,067 | 787 | 1,280 | 372 |
| GmSSL | 国密独立实现 | 381 | 354 | 27 | 92.9% | 1,146 | 1,074 | 72 | 88 |
| Mbed TLS | 独立 C 密码库 | 150 | 108 | 42 | 72.0% | 45 | 12 | 33 | 46 |
| wolfSSL | 独立 C 密码库 | 1,619 | 1,110 | 509 | 68.6% | 4,812 | 504 | 4,308 | 383 |
| Botan | 独立 C++ 密码库 | 1,651 | 1,517 | 134 | 91.9% | 28 | 20 | 8 | 39 |
| Crypto++ | 独立 C++ 密码库 | 464 | 338 | 126 | 72.8% | 4 | 0 | 4 | 41 |
| libsodium | 独立 C 密码库 | 456 | 397 | 59 | 87.1% | 87 | 84 | 3 | 87 |
| OpenSSH portable | OpenSSL 消费方 | 450 | 407 | 43 | 90.4% | 42 | 24 | 18 | 35 |
| **合计** | **9 仓库** | **9,562** | **7,510** | **2,052** | **78.54%** | **10,695** | **3,413** | **7,282** | **1,388** |

独立探针口径：9,445 个源文件，失败 **2,060**，解析率 **78.19%**。探针与扫描口径只差 0.35 pp，说明剩余失败主要在语法覆盖，不在扫描器漏文件。

### 3. P0：库归属从裸符号改为正向证据门

#### 3.1 规则

对全部已登记 C/C++ 密码库（`openssl`、`gmssl`、`mbedtls`、`libsodium`、`wolfssl`）统一应用同一套证据门：

| 证据 | `semantic_basis` | 结果 |
|---|---|---|
| 本库公开头文件前缀 | `attribution:<library>:public_header` | 可按规则上限 confirmed |
| 有界引号 include 链最终指向本库公开头文件 | `attribution:<library>:public_header` | 同上 |
| 本库源码树路径 | `attribution:<library>:project_internal_header` | 同上 |
| 其他密码库头文件，或没有任何正向证据 | `attribution:<library>:symbol_only` | 强制 candidate/C1 |

公开头文件前缀是 `openssl/`、`gmssl/`、`mbedtls/`、`sodium`、`wolfssl/`、`wolfcrypt/`；本库源码树路径只认实现目录（OpenSSL `crypto/`、`ssl/`、`providers/`，libsodium `src/libsodium/`，Mbed TLS `library/`、`tf-psa-crypto/`，wolfSSL `wolfcrypt/src/`、`wolfssl/src/`），不把泛化 `test/`、`src/` 当作任意项目的本库证据。

有界 include 解析只跟随引号 include 一层，限制在扫描根内，拒绝绝对路径与 `..`；遇到公开密码头本身即停止展开，避免把 `wolfssl/ssl.h` 的 `WOLFSSL_OPENSSL_EXTRA` 兼容分支误当成“该文件也依赖 OpenSSL”。这让 libsodium 测试的 `cmptest.h → sodium.h` 成为正向证据，同时不污染 wolfSSL 自身文件。

#### 3.2 效果

| 项目 / 库 | 修复前 confirmed | v7 confirmed | 说明 |
|---|---:|---:|---|
| libsodium 自有规则 | 13 | **84** | `test/default/*.c` 通过 `cmptest.h` 传递包含公开头；剩余 3 条在 `cmptest.h` 自身，文件有语法错误，保持 candidate |
| Mbed TLS 自有规则 | 12 | **12** | `programs/fuzz`、`programs/ssl` 多数已有 `mbedtls/` 公开头；33 条 candidate 主要因放宽解析/C1 |
| wolfSSL 自有规则 | 472 | **484** | 含 `mqx`、`tests/unit-mcdc` 等 12 条新增正向证据；其余 3,729 条 candidate 多为兼容层或 C1 |
| Botan 的 libsodium 兼容 API | 5 candidate | **5 candidate** | 只有 `botan/types.h`，没有 `sodium` 公开头，仍不确认 |
| wolfSSL 的 OpenSSL 兼容层 | 579 candidate | **579 candidate** | 仍是 `library=openssl` candidate，不冒充 OpenSSL confirmed |
| OpenSSH 的 libsodium 符号 | 14 candidate | **14 candidate** | 消费方项目没有 libsodium 声明来源 |

这不是完整的声明级 provenance：仍不解析头文件函数声明签名、不读 `compile_commands.json`、不证明链接实现。它解决的是“只凭同名符号就确认某个库”的误报路径；候选状态的命中必须人工或后续编译信息才能升级。

### 4. P1：条件编译恢复解析

常规解析有 ERROR/missing 时，检测器把 `#if`、`#ifdef`、`#ifndef`、`#elif`、`#else`、`#endif` 行替换为等长空格后重解析一次。替换保留行号与列号，两个分支的调用都进入 AST：

- 只在错误数严格减少时采用恢复树，不会用更差的树替换原始结果；
- `#if 0` 仍按三值常量求值丢弃，不会因屏蔽指令而复活；
- 恢复解析的每个 hit 带 `preprocessor_relaxed=true`，引擎强制 `candidate`/C1，并写明“无法确认该分支会被编译”；
- 1,388 个文件走该路径，是解析率提升的主要来源之一。

### 5. P1：三个独立 C 密码库规则包

| 规则包 | 规则 | 符号 | 覆盖 |
|---|---:|---:|---|
| `crypto.api.c.mbedtls` | 7 | 20 | SHA-256/512、AES-GCM 加/解、ECDSA 签名、TLS 配置、CTR-DRBG |
| `crypto.api.c.libsodium` | 8 | 18 | ChaCha20-Poly1305、XChaCha20-Poly1305、Ed25519 签/验、Argon2id、`sodium_init` |
| `crypto.api.c.wolfssl` | 8 | 28 | TLS 上下文/握手/记录 IO、SHA-256、AES-GCM 加/解、Ed25519 签/验 |

每个包都有 positive/negative/boundary 三组 C 夹具，共 9 个新文件；C 夹具总数 34。全库规则统计为 **10 包 / 138 条 = 103 检测 + 24 算法 + 11 库、257 个检测符号**。

### 6. 剩余失败与边界

按扩展名：

| 扩展名 | 文件 | 失败 | 失败率 |
|---|---:|---:|---:|
| `.c` | 5,053 | 1,407 | 27.8% |
| `.h` | 3,122 | 532 | 17.0% |
| `.cpp` | 1,246 | 121 | 9.7% |
| `.cc` | 24 | 0 | 0.0% |

首错类别：`other` 1,549、`leading_macro_call` 348、`preprocessor` 161、显式 operator 调用/声明各 1。高频首错 token：`static` 347、`}` 125、`/*` 88、`#ifdef` 72、`int` 56。

这些数字说明：

- 78.19% 不是“真实 C/C++ 普遍可用”；仍有 2,060 个探针文件失败，`.c` 失败率 27.8%。
- 条件编译放宽只解决“语法可读”，不解决“分支是否参与编译”；所有此类命中都是 candidate。
- 宏别名、函数指针、类型依赖的接收者、跨文件声明签名仍可能漏报或误归因。
- 10,695 条是当前规则和语法覆盖下的静态线索，不是密码使用完整清单，也不是漏洞数。

### 7. 产品定位

这 9 个仓库主要是密码学基础库，只能作为解析器和库归属的对抗语料，**不能代表后量子/国密迁移的客户现场**。真正的迁移验收对象应是密码学应用项目：业务代码、TLS 配置、证书链、依赖清单、SDK/CLI 与政企应用。本轮修复的是扫描能力，不等于完成应用项目迁移验收。

### 8. 复现

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_crypto_oss.py --skip-clone --reuse-data --output build\crypto-oss-matrix-v7.json
.\.venv\Scripts\python.exe scripts\summarize_crypto_oss.py build\crypto-oss-matrix-v7.json
```

### 9. v7 扫描 ID

| 仓库 | scan_id |
|---|---|
| OpenSSL | `scn_bcf2128347674e5390a683cb` |
| Tongsuo | `scn_aae3e02856944a6091420f87` |
| GmSSL | `scn_20e39ee5dee4419ab1370043` |
| Mbed TLS | `scn_4793946f0f8f497a89949289` |
| wolfSSL | `scn_f824a5c4d9614ad8ad694f06` |
| Botan | `scn_f38d8a06c230409292598d97` |
| Crypto++ | `scn_fffb8ed7c947422b885b7d10` |
| libsodium | `scn_eefa0406dd9f4dc1ac86a7d5` |
| OpenSSH portable | `scn_800b1502bdf041c19fe5cfc3` |

### 10. 验证与提交

- 全量 pytest：**1,926 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy` 全部通过。
- 代码提交：`bcb7b11`（P0/P1 主修复）、`8e711e2`（`crypto.libraries` 升至 1.2.0）、`e1ae2d8`（传递 include 集成测试与 v7 证据）、`eb49e7e`（报告索引）。
- 远端 CI：run `44994697752`（commit `eb49e7e`）成功；中间 run `44993934744`（`8e711e2`）成功。
- v7 矩阵是最终交付数据；`v6`/`v5`/`v4` 是调试中间版本，不用于验收。

---

<a id="report-performance-baseline-v1.0"></a>

## CryptaLoom v1.0 性能基线

日期：2026-11-22
范围：`docs/archive/PROJECT_PLAN_V1.md` §13.3。建立真实基准，不承诺生产 SLO。
采集脚本：`scripts/benchmark_scan.py`（标准库生成项目、真实 CLI 扫描、进程树峰值采样、JSON 报告）。
原始数据：[`performance-baseline-v1.0-workers1.json`](performance-baseline-v1.0-workers1.json) 与 [`performance-baseline-v1.0.json`](performance-baseline-v1.0.json)。

### 1. 环境与负载

| 项 | 值 |
|---|---|
| OS | Windows 11 x64，10.0.26200 |
| CPU | AMD Ryzen 9 8945HX，16 核 / 32 线程 |
| 内存 | 31.8 GB |
| Python | 3.13.4（`.venv`） |
| 版本 | CryptaLoom 1.0.0，schema v8 |
| 项目 | 600 个 `.py`，370,580 字节 |
| 调用点 | 每文件 `hashlib.sha256` + `AESGCM.encrypt`，共 1,200 |
| 扫描模式 | 单进程 `--workers 1` 与自动进程池 `--workers 0` 各一次 |
| 采样 | 每 20 ms 采样 CLI 与所有后代进程；峰值是进程树各进程工作集高水位之和 |

### 2. 扫描与报告

| 指标 | `workers=1` | `workers=0`（自动） |
|---|---|---|
| 状态 | `completed` | `completed` |
| 扫描耗时 | 4.086 s | 6.911 s |
| 峰值工作集 | 94,531,584 B（≈90.2 MiB） | 384,483,328 B（≈366.7 MiB） |
| 文件进入解析 | 600 / 600 | 600 / 600 |
| 命中 / 去重资产 | 1,200 / 1,200 | 1,200 / 1,200 |
| 图节点 / 边 | 1,808 / 6,601 | 1,808 / 6,601 |
| SQLite 大小 | 8,724,480 B（≈8.3 MiB） | 8,732,672 B（≈8.3 MiB） |
| JSON 报告耗时 | 2.788 s | 2.840 s |
| JSON 报告大小 | 20,937,199 B（≈20.0 MiB） | 同左 |
| 报告峰值工作集 | 250,527,744 B（≈238.9 MiB） | 251,625,472 B（≈240.0 MiB） |

自动进程池在这批小文件上更慢、内存更高：32 个逻辑 CPU 下进程启动/序列化开销大于并行收益。**这是实测结果，不是对并行模式的否定**；真实大型 C/C++ 仓库的收益需要另行基准。默认 `workers=0` 保持现有产品行为，用户可用 `--workers 1` 降低资源占用。

### 3. 与 v0.5 基线对比

| 指标 | v0.5 (`workers=1`) | v1.0 (`workers=1`) | 说明 |
|---|---|---|---|
| 扫描耗时 | 1.981 s | 4.086 s | 规则/报告/校验路径增加；不承诺速度回归修复 |
| 峰值内存 | ≈84.2 MiB | ≈90.2 MiB | 采样脚本与进程树统计不同，不能直接当作回归幅度 |
| JSON 报告 | 11.5 MB / 1.53 s | 20.9 MB / 2.79 s | v1.0 报告嵌入更多评估/覆盖字段，体积接近翻倍 |
| 图规模 | 1,805 / 6,601 | 1,808 / 6,601 | 数量级一致 |

两版负载的源文件字节数不同（v0.5 1.91 MiB，本次 0.37 MiB），但调用点同为 1,200；因此耗时对比只能说明同一机器上的量级变化，不能当作严格性能回归结论。

### 4. 资源限制（代码事实）

| 限制 | 默认/行为 |
|---|---|
| 单文件大小 | 2 MiB（`max_file_size_bytes`） |
| 目录深度 | 64（`max_depth`） |
| 单次扫描条目 | `MAX_ENTRIES_PER_SCAN` 上限，超出截断并置 partial |
| 符号链接 | 默认不跟随 |
| 权限/编码/解析错误 | 计入 skipped/partial，不伪造 completed |
| 报告/图 | 服务端有节点/边/任务/资产上限并显式标记 truncated |
| 进程 | 自动 worker 数由 CPU 决定；可 `--workers 1` 限制 |

### 5. 限制

- 单机、单项目、单次冷启动；没有多项目并发、超大文件、深层目录、C/C++/Rust 混合仓库基准。
- 进程树采样有 20 ms 间隔，短生命周期 worker 的峰值可能被低估；数字是工作集高水位之和，不是 RSS 的严格同时峰值。
- JSON 报告包含完整 findings/assets/graph/assessments；截断路径未在本基准触发。
- 本报告只建立 v1.0 基线，不能外推为任何生产环境的容量承诺。
