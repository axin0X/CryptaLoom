# 开发指南

面向贡献者与维护者的开发总览：当前进度、运行时基线、验证门禁、质量证据、发布与桌面壳状态。面向用户的**功能展示与快速体验**见根目录 [README](../../README.md)。

---

## 1. 当前进度

当前主线是 **v1.2.0 开发线**；最新已发布 Release 仍为 **v1.1.0**，`v1.2.0` 尚未发布，是否创建 tag/Release 由项目所有者明确指令决定。

| 阶段 | 主题 | 状态 |
|---|---|---|
| P0–v0.5 | 底座、检测、语义、图、资产与报告 | ✅ |
| v0.6 | 独立 PQC 评估 | ✅ |
| v0.7 | Guomi、SM2 证书、TLCP 静态证据 | ✅ |
| v0.8 | 双目标比较、任务 DAG、人工决定 | ✅ |
| v0.9 | 验证任务、工具适配、扫描差异 | ✅ |
| v1.0 | 稳定版、打包、Electron 壳、Action、文档与试点 | ✅ 1.0.0 发行基线 |
| v1.1 | 人工标注 benchmark、C/语义质量、自动并行性能、统一覆盖报告 | ✅ v1.1.0 Release（v1.1.7 收口） |
| v1.2.0 | 运行时基线升级（Python 3.14 / Node 26 / Electron 45.4.1） | ✅ 开发线 |
| v1.2.1–v1.2.4 | CycloneDX 1.7 CBOM 只读导出（CLI/API/Web + 离线 Schema 校验） | ✅ 开发线 |
| v1.2 质量加固 | +87 条 Python 规则、绑定/宏/指针语义、真实项目复扫 | ✅ 2026-11-23 |
| 桌面壳本地能力 | Electron 45 本地运行与本地打包恢复（托管发布暂停） | ✅ 2026-11-24 |

关键里程碑报告：

- [v1.2 汇总](../reports/v1.2-summary.md)（运行时基线 + CBOM）
- [v1.2 质量加固汇总](../reports/v1.2-quality-hardening-2026-11-23.md)（规则与语义前后对比，当前质量基线）
- [v1.1 汇总](../reports/v1.1-summary.md)、[v1.1.7 覆盖报告](../reports/v1.1.7-coverage-report.md)
- [v1.0 验收报告](../reports/v1.0-acceptance-report.md)
- 全部报告见 [reports 索引](../reports/README.md)

## 2. 运行时基线（v1.2.0）

| 组件 | 基线 | 说明 |
|---|---|---|
| Python | **3.14**（CI 覆盖 3.14） | `requires-python = ">=3.14"`；3.11–3.13 不再支持；3.15 因 `tree-sitter` 尚无 cp315 wheel，暂不纳入矩阵 |
| Node.js | **26 LTS**（26.13.1，`.nvmrc` = 26） | 仅构建源码/Web/桌面壳时需要；安装 wheel 的用户不需要 Node |
| Electron | **45.4.1**（Chromium 156 / Node 24） | 可选桌面壳；上游支持至 2027-04-27；本地可运行/可打包（ADR-0019），安装包 unsigned |
| 操作系统 | Windows 10/11 x64；Linux x86-64（Ubuntu 22.04+ / Debian 12+） | Windows 7/8/8.1 与老 glibc 发行版不再支持 |
| 数据库 | SQLite schema v8 | 前向迁移；schema 超前时拒绝启动 |

基线决策见 [ADR-0017](../adr/0017-runtime-baseline-2026-11.md)；兼容边界见 [兼容矩阵](../compatibility.md)。

## 3. 仓库结构

```text
src/cryptaloom/        # core/storage/discovery/rules/detection/semantic/inventory/
                        # policies/migration/validation/adapters/api/cli/services/cbom
apps/web/               # React + TypeScript + Vite 本地 UI（10 页）
apps/desktop/           # Electron 45 薄壳（main.js / preload.js）
packaging/              # Windows/Linux per-user 安装与卸载脚本
scripts/                # 打包、Action helper、benchmark、校验和、发布说明
tests/                  # unit / integration / e2e / cross_platform / fixtures
docs/                   # 架构、用户指南、ADR、开发、验收、性能与试点
action.yml              # GitHub composite Action
```

分层约束：`cli` 与 `api` 都不得绕过 `services` 直接读写数据库；`services` 是唯一能力实现。架构细节见 [架构总览](../architecture/overview.md) 与 [发布形态](../architecture/distribution.md)。

## 4. 本地开发与验证

要求 Python 3.14、Node.js 26 LTS、npm 11。完整环境说明见 [开发环境](environment.md)。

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

验证门禁（`scripts/check.ps1` / `check.sh`）：

- Python：`ruff check`、`ruff format --check`、`mypy`（87 个源文件）、`pytest`（3828 passed / 2 skipped；覆盖率门槛 85，本轮未重跑覆盖率）；
- Web：eslint、prettier、tsc、Vitest（32 用例）、`vite build`；
- 分发：wheel/sdist 往返、CBOM Schema 随包断言、CLI 冒烟。

构建产物：

- `python scripts/package.py` → wheel / 安装脚本 / `SHA256SUMS`；
- `npm run build` → Web 资源（`hatch_build.py` 打入 wheel）；
- `npm run dist:win|dist:linux --workspace cryptaloom-desktop` → 本机 Electron 安装包（`release-desktop/`，gitignore，不入发布）。

> **托管 CI 现状：** 远端 CI 因账户额度耗尽暂停运行；本地门禁与全量测试仍是合并前的唯一依据。恢复托管 CI 需项目所有者明确指令。

## 5. 质量证据

- **标注语料 benchmark**（[v1.2-quality-after.json](../reports/benchmarks/v1.2-quality-after.json)）：
  - dev：confirmed 110/118 = 0.9322，candidate-inclusive 117/118 = 0.9915，precision 1.0，FP 0；
  - heldout：confirmed 55/60 = 0.9167，candidate-inclusive 60/60 = 1.0，precision 1.0，missed 0；
  - 质量基线对比：dev 102/118 → 110/118，heldout 42/60 → 55/60。
- **真实 Python 项目**（[python-oss 快照](../reports/pilots/python-oss-20261123/summary.json)）：jwcrypto 同 commit 45 → 101 条全 confirmed；PyJWT 28；python-ecdsa 32。
- **算法对照消融**（[algorithm-benchmark-2026-11-24.md](../reports/algorithm-benchmark-2026-11-24.md)）：Botan 423 → 434 → 445 → 602；接收者绑定 +157（77 confirmed / 80 candidate），但 148/157 在测试、`src/lib/` 为 0；`auto` 直接构造 +11 C1（全在测试）；7 个 Python 项目 +13（6 条 Paramiko 源码、7 条 pyOpenSSL 测试，5/7 项目零变化）；Crypto++ 35 → 35（无语料形态，非引擎无效）；合成 benchmark 逐项不变。**机制可移植不等于覆盖通用。**
- **C/C++ 9 仓库矩阵**（[crypto-oss 快照](../reports/pilots/crypto-oss-20261123/summary.json)）：analyzed 9562 / parsed 7510（78.54%），findings 11691（confirmed 3755），宏/指针加固零 FP 增量。
- **规则覆盖**：[rules-coverage.md](../rules-coverage.md)（28 包 / 373 条 / 294 语义检测 / 522 符号 / 51 算法登记 / 28 库登记）；夹具 112 个。
- **性能**：[v1.0 性能基线](../reports/performance-baseline-v1.0.md)、[v1.1.6 性能治理](../reports/v1.1.6-scan-performance.md)。

## 6. 发布与桌面壳

- **Release 内容**：`cryptaloom-<version>` wheel、sdist、`install-scripts.zip`、`SHA256SUMS`；流程见 [发布流程](../release-process.md)。
- **桌面壳**：Electron 45.4.1 薄壳可本地运行与本地打包（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)）；托管 CI 与 Release 的桌面打包发布**仍暂停**，Release 不含桌面安装包，安装包 unsigned。
- **不提交新 Release**：除非项目所有者明确指令；现有 v1.1.0 Release 保持不变。

## 7. 开发文档索引

| 文档 | 用途 |
|---|---|
| [文档总索引](../README.md) | 全部文档的角色入口与单一事实源 |
| [开发环境](environment.md) | 工具链、路径、常见问题 |
| [架构总览](../architecture/overview.md) / [发布形态](../architecture/distribution.md) | 分层、模块边界、分发链路 |
| [ADR](../adr/README.md) | 不可轻易回退的技术决策 |
| [规则开发指南](../rules-authoring.md) | 规则 Schema、质量门、版本与回滚、外部规则包 |
| [检测边界与语义](../detection-boundaries.md) | C0–C4、误报漏报、证据强度、语义词表与参数目录 |
| [PQC](../pqc-assessment.md) / [Guomi](../guomi-assessment.md) / [迁移计划](../migration-planning.md) / [验证](../validation.md) | 各引擎契约与限制 |
| [安全边界](../security-boundaries.md) | 能做什么、不能做什么、Electron 安全默认值 |
| [CONTRIBUTING](../../CONTRIBUTING.md) | 分支、提交、评审与测试要求 |

## 8. 贡献

先读 [CONTRIBUTING.md](../../CONTRIBUTING.md)。安全漏洞按 [SECURITY.md](../../SECURITY.md) 私下报告；不要在 Issue/PR 中粘贴真实密钥或完整源码。
