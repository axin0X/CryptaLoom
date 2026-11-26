# v1.5 可选试用说明

这是一份**可选的可用性试用**材料，不是发布公告，也不是后续开发的硬性阻塞项。CryptaLoom 仍是静态分析 + 受控验证工具，不提供风险评分、合规认证或运行时安全证明。

## 1. 试用目标

用 30–45 分钟回答三个问题：

1. 一个没有参与开发的人，能否按文档完成安装、`doctor`、添加项目、扫描和打开报告？
2. 官方 Demo 的 27 条 findings 是否可复现，未知/候选/已确认是否被正确区分？
3. 报告和错误提示是否足以让人判断“下一步做什么”，而不是只看到一个数字？

不要求试用者提供真实源码。优先使用 [`examples/demo-project`](../../examples/README.md#example-demo)，或自己构造的合成项目。

## 2. 环境与前置

- Windows 10/11 x64，或 Ubuntu 22.04+/Debian 12+ x86-64；
- Python **3.14**；只跑 CLI 不需要 Node.js、Java、OpenSSL；
- 从源码安装时，构建 Web UI 需要 Node.js **26 LTS**；
- 可选桌面壳需要 Electron 45.5.0（仅本地构建，当前不发布桌面包）。

安装与首次扫描步骤以 [首次五分钟](../user-guide/install.md#first-five) 为准。不要依赖开发机的全局包、未声明环境变量或已有数据库。

## 3. 试用步骤

### 3.1 安装与自检（5 分钟）

```powershell
.\.venv\Scripts\cryptaloom.exe --version
.\.venv\Scripts\cryptaloom.exe doctor
```

```bash
.venv/bin/cryptaloom --version
.venv/bin/cryptaloom doctor
```

记录：版本、Python、平台、数据目录是否可写、数据库 schema、规则包数量、可选工具状态。`doctor` 的可选工具缺失不应阻塞扫描；Web UI 缺失只影响 `serve`。

### 3.2 官方 Demo（10 分钟）

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

```bash
./examples/demo-project/scan.sh
```

预期：**5 files scanned / 5 parsed；27 findings（26 confirmed、1 candidate、8 unknown）；27 assets**。打开 `build/demo-report/demo.html`，检查：

- `AES`、`RSA`、`EC`、`SM2`、`SM3`、`SM4` 是否出现在资产表；
- C++ `Botan::SHA_256` 是否为 **C1 candidate**，而不是 confirmed；
- 动态 `Cipher.getInstance(String)` 是否保留 **unknown**，没有被猜成某个算法；
- `negative.py` 的注释、字符串、同名函数、未使用 import 是否没有产生 finding。

### 3.3 扫描自己的项目（10–20 分钟）

只登记你有权读取的目录；扫描不执行目标代码、不上传源码：

```powershell
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name trial-project
.\.venv\Scripts\cryptaloom.exe scan prj_...
.\.venv\Scripts\cryptaloom.exe report scn_... --format html --output trial-report.html
```

```bash
.venv/bin/cryptaloom project add /path/to/your-repo --name trial-project
.venv/bin/cryptaloom scan prj_...
.venv/bin/cryptaloom report scn_... --format html --output trial-report.html
```

记录：扫描了多少文件、多少解析失败、findings 的 confirmed/candidate/unknown 比例、是否有明显误报/漏报、报告能否解释证据和限制。

### 3.4 可选桌面壳（5 分钟）

只有在你已构建 Web UI、并安装本地 CLI 时才尝试。当前桌面包**不发布、unsigned**，仅限本地自用/演示；桌面壳不是核心功能依赖。

## 4. 当前能力与边界（试用时请按此判断）

| 能做 | 不能做 |
|---|---|
| 静态识别 C/C++、Python、Java 源码中的密码 API、算法、库与用途 | 证明代码在运行时执行、密钥长度足够、协议配置安全 |
| 区分 confirmed / candidate / unknown，并保留证据、位置、规则版本与限制 | 给出风险评分、漏洞结论、合规认证或“已迁移”结论 |
| 独立运行 PQC 与 Guomi 评估、双目标迁移计划、受控验证任务 | 自动改写代码、自动执行迁移或替代人工评审 |
| 导出 JSON / HTML / SARIF 2.1.0 / CycloneDX 1.7 CBOM | 保证覆盖所有库、所有动态调用或所有构建变体 |
| 本机回环 Web UI、可选 Electron 薄壳、SQLite 备份恢复 | 云端多租户、账号系统、插件市场或远程规则自动更新 |

当前 Java 支持 JCA/JCE、Provider/Bouncy Castle、Maven/Gradle 静态依赖与只读 JAR 字节码；JAR 命中是独立 `BYTECODE_CALL` 证据、固定 C1 candidate。PQC 评估不会因为项目里出现 ML-KEM/ML-DSA 字样就声称已实现迁移。

## 5. 反馈分类

反馈请按以下五类之一标记；不要把所有问题都写成“检测不准”：

| 类别 | 典型问题 | 示例 |
|---|---|---|
| 安装/环境 | 装不上、`doctor` 报错、wheel 缺 Web 资源、平台不兼容 | `doctor` 显示 data dir NOT writable |
| 检测问题 | 漏报、误报、文件未解析、规则未命中 | 明明调用了 `EVP_DigestSignInit` 却没有 finding |
| 语义问题 | 算法/用途/操作/证据/unknown 判断错误 | 把 `Cipher.getInstance` 配置当成加密执行 |
| 报告问题 | HTML/JSON/SARIF/CBOM 字段、排序、导出、可读性 | CBOM 缺少某个资产或 properties 不可读 |
| 功能建议 | 新能力、新语言、新集成、体验改进 | 希望支持某个构建系统 |

每条反馈尽量包含：版本、平台、安装方式、复现命令、预期/实际、脱敏后的截图或报告片段、是否可用合成 fixture 复现。**不要附带真实密钥、生产证书、客户源码或未脱敏扫描输出。**

## 6. 隐私与联系边界

- 试用由项目所有者自行邀请；维护者/Agent **不得自动联系外部人员、发 Issue 或上传代码**。
- 源码和扫描结果留在试用者本机；反馈只提交脱敏片段或合成复现。
- 安全问题按 [`SECURITY.md`](../../SECURITY.md) 私下报告，不打开公开 Issue。
- 没有真实参与者时，状态只写“尚无外部反馈”，不生成模拟用户、模拟评分或模拟结论。

## 7. 状态

- **外部反馈：尚无外部反馈（截至 2026-11-26）。**
- 内部自测：Windows 干净 venv 安装 + Demo 复现 + Electron 45.5.0 E2E 已完成；Ubuntu 22.04.5 LTS 干净环境按 `requirements-dev.txt` + editable 源码安装，完整 pytest **4,502 passed / 5 skipped**、覆盖率 85.84%，Web Vitest 38 passed、Playwright 15 passed，Demo（5 files / 27 findings / 27 assets）与 `serve` 健康检查通过，Electron 45.5.0 在 Xvfb 下补充启动/设置页/退出冒烟通过。这些是内部自测，不替代外部试用证据；Linux 安装包与升级/卸载矩阵仍未验证。
- 试用不是 v1.6 的启动条件；本文件只用于收集真实可用性证据。

---

<a id="feedback"></a>

## 反馈模板

复制以下模板，按实际内容填写。不要提交真实密钥、生产证书、客户源码或未脱敏扫描输出。能用合成 fixture 复现时，优先附最小复现，而不是整个仓库。

---

### 1. 元信息

| 项目 | 填写 |
|---|---|
| 反馈日期 | YYYY-MM-DD |
| CryptaLoom 版本 | `cryptaloom --version` 输出 |
| Python / 平台 | 例如 3.14.10 / Windows 11 x64；或 3.14.x / Ubuntu 24.04 |
| 安装方式 | 源码 venv / wheel / 安装脚本 / 桌面壳 |
| 数据目录 | 默认或自定义（不要贴含用户名的完整路径，可写 `<data-dir>`） |
| 项目类型 | Python / C / C++ / Java / 混合 / Demo |
| 扫描 ID（可选） | `scn_...`（仅在你愿意公开时填写） |

### 2. 反馈类别（单选）

- [ ] 安装/环境问题
- [ ] 检测问题（漏报/误报/未解析/规则未命中）
- [ ] 语义问题（算法/用途/操作/证据/unknown 判断）
- [ ] 报告问题（JSON/HTML/SARIF/CBOM/可读性）
- [ ] 功能建议

### 3. 问题描述

**一句话结论：**

```text
例如：Python 项目里调用 hashlib.md5 没有产生 finding。
```

**预期行为：**

```text

```

**实际行为：**

```text

```

### 4. 复现

**最小命令/步骤：**

```powershell

```

```bash

```

**最小合成复现（不要贴真实源码）：**

```text
文件路径：
关键片段（脱敏）：
```

**报告/截图（脱敏）：**

```text

```

### 5. 影响与严重度

- [ ] 阻塞：无法安装/无法启动/扫描直接失败
- [ ] 高：核心检测明显漏报或误报，影响结论
- [ ] 中：语义/报告字段错误，但有 workaround
- [ ] 低：文案、排序、体验或建议

**是否影响你做出迁移/审计决定：**

```text

```

### 6. 环境自检

请附上脱敏后的 `doctor` 摘要（至少保留版本、平台、data dir、schema、rule packs、optional tools）：

```text

```

### 7. 建议与补充

```text

```

---

#### 维护者处理记录（反馈者无需填写）

| 项目 | 内容 |
|---|---|
| Triage 类别 | install / detection / semantic / report / feature |
| 是否可复现 | yes / no / needs-info |
| 关联规则/包 | `rule_id` / `rule_pack_id` |
| 关联扫描/报告 | `scn_...` / report path |
| 结论 | accepted / duplicate / by-design / needs-more-evidence / fixed |
| 修复版本/提交 |  |
| 隐私检查 | 已确认无密钥、客户源码、未脱敏输出 |
