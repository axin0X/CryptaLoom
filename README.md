# CryptaLoom

**密码资产发现、分析与迁移平台**  
Cryptographic Discovery, Assessment & Migration Platform

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-1.3.2-blue.svg)](CHANGELOG.md)

**语言 / Language：** 中文 ｜ [English](README.en.md)

CryptaLoom 在本地扫描源码里的密码 API 和依赖，建立带证据的密码资产图，分别做 PQC 与国密（Guomi）迁移评估，生成迁移计划，并在受控条件下记录验证证据。源码不离开本机，扫描不执行被扫描项目的代码，结论始终区分「静态命中」和「运行时证明」。

>CryptaLoom 是静态分析加受控验证工具，不做风险评分，不签发合规结论。

文档里的三个词有固定含义，不互换：**国密**（代码与 CLI 写作 `guomi`）、**finding**（一条规则命中）、**asset**（跨扫描去重后的密码资产）。

![Web UI 总览：项目、资产与待复核数量，都来自本机 SQLite](docs/assets/dashboard.png)

## 能做什么

- **发现密码资产**：识别 C/C++、Python、Java 源码中的密码 API、算法、库和用途。`getInstance` 之类只算配置，`sign` / `verify` / `doFinal` 才算执行；解析不了的动态算法保留为 unknown。
- **项目内调用图与影响分析**：为四语言提取函数符号，保守解析可唯一证明的直接调用；Python 额外支持最多 3 层的密码配置传播。可在 Web 图页查看调用者、被调用者和关联资产，未解析/歧义调用点只统计、不伪造边；C/C++ 跨翻译单元调用仅在提供 `compile_commands.json` 并安装可选 libclang（`cryptaloom[clang]`）时按 clang USR 唯一证明连边，否则保持不连边；启用后跨 TU 索引默认按翻译单元多进程解析，`--workers 1` 保持串行。
- **评估两条迁移路线**：PQC 与国密各用独立的规则包和策略引擎，输出候选、缺口和前置条件，不给替换指令。
- **国密标准目录与证据映射**：22 条可追溯标准、12 个 GB/T 39786-2021 第三/四级技术控制项。每条证据标注是直接证据还是支持性证据，已拒绝的误报不计入。
- **规划与验证迁移**：七维双目标比较、任务 DAG、不可变计划；迁移前后扫描差异与脱敏后的验证命令记录。
- **导出**：JSON、HTML、SARIF 2.1.0 和 CycloneDX 1.7 CBOM（随包官方 Schema，可离线校验）。
- **三种用法**：命令行、本机 Web UI（`127.0.0.1:8765`，11 个页面），以及自包含的 Electron 桌面安装包（内置 CLI、API 与 Web UI）。
- **集成**：wheel、Windows/Linux per-user 安装脚本、GitHub composite Action、`SHA256SUMS`。

规则包数量和逐条规则状态见[规则覆盖清单](docs/rules-coverage.md)。

## 快速开始

要求 Windows 10/11 x64 或 Ubuntu 22.04+ / Debian 12+，Python 3.14。构建 Web UI 才需要 Node.js 26；只跑 CLI 不需要 Node，也不需要 JDK。

### 安装

```powershell
git clone https://github.com/axin0X/CryptaLoom.git
cd CryptaLoom
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\cryptaloom.exe doctor
```

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install .
.venv/bin/cryptaloom doctor
```

如果安装提示缺少 Web 资源，先 `npm ci && npm run build` 再重新安装。完整步骤、升级与卸载见[安装指南](docs/user-guide/install.md)。

### 扫描一个项目

```powershell
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name my-service
.\.venv\Scripts\cryptaloom.exe scan prj_xxxxxxxxxxxxxxxxxxxxxxxx
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
.\.venv\Scripts\cryptaloom.exe serve    # Web UI: http://127.0.0.1:8765/
```

Linux 把 `.\.venv\Scripts\cryptaloom.exe` 换成 `.venv/bin/cryptaloom`。`project add` 只登记路径，不读取或上传源码。报告格式还可选 `json` / `sarif` / `cbom`。

想先看效果，可以跑官方 Demo（AES-GCM、RSA-OAEP、ECDSA、ECDH、SM2/SM3/SM4、一个 Botan 类型引用，外加注释、字符串、同名函数等负例）：

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

Demo 使用独立数据目录，基线为 5 个文件、27 条 finding，说明见 [examples/README.md](examples/README.md#example-demo)。

全部命令见 [CLI 指南](docs/user-guide/cli.md)，页面说明见 [Web UI 指南](docs/user-guide/web-ui.md)。

### 桌面端（可选）

桌面端是自包含安装包：`resources/backend` 内含冻结的 CLI、API、Web UI 与规则包，安装后不需要另装 Python 或 CLI。它负责启动 `cryptaloom serve`、校验本地服务版本与自身一致、等待健康检查，再加载本机 Web UI；`CRYPTALOOM_BIN` 可覆盖为外部 CLI。关闭窗口默认隐藏到系统托盘；托盘菜单或设置页“退出桌面应用”才退出，并且只结束自己启动的进程。窗口尺寸/位置会记住，帮助、关于和更新检查都在壳内完成；更新只提示并打开 GitHub Release，不自动下载安装。

```powershell
npm ci
npm run start --workspace cryptaloom-desktop
```

安装包可以本地构建（`npm run dist:win --workspace cryptaloom-desktop` / `npm run dist:linux --workspace cryptaloom-desktop`；需先 `pip install -e ".[desktop-build]"`），产物在 `release-desktop/`，不随 Release 发布，且未签名。构建细节见[发布流程](docs/release-process.md#4-桌面安装包)。

## GitHub Action

```yaml
permissions:
  contents: read
  security-events: write

steps:
  - uses: actions/checkout@v4
  - uses: axin0X/CryptaLoom@v1.3.2
    id: cryptaloom
    with:
      output-dir: cryptaloom-artifacts
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: cryptaloom-artifacts/cryptaloom.sarif
```

Action 只上传报告，不上传源码；SARIF 结果为 `note` 级并标明静态分析边界。同仓库自扫可写 `uses: ./`，跨仓库用上面这行。详见 [GitHub Action 指南](docs/user-guide/github-action.md)。

## 版本

当前版本 1.3.2，已发布 [v1.3.2](https://github.com/axin0X/CryptaLoom/releases/tag/v1.3.2)（2026-11-29）；上一版为 [v1.2.1](https://github.com/axin0X/CryptaLoom/releases/tag/v1.2.1)。1.3.0 新增四语言函数符号索引、保守的直接调用图、Python 有界跨函数密码上下文传播、函数级资产关联与方向性影响查询；1.3.1 把 Java 有界传播推进到深度 3，并加入 JCA transformation 拆分、类型感知重载收窄、工厂接收者上下文与构造器参数→final 字段桥接；1.3.2 新增 C/C++ 跨翻译单元调用图：项目提供 `compile_commands.json` 且安装可选 libclang 时按 clang USR 唯一证明连边，否则保持 unresolved。跨 TU 索引默认按翻译单元多进程分片（自动最多 4 个进程，少于 32 个 TU 串行，`--workers 1` 强制串行）；Crypto++ 8.9 的 174 个 C++ 库 TU gate 从串行 18 分 51 秒降到 478.4 秒（2.36×），summary、findings、资产与 7,376 条图边语义一致。mbedtls 3.6.8 用自身 CMake 工程生成编译数据库的真实语料 gate 新增 2,655 条调用边，finding 与资产覆盖零回归；Crypto++ gate 新增 177 条调用边，finding 与资产覆盖零回归，C++ 不再只有 fixture。动态分派和全程序分析仍不支持。变更记录见 [CHANGELOG](CHANGELOG.md)。

## 边界

CryptaLoom 不会：

- 自动改码、轮换证书或自动启用混合方案；
- 做未授权的网络扫描、完整数据流分析或运行时证据采集；
- 把静态命中说成风险或漏洞，把国密候选说成合规认证；
- 支持 Windows 7/8/8.1、Python 3.13 及以下或 Node 22 及以下（见[兼容矩阵](docs/compatibility.md)）。

「没有发现」也不等于「没有使用密码学」。这些约束落在数据模型、报告文案和测试里，详见[安全边界](docs/security-boundaries.md)与[检测边界](docs/detection-boundaries.md)。

## 文档

| 文档 | 内容 |
|---|---|
| [安装、升级与卸载](docs/user-guide/install.md) | Windows/Linux 安装、`doctor`、常见错误 |
| [CLI 指南](docs/user-guide/cli.md) | 全部命令、退出码、示例 |
| [Web UI 指南](docs/user-guide/web-ui.md) | 页面用途、数字含义、隐私边界 |
| [CBOM 导出](docs/user-guide/cbom.md) | CycloneDX 1.7 导出、字段映射与校验 |
| [兼容性矩阵](docs/compatibility.md) | Python / OS / Electron / 数据库版本边界 |
| [架构总览](docs/architecture/overview.md) | 分层、模块边界、数据模型 |
| [检测边界](docs/detection-boundaries.md) | 证据等级、结论规范、已知误报漏报 |
| [评估与迁移](docs/assessments.md) | PQC、国密、双目标计划、人工决策（含批量写入）、证据阻塞解除（协议证明可引用通过运行或人工声明）、由计划派生的验证证据（协议握手通过自动解除对应阻塞，不回写任务执行状态） |
| [规则开发](docs/rules-authoring.md) | 规则结构、夹具要求、外部规则包 |
| [技术决策](docs/decisions.md) | 影响后续改动的取舍 |
| [开发](docs/development/README.md) | 环境、本地门禁、跨平台约定 |

## 贡献与许可证

改动前先看[开发](docs/development/README.md)；规则变更遵循[规则开发](docs/rules-authoring.md)。提交前本地门禁全绿并同步 CHANGELOG。安全漏洞请按 [SECURITY.md](SECURITY.md) 的渠道私下报告。

[Apache-2.0](LICENSE) © 2026 The CryptaLoom Authors.
