# CryptaLoom

> **项目标识：** 仓库名、Python 包名 `cryptaloom`、CLI 命令、数据库文件 `cryptaloom.sqlite3`、数据目录与 `CRYPTALOOM_*` 环境变量统一使用 **CryptaLoom** 拼写。

**密码资产发现、分析与迁移平台**  
Cryptographic Discovery, Assessment & Migration Platform

[![CI](https://github.com/axin0X/CryptaLoom/actions/workflows/ci.yml/badge.svg)](https://github.com/axin0X/CryptaLoom/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-v1.2.0%20dev-orange.svg)](CHANGELOG.md)

**语言 / Language：** 中文 ｜ [English](README.en.md)

> 在本地发现密码 API 与依赖，建立证据化资产图，执行独立的 PQC/Guomi 评估与迁移计划，并在受控条件下验证迁移证据。源码不上传，扫描不执行被扫描项目的代码。

---

## 当前状态：v1.2.0 开发线（运行时基线升级 + CBOM 标准化输出；v1.1.0 为最新 Release）

v1.0 收口了安装/卸载、Electron 桌面壳、GitHub Action、SARIF、规则插件入口、数据库备份恢复、跨版本兼容、性能基线、真实开源试点和发布流程。v1.1.1–v1.1.7 在保持数据与契约兼容的前提下，补上了可重复的人工标注 benchmark、C/C++ 规则缺口、语义/库归属修正、自动并行性能治理和四格式统一的扫描覆盖统计（见 [v1.1 汇总](docs/reports/v1.1-summary.md)）。v1.2.0 把运行时基线抬到 **Python 3.14、Node.js 26 LTS、Electron 45.4.1**，不再支持 Python 3.11–3.13、Node 22 与 Windows 7/8/8.1；v1.2.1–v1.2.4 新增 CycloneDX 1.7 CBOM 只读导出（CLI/API/Web 同一 adapter，随包官方 Schema 离线校验，见 [v1.2 汇总](docs/reports/v1.2-summary.md)）。v1.2 质量加固（2026-11-23）在既有 Python/C/C++ 能力内新增 87 条检测规则与绑定失效/内联接收者/宏展开/指针追踪语义，标注语料 heldout candidate-inclusive 召回达 100%、精度保持 1.0，jwcrypto 真实扫描命中 45→101（见 [质量加固汇总](docs/reports/v1.2-quality-hardening-2026-11-23.md)）。2026-11-24 按用户指示恢复 Electron 桌面壳的本地运行与本地打包（[ADR-0019](docs/adr/0019-desktop-shell-local-restored.md)）；托管 CI 与 Release 的打包发布仍暂停，不提交新 Release，安装包仍为 unsigned。它仍是**静态分析 + 受控验证**工具，不是风险、合规或全系统安全认证产品。

**发行版本说明**：`__version__ = "1.2.0"`（`cryptaloom --version`）是当前 main 的开发版本；最新已发布 Release 仍为 `v1.1.0`，内含 `cryptaloom-1.1.0` wheel、sdist、Windows/Linux 安装脚本压缩包与 `SHA256SUMS`。Electron 桌面壳运行在受支持的 **45.4.1** 上，本地运行与本地打包已于 2026-11-24 恢复（ADR-0019），但托管 CI 与 Release 的桌面打包发布继续暂停，Release 不含桌面安装包；本地构建产物 unsigned，仅供自用与演示。**v1.2.0 尚未发布；不提交新的 Release，现有 v1.1.0 Release 保持不变。**

### 运行时基线（v1.2.0）

| 组件 | 基线 | 说明 |
|---|---|---|
| Python | **3.14**（CI 覆盖 3.14） | `requires-python = ">=3.14"`；3.11–3.13 不再支持；3.15 因 `tree-sitter` 尚无 cp315 wheel，暂不纳入支持矩阵 |
| Node.js | **26 LTS**（26.13.1，`.nvmrc` = 26） | 仅构建源码/Web 时需要；安装 wheel 的用户不需要 Node |
| Electron | **45.4.1**（Chromium 156 / Node 24） | 可选桌面壳；上游支持至 2027-04-27；构建与发布已恢复（ADR-0019），安装包 unsigned |
| 操作系统 | Windows 10/11 x64；Linux x86-64（Ubuntu 22.04+ / Debian 12+） | Windows 7/8/8.1 与老 glibc 发行版不再支持 |

### 已交付

- **CLI**：`doctor`、`project`、`scan`、`assess pqc|guomi`、`plan`、`validation`、`report`、`graph`、`serve`、`data backup|restore|clear`；退出码 0–6
- **本地 API + 10 页 Web UI**：总览、资产、PQC、Guomi、迁移计划、迁移验证、关系图、项目、扫描记录、设置；默认仅绑定 `127.0.0.1`
- **检测与资产图**：10 个内置规则包 / 253 条规则（194 条语义检测、365 个符号 + 47 条算法登记 + 12 条库登记）；跨扫描去重资产、证据/置信度/状态三轴、JSON/HTML/SARIF 报告；覆盖统计四格式同源（eligible/scanned/parsed/failed/unsupported/unknown 分开）
- **CBOM 标准化输出（v1.2）**：CycloneDX 1.7（ECMA-424 第 2 版）只读导出，CLI `report --format cbom` / API / Web 同一 adapter；随包官方 Schema（tag 1.7.2）离线校验；证据四维与限制保留在 `cryptaloom:` properties；[使用指南](docs/user-guide/cbom.md) / [字段映射](docs/architecture/cbom-mapping.md)
- **PQC 与 Guomi**：两套独立规则包和策略引擎，不共享 verdict；7 维双目标比较、任务 DAG、不可变计划、人工决定
- **迁移验证**：四类功能模板、OpenSSL/GmSSL/Tongsuo/liboqs 探测与适配、六态执行/证据分离、迁移前后扫描差异、argv/日志脱敏
- **v1.0/v1.1/v1.2 分发**：含 Web 资源的 wheel、sdist、Windows/Linux per-user 安装与卸载、Electron 45.4.1 桌面壳（NSIS/AppImage/deb，unsigned）、GitHub composite Action、SARIF 2.1.0、release 工作流（v1.1.0 首次执行）与 SHA256 清单
- **稳定性**：SQLite schema v8 前向迁移、`data backup/restore`（完整性与 schema 校验）、外部规则包运行时加载、v7→v8/API 兼容测试
- **证据**：600 文件性能基线、`latchset/jwcrypto 1.6.1` 真实 OSS 试点、Windows CLI 安装实测；Electron 45 桌面壳本地构建与实机启动（后端自启、健康检查、退出清理）

### 明确不做

- ❌ 自动改码、证书轮换、自动启用混合方案
- ❌ 未授权网络扫描、完整数据流分析、C4 运行时证据
- ❌ 把静态命中说成风险/漏洞，把单次测试说成系统安全，把 Guomi 候选说成合规认证
- ❌ 为 Windows 7/8/8.1 提供运行时（Python 3.14 与 Electron 45 均要求 Windows 10/11；详见[兼容矩阵](docs/compatibility.md)）

总览同时区分**原始规则命中**与**跨扫描去重资产**。`completed`/`partial` 报告是截至该扫描的 findings 快照；`failed`/`cancelled` 明确展示项目当前基线，不伪造快照。

---

## 安装

完整步骤见 [安装、升级与卸载](docs/user-guide/install.md)。源码安装要求 **Python 3.14** 与 **Node.js 26 LTS**。[v1.1.0 Release](https://github.com/axin0X/CryptaLoom/releases/tag/v1.1.0) 提供 wheel、sdist、安装脚本压缩包 `cryptaloom-1.1.0-install-scripts.zip` 与 `SHA256SUMS`；下载后解压脚本包即可得到下文 `install/...` 目录结构。Electron 安装包自 v1.1.1 起暂停发布，不属于本次 Release。

### Windows（CLI）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\install.ps1 `
  -Wheel .\cryptaloom-1.1.0-py3-none-any.whl
cryptaloom doctor
```

### Linux（CLI）

```bash
bash install/linux/install.sh cryptaloom-1.1.0-py3-none-any.whl
export PATH="$HOME/.local/bin:$PATH"
cryptaloom doctor
```

### Electron 桌面壳（可选，已恢复本地运行）

桌面端是薄壳：先安装 CLI，然后由桌面端启动 `cryptaloom serve`、等待健康检查、加载本机 `127.0.0.1:8765` 的 Web UI；关闭窗口时只终止自己启动的进程。源码运行：

```powershell
npm ci
npm run start --workspace cryptaloom-desktop
```

需要安装包时可在本机自行构建：`npm run dist:win --workspace cryptaloom-desktop`（Linux 用 `dist:linux`），产物写入 `release-desktop/`。按 [ADR-0019](docs/adr/0019-desktop-shell-local-restored.md)，这些产物仅供本地自用与演示；托管 CI 与 Release 的打包发布仍暂停，Release 不含桌面安装包。

> **安装包为 unsigned。** Windows SmartScreen 可能提示“未知发布者”；`SHA256SUMS` 只证明文件完整性，不证明发布者身份。企业环境可能需要自行签名后再分发，具体边界见 [security-boundaries.md](docs/security-boundaries.md)。

---

## 两分钟体验

```powershell
# 登记一个你有权读取的目录
cryptaloom project add .\your-repo --name my-service

# 扫描（真实遍历 + 静态检测）
cryptaloom scan prj_xxxxxxxxxxxxxxxxxxxxxxxx

# 覆盖范围与命中
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx

# 导出三种报告 + CBOM（CycloneDX 1.7，离线 Schema 校验）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format json  --output report.json
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html  --output report.html
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format sarif --output report.sarif
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom  --output demo.cbom.json

# 独立 PQC / Guomi 评估
cryptaloom assess pqc   prj_xxxxxxxxxxxxxxxxxxxxxxxx --data-years 10 --migration-years 3 --protocol "TLS 1.3"
cryptaloom assess guomi prj_xxxxxxxxxxxxxxxxxxxxxxxx --protocol "TLCP 1.1" --target-runtime gmssl

# 双目标计划与人工决定
cryptaloom plan create prj_xxxxxxxxxxxxxxxxxxxxxxxx --plan-version 1 --pqc-protocol "TLS 1.3" --guomi-protocol "TLCP 1.1"
cryptaloom plan report prj_xxxxxxxxxxxxxxxxxxxxxxxx 1 --format html --output migration-plan.html

# 关系图
cryptaloom graph show prj_xxxxxxxxxxxxxxxxxxxxxxxx

# 本地 UI
cryptaloom serve   # http://127.0.0.1:8765/
```

Linux 将 `cryptaloom` 换成 `~/.local/bin/cryptaloom` 即可。完整命令、退出码与字段见 [CLI 指南](docs/user-guide/cli.md) 与 [Web UI 指南](docs/user-guide/web-ui.md)。

---

## GitHub Action

```yaml
permissions:
  contents: read
  security-events: write

steps:
  - uses: actions/checkout@v4
  - uses: axin0X/CryptaLoom@v1.1.0
    id: cryptaloom
    with:
      output-dir: cryptaloom-artifacts
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: cryptaloom-artifacts/cryptaloom.sarif
```

Action 默认只上传三份报告，不上传源码；SARIF 结果为 `note` 并明确静态识别边界。仓库已有 `v1.1.0` tag/Release（正式 Release），示例固定到 `@v1.1.0`；开发分支才使用 `@main`。**注意：本仓库当前为 private，`uses: axin0X/CryptaLoom@…` 仅限同仓库（`uses: ./`）或获授权的同账号/同企业仓库；外部仓库在仓库公开前无法引用。** 详见 [GitHub Action 指南](docs/user-guide/github-action.md)。

---

## 开发

要求 Python 3.14、Node.js 26 LTS、npm 11。

```powershell
git clone https://github.com/axin0X/CryptaLoom.git
Set-Location .\CryptaLoom
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
npm ci
.\scripts\check.ps1
```

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install -e . --no-deps
npm ci
bash scripts/check.sh
```

Electron 开发：

```powershell
$env:CRYPTALOOM_BIN = (Resolve-Path '.venv\Scripts\cryptaloom.exe').Path
npm run start --workspace cryptaloom-desktop
```

构建：`python scripts/package.py`（wheel/安装脚本/校验和）、`npm run dist:win|dist:linux --workspace cryptaloom-desktop`（Electron 本地自测；桌面包不进入发布流程）。所有测试与闸门以 `scripts/check.ps1`/`check.sh` 为准。

---

## 仓库结构

```text
src/cryptaloom/        # core/storage/discovery/rules/detection/semantic/inventory/
                          # policies/migration/validation/adapters/api/cli/services
apps/web/                 # React + TypeScript + Vite 本地 UI
apps/desktop/             # Electron 45 thin shell (main.js/preload.js)
packaging/                # Windows/Linux per-user 安装与卸载脚本
scripts/                  # 打包、Action helper、基准、校验和、发布说明
tests/                    # unit / integration / e2e / cross_platform / fixtures
docs/                     # 架构、用户指南、ADR、验收、性能与试点
action.yml                # GitHub composite Action
```

设计决策见 [架构总览](docs/architecture/overview.md)、[发布形态](docs/architecture/distribution.md) 与 [ADR](docs/adr/)。

---

## 文档

| 文档 | 用途 |
|---|---|
| [PROJECT_PLAN_V1.md](docs/PROJECT_PLAN_V1.md) | 权威任务书：范围、架构、验收与版本路线 |
| [安装/升级/卸载](docs/user-guide/install.md) | Windows/Linux CLI 与 Electron 安装、升级、卸载 |
| [兼容性矩阵](docs/compatibility.md) | Python/OS/Electron/规则/数据库版本支持边界 |
| [GitHub Action](docs/user-guide/github-action.md) | 扫描、SARIF、artifact、隐私默认值 |
| [CLI 指南](docs/user-guide/cli.md) | 全部命令、退出码、示例 |
| [CBOM 导出](docs/user-guide/cbom.md) | CycloneDX 1.7 导出、离线校验、PowerShell 示例、表达边界 |
| [Web UI 指南](docs/user-guide/web-ui.md) | 10 个页面、数字含义、隐私边界 |
| [插件开发](docs/plugin-development.md) | 外部规则包、`CRYPTALOOM_RULE_PACKS`、失败语义 |
| [规则开发](docs/rules-authoring.md) / [规则更新流程](docs/rules-update-process.md) | Schema、质量门、版本与回滚 |
| [安全边界](docs/security-boundaries.md) | 能做什么、不能做什么、日志与 Electron 安全默认值 |
| [发布流程](docs/release-process.md) | tag、CI、工件、校验、回滚 |
| [检测边界](docs/detection-boundaries.md) | C0–C4、误报/漏报、结论范围 |
| [PQC](docs/pqc-assessment.md) / [Guomi](docs/guomi-assessment.md) / [迁移计划](docs/migration-planning.md) / [验证](docs/validation.md) | 各引擎契约与限制 |
| [v1.1 汇总](docs/reports/v1.1-summary.md) / [v1.1.7 覆盖报告](docs/reports/v1.1.7-coverage-report.md) | 当前里程碑：指标演进、性能前后、覆盖统计口径 |
| [性能基线 v1.0](docs/reports/performance-baseline-v1.0.md) / [v1.1.6 性能治理](docs/reports/v1.1.6-scan-performance.md) | 600 文件基线、auto 模式前后对比 |
| [jwcrypto 试点](docs/reports/jwcrypto-pilot.md) | 真实开源项目扫描、PQC/Guomi 与限制 |
| [P0/P1 修复复扫 v7](docs/reports/crypto-oss-remediation-2026-11-22.md) / [一页汇总](docs/reports/crypto-oss-summary-2026-11-22.md) | 当前矩阵数据、库归属证据门、剩余边界 |
| [v1.0 验收报告](docs/reports/v1.0-acceptance-report.md) | 逐项验收证据与未达标项（文末含 v7 补充） |
| [CHANGELOG](CHANGELOG.md) | 版本变更 |

---

## 版本路线

| 阶段 | 主题 | 状态 |
|---|---|---|
| P0–v0.5 | 底座、检测、语义、图、资产与报告 | ✅ |
| v0.6 | 独立 PQC 评估 | ✅ |
| v0.7 | Guomi、SM2 证书、TLCP 静态证据 | ✅ |
| v0.8 | 双目标比较、任务 DAG、人工决定 | ✅ |
| v0.9 | 验证任务、工具适配、扫描差异 | ✅ |
| **v1.0** | **稳定版、打包、Electron 壳、Action、文档与试点** | ✅ 已交付（1.0.0 发行基线） |
| **v1.1** | **人工标注 benchmark、C/语义质量、性能、统一覆盖报告** | ✅ 已发布（v1.1.0 Release；v1.1.7 里程碑收口） |
| **v1.2** | **运行时基线升级 + CBOM 标准化输出（CycloneDX 1.7）** | 🚧 开发线（v1.2.1–v1.2.4 已完成，待发布） |

---

## 非目标与诚实性约束

CryptaLoom 不会：

- 因为发现某算法就宣称系统可被利用；
- 因为发现 SM2/SM3/SM4 就宣称满足国密合规；
- 把“没有发现”等同于“没有使用密码学”；
- 用示例数据、硬编码数字或演示 fixture 冒充真实结果；
- 把静态识别、单次验证或计划接受描述为风险、合规或迁移完成。

这些约束落在数据模型、报告文案和测试中，详见 [安全边界](docs/security-boundaries.md) 与 [检测边界](docs/detection-boundaries.md)。

## 贡献

先读 [CONTRIBUTING.md](CONTRIBUTING.md)、[开发环境](docs/development/environment.md) 和 [规则更新流程](docs/rules-update-process.md)。安全漏洞按 [SECURITY.md](SECURITY.md) 私下报告。

## 许可证

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
