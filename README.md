# CryptaLoom

> **项目标识：** 仓库名、Python 包名 `cryptaloom`、CLI 命令、数据库文件 `cryptaloom.sqlite3`、数据目录与 `CRYPTALOOM_*` 环境变量统一使用 **CryptaLoom** 拼写。

**密码资产发现、分析与迁移平台**  
Cryptographic Discovery, Assessment & Migration Platform

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-v1.5%20done%20%2F%201.2.0%20dev-orange.svg)](CHANGELOG.md)

**语言 / Language：** 中文 ｜ [English](README.en.md)

CryptaLoom 在本地扫描源码中的密码 API 与依赖，建立带证据的密码资产图，执行**相互独立**的 PQC 与 Guomi 评估，生成双目标迁移计划，并在受控条件下记录迁移验证证据。源码只留在本机，扫描不执行被扫描项目的代码，结论始终区分"静态命中"与"运行时证明"。

> **当前阶段（2026-11-26）：** 最新 Release 仍为 `v1.1.0`；`main` 是 `v1.2.0` 开发线 + 检测校准 + 本地 API/工作台收口 + **v1.4 Java 支持** + **v1.5 开发者体验**，尚未发布。`v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**；v1.4.1–v1.4.8 与 v1.5.1–v1.5.5 已完成。v1.5 不改变 `__version__` 与打包版本（仍为 `1.2.0`），只把开发线推进到 v1.5；详见 [v1.5 汇总](docs/reports/v1.5-summary.md) 与 [开发指南](docs/development/README.md)。

---

## 能做什么

- **发现密码资产**：C/C++、Python、Java 源码的密码 API、算法、库与用途识别；30 个规则包、443 条规则、590 个符号，跨扫描去重为项目级资产。Java 覆盖 JCA/JCE（Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom）与 Provider/Bouncy Castle 68 条规则；`getInstance` 只记配置，真正执行看 `sign`/`verify`/`doFinal`；动态算法保留 unknown。C++ 类型声明（如 `Botan::AutoSeeded_RNG`、`CryptoPP::SHA256`）作为 C1 配置线索记录，不冒充已执行的调用；`auto` 变量的 `new` / `std::make_shared` / `std::make_unique` / 直接构造 / 花括号初始化器类型会参与类型引用匹配，同词法作用域内可证明接收者类型的方法调用按 C2/`AST_CALL` 记录，未知接收者不猜。**方法伪符号目前只有 Botan 包登记 3 条规则（`sign_message`/`verify_message`/`randomize`），不代表其他 C++ 库已被覆盖；`auto` 直接构造/花括号只增加 C1 类型线索。**
- **评估两条迁移路线**：PQC（抗量子）与 Guomi（国密）各用独立规则包与策略引擎，从不共享 verdict；输出候选、缺口与前置条件，而不是替换指令。
- **规划与验证迁移**：7 维双目标比较、任务 DAG、不可变计划与人工决定；四类功能模板在受控环境中执行，记录脱敏命令、输入版本与迁移前后扫描差异。
- **四格式报告 + 标准 CBOM**：JSON、HTML、SARIF 2.1.0 与 **CycloneDX 1.7 CBOM**（随包官方 Schema 离线校验），证据与限制写入 `cryptaloom:` properties。
- **三种使用方式**：命令行、本机 `127.0.0.1` 的 10 页 Web UI（全局项目上下文、主题首帧、项目级扫描配置与 SQLite 备份），以及可选的 Electron 45.5.0 桌面薄壳（自动拉起本地服务、原生目录选择、关闭即清理）。
- **本地 API 防线**：默认回环绑定，另加 Host/Origin 请求守卫，拒绝非回环 Host、跨站写请求与 DNS rebinding；健康检查带 `service=cryptaloom` 标识，备份与运行中项目删除有明确数据生命周期约束。
- **可分发与可集成**：wheel（含 Web 资源）、Windows/Linux per-user 安装脚本、GitHub composite Action 与 `SHA256SUMS`。
- **Java 依赖与字节码**：静态解析 Maven `pom.xml`、Gradle 声明与 lockfile（不执行构建、不下载依赖）；`cryptaloom jar inspect` 只读 JAR 的 Manifest/`pom.properties`/class 字节码，不加载、不执行、不落盘解压，字节码命中使用独立 `BYTECODE_CALL` 证据并固定 C1 候选。

> CryptaLoom 是**静态分析 + 受控验证**工具，不是风险评分、合规认证或全系统安全认证产品。

---

## 快速体验

完整走查见 **[首次五分钟](docs/user-guide/first-five-minutes.md)**。v1.5 已完成但尚未发布 Release；已发布的 v1.1.0 不包含 Java/CBOM/v1.5 的后续改进。当前请从源码 checkout 运行，或等项目所有者发布新版本后使用 wheel。

### 从源码安装（Windows）

要求：Windows 10/11 x64、Python 3.14、PowerShell 7（`pwsh`）。构建 Web UI 才需要 Node.js 26；只跑 CLI 不需要 Node，也不需要 Java/JDK。

```powershell
git clone https://github.com/axin0X/CryptaLoom.git
cd CryptaLoom
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\cryptaloom.exe --version
.\.venv\Scripts\cryptaloom.exe doctor
```

若 `apps/web/dist` 不存在且安装提示缺少 Web 资源，先执行 `npm ci && npm run build`，再重新安装。

### 第一次扫描：官方 Demo

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

Demo 使用独立数据目录 `build\demo-data`，不会碰日常数据；报告写到 `build\demo-report\`。当前基线为 **5 files / 27 findings（26 confirmed、1 candidate、8 unknown）/ 27 assets**。详见 [Demo 说明](examples/demo-project/README.md)。

Linux 等价步骤：

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/cryptaloom doctor
export CRYPTALOOM_DATA_DIR="$PWD/build/demo-data"
.venv/bin/cryptaloom project add ./examples/demo-project --name cryptaloom-demo
.venv/bin/cryptaloom scan prj_...
.venv/bin/cryptaloom report scn_... --format html --output build/demo-report/demo.html
```

### 扫描自己的项目

```powershell
# 登记一个你有权读取的目录；只登记路径，不读取或上传源码
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name my-service

# 扫描（本地遍历 + 静态检测）
.\.venv\Scripts\cryptaloom.exe scan prj_xxxxxxxxxxxxxxxxxxxxxxxx

# 摘要与四种报告
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format json  --output report.json
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html  --output report.html
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format sarif --output report.sarif
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom  --output demo.cbom.json

# 独立 PQC / Guomi 评估
.\.venv\Scripts\cryptaloom.exe assess pqc   prj_xxxxxxxxxxxxxxxxxxxxxxxx --data-years 10 --migration-years 3 --protocol "TLS 1.3"
.\.venv\Scripts\cryptaloom.exe assess guomi prj_xxxxxxxxxxxxxxxxxxxxxxxx --protocol "TLCP 1.1" --target-runtime gmssl

# 双目标计划与人工决定
.\.venv\Scripts\cryptaloom.exe plan create prj_xxxxxxxxxxxxxxxxxxxxxxxx --plan-version 1 --pqc-protocol "TLS 1.3" --guomi-protocol "TLCP 1.1"
.\.venv\Scripts\cryptaloom.exe plan report prj_xxxxxxxxxxxxxxxxxxxxxxxx 1 --format html --output migration-plan.html

# 关系图与本地 UI
.\.venv\Scripts\cryptaloom.exe graph show prj_xxxxxxxxxxxxxxxxxxxxxxxx
.\.venv\Scripts\cryptaloom.exe serve   # http://127.0.0.1:8765/
```

Linux 将 `.\.venv\Scripts\cryptaloom.exe` 换成 `.venv/bin/cryptaloom`。完整命令、退出码与字段见 [CLI 指南](docs/user-guide/cli.md) 与 [Web UI 指南](docs/user-guide/web-ui.md)。

已安装 CLI 的用户可用安装文档中的 wheel/安装脚本流程；[v1.1.0 Release](https://github.com/axin0X/CryptaLoom/releases/tag/v1.1.0) 仍是当前已发布产物，安装步骤见 [安装、升级与卸载](docs/user-guide/install.md)。

### 桌面端（可选）

桌面端是薄壳：先安装 CLI，然后由桌面端启动 `cryptaloom serve`、等待健康检查、加载本机 Web UI；关闭窗口时只终止自己启动的进程。源码运行：

```powershell
npm ci
npm run start --workspace cryptaloom-desktop
```

需要安装包时本地构建 `npm run dist:win --workspace cryptaloom-desktop`（Linux 用 `dist:linux`）。当前桌面安装包不随 Release 发布，仅供本地自用与演示；安装包为 **unsigned**，Windows SmartScreen 可能提示未知发布者，边界见 [security-boundaries.md](docs/security-boundaries.md)。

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

Action 默认只上传三份报告，不上传源码；SARIF 结果为 `note` 并明确静态识别边界。仓库当前为 private，`uses: axin0X/CryptaLoom@…` 仅限同仓库（`uses: ./`）或获授权的同账号/同企业仓库。v1.3 的 SARIF 自动上传、PR 基线比较与资产差异**尚未实现**，当前只保留现有 composite Action 能力；详见 [GitHub Action 指南](docs/user-guide/github-action.md)。

---

## 明确不做

- ❌ 自动改码、证书轮换、自动启用混合方案
- ❌ 未授权网络扫描、完整数据流分析、C4 运行时证据
- ❌ 把静态命中说成风险/漏洞，把单次测试说成系统安全，把 Guomi 候选说成合规认证
- ❌ 为 Windows 7/8/8.1 提供运行时（Python 3.14 与 Electron 45 均要求 Windows 10/11；详见[兼容矩阵](docs/compatibility.md)）

CryptaLoom 也**不会**：因为发现某算法就宣称系统可被利用；因为发现 SM2/SM3/SM4 就宣称满足国密合规；把"没有发现"等同于"没有使用密码学"；用示例数据或演示 fixture 冒充真实结果。这些约束落在数据模型、报告文案与测试中，详见 [安全边界](docs/security-boundaries.md) 与 [检测边界](docs/detection-boundaries.md)。

---

## 文档

| 文档 | 用途 |
|---|---|
| **[文档索引](docs/README.md)** | **按“使用 / 边界 / 实现 / 规则 / 评估 / 开发 / 历史”七类场景找全部文档** |
| [安装/升级/卸载](docs/user-guide/install.md) | Windows/Linux CLI 与桌面壳安装、升级、卸载 |
| [CLI 指南](docs/user-guide/cli.md) | 全部命令、退出码、示例 |
| [Web UI 指南](docs/user-guide/web-ui.md) | 10 个页面、数字含义、隐私边界 |
| [CBOM 导出](docs/user-guide/cbom.md) | CycloneDX 1.7 导出、离线校验与表达边界 |
| [GitHub Action](docs/user-guide/github-action.md) | 扫描、SARIF、artifact、隐私默认值 |
| [兼容性矩阵](docs/compatibility.md) | Python/OS/Electron/规则/数据库版本支持边界 |
| [安全边界](docs/security-boundaries.md) | 能做什么、不能做什么、Electron 安全默认值 |
| [CHANGELOG](CHANGELOG.md) | 版本变更 |
| [v1.4 Java 支持汇总](docs/reports/v1.4-summary.md) | Java AST/JCA/BC、Maven/Gradle、JAR 与 benchmark 的交付与边界 |
| **[开发指南](docs/development/README.md)** | **开发进度、运行时基线、测试门禁、质量证据、发布流程** |
| [架构总览](docs/architecture/overview.md) / [ADR](docs/adr/) | 分层与不可轻易回退的技术决策 |

---

## 贡献与许可证

先读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [开发指南](docs/development/README.md)；规则变更遵循 [规则开发指南](docs/rules-authoring.md)。安全漏洞按 [SECURITY.md](SECURITY.md) 私下报告。

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
